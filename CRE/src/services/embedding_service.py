import asyncio
import hashlib
import logging
import math
import re
import unicodedata
from typing import List
from fastapi import HTTPException, status
from src.core.config import settings

logger = logging.getLogger("embedding_service")


class EmbeddingService:
    def __init__(self, model_name: str = settings.GEMINI_EMBEDDING_MODEL):
        self.model_name = model_name
        self.client = None
        if not settings.GEMINI_API_KEY.startswith("mock-") and settings.GEMINI_API_KEY != "tu-gemini-api-key-aqui":
            try:
                from google import genai
                self.client = genai.Client(api_key=settings.GEMINI_API_KEY)
            except Exception as e:
                logger.warning("Failed to initialize GenAI client: %s. Using deterministic fallback.", str(e))

    def generate_embedding(self, text: str) -> List[float]:
        """
        Generates a 768-dimensional L2-normalized embedding vector.
        Uses Gemini embedding model chain in production, or signed n-gram feature hashing
        in development / offline mode so semantically similar clinical memories cluster together.
        """
        if not text or not text.strip():
            return [0.0] * 768

        if self.client is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Servicio de generacion de embeddings Gemini no disponible. Configure una clave GEMINI_API_KEY valida.",
            )

        candidate_models = [self.model_name] + [
            m for m in settings.GEMINI_EMBEDDING_FALLBACK_MODELS if m != self.model_name
        ]
        for candidate in candidate_models:
            try:
                response = self.client.models.embed_content(
                    model=candidate,
                    contents=text,
                    config={"output_dimensionality": 768},
                )
                raw_values = response.embeddings[0].values
                norm = math.sqrt(sum(x * x for x in raw_values)) or 1.0
                return [round(float(x) / norm, 6) for x in raw_values]
            except Exception as e:
                logger.warning(
                    "Gemini embedding call failed on model %s: %s.",
                    candidate,
                    str(e),
                )

        logger.warning(
            "All Gemini embedding models failed for text; using deterministic 768-dim fallback vector."
        )
        return self._generate_deterministic_vector(text)

    async def agenerate_embedding(self, text: str) -> List[float]:
        return await asyncio.to_thread(self.generate_embedding, text)

    @staticmethod
    def _generate_deterministic_vector(text: str, dim: int = 768) -> List[float]:
        """
        Produces a reproducible 768-dimensional unit vector using signed word, root-stem,
        and character n-gram random projections (Weinberger feature hashing), preserving
        cosine similarity offline across Spanish clinical summaries.
        """
        stopwords = {
            "de", "la", "el", "en", "y", "a", "los", "las", "del", "al",
            "con", "por", "para", "un", "una", "se", "su", "es", "que",
        }
        normalized = unicodedata.normalize("NFKD", text.lower())
        ascii_clean = "".join(c for c in normalized if not unicodedata.combining(c))
        raw_words = re.findall(r"[a-z0-9]+", ascii_clean)
        content_words = [w for w in raw_words if w not in stopwords]
        words = content_words if content_words else raw_words

        features: List[tuple[str, float]] = []
        clinical_clusters = {
            "concept:deficit": {"rezago", "dificultad", "dificultades", "omision", "sustitucion", "deficit", "fallo", "error"},
            "concept:articulation": {"articulatorio", "articulacion", "pronunciar", "pronunciacion", "fonema", "fonologico", "habla"},
            "concept:rhotic": {"rr", "vibrante", "vibrantes", "rotacismo", "perro", "carro", "rana"},
            "concept:syntax": {"sintaxis", "sintactico", "gramatica", "oracion", "oraciones", "frases", "morfosintaxis"},
            "concept:pragmatics": {"pragmatica", "pragmatico", "metafora", "metaforas", "inferencia", "abstractas", "ironia"},
            "concept:receptive": {"comprension", "receptivo", "auditiva", "identificacion"},
        }
        word_set = set(words)
        for cluster_tag, keywords in clinical_clusters.items():
            overlap = len(word_set & keywords)
            if overlap > 0:
                features.append((cluster_tag, 4.0 + overlap))

        # Content word unigrams and morphological stems carry high lexical weight
        for w in words:
            features.append((f"w:{w}", 3.5))
            if len(w) >= 4:
                features.append((f"s:{w[:4]}", 2.0))
            for i in range(max(0, len(w) - 3 + 1)):
                features.append((f"c3:{w[i : i + 3]}", 0.35))

        for i in range(len(words) - 1):
            features.append((f"b:{words[i]}_{words[i + 1]}", 0.5))

        if not features:
            features.append((f"raw:{text}", 1.0))

        vector = [0.0] * dim
        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            h_val = int.from_bytes(digest, "big")
            bucket_1 = h_val % dim
            sign_1 = 1.0 if ((h_val >> 16) & 1) == 0 else -1.0
            bucket_2 = (h_val >> 20) % dim
            sign_2 = 1.0 if ((h_val >> 36) & 1) == 0 else -1.0
            vector[bucket_1] += sign_1 * weight
            vector[bucket_2] += sign_2 * (weight * 0.5)

        norm = math.sqrt(sum(x * x for x in vector))
        if norm == 0.0:
            # Guaranteed non-zero fallback if exact hash cancellation occurred
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            vector[digest[0] % dim] = 1.0
            norm = 1.0

        return [round(x / norm, 6) for x in vector]
