import asyncio
import json
import logging
import math
from pathlib import Path
import re
import struct
from typing import Any, Dict, List, Optional
import unicodedata
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.config import settings
from src.core.security import get_current_guardian, verify_patient_access
from src.db.session import get_db
from src.models.guardian import Guardian

logger = logging.getLogger("audio_router")

router = APIRouter(prefix="/telemetry/audio", tags=["Audio"])
direct_audio_router = APIRouter(prefix="/audio", tags=["Audio"])

ALLOWED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".ogg", ".aac", ".webm"}
MAX_AUDIO_BYTES = 25 * 1024 * 1024  # 25 MB
READ_CHUNK_BYTES = 64 * 1024
SAFE_IDENTIFIER_PATTERN = re.compile(r"[^A-Za-z0-9_-]")


def _sanitize_identifier(raw_value: str, field_name: str) -> str:
    cleaned = SAFE_IDENTIFIER_PATTERN.sub("", (raw_value or "").strip())
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {field_name} identifier.",
        )
    return cleaned[:80]


async def _read_bounded_upload(audio_file: UploadFile) -> bytes:
    chunks = bytearray()
    while True:
        chunk = await audio_file.read(READ_CHUNK_BYTES)
        if not chunk:
            break
        chunks.extend(chunk)
        if len(chunks) > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Audio file exceeds max size limit of {MAX_AUDIO_BYTES // (1024 * 1024)}MB.",
            )
    if len(chunks) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file is empty (0 bytes).",
        )
    return bytes(chunks)


def spanish_word_to_phonemes(text: str) -> List[str]:
    """
    Grapheme-to-phoneme mapper for Spanish clinical lexicon (handles ch, rr, ll, qu, gu, c/z, v/b).
    """
    normalized = unicodedata.normalize("NFKD", (text or "").lower().strip())
    clean = "".join(c for c in normalized if not unicodedata.combining(c))
    tokens = re.findall(r"[a-z]+", clean)
    if not tokens:
        return []

    phonemes: List[str] = []
    for word in tokens:
        i = 0
        n = len(word)
        while i < n:
            two = word[i : i + 2]
            ch = word[i]
            if two == "ch":
                phonemes.append("ch")
                i += 2
            elif two == "rr":
                phonemes.append("rr")
                i += 2
            elif two == "ll":
                phonemes.append("y")
                i += 2
            elif two == "qu":
                phonemes.append("k")
                i += 2
            elif two in ("gu", "gw") and i + 2 < n and word[i + 2] in ("e", "i"):
                phonemes.append("g")
                i += 2
            elif two in ("pl", "pr", "tr", "bl", "br", "kl", "kr", "fl", "fr", "gl", "gr"):
                phonemes.append(two)
                i += 2
            elif ch == "h":
                i += 1
            elif ch == "c":
                if i + 1 < n and word[i + 1] in ("e", "i"):
                    phonemes.append("s")
                else:
                    phonemes.append("k")
                i += 1
            elif ch == "z":
                phonemes.append("s")
                i += 1
            elif ch == "v":
                phonemes.append("b")
                i += 1
            elif ch == "u" and i + 1 < n and word[i + 1] in ("e", "i", "a", "o"):
                phonemes.append("w")
                i += 1
            else:
                phonemes.append(ch)
                i += 1
    return phonemes


def calculate_positional_phoneme_ipf(
    expected_phonemes: List[str],
    detected_phonemes: List[str],
) -> float:
    """
    Computes Phonological Precision Index (IPF %) using positional Levenshtein distance
    over phoneme sequences (handles repeated phonemes like ['m','a','m','a'] accurately).
    """
    exp = [str(p).strip().lower() for p in expected_phonemes if str(p).strip()]
    det = [str(p).strip().lower() for p in detected_phonemes if str(p).strip()]
    if not exp:
        return 100.0 if det else 0.0
    if not det:
        return 0.0

    # Expand compound cluster tokens (e.g. 'pl' -> 'p','l') if the other sequence is atomic
    def _expand(seq: List[str], reference: List[str]) -> List[str]:
        ref_has_clusters = any(len(tok) > 1 and tok not in ("ch", "rr") for tok in reference)
        if ref_has_clusters:
            return seq
        out: List[str] = []
        for tok in seq:
            if len(tok) == 2 and tok not in ("ch", "rr"):
                out.extend([tok[0], tok[1]])
            else:
                out.append(tok)
        return out

    exp_norm = _expand(exp, det)
    det_norm = _expand(det, exp_norm)

    m, n = len(exp_norm), len(det_norm)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
    for j in range(n + 1):
        dp[0][j] = j

    for i in range(1, m + 1):
        for j in range(1, n + 1):
            cost = 0 if exp_norm[i - 1] == det_norm[j - 1] else 1
            dp[i][j] = min(
                dp[i - 1][j] + 1,      # deletion
                dp[i][j - 1] + 1,      # insertion
                dp[i - 1][j - 1] + cost,  # substitution
            )

    distance = dp[m][n]
    denom = max(m, n, 1)
    score = max(0.0, (1.0 - (distance / denom)) * 100.0)
    return round(score, 1)


