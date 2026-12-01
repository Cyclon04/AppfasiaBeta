import io
import pytest


@pytest.mark.asyncio
async def test_patient_crud_lifecycle(client_with_db):
    # 1. Register a guardian to obtain a valid token
    reg_res = await client_with_db.post(
        "/api/v1/auth/register",
        json={
            "email": "tutor.lucas@appfasia.org",
            "password": "PasswordLucas123",
            "full_name": "Mamá de Lucas",
        },
    )
    assert reg_res.status_code == 201
    token = reg_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Create Patient
    create_payload = {
        "first_name": "Lucas",
        "last_name": "Gómez",
        "birth_date": "2022-04-15",
        "diagnosis_notes": "Afasia expresiva infantil",
        "initial_level": 2,
        "avatar_id": "avatar_explorer",
    }
    create_res = await client_with_db.post("/api/v1/patients/", json=create_payload, headers=headers)
    assert create_res.status_code == 201
    patient_data = create_res.json()
    patient_id = patient_data["patient_id"]
    assert patient_data["first_name"] == "Lucas"
    assert patient_data["full_name"] == "Lucas Gómez"
    assert patient_data["current_level"] == 2
    assert patient_data["age_years"] is not None
    assert patient_data["age_years"] > 0

    # 3. List Patients for this guardian
    list_res = await client_with_db.get("/api/v1/patients/", headers=headers)
    assert list_res.status_code == 200
    patients_list = list_res.json()
    assert len(patients_list) == 1
    assert patients_list[0]["patient_id"] == patient_id

    # 4. Get Patient Detail
    get_res = await client_with_db.get(f"/api/v1/patients/{patient_id}", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["patient_id"] == patient_id

    # 5. Update Patient
    update_res = await client_with_db.put(
        f"/api/v1/patients/{patient_id}",
        json={"first_name": "Lucas Mateo", "avatar_id": "avatar_astronaut"},
        headers=headers,
    )
    assert update_res.status_code == 200
    updated_data = update_res.json()
    assert updated_data["first_name"] == "Lucas Mateo"
    assert updated_data["full_name"] == "Lucas Mateo Gómez"
    assert updated_data["avatar_id"] == "avatar_astronaut"

    # 6. Submit Tutor Context Note
    note_payload = {
        "tags": ["CANSADO", "FIEBRE_LEVE"],
        "note": "El niño tuvo mala noche, observar si se frustra rápido.",
    }
    note_res = await client_with_db.post(
        f"/api/v1/patients/{patient_id}/tutor-note",
        json=note_payload,
        headers=headers,
    )
    assert note_res.status_code == 200
    assert note_res.json()["status"] == "success"
    assert "CANSADO" in note_res.json()["recorded_tags"]


@pytest.mark.asyncio
async def test_static_assets_serving(client_with_db):
    # Verify PNG images serve with 200 OK and valid mime
    png_res = await client_with_db.get("/assets/img/vaca.png")
    assert png_res.status_code == 200
    assert "image/png" in png_res.headers.get("content-type", "")
    assert len(png_res.content) > 50

    # Verify MP3 prompts serve with 200 OK and audio mime
    mp3_res = await client_with_db.get("/assets/audio/prompts/busca_vaca.mp3")
    assert mp3_res.status_code == 200
    assert "audio" in mp3_res.headers.get("content-type", "")
    assert len(mp3_res.content) > 100


@pytest.mark.asyncio
async def test_audio_speech_upload(client_with_db):
    # Mock speech audio bytes
    fake_wav_bytes = b"RIFF" + b"\x00" * 100
    files = {
        "audio_file": ("speaking_attempt_01.wav", io.BytesIO(fake_wav_bytes), "audio/wav"),
    }
    data = {
        "session_id": "SES_TEST_AUDIO_01",
        "patient_id": "PAT_001",
        "activity_id": "ACT_NOMBRADOR_01",
    }
    upload_res = await client_with_db.post(
        "/api/v1/telemetry/audio/upload",
        data=data,
        files=files,
    )
    assert upload_res.status_code == 201
    res_json = upload_res.json()
    assert res_json["status"] == "uploaded"
    assert res_json["session_id"] == "SES_TEST_AUDIO_01"
    assert res_json["activity_id"] == "ACT_NOMBRADOR_01"
    assert "storage_uri" in res_json
