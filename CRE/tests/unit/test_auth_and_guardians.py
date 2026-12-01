import pytest
from src.core.jwt import create_access_token, decode_access_token, hash_password, verify_password


def test_password_hashing():
    plain = "SuperSecretPassword123!"
    hashed = hash_password(plain)

    assert hashed != plain
    assert verify_password(plain, hashed) is True
    assert verify_password("WrongPassword!", hashed) is False


def test_jwt_token_encode_decode():
    payload = {"sub": "GRD_TEST_999", "email": "tutor.test@appfasia.org"}
    token = create_access_token(payload)

    assert isinstance(token, str)
    decoded = decode_access_token(token)
    assert decoded is not None
    assert decoded["sub"] == "GRD_TEST_999"
    assert decoded["email"] == "tutor.test@appfasia.org"
    assert "exp" in decoded


@pytest.mark.asyncio
async def test_auth_register_and_login_flow(client_with_db):
    test_email = "maria.guardia@appfasia.org"
    test_pwd = "PasswordSeguro2026"

    # 1. Register new guardian
    reg_payload = {
        "email": test_email,
        "password": test_pwd,
        "full_name": "María Guardia",
        "phone": "+5491145678901",
    }
    res_reg = await client_with_db.post("/api/v1/auth/register", json=reg_payload)
    assert res_reg.status_code == 201
    data_reg = res_reg.json()
    assert "access_token" in data_reg
    assert data_reg["token_type"] == "bearer"
    assert data_reg["full_name"] == "María Guardia"
    guardian_id = data_reg["guardian_id"]

    # 2. Duplicate registration attempt should return 409
    res_dup = await client_with_db.post("/api/v1/auth/register", json=reg_payload)
    assert res_dup.status_code == 409

    # 3. Successful login
    login_payload = {
        "email": test_email,
        "password": test_pwd,
    }
    res_login = await client_with_db.post("/api/v1/auth/login", json=login_payload)
    assert res_login.status_code == 200
    data_login = res_login.json()
    assert "access_token" in data_login
    token = data_login["access_token"]

    # 4. Failed login with wrong password
    bad_login = {
        "email": test_email,
        "password": "WrongPassword123",
    }
    res_bad = await client_with_db.post("/api/v1/auth/login", json=bad_login)
    assert res_bad.status_code == 401

    # 5. Access /me with valid Bearer token
    headers = {"Authorization": f"Bearer {token}"}
    res_me = await client_with_db.get("/api/v1/auth/me", headers=headers)
    assert res_me.status_code == 200
    data_me = res_me.json()
    assert data_me["guardian_id"] == guardian_id
    assert data_me["email"] == test_email
    assert data_me["full_name"] == "María Guardia"

    # 6. Verify password endpoint (Parental gate)
    res_pwd_ok = await client_with_db.post(
        "/api/v1/auth/verify-password",
        json={"password": test_pwd},
        headers=headers,
    )
    assert res_pwd_ok.status_code == 200
    assert res_pwd_ok.json()["verified"] is True

    res_pwd_bad = await client_with_db.post(
        "/api/v1/auth/verify-password",
        json={"password": "IncorrectPassword!"},
        headers=headers,
    )
    assert res_pwd_bad.status_code == 401


@pytest.mark.asyncio
async def test_auth_me_requires_jwt_token(unauth_client):
    # Without headers, strict JWT authentication returns 401 Unauthorized
    res = await unauth_client.get("/api/v1/auth/me")
    assert res.status_code == 401
    assert "Credenciales no proporcionadas" in res.json()["detail"]


@pytest.mark.asyncio
async def test_auth_update_profile_and_password(client_with_db):
    reg_payload = {
        "email": "tutor.edit@appfasia.org",
        "password": "OldPassword123!",
        "full_name": "Carlos Tutor",
        "phone": "+525511223344",
    }
    res_reg = await client_with_db.post("/api/v1/auth/register", json=reg_payload)
    assert res_reg.status_code == 201
    token = res_reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Update name and phone
    res_upd = await client_with_db.put(
        "/api/v1/auth/me",
        json={"full_name": "Carlos Gómez", "phone": "+525599887766"},
        headers=headers,
    )
    assert res_upd.status_code == 200
    assert res_upd.json()["full_name"] == "Carlos Gómez"
    assert res_upd.json()["phone"] == "+525599887766"

    # 2. Password change fails with wrong current_password
    res_bad_pwd = await client_with_db.put(
        "/api/v1/auth/me",
        json={"current_password": "WrongPassword!", "new_password": "NewPassword456!"},
        headers=headers,
    )
    assert res_bad_pwd.status_code == 401

    # 3. Password change succeeds with valid current_password
    res_ok_pwd = await client_with_db.put(
        "/api/v1/auth/me",
        json={"current_password": "OldPassword123!", "new_password": "NewPassword456!"},
        headers=headers,
    )
    assert res_ok_pwd.status_code == 200

    # 4. Login works with the new password
    res_login = await client_with_db.post(
        "/api/v1/auth/login",
        json={"email": "tutor.edit@appfasia.org", "password": "NewPassword456!"},
    )
    assert res_login.status_code == 200
