import logging
from functools import lru_cache
from app.config import get_settings

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def local_model():
    settings = get_settings()
    if not settings.embeddings_enabled:
        return None
    try:
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(settings.embedding_model, local_files_only=True)
    except Exception:
        log.warning("Local embedding model unavailable; using keyword and metadata retrieval")
        return None


def embed(text):
    model = local_model()
    if model is None:
        return None
    try:
        vector = model.encode(text, normalize_embeddings=True).tolist()
        return vector if len(vector) == 384 else None
    except Exception:
        return None
