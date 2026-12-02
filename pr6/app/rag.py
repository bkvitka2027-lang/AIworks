import time
from dataclasses import dataclass, field

from .index import Hit, SearchIndex
from .keyword import KeywordIndex
from .retrieval import Source, retrieve, build_context
from .llm import ask, LLMError


@dataclass
class Answer:
    text: str
    found: bool
    sources: list[Source] = field(default_factory=list)
    retrieved: list[Hit] = field(default_factory=list)
    model: str | None = None
    elapsed: dict = field(default_factory=dict)
    usage: dict | None = None


def answer(
    question: str,
    index: SearchIndex,
    keyword_index: KeywordIndex | None,
    filters: dict | None = None,
) -> Answer:
    t0 = time.time()
    hits = retrieve(question, index, keyword_index, filters=filters)
    retrieval_elapsed = time.time() - t0

    if not hits:
        return Answer(
            text="У базі знань немає інформації про це. Рекомендую звернутися до оператора.",
            found=False,
            sources=[],
            retrieved=[],
            model=None,
            elapsed={"retrieval": retrieval_elapsed, "generation": 0.0},
            usage=None,
        )

    context, sources = build_context(hits)

    valid_refs = {s.ref for s in sources}

    try:
        result = ask(question, context)
    except LLMError as e:
        return Answer(
            text=f"Вибачте, сталася технічна помилка: {e}. Спробуйте пізніше.",
            found=False,
            sources=[],
            retrieved=hits,
            model=None,
            elapsed={"retrieval": retrieval_elapsed, "generation": 0.0},
            usage=None,
        )

    parsed = result["answer"]
    generation_elapsed = result["elapsed"]
    model_name = result["model"]
    usage = result["usage"]

    cited_refs = [r for r in parsed.source_ids if r in valid_refs]

    found = parsed.found and bool(cited_refs)

    if not found:
        cited_sources = []
    else:
        cited_sources = [s for s in sources if s.ref in cited_refs]

    return Answer(
        text=parsed.answer_text,
        found=found,
        sources=cited_sources,
        retrieved=hits,
        model=model_name,
        elapsed={
            "retrieval": retrieval_elapsed,
            "generation": generation_elapsed,
        },
        usage=usage,
    )