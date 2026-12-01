import math
from fastapi import HTTPException
import pytest
from src.services.embedding_service import EmbeddingService


def test_embedding_service_unconfigured_raises_503():
    service = EmbeddingService()
    service.client = None
    with pytest.raises(HTTPException) as exc:
        service.generate_embedding("Texto no vacio")
    assert exc.value.status_code == 503


def test_embedding_service_dimension_and_norm():
    service = EmbeddingService()
    embedding = service.generate_embedding("Sesion 1 superada con exito en fonema p")

    assert len(embedding) == 768
    # Test L2 unit normalization (sum of squares ~ 1.0)
    norm = math.sqrt(sum(x * x for x in embedding))
    assert pytest.approx(norm, rel=1e-3) == 1.0


def test_embedding_service_empty_text():
    service = EmbeddingService()
    embedding = service.generate_embedding("")
    assert len(embedding) == 768
    assert all(x == 0.0 for x in embedding)


def test_embedding_service_reproducible_for_same_input():
    service = EmbeddingService()
    emb1 = service.generate_embedding("Palabra clave")
    emb2 = service.generate_embedding("Palabra clave")
    assert emb1 == emb2
