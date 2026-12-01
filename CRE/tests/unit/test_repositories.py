from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from src.models.atom import ResourceAtom
from src.models.clinical_memory import PatientClinicalMemory
from src.models.patient_state import PatientState
from src.models.session_recipe import SessionRecipeRecord
from src.models.spaced_repetition import SpacedRepetitionItem
from src.models.telemetry_log import TelemetryLogRecord
from src.repositories.clinical_memory_repository import ClinicalMemoryRepository
from src.repositories.dictionary_repository import DictionaryRepository
from src.repositories.patient_state_repository import PatientStateRepository
from src.repositories.session_recipe_repository import SessionRecipeRepository
from src.repositories.spaced_repetition_repository import SpacedRepetitionRepository
from src.repositories.telemetry_repository import TelemetryRepository


def create_mock_async_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.add_all = MagicMock()
    return session


@pytest.mark.asyncio
async def test_dictionary_repository_list_and_count():
    session = create_mock_async_session()

    # Mock scalars result for list_atoms
    mock_atom = ResourceAtom(
        atom_id="ATOM_L1_01",
        target_phoneme="m",
        suggested_level=1,
        semantic_category="familia",
        articulation_difficulty="BAJA",
        template="El_Nombrador",
        hardware="V-M",
        target_metric="IPF",
        config={"target_word": "Mama"},
    )
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [mock_atom]

    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    mock_result.scalar_one.return_value = 1

    session.execute.return_value = mock_result

    repo = DictionaryRepository(session)
    atoms = await repo.list_atoms(suggested_level=1, target_phoneme="m")
    assert len(atoms) == 1
    assert atoms[0].atom_id == "ATOM_L1_01"

    count = await repo.count_atoms(suggested_level=1)
    assert count == 1
    assert session.execute.call_count == 2


@pytest.mark.asyncio
async def test_patient_state_repository_create_and_update():
    session = create_mock_async_session()
    session.get.return_value = None  # No existing patient

    repo = PatientStateRepository(session)
    new_patient = await repo.create_or_init(patient_id="PAT_NEW", current_level=2)
    assert new_patient.patient_id == "PAT_NEW"
    assert new_patient.current_level == 2
    assert new_patient.consecutive_deficitary_count == 0
    session.add.assert_called_once()
    session.flush.assert_called_once()

    # Test update
    existing_patient = PatientState(
        patient_id="PAT_001",
        current_level=2,
        consecutive_deficitary_count=0,
    )
    session.get.return_value = existing_patient
    updated = await repo.update_clinical_state(
        patient_id="PAT_001",
        new_level=3,
        consecutive_deficitary_count=1,
        active_lag_tickets=["LAG_TICKET_P01"],
    )
    assert updated.current_level == 3
    assert updated.consecutive_deficitary_count == 1
    assert updated.active_lag_tickets == ["LAG_TICKET_P01"]


@pytest.mark.asyncio
async def test_spaced_repetition_repository():
    session = create_mock_async_session()
    repo = SpacedRepetitionRepository(session)

    now = datetime.now(timezone.utc)
    item = await repo.schedule_atom(
        patient_id="PAT_001",
        atom_id="ATOM_L1_01",
        target_phoneme="m",
        interval_stage="24H",
        scheduled_for=now,
    )
    assert item.patient_id == "PAT_001"
    assert item.interval_stage == "24H"
    assert item.status == "PENDING"
    session.add.assert_called_once()

    # Test update status
    mock_item = SpacedRepetitionItem(
        item_id=1,
        patient_id="PAT_001",
        atom_id="ATOM_L1_01",
        interval_stage="24H",
        scheduled_for=now,
        status="PENDING",
    )
    session.get.return_value = mock_item
    updated_item = await repo.update_status(item_id=1, status="COMPLETED")
    assert updated_item.status == "COMPLETED"


@pytest.mark.asyncio
async def test_clinical_memory_repository():
    session = create_mock_async_session()
    repo = ClinicalMemoryRepository(session)

    dummy_embedding = [0.1] * 768
    memory = await repo.add_memory(
        patient_id="PAT_001",
        session_id="SES_001",
        rag_summary="Sesion completada con exito",
        embedding=dummy_embedding,
    )
    assert memory.patient_id == "PAT_001"
    assert memory.session_id == "SES_001"
    assert len(memory.embedding) == 768
    session.add.assert_called_once()

    # Test similar memories search mock
    mock_memory_record = PatientClinicalMemory(
        memory_id=1,
        patient_id="PAT_001",
        session_id="SES_001",
        rag_summary="Sesion previa",
        embedding=dummy_embedding,
    )
    mock_result = MagicMock()
    mock_result.all.return_value = [(mock_memory_record, 0.05)]
    session.execute.return_value = mock_result

    similar = await repo.search_similar_memories(
        patient_id="PAT_001",
        query_embedding=dummy_embedding,
        limit=1,
    )
    assert len(similar) == 1
    retrieved_memory, distance = similar[0]
    assert retrieved_memory.session_id == "SES_001"
    assert distance == 0.05


@pytest.mark.asyncio
async def test_telemetry_repository():
    session = create_mock_async_session()
    repo = TelemetryRepository(session)

    record = await repo.save_log(
        session_id="SES_001",
        patient_id="PAT_001",
        raw_log={"key": "value"},
    )
    assert record.session_id == "SES_001"
    assert record.status == "RECEIVED"
    session.add.assert_called_once()

    session.get.return_value = record
    updated = await repo.update_status("SES_001", "PROCESSED")
    assert updated.status == "PROCESSED"


@pytest.mark.asyncio
async def test_session_recipe_repository():
    session = create_mock_async_session()
    repo = SessionRecipeRepository(session)

    record = await repo.save_recipe(
        session_id="SES_001",
        patient_id="PAT_001",
        mode="REGULAR_LESSON",
        recipe={"activities": []},
    )
    assert record.session_id == "SES_001"
    assert record.mode == "REGULAR_LESSON"
    session.add.assert_called_once()
