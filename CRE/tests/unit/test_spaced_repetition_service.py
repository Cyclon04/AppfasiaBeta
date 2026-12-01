from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from src.models.spaced_repetition import SpacedRepetitionItem
from src.services.spaced_repetition_service import SpacedRepetitionService


@pytest.mark.asyncio
async def test_srs_new_mastered_atom_enqueued_24h():
    session = AsyncMock()
    session.add = MagicMock()
    service = SpacedRepetitionService(session)

    # Mock no due items currently in queue
    service.repo.get_due_items = AsyncMock(return_value=[])
    service.repo.schedule_atom = AsyncMock()

    events = [
        {
            "activity_id": "ATOM_PATO",
            "hardware_used": "V-M",
            "expected_phonemes": ["p", "a", "t", "o"],
            "ipf_score": 100.0,
            "tra_sec": 3.0,
        }
    ]

    base_time = datetime(2026, 10, 20, 10, 0, tzinfo=timezone.utc)
    updates = await service.update_spaced_repetition("PAT_001", events, base_time)

    assert len(updates) == 1
    assert updates[0]["action"] == "ENQUEUED_24H"
    assert updates[0]["phoneme"] == "p"
    service.repo.schedule_atom.assert_called_once()


@pytest.mark.asyncio
async def test_srs_stage_progression_from_24h_to_72h():
    session = AsyncMock()
    session.add = MagicMock()
    service = SpacedRepetitionService(session)

    existing_item = SpacedRepetitionItem(
        item_id=10,
        patient_id="PAT_001",
        atom_id="ATOM_PATO",
        target_phoneme="p",
        interval_stage="24H",
        status="PENDING",
        scheduled_for=datetime(2026, 10, 20, 10, 0, tzinfo=timezone.utc),
    )
    service.repo.get_due_items = AsyncMock(return_value=[existing_item])
    service.repo.update_status = AsyncMock()
    service.repo.schedule_atom = AsyncMock()

    events = [
        {
            "activity_id": "ATOM_PATO",
            "hardware_used": "V-M",
            "expected_phonemes": ["p", "a", "t", "o"],
            "ipf_score": 90.0,
            "tra_sec": 2.5,
        }
    ]

    base_time = datetime(2026, 10, 20, 10, 0, tzinfo=timezone.utc)
    updates = await service.update_spaced_repetition("PAT_001", events, base_time)

    assert len(updates) == 1
    assert updates[0]["action"] == "PROMOTED"
    assert updates[0]["new_stage"] == "72H"
    service.repo.update_status.assert_called_once_with(10, "COMPLETED")
    service.repo.schedule_atom.assert_called_once()


@pytest.mark.asyncio
async def test_srs_regression_resets_to_24h():
    session = AsyncMock()
    session.add = MagicMock()
    service = SpacedRepetitionService(session)

    existing_item = SpacedRepetitionItem(
        item_id=15,
        patient_id="PAT_001",
        atom_id="ATOM_CASA",
        target_phoneme="k",
        interval_stage="7D",
        status="PENDING",
        scheduled_for=datetime(2026, 10, 20, 10, 0, tzinfo=timezone.utc),
    )
    service.repo.get_due_items = AsyncMock(return_value=[existing_item])
    service.repo.update_status = AsyncMock()
    service.repo.schedule_atom = AsyncMock()

    # Regression event: IPF drops to 40% (< 60%)
    events = [
        {
            "activity_id": "ATOM_CASA",
            "hardware_used": "V-M",
            "expected_phonemes": ["k", "a", "s", "a"],
            "ipf_score": 40.0,
            "tra_sec": 3.5,
        }
    ]

    base_time = datetime(2026, 10, 20, 10, 0, tzinfo=timezone.utc)
    updates = await service.update_spaced_repetition("PAT_001", events, base_time)

    assert len(updates) == 1
    assert updates[0]["action"] == "RESET_TO_24H"
    assert updates[0]["phoneme"] == "k"
    service.repo.update_status.assert_called_once_with(15, "RESET")
    service.repo.schedule_atom.assert_called_once()
