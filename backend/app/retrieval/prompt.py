"""Build a retrieval-grounded prompt from the top-ranked chunks."""

from __future__ import annotations

from app.providers.base import Prompt
from app.retrieval.search import RetrievedChunk

_SYSTEM_PROMPT = (
    "You are EvalForge's retrieval-grounded assistant. Answer the user's question using "
    "only the provided context. If the context does not contain the answer, say that the "
    "available context is insufficient. Cite the context chunk numbers you used in square "
    "brackets, for example [1]."
)


def build_prompt(question: str, chunks: list[RetrievedChunk], *, max_context_chars: int) -> Prompt:
    blocks: list[str] = []
    used = 0
    for position, chunk in enumerate(chunks, start=1):
        header = f"[{position}] {chunk.filename} (chunk {chunk.chunk_index})"
        remaining = max_context_chars - used - len(header) - 2
        if remaining <= 0:
            break
        content = chunk.content
        if len(content) > remaining:
            content = content[: max(remaining - 1, 0)].rstrip() + "…"
        block = f"{header}\n{content}"
        blocks.append(block)
        used += len(block) + 2
        if used >= max_context_chars:
            break

    context = "\n\n".join(blocks) if blocks else "(no relevant context found)"
    user = f"Context:\n{context}\n\nQuestion: {question}\n\nAnswer:"
    return Prompt(system=_SYSTEM_PROMPT, user=user, question=question, context=context)
