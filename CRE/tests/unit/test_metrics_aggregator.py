import pytest
from src.services.metrics_aggregator import MetricsAggregator


def test_metrics_aggregator_valid_session():
    telemetry_data = {
        "session_id": "SES_TEST_001",
        "patient_id": "PAT_001",
        "ambient_snr_avg_dbfs": -34.2,
        "tutor_context_tags": ["DORMIO_BIEN"],
        "minigames_triggered": 0,
        "events": [
            {
                "activity_id": "ACT_01",
                "hardware_used": "T-S",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 2.15,
                "is_correct": True,
            },
            {
                "activity_id": "ACT_02",
                "hardware_used": "V-M",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 3.80,
                "ipf_score": 100.0,
                "raw_transcription_utterance": "el pato amarillo",
            },
            {
                "activity_id": "ACT_03",
                "hardware_used": "T-A",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 5.40,
                "is_correct": False,
            },
        ],
    }

    result = MetricsAggregator.aggregate(telemetry_data)

    assert result.session_id == "SES_TEST_001"
    assert result.patient_id == "PAT_001"
    assert result.total_events == 3
    assert result.total_voice_events == 1
    assert result.total_receptive_events == 2

    # Voice IPF
    assert result.ipf_avg == 100.0

    # TRA Average: (2.15 + 3.80 + 5.40) / 3 = 11.35 / 3 = 3.78
    assert result.tra_avg == 3.78

    # ICR: 1 success in 1st attempt / 2 receptive activities = 50.0%
    assert result.icr == 50.0

    # Noise check: -34.2 dBFS is quiet (<= -25.0)
    assert result.is_noisy_environment is False

    # Utterances
    assert result.transcription_utterances == ["el pato amarillo"]


def test_metrics_aggregator_noisy_environment():
    telemetry_data = {
        "session_id": "SES_NOISY",
        "patient_id": "PAT_002",
        "ambient_snr_avg_dbfs": -18.5,  # Exceeds -25 dBFS threshold
        "events": [
            {
                "activity_id": "ACT_01",
                "hardware_used": "V-M",
                "status": "VALID_RESPONSE",
                "tra_sec": 2.0,
                "ipf_score": 70.0,
                "raw_transcription_utterance": "casa",
            }
        ],
    }

    result = MetricsAggregator.aggregate(telemetry_data)
    assert result.is_noisy_environment is True
    assert result.ipf_avg == 70.0
    assert result.icr == 0.0


def test_metrics_aggregator_empty_events():
    telemetry_data = {
        "session_id": "SES_EMPTY",
        "patient_id": "PAT_003",
        "ambient_snr_avg_dbfs": -30.0,
        "events": [],
    }

    result = MetricsAggregator.aggregate(telemetry_data)
    assert result.ipf_avg == 0.0
    assert result.tra_avg == 0.0
    assert result.icr == 0.0
    assert len(result.transcription_utterances) == 0
