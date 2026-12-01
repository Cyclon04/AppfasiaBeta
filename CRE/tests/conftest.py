import atexit
import gc
import json
import re
from unittest.mock import AsyncMock, MagicMock, patch

atexit.register(gc.disable)
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from src.core.config import settings
from src.core.jwt import create_access_token
from src.core.security import get_current_guardian, get_current_patient_id
from src.db.base import Base
from src.db.session import get_db
from src.main import app
from src.models import (
    ClinicalEvaluationRecord,
    Guardian,
    PatientClinicalMemory,
    PatientState,
    ResourceAtom,
    SessionAnalyticsHistory,
    SessionRecipeRecord,
    SpacedRepetitionItem,
    TelemetryLogRecord,
)

TEST_GUARDIAN = Guardian(
    guardian_id="GUARDIAN_AUDIT_01",
    email="test_tutor@appfasia.org",
    full_name="Tutor Test",
    hashed_password="mock-test-password-hash",
)


@pytest.fixture(autouse=True)
def mock_google_genai_cloud(monkeypatch):
    """
    Mock google.genai.Client for automated test suites so that third-party Gemini cloud
    deliberation and embedding pipelines execute end-to-end without network dependencies.
    """
    mock_client = MagicMock()

    def fake_generate_content(model, contents, config=None):
        resp = MagicMock()
        text_content = str(contents)
        sys_instruction = str((config or {}).get("system_instruction", ""))

        # 1. Chatbot plain-text generation mock
        if "Tutor (consulta actual):" in text_content or "Asistente Fonoaudiologico de Orientacion Familiar" in sys_instruction:
            name_match = re.search(r"- Nombre:\s*([^\n]+)", sys_instruction)
            patient_name = name_match.group(1).strip() if name_match else "tu hijo"
            if "ALERTA PRIORITARIA" in sys_instruction:
                resp.text = (
                    f"Para el cuidado de {patient_name}, es prioritario consultar con un fonoaudiologo "
                    "clinico o pediatra para evaluar estas senales. Mientras tanto, aplica la tecnica de "
                    "Expansion del Habla validando cada intento comunicativo con frases breves."
                )
            else:
                resp.text = (
                    f"Con base en el progreso de {patient_name}, te recomiendo aplicar la tecnica de "
                    "Expansion del Habla durante el juego diario: repite su palabra con claridad y agrega "
                    "una o dos palabras funcionales sin presionar. Esta orientacion no constituye un "
                    "diagnostico medico y complementa el seguimiento de su fonoaudiologo."
                )
            return resp

        sid_match = re.search(r"ID de Sesion:\s*([^\n]+)", text_content)
        pid_match = re.search(r"ID de Paciente:\s*([^\n]+)", text_content)
        lvl_match = re.search(
            r"(?:Nivel Actual del Paciente|Nivel Tentativo Inicial \(por Edad\)):\s*Nivel\s*(\d+)",
            text_content,
        )
        def_match = re.search(r"Sesiones Deficitarias Consecutivas Previas:\s*(\d+)", text_content)
        ipf_match = re.search(r"IPF Promedio.*?:\s*(\d+(?:\.\d+)?)", text_content)
        icr_match = re.search(r"ICR.*?:\s*(\d+(?:\.\d+)?)", text_content)
        lme_match = re.search(r"LME.*?:\s*(\d+(?:\.\d+)?)", text_content)
        rtl_match = re.search(r"RTL.*?:\s*(\d+(?:\.\d+)?)", text_content)
        failed_match = re.search(r"Fonemas con Dificultad en Sesion:\s*\[([^\]]*)\]", text_content)

        sid = sid_match.group(1).strip() if sid_match else "SES_TEST"
        pid = pid_match.group(1).strip() if pid_match else "PAT_001"
        lvl = int(lvl_match.group(1)) if lvl_match else 2
        consec_def = int(def_match.group(1)) if def_match else 0
        ipf = float(ipf_match.group(1)) if ipf_match else 80.0
        icr = float(icr_match.group(1)) if icr_match else 80.0
        lme = float(lme_match.group(1)) if lme_match else 2.5
        rtl = float(rtl_match.group(1)) if rtl_match else 0.7

        raw_failed = (
            [x.strip(" '\"") for x in failed_match.group(1).split(",") if x.strip(" '\"")]
            if failed_match
            else []
        )

        # 2. Diagnostic post-test mock (no clinical inertia)
        if "EVALUACION DIAGNOSTICA POST-TEST" in text_content:
            reason_match = re.search(r"termination_reason\):\s*([^\n]+)", text_content)
            basal_match = re.search(r"basal_established\):\s*([^\n]+)", text_content)
            reason = reason_match.group(1).strip() if reason_match else "COMPLETED_NORMALLY"
            basal_val = basal_match.group(1).strip() if basal_match else "None"

            is_motor_discrepancy = icr >= 80.0 and ipf < 50.0
            if is_motor_discrepancy:
                eff_lvl = lvl
                lags = raw_failed if raw_failed else ["p", "t", "k"]
            elif reason == "CEILING_REACHED" or basal_val == "False":
                eff_lvl = max(1, lvl - 1)
                lags = raw_failed
            elif ipf >= 80.0 and icr >= 80.0 and reason == "BASAL_CONFIRMED":
                eff_lvl = min(5, lvl + 1)
                lags = raw_failed
            else:
                eff_lvl = lvl
                lags = raw_failed

            level_change = (
                "PROMOTE" if eff_lvl > lvl else ("DEMOTE" if eff_lvl < lvl else "MAINTAIN")
            )
            eval_payload = {
                "clinical_reasoning_cot": (
                    f"Diagnostico {reason}: ICR={icr}%, IPF={ipf}%, LME={lme}. "
                    f"Nivel calibrado={eff_lvl}, lags={lags}."
                ),
                "session_id": sid,
                "patient_id": pid,
                "computed_metrics": {
                    "lme": lme,
                    "rtl": rtl,
                    "icg": 85.0 if icr >= 70.0 else 60.0,
                    "iac": 90.0 if icr >= 70.0 else 65.0,
                },
                "clinical_evaluation": {
                    "level_change": level_change,
                    "assigned_level_effective": eff_lvl,
                    "consecutive_deficitary_sessions": 0,
                    "lag_tickets_emitted": bool(lags),
                    "target_lag_phonemes": lags,
                },
                "parent_report_markdown": (
                    f"# Reporte Inicial de Diagnostico Fonoaudiologico\n"
                    f"**Nivel Base Asignado:** Nivel {eff_lvl}\n\n"
                    f"### Fortalezas Observadas (En que destaca)\n"
                    f"- Comprension receptiva observada del {icr}%.\n\n"
                    f"### Areas por Fortalecer (Que falta por mejorar)\n"
                    f"- Precision fonologica de {ipf}% y practica guiada en casa.\n\n"
                    f"### Recomendaciones Iniciales para el Hogar\n"
                    f"1. Aplicar Expansion del Habla en actividades cotidianas.\n"
                    f"2. Celebrar cada intento comunicativo espontaneo."
                ),
                "rag_summary_text": (
                    f"RAG Genesis Diagnostico {sid} ({reason}). Nivel Base: {eff_lvl}. "
                    f"IPF: {ipf}%, ICR: {icr}%. Lags: {lags}."
                ),
            }
            resp.text = json.dumps(eval_payload)
            return resp

        is_sick = (
            "ENFERMO" in text_content
            or "FIEBRE" in text_content
            or "CANSANCIO" in text_content
            or "MAL_SUENO" in text_content
        )
        is_mastery = ipf >= 85.0 and icr >= 85.0
        is_deficit = ipf < 60.0 or icr < 65.0

        if is_mastery:
            level_change = "PROMOTE"
            eff_lvl = min(5, lvl + 1)
            new_def = 0
        elif is_deficit:
            if is_sick:
                level_change = "MAINTAIN"
                eff_lvl = lvl
                new_def = consec_def
            elif consec_def >= 2:
                level_change = "DEMOTE"
                eff_lvl = max(1, lvl - 1)
                new_def = 0
            else:
                level_change = "MAINTAIN"
                eff_lvl = lvl
                new_def = consec_def + 1
        else:
            level_change = "MAINTAIN"
            eff_lvl = lvl
            new_def = 0

        has_lags = (lvl >= 3 and is_deficit) or bool(raw_failed)
        lags = raw_failed if raw_failed else (["rr"] if has_lags else [])

        eval_payload = {
            "clinical_reasoning_cot": (
                f"Fase 1 (ICR={icr}% vs IPF={ipf}%/LME={lme}). "
                f"Fase 2 (Inercia={consec_def}, Inmunidad={is_sick} -> {level_change}). "
                f"Fase 3 (Lag tickets={lags})."
            ),
            "session_id": sid,
            "patient_id": pid,
            "computed_metrics": {
                "lme": lme,
                "rtl": rtl,
                "icg": 85.0,
                "iac": 88.0,
            },
            "clinical_evaluation": {
                "level_change": level_change,
                "assigned_level_effective": eff_lvl,
                "consecutive_deficitary_sessions": new_def,
                "lag_tickets_emitted": bool(lags),
                "target_lag_phonemes": lags,
            },
            "parent_report_markdown": f"# Reporte de Progreso Fonoaudiologico\nEl paciente demostro un desempeno consistente en su nivel terapeutico {eff_lvl}.\nSugerencias para el hogar:\n1. Estimular conversacion guiada diaria.\n2. Reforzar el vocabulario con lecturas compartidas.",
            "rag_summary_text": f"Sesion {sid} completada. Nivel {eff_lvl}.",
        }
        resp.text = json.dumps(eval_payload)
        return resp

    def fake_embed_content(model, contents, config=None):
        resp = MagicMock()
        emb_obj = MagicMock()
        emb_obj.values = [1.0 / (768.0 ** 0.5)] * 768
        resp.embeddings = [emb_obj]
        return resp

    mock_client.models.generate_content.side_effect = fake_generate_content
    mock_client.models.embed_content.side_effect = fake_embed_content

    try:
        import google.genai
        monkeypatch.setattr(google.genai, "Client", lambda **kwargs: mock_client)
    except Exception:
        pass

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-live-gemini-cloud-key-3918")
    return mock_client


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.add_all = MagicMock()
    session.get.return_value = None

    mock_scalars = MagicMock()
    mock_scalars.all.return_value = []
    mock_scalars.first.return_value = None
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    session.execute.return_value = mock_result

    return session


@pytest.fixture
async def real_db_session(monkeypatch):
    """
    Creates an isolated in-memory SQLite database for integration and auth tests.
    Monkeypatches AsyncSessionLocal so background tasks also use the test database.
    """
    test_engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    SessionMaker = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    import src.db.session
    import src.workers.tasks
    monkeypatch.setattr(src.db.session, "AsyncSessionLocal", SessionMaker)
    monkeypatch.setattr(src.workers.tasks, "AsyncSessionLocal", SessionMaker)

    async with SessionMaker() as session:
        # Seed test guardian and test patient
        guardian = Guardian(
            guardian_id="GUARDIAN_AUDIT_01",
            email="test_tutor@appfasia.org",
            full_name="Tutor Test",
            hashed_password="mock-test-password-hash",
        )
        patient = PatientState(
            patient_id="PAT_001",
            guardian_id="GUARDIAN_AUDIT_01",
            current_level=2,
            consecutive_deficitary_count=0,
            active_lag_tickets=[],
        )
        session.add(guardian)
        session.add(patient)
        await session.commit()
        yield session

    await test_engine.dispose()


@pytest.fixture
def test_jwt_token():
    return create_access_token({"sub": "GUARDIAN_AUDIT_01", "patient_id": "PAT_001"})


@pytest.fixture
def test_auth_headers(test_jwt_token):
    return {"Authorization": f"Bearer {test_jwt_token}"}