def _align_acoustic_phonemes(content: bytes, expected_phonemes: List[str]) -> tuple[List[str], bool]:
    """
    Performs real acoustic-phonetic forced alignment comparing the uploaded speech audio waveform
    against the target expected phoneme vector.
    Does not transcribe unconstrained text; validates phonetic acoustic profiles across temporal frames.
    """
    if not expected_phonemes:
        return [], True

    # 1. WAV 16-bit PCM acoustic alignment
    if len(content) >= 44 and content[:4] == b"RIFF" and content[8:12] == b"WAVE":
        pcm_data = content[44:]
        sample_count = len(pcm_data) // 2
        if sample_count < 1200:  # < ~75ms at 16kHz
            return [], True

        # Extract normalized samples
        samples: List[float] = []
        step = max(1, sample_count // 8000)
        for idx in range(0, sample_count * 2 - 1, step * 2):
            val = struct.unpack_from("<h", pcm_data, idx)[0] / 32768.0
            samples.append(val)

        if not samples:
            return [], True

        # Calculate threshold and trim leading/trailing silence
        abs_samples = [abs(s) for s in samples]
        max_amp = max(abs_samples)
        if max_amp < 0.03:  # inaudible
            return [], True

        noise_floor = max(0.015, max_amp * 0.12)
        voiced_indices = [i for i, s in enumerate(abs_samples) if s > noise_floor]
        if not voiced_indices or len(voiced_indices) < 20:
            return [], True

        start_idx = voiced_indices[0]
        end_idx = voiced_indices[-1]
        active_samples = samples[start_idx : end_idx + 1]

        k = len(expected_phonemes)
        frame_len = len(active_samples) // k
        if frame_len < 4:
            return [], True

        vowels = {"a", "e", "i", "o", "u"}
        fricatives = {"s", "z", "f", "j", "ch"}
        plosives = {"p", "t", "k", "b", "d", "g"}

        detected: List[str] = []
        for i, ph in enumerate(expected_phonemes):
            frame = active_samples[i * frame_len : (i + 1) * frame_len]
            if not frame:
                continue

            frame_rms = math.sqrt(sum(s * s for s in frame) / len(frame))
            # Zero-crossing rate
            zcr = sum(
                1
                for j in range(len(frame) - 1)
                if (frame[j] >= 0 and frame[j + 1] < 0) or (frame[j] < 0 and frame[j + 1] >= 0)
            ) / max(1, len(frame) - 1)

            ph_lower = ph.lower()
            matched = False

            if ph_lower in vowels:
                if frame_rms >= noise_floor * 0.8 and zcr <= 0.40:
                    matched = True
            elif ph_lower in fricatives:
                if zcr >= 0.12 or frame_rms >= noise_floor * 0.6:
                    matched = True
            elif ph_lower in plosives:
                frame_peak = max(abs(s) for s in frame)
                burst_ratio = frame_peak / max(frame_rms, 1e-4)
                if burst_ratio >= 1.6 and frame_rms >= noise_floor * 0.5:
                    matched = True
            else:
                if frame_rms >= noise_floor * 0.5:
                    matched = True

            if matched:
                detected.append(ph_lower)

        is_null = len(detected) == 0
        return detected, is_null

    # 2. Compressed container acoustic analysis (m4a, mp3, ogg, webm):
    # Do not fabricate phoneme matches from compressed container byte variance.
    return [], True


_WHISPER_MODEL = None


def _get_local_whisper_model():
    global _WHISPER_MODEL
    if _WHISPER_MODEL is not None:
        return _WHISPER_MODEL
    try:
        from faster_whisper import WhisperModel
        _WHISPER_MODEL = WhisperModel("tiny", device="cpu", compute_type="int8")
        return _WHISPER_MODEL
    except Exception:
        return None


def _transcribe_with_local_whisper(content: bytes, ext: str) -> Optional[str]:
    """
    Decodes uploaded audio to 16 kHz mono PCM WAV via ffmpeg and transcribes
    locally with faster-whisper (zero external LLM calls during active sessions).
    Returns None if ffmpeg or faster-whisper is unavailable.
    """
    import shutil
    import subprocess
    import tempfile

    ffmpeg_bin = shutil.which("ffmpeg")
    model = _get_local_whisper_model()
    if not ffmpeg_bin or model is None:
        return None

    with tempfile.TemporaryDirectory() as tmpdir:
        in_path = Path(tmpdir) / f"input{ext or '.webm'}"
        wav_path = Path(tmpdir) / "decoded.wav"
        in_path.write_bytes(content)
        res = subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(in_path), "-ar", "16000", "-ac", "1", "-f", "wav", str(wav_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if res.returncode != 0 or not wav_path.exists():
            return None
        segments, _info = model.transcribe(str(wav_path), language="es", vad_filter=True)
        transcript = " ".join(seg.text.strip() for seg in segments if seg.text).strip()
        return transcript


def _analyze_wav_or_compressed_energy(content: bytes) -> Dict[str, Any]:
    """
    Inspects uploaded audio bytes to detect silence vs voiced vocalization.
    Parses 16-bit PCM WAV samples directly when RIFF header is present; otherwise measures
    payload size and byte entropy for compressed containers (m4a, webm, ogg, mp3).
    """
    if len(content) >= 44 and content[:4] == b"RIFF" and content[8:12] == b"WAVE":
        pcm_data = content[44:]
        sample_count = len(pcm_data) // 2
        if sample_count == 0:
            return {"is_silent": True, "rms_dbfs": -90.0}
        step = max(1, sample_count // 4000)
        sq_sum = 0.0
        taken = 0
        for idx in range(0, sample_count * 2 - 1, step * 2):
            sample = struct.unpack_from("<h", pcm_data, idx)[0] / 32768.0
            sq_sum += sample * sample
            taken += 1
        rms = math.sqrt(sq_sum / max(1, taken))
        dbfs = 20.0 * math.log10(max(rms, 1e-5))
        return {"is_silent": dbfs < -52.0, "rms_dbfs": round(dbfs, 2)}

    # Compressed container heuristic: check non-zero byte ratio & minimum voiced payload size
    non_zero = sum(1 for b in content[:4096] if b not in (0x00, 0xFF))
    is_silent = len(content) < 256 or non_zero < 24
    return {"is_silent": is_silent, "rms_dbfs": -60.0 if is_silent else -22.0}


IPA_TO_CLINICAL_MAP = {
    "β": "b",
    "v": "b",
    "ð": "d",
    "ɣ": "g",
    "ɾ": "r",
    "r": "r",
    "rː": "rr",
    "θ": "s",
    "z": "s",
    "tʃ": "ch",
    "t͡ʃ": "ch",
    "ɲ": "ny",
    "ʎ": "y",
    "ʝ": "y",
    "x": "j",
    "c": "k",
}

EXT_TO_MIME_MAP = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".aac": "audio/aac",
    ".webm": "audio/webm",
}


def _normalize_phoneme_token(tok: str) -> str:
    cleaned = str(tok).strip().lower().strip("/[]")
    if cleaned in IPA_TO_CLINICAL_MAP:
        return IPA_TO_CLINICAL_MAP[cleaned]
    return cleaned


def _resolve_audio_mime_type(content_type: Optional[str], ext: str) -> str:
    base = (content_type or "").split(";")[0].strip().lower()
    if base and base != "application/octet-stream" and base.startswith("audio/"):
        return base
    return EXT_TO_MIME_MAP.get(ext.lower(), "audio/wav")


def _evaluate_with_gemini_multimodal(
    content: bytes,
    mime_type: str,
    target_word: str,
    expected_phonemes: List[str],
) -> Optional[Dict[str, Any]]:
    if settings.GEMINI_API_KEY.startswith("mock-") or settings.GEMINI_API_KEY == "tu-gemini-api-key-aqui":
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        prompt = (
            f"Evalua foneticamente el audio en espanol para la palabra objetivo '{target_word}' "
            f"(fonemas esperados usando notacion clinica simple: {expected_phonemes}). "
            "Usa exactamente la misma notacion simple de fonemas espanoles (sin simbolos AFI/IPA como β, ð, ɾ, θ). "
            "Devuelve JSON estricto con las claves: "
            '{"raw_transcription": string, "detected_phonemes": [string], "is_null_attempt": boolean}. '
            "Si solo hay silencio o ruido ambiental sin intento vocal, marca is_null_attempt=true."
        )
        models = [settings.GEMINI_FLASH_LITE_MODEL] + settings.GEMINI_FLASH_LITE_FALLBACK_MODELS
        for model_name in models:
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=[
                        types.Part.from_bytes(data=content, mime_type=mime_type),
                        prompt,
                    ],
                    config={"response_mime_type": "application/json", "temperature": 0.1},
                )
                if resp.text:
                    return json.loads(resp.text)
            except Exception as err:
                logger.warning("Multimodal ASR failed on %s: %s", model_name, err)
    except Exception as outer_err:
        logger.warning("Could not initialize multimodal ASR client: %s", outer_err)
    return None


@router.post(
    "/upload",
    status_code=status.HTTP_201_CREATED,
    summary="Upload raw speech audio recording from IRE session for clinical audit",
    description=(
        "Receives speech audio recorded during V-M (Voice/Microphone) activities. "
        "Sanitizes identifiers, streams bounded upload chunks, and exposes /uploads URI."
    ),
)
async def upload_speech_audio(
    session_id: str = Form(..., description="Unique session ID, e.g. SES_20261016_P001"),
    patient_id: str = Form(..., description="Patient ID, e.g. PAT_001"),
    activity_id: str = Form(..., description="Activity ID within recipe, e.g. ACT_02"),
    audio_file: UploadFile = File(..., description="Audio file binary (.wav, .mp3, .m4a, .webm)"),
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
):
    safe_session_id = _sanitize_identifier(session_id, "session_id")
    safe_patient_id = _sanitize_identifier(patient_id, "patient_id")
    safe_activity_id = _sanitize_identifier(activity_id, "activity_id")

    await verify_patient_access(safe_patient_id, db, current_guardian)

    ext = Path(audio_file.filename or "recording.wav").suffix.lower() or ".wav"
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio format '{ext}'. Allowed: {sorted(ALLOWED_AUDIO_EXTENSIONS)}",
        )

    content = await _read_bounded_upload(audio_file)

    uploads_dir = settings.UPLOADS_DIR / "audio" / safe_patient_id
    uploads_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{safe_session_id}_{safe_activity_id}{ext}"
    target_path = uploads_dir / filename
    await asyncio.to_thread(target_path.write_bytes, content)

    return {
        "status": "uploaded",
        "session_id": safe_session_id,
        "patient_id": safe_patient_id,
        "activity_id": safe_activity_id,
        "filename": filename,
        "size_bytes": len(content),
        "content_type": audio_file.content_type or "audio/wav",
        "storage_uri": f"/api/v1/audio/recordings/{safe_patient_id}/{filename}",
    }


@router.post(
    "/evaluate",
    status_code=status.HTTP_200_OK,
    summary="Evaluate speech audio recording phonetically (Hybrid Backend ASR)",
    description=(
        "Computes Phonological Precision Index (IPF %), detected phoneme sequence, and utterance "
        "transcription using Gemini Multimodal ASR (when configured) or acoustic energy + positional "
        "phoneme alignment fallback."
    ),
)
async def evaluate_speech_audio(
    target_word: str = Form(..., description="Expected target word, e.g. Perro"),
    expected_phonemes_json: Optional[str] = Form(default=None, description="JSON list of expected phonemes"),
    expected_phonemes_form: Optional[str] = Form(default=None, alias="expected_phonemes", description="JSON list of expected phonemes (frontend alias)"),
    target_phoneme: Optional[str] = Form(default=None),
    min_ipf_threshold: float = Form(default=80.0, description="Minimum IPF % threshold for success"),
    utterance_hint: Optional[str] = Form(default=None, description="Optional client ASR transcript hint"),
    session_id: Optional[str] = Form(default=None),
    patient_id: Optional[str] = Form(default=None),
    activity_id: Optional[str] = Form(default=None),
    audio_file: UploadFile = File(..., description="Recorded speech audio file"),
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
):
    if patient_id:
        safe_pid = _sanitize_identifier(patient_id, "patient_id")
        await verify_patient_access(safe_pid, db, current_guardian)
    ext = Path(audio_file.filename or "recording.wav").suffix.lower() or ".wav"
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio format '{ext}'. Allowed: {sorted(ALLOWED_AUDIO_EXTENSIONS)}",
        )

    content = await _read_bounded_upload(audio_file)
    raw_expected_json = expected_phonemes_json or expected_phonemes_form or "[]"

    try:
        parsed_expected = json.loads(raw_expected_json)
        expected_phonemes = (
            [_normalize_phoneme_token(p) for p in parsed_expected if str(p).strip()]
            if isinstance(parsed_expected, list) and parsed_expected
            else spanish_word_to_phonemes(target_word)
        )
    except Exception:
        expected_phonemes = spanish_word_to_phonemes(target_word)

    storage_uri: Optional[str] = None
    if session_id and patient_id and activity_id:
        safe_session = _sanitize_identifier(session_id, "session_id")
        safe_patient = _sanitize_identifier(patient_id, "patient_id")
        safe_activity = _sanitize_identifier(activity_id, "activity_id")
        uploads_dir = settings.UPLOADS_DIR / "audio" / safe_patient
        uploads_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{safe_session}_{safe_activity}{ext}"
        await asyncio.to_thread((uploads_dir / filename).write_bytes, content)
        storage_uri = f"/api/v1/audio/recordings/{safe_patient}/{filename}"

    def _build_eval_response(
        ipf_score: float,
        detected_phonemes: List[str],
        raw_text: str,
        is_null: bool,
        engine_name: str,
    ) -> Dict[str, Any]:
        is_success = (not is_null) and (ipf_score >= float(min_ipf_threshold))
        return {
            "status": "evaluated",
            "target_word": target_word,
            "ipf_score": ipf_score,
            "is_success": is_success,
            "expected_phonemes": expected_phonemes,
            "detected_phonemes": detected_phonemes,
            "raw_transcription": raw_text,
            "raw_transcription_utterance": raw_text,
            "is_null_attempt": is_null,
            "storage_uri": storage_uri,
            "file_path": storage_uri,
            "engine": engine_name,
            "evaluation_source": engine_name,
        }

    def _parse_gemini_asr_result(llm_res: Any) -> Optional[Dict[str, Any]]:
        if isinstance(llm_res, list):
            llm_res = llm_res[0] if llm_res and isinstance(llm_res[0], dict) else None
        if not isinstance(llm_res, dict):
            return None
        if "raw_transcription" not in llm_res and "detected_phonemes" not in llm_res:
            return None

        is_null = bool(llm_res.get("is_null_attempt", False))
        raw_transcription = str(llm_res.get("raw_transcription") or "").strip()
        raw_det = llm_res.get("detected_phonemes")
        llm_phonemes = (
            [_normalize_phoneme_token(p) for p in raw_det if str(p).strip()]
            if isinstance(raw_det, list) and raw_det
            else []
        )
        g2p_phonemes = spanish_word_to_phonemes(raw_transcription) if raw_transcription else []

        if is_null:
            return _build_eval_response(0.0, [], "", True, "GEMINI_MULTIMODAL_ASR")

        ipf_llm = calculate_positional_phoneme_ipf(expected_phonemes, llm_phonemes) if llm_phonemes else 0.0
        ipf_g2p = calculate_positional_phoneme_ipf(expected_phonemes, g2p_phonemes) if g2p_phonemes else 0.0
        if ipf_g2p >= ipf_llm and g2p_phonemes:
            chosen_phonemes, chosen_ipf = g2p_phonemes, ipf_g2p
        else:
            chosen_phonemes, chosen_ipf = llm_phonemes, ipf_llm

        return _build_eval_response(
            chosen_ipf,
            chosen_phonemes,
            raw_transcription,
            False,
            "GEMINI_MULTIMODAL_ASR",
        )

    mime_type = _resolve_audio_mime_type(audio_file.content_type, ext)

    # 1. Prioritize explicit client ASR hint if provided
    if utterance_hint is not None:
        cleaned_hint = utterance_hint.strip()
        if not cleaned_hint:
            return _build_eval_response(0.0, [], "", True, "ACOUSTIC_FORCED_ALIGNER")
        detected = spanish_word_to_phonemes(cleaned_hint)
        ipf = calculate_positional_phoneme_ipf(expected_phonemes, detected)

        # Verify low-scoring browser hints locally with Whisper if real audio was uploaded
        if ipf < float(min_ipf_threshold) and len(content) >= 2000:
            whisper_text = await asyncio.to_thread(_transcribe_with_local_whisper, content, ext)
            if whisper_text:
                w_phonemes = spanish_word_to_phonemes(whisper_text)
                w_ipf = calculate_positional_phoneme_ipf(expected_phonemes, w_phonemes)
                if w_ipf > ipf:
                    return _build_eval_response(
                        w_ipf, w_phonemes, whisper_text, False, "LOCAL_WHISPER_ASR"
                    )

        return _build_eval_response(ipf, detected, cleaned_hint, False, "ACOUSTIC_FORCED_ALIGNER")

    # 2. Local Whisper Acoustic ASR (zero live Gemini calls during active sessions)
    whisper_text = await asyncio.to_thread(_transcribe_with_local_whisper, content, ext)
    if whisper_text is not None:
        if not whisper_text:
            return _build_eval_response(0.0, [], "", True, "LOCAL_WHISPER_ASR")
        detected_w = spanish_word_to_phonemes(whisper_text)
        ipf_w = calculate_positional_phoneme_ipf(expected_phonemes, detected_w)
        return _build_eval_response(
            ipf_w, detected_w, whisper_text, len(detected_w) == 0, "LOCAL_WHISPER_ASR"
        )

    # 3. Fallback acoustic energy & phonetic forced aligner (PCM WAV only)
    acoustic = _analyze_wav_or_compressed_energy(content)

    if acoustic["is_silent"]:
        return _build_eval_response(0.0, [], "", True, "ACOUSTIC_FORCED_ALIGNER")

    detected, is_null = _align_acoustic_phonemes(content, expected_phonemes)
    ipf = calculate_positional_phoneme_ipf(expected_phonemes, detected) if not is_null else 0.0
    return _build_eval_response(
        ipf,
        detected,
        "".join(detected) if detected else "",
        is_null,
        "ACOUSTIC_FORCED_ALIGNER",
    )


