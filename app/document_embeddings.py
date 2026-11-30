"""Optional multilingual embeddings from a locally hosted Ollama instance."""
import math
import os
from dataclasses import dataclass
from threading import BoundedSemaphore

import httpx

_slots = BoundedSemaphore(2)


class EmbeddingUnavailable(Exception):
    pass


@dataclass(frozen=True)
class EmbeddingService:
    url: str
    model: str

    def embed(self, passages: list[str]) -> list[list[float]]:
        if not _slots.acquire(blocking=False):
            raise EmbeddingUnavailable
        try:
            response = httpx.post(
                self.url + "/api/embed", json={"model": self.model, "input": passages, "truncate": False},
                timeout=httpx.Timeout(12, connect=2), trust_env=False,
            )
            response.raise_for_status()
            vectors = response.json()["embeddings"]
            if len(vectors) != len(passages) or any(
                not isinstance(vector, list) or not 1 <= len(vector) <= 4096
                or any(type(value) not in (float, int) or not math.isfinite(value) or abs(value) > 1e6
                       for value in vector)
                or not any(vector)
                for vector in vectors
            ):
                raise EmbeddingUnavailable
            if len({len(vector) for vector in vectors}) > 1:
                raise EmbeddingUnavailable
            return vectors
        except (httpx.HTTPError, ValueError, KeyError, TypeError, OverflowError) as exc:
            raise EmbeddingUnavailable from exc
        finally:
            _slots.release()


def configured() -> EmbeddingService | None:
    url = os.getenv("FRAMATEX_DOCUMENT_EMBEDDINGS_URL", "").strip().rstrip("/")
    model = os.getenv("FRAMATEX_DOCUMENT_EMBEDDINGS_MODEL", "bge-m3").strip()
    if url and 1 <= len(model) <= 160:
        return EmbeddingService(url, model)
    return None