@pytest.fixture
async def client(request, real_db_session, test_auth_headers):
    """
    HTTP test client. If the test requests 'mock_db_session', binds get_db to mock_db_session
    and overrides security dependencies with TEST_GUARDIAN.
    Otherwise binds to real_db_session and attaches valid JWT Bearer credentials.
    """
    overrides_to_clear = [get_db]

    if "mock_db_session" in request.fixturenames:
        mock_db = request.getfixturevalue("mock_db_session")
        app.dependency_overrides[get_db] = lambda: mock_db
        app.dependency_overrides[get_current_guardian] = lambda: TEST_GUARDIAN
        app.dependency_overrides[get_current_patient_id] = lambda: "PAT_001"
        overrides_to_clear.extend([get_current_guardian, get_current_patient_id])
    else:
        async def override_get_db():
            yield real_db_session
        app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers=test_auth_headers,
    ) as ac:
        yield ac

    for dep in overrides_to_clear:
        app.dependency_overrides.pop(dep, None)


@pytest.fixture
async def unauth_client(real_db_session):
    """
    HTTP test client without Authorization headers for testing 401 Unauthorized assertions.
    """
    async def override_get_db():
        yield real_db_session
    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.pop(get_db, None)


# Alias fixture for tests explicitly requesting client_with_db
client_with_db = client
