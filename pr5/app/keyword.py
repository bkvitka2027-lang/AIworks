import re
from dataclasses import dataclass, field

from rank_bm25 import BM25Okapi

from .documents import Chunk
from .index import DEFAULT_TOP_K, Hit


@dataclass
class KeywordIndex:
    chunks: list[Chunk]
    extra: dict = field(default_factory=dict)


_TOKEN_RE = re.compile(r"[а-яєіїґa-z0-9\-]+", re.IGNORECASE)


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def build(chunks: list[Chunk]) -> KeywordIndex:
    corpus = [tokenize(c.text) for c in chunks]
    bm25 = BM25Okapi(corpus)
    return KeywordIndex(chunks=chunks, extra={"bm25": bm25})


def search(
    index: KeywordIndex,
    query: str,
    top_k: int = DEFAULT_TOP_K,
    filters: dict | None = None,
) -> list[Hit]:
    bm25 = index.extra.get("bm25")
    if bm25 is None:
        return []

    tokens = tokenize(query)
    if not tokens:
        return []

    scores = bm25.get_scores(tokens)

    candidates = []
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
        if scores[i] > 0:
            candidates.append((i, float(scores[i])))

    candidates.sort(key=lambda x: x[1], reverse=True)

    hits: list[Hit] = []
    for i, score in candidates[:top_k]:
        hits.append(Hit(chunk=index.chunks[i], score=score))
    return hits