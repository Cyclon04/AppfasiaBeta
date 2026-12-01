from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import AsyncClient
from src.db.session import get_db
from src.main import app
from src.models.atom import ResourceAtom
from src.models.patient_state import PatientState


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.add_all = MagicMock()
    app.dependency_overrides[get_db] = lambda: session
    yield session
    app.dependency_overrides.pop(get_db, None)


@pytest.mark.asyncio
async def test_initialize_patient_endpoint(client: AsyncClient, mock_db_session):
    # Patient does not exist initially
    mock_db_session.get.return_value = None

    payload = {"patient_id": "PAT_TEST_001", "initial_level": 2}
    response = await client.post("/api/v1/patients/init", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["patient_id"] == "PAT_TEST_001"
    assert data["current_level"] == 2
    assert data["consecutive_deficitary_count"] == 0


@pytest.mark.asyncio
async def test_get_patient_state_endpoint(client: AsyncClient, mock_db_session):
    mock_patient = PatientState(
        patient_id="PAT_TEST_001",
        guardian_id="GUARDIAN_AUDIT_01",
        current_level=3,
        consecutive_deficitary_count=1,
        active_lag_tickets=["LAG_TICKET_K01"],
        last_evaluation_date=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    mock_db_session.get.return_value = mock_patient

    response = await client.get("/api/v1/patients/PAT_TEST_001/state")
    assert response.status_code == 200
    data = response.json()
    assert data["patient_id"] == "PAT_TEST_001"
    assert data["current_level"] == 3
    assert data["consecutive_deficitary_count"] == 1
    assert "LAG_TICKET_K01" in data["active_lag_tickets"]


@pytest.mark.asyncio
async def test_get_patient_state_not_found(client: AsyncClient, mock_db_session):
    mock_db_session.get.return_value = None

    response = await client.get("/api/v1/patients/PAT_UNKNOWN/state")
    assert response.status_code == 404
    data = response.json()
    assert "not found" in data["detail"].lower()


@pytest.mark.asyncio
async def test_list_dictionary_atoms_endpoint(client: AsyncClient, mock_db_session):
    mock_atom = ResourceAtom(
        atom_id="ATOM_L1_01",
        target_phoneme="p",
        suggested_level=1,
        semantic_category="animales",
        articulation_difficulty="BAJA",
        template="El_Nombrador",
        hardware="V-M",
        target_metric="IPF",
        config={"target_word": "Pato"},
        created_at=datetime.now(timezone.utc),
    )
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [mock_atom]

    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    mock_result.scalar_one.return_value = 1

    mock_db_session.execute.return_value = mock_result

    response = await client.get("/api/v1/dictionary/atoms?suggested_level=1&target_phoneme=p")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["atom_id"] == "ATOM_L1_01"
    assert data["items"][0]["target_phoneme"] == "p"


@pytest.mark.asyncio
async def test_get_atom_by_id_endpoint(client: AsyncClient, mock_db_session):
    mock_atom = ResourceAtom(
        atom_id="ATOM_L1_01",
        target_phoneme="p",
        suggested_level=1,
        semantic_category="animales",
        articulation_difficulty="BAJA",
        template="El_Nombrador",
        hardware="V-M",
        target_metric="IPF",
        config={"target_word": "Pato"},
        created_at=datetime.now(timezone.utc),
    )
    mock_db_session.get.return_value = mock_atom

    response = await client.get("/api/v1/dictionary/atoms/ATOM_L1_01")
    assert response.status_code == 200
    data = response.json()
    assert data["atom_id"] == "ATOM_L1_01"


@pytest.mark.asyncio
async def test_get_atom_by_id_not_found(client: AsyncClient, mock_db_session):
    mock_db_session.get.return_value = None

    response = await client.get("/api/v1/dictionary/atoms/NON_EXISTENT")
    assert response.status_code == 404
