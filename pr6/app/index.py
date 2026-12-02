import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from dotenv import load_dotenv

from .documents import Chunk

load_dotenv()

INDEX_DIR = Path(__file__).parent.parent / "index"

DEFAULT_TOP_K = int(os.getenv("SEARCH_TOP_K", "5"))
_threshold = os.getenv("SIMILARITY_THRESHOLD", "").strip()
SIMILARITY_THRESHOLD: float | None = float(_threshold) if _threshold else None


@dataclass
class Hit:
    chunk: Chunk
    score: float


@dataclass
class SearchIndex:
    chunks: list[Chunk]
    vectors: np.ndarray
    model_name: str
    extra: dict = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.chunks)


def build(chunks: list[Chunk], vectors: np.ndarray, model_name: str) -> SearchIndex:
    vectors = np.asarray(vectors, dtype=np.float32)
    if len(chunks) != len(vectors):
        raise ValueError(
            f"Кількість фрагментів ({len(chunks)}) не збігається з кількістю векторів ({len(vectors)})"
        )
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    vectors = vectors / norms
    return SearchIndex(chunks=chunks, vectors=vectors, model_name=model_name)


def save(index: SearchIndex, path: Path = INDEX_DIR) -> None:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    np.save(path / "vectors.npy", index.vectors)

    chunks_data = []
    for c in index.chunks:
        chunks_data.append({
            "text": c.text,
            "metadata": dict(c.metadata) if c.metadata else {},
            "source": getattr(c, "source", ""),
        })

    with open(path / "chunks.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "model_name": index.model_name,
                "chunks": chunks_data,
                "extra": index.extra,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )


def load(path: Path = INDEX_DIR) -> SearchIndex:
    path = Path(path)
    vectors_path = path / "vectors.npy"
    chunks_path = path / "chunks.json"

    if not vectors_path.exists() or not chunks_path.exists():
        raise FileNotFoundError(
            f"Індекс не знайдено у {path}. Спочатку виконайте: python ingest.py"
        )

    vectors = np.load(vectors_path)
    with open(chunks_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    chunks = []
    for c in data["chunks"]:
        chunks.append(
            Chunk(
                text=c["text"],
                metadata=c.get("metadata", {}),
                source=c.get("source", ""),
            )
        )

    return SearchIndex(
        chunks=chunks,
        vectors=vectors,
        model_name=data["model_name"],
        extra=data.get("extra", {}),
    )


def search(
    index: SearchIndex,
    query_vector: np.ndarray,
    top_k: int = DEFAULT_TOP_K,
    filters: dict | None = None,
    threshold: float | None = SIMILARITY_THRESHOLD,
) -> list[Hit]:
    query_vector = np.asarray(query_vector, dtype=np.float32)
    norm = np.linalg.norm(query_vector)
    if norm > 0:
        query_vector = query_vector / norm

    valid_indices = []
    for i, chunk in enumerate(index.chunks):
        if filters:
            ok = True
            for k, v in filters.items():
                if v is None or v == "":
                    continue
                if str(chunk.metadata.get(k, "")) != str(v):
                    ok = False
                    break
            if not ok:
                continue
        valid_indices.append(i)

    if not valid_indices:
        return []

    valid_vectors = index.vectors[valid_indices]
    scores = valid_vectors @ query_vector

    order = np.argsort(-scores)

    hits: list[Hit] = []
    for idx in order:
        score = float(scores[idx])
        if threshold is not None and score < threshold:
            continue
        hits.append(Hit(chunk=index.chunks[valid_indices[idx]], score=score))
        if len(hits) >= top_k:
            break

    return hits