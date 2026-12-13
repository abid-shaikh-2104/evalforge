"""Retrieval building blocks: prompt construction and vector similarity search."""

from app.retrieval.prompt import build_prompt
from app.retrieval.search import RetrievedChunk, search_similar_chunks

__all__ = ["RetrievedChunk", "build_prompt", "search_similar_chunks"]
