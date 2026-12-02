import os
from dataclasses import dataclass

from dotenv import load_dotenv

from .documents import Chunk
from .index import Hit, SearchIndex, search as semantic_search
from .keyword import KeywordIndex, search as keyword_search

load_dotenv()

CONTEXT_CHUNKS = int(os.getenv("RAG_CONTEXT_CHUNKS", "4"))
CONTEXT_BUDGET = int(os.getenv("RAG_CONTEXT_BUDGET", "1500"))


@dataclass
class Source:
    ref: int
    chunk: Chunk
    score: float


def retrieve(
    query: str,
    index: SearchIndex,
    keyword_index: KeywordIndex | None,
    filters: dict | None = None,
) -> list[Hit]:
    from .embeddings import embed_query

    forced_filters = {"audience": "клієнти", "status": "чинний"}
    combined = dict(forced_filters)
    if filters:
        for k, v in filters.items():
            if v:
                combined[k] = v

    query_vector = embed_query(query)
    semantic_hits = semantic_search(index, query_vector, top_k=10, filters=combined)

    all_hits = list(semantic_hits)

    if keyword_index is not None:
        kw_hits = keyword_search(keyword_index, query, top_k=10, filters=combined)
        seen = {h.chunk.source + h.chunk.text[:50] for h in all_hits}
        for h in kw_hits:
            key = h.chunk.source + h.chunk.text[:50]
            if key not in seen:
                all_hits.append(h)
                seen.add(key)

    all_hits.sort(key=lambda h: h.score, reverse=True)
    return all_hits[:CONTEXT_CHUNKS]


def build_context(hits: list[Hit], budget: int = CONTEXT_BUDGET) -> tuple[str, list[Source]]:
    parts = []
    sources = []
    ref = 1
    total_len = 0

    for h in hits:
        meta = h.chunk.metadata or {}
        title = meta.get("title", h.chunk.source)
        section = meta.get("section", "")
        updated = meta.get("updated", "")

        header = f"[{ref}] {title}"
        if section:
            header += f" › {section}"
        if updated:
            header += f" ({updated})"

        body = h.chunk.text
        block = f"{header}:\n{body}\n"

        if total_len + len(block) > budget * 3:
            break

        parts.append(block)
        sources.append(Source(ref=ref, chunk=h.chunk, score=h.score))
        total_len += len(block)
        ref += 1

    return "\n".join(parts), sources