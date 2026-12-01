import pytest
from src.models.atom import ResourceAtom
from src.models.clinical_evaluation import ClinicalEvaluationRecord
from src.models.clinical_memory import PatientClinicalMemory
from src.models.patient_state import PatientState
from src.models.session_recipe import SessionRecipeRecord
from src.models.spaced_repetition import SpacedRepetitionItem
from src.models.telemetry_log import TelemetryLogRecord


def test_resource_atom_model_structure():
    assert ResourceAtom.__tablename__ == "resources_dictionary"
    columns = {c.name: c for c in ResourceAtom.__table__.columns}
    assert "atom_id" in columns
    assert columns["atom_id"].primary_key is True
    assert "target_phoneme" in columns
    assert "suggested_level" in columns
    assert "semantic_category" in columns
    assert "articulation_difficulty" in columns
    assert "template" in columns
    assert "hardware" in columns
    assert "target_metric" in columns
    assert "config" in columns
    assert "created_at" in columns

    indexes = {idx.name for idx in ResourceAtom.__table__.indexes}
    assert "ix_resources_dictionary_level_phoneme" in indexes
    assert "ix_resources_dictionary_template_hardware" in indexes


def test_patient_state_model_structure():
    assert PatientState.__tablename__ == "patients_state"
    columns = {c.name: c for c in PatientState.__table__.columns}
    assert "patient_id" in columns
    assert columns["patient_id"].primary_key is True
    assert "current_level" in columns
    assert "consecutive_deficitary_count" in columns
    assert "last_evaluation_date" in columns
    assert "active_lag_tickets" in columns
    assert "updated_at" in columns


def test_spaced_repetition_item_model_structure():
    assert SpacedRepetitionItem.__tablename__ == "spaced_repetition_queue"
    columns = {c.name: c for c in SpacedRepetitionItem.__table__.columns}
    assert "item_id" in columns
    assert columns["item_id"].primary_key is True
    assert "patient_id" in columns
    assert "atom_id" in columns
    assert "target_phoneme" in columns
    assert "interval_stage" in columns
    assert "scheduled_for" in columns
    assert "status" in columns

    indexes = {idx.name for idx in SpacedRepetitionItem.__table__.indexes}
    assert "ix_srs_patient_schedule_status" in indexes


def test_patient_clinical_memory_model_structure():
    assert PatientClinicalMemory.__tablename__ == "patient_clinical_memory"
    columns = {c.name: c for c in PatientClinicalMemory.__table__.columns}
    assert "memory_id" in columns
    assert columns["memory_id"].primary_key is True
    assert "patient_id" in columns
    assert "session_id" in columns
    assert "rag_summary" in columns
    assert "embedding" in columns
    assert "created_at" in columns

    # Verify pgvector dimension
    embedding_type = columns["embedding"].type
    assert hasattr(embedding_type, "dim")
    assert embedding_type.dim == 768

    indexes = {idx.name: idx for idx in PatientClinicalMemory.__table__.indexes}
    assert "ix_clinical_memory_embedding_hnsw" in indexes
    hnsw_index = indexes["ix_clinical_memory_embedding_hnsw"]
    assert hnsw_index.dialect_options["postgresql"]["using"] == "hnsw"
    assert hnsw_index.dialect_options["postgresql"]["ops"]["embedding"] == "vector_cosine_ops"


def test_telemetry_log_record_model_structure():
    assert TelemetryLogRecord.__tablename__ == "telemetry_logs"
    columns = {c.name: c for c in TelemetryLogRecord.__table__.columns}
    assert "session_id" in columns
    assert columns["session_id"].primary_key is True
    assert "patient_id" in columns
    assert "raw_log" in columns
    assert "status" in columns

    indexes = {idx.name: idx for idx in TelemetryLogRecord.__table__.indexes}
    assert "ix_telemetry_logs_raw_log_gin" in indexes
    gin_index = indexes["ix_telemetry_logs_raw_log_gin"]
    assert gin_index.dialect_options["postgresql"]["using"] == "gin"


def test_session_recipe_record_model_structure():
    assert SessionRecipeRecord.__tablename__ == "session_recipes"
    columns = {c.name: c for c in SessionRecipeRecord.__table__.columns}
    assert "session_id" in columns
    assert "patient_id" in columns
    assert "mode" in columns
    assert "recipe" in columns

    indexes = {idx.name: idx for idx in SessionRecipeRecord.__table__.indexes}
    assert "ix_session_recipes_recipe_gin" in indexes
    gin_index = indexes["ix_session_recipes_recipe_gin"]
    assert gin_index.dialect_options["postgresql"]["using"] == "gin"


def test_clinical_evaluation_record_model_structure():
    assert ClinicalEvaluationRecord.__tablename__ == "clinical_evaluations"
    columns = {c.name: c for c in ClinicalEvaluationRecord.__table__.columns}
    assert "session_id" in columns
    assert "patient_id" in columns
    assert "evaluation_output" in columns