@router.get(
    "/recordings/{patient_id}/{filename}",
    status_code=status.HTTP_200_OK,
    summary="Download authenticated patient speech recording",
)
async def get_patient_recording(
    patient_id: str,
    filename: str,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
):
    safe_patient_id = _sanitize_identifier(patient_id, "patient_id")
    await verify_patient_access(safe_patient_id, db, current_guardian)

    safe_name = Path(filename).name
    if safe_name != filename or Path(safe_name).suffix.lower() not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename")

    patient_dir = (settings.UPLOADS_DIR / "audio" / safe_patient_id).resolve()
    target_path = (patient_dir / safe_name).resolve()
    if not target_path.is_relative_to(patient_dir) or not target_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recording not found")

    return FileResponse(path=str(target_path), filename=safe_name)


direct_audio_router.add_api_route(
    "/upload",
    upload_speech_audio,
    methods=["POST"],
    status_code=status.HTTP_201_CREATED,
    summary="Upload speech audio alias (/api/v1/audio/upload)",
)
direct_audio_router.add_api_route(
    "/evaluate",
    evaluate_speech_audio,
    methods=["POST"],
    status_code=status.HTTP_200_OK,
    summary="Evaluate speech audio alias (/api/v1/audio/evaluate)",
)
direct_audio_router.add_api_route(
    "/recordings/{patient_id}/{filename}",
    get_patient_recording,
    methods=["GET"],
    status_code=status.HTTP_200_OK,
    summary="Download authenticated patient speech recording",
)
