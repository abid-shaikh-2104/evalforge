"""Deterministic, CPU-only hashing embeddings.

Tokens and bigrams are hashed into a fixed-width vector with signed accumulation,
then L2-normalised. This is not a semantic embedding model: it is a stable,
credential-free fallback that scores lexical overlap, which keeps the application
fully functional without external AI services.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


class HashEmbeddingProvider:
    def __init__(self, dimension: int) -> None:
        if dimension <= 0:
            raise ValueError("embedding dimension must be positive")
        self.dimension = dimension
        self.model = f"hash-{dimension}"

    def _add(self, vector: list[float], feature: str, weight: float) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "little") % self.dimension
        sign = 1.0 if digest[4] & 1 else -1.0
        vector[index] += sign * weight

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        tokens = _tokenize(text)
        if not tokens:
            return vector
        for token, count in Counter(tokens).items():
            self._add(vector, f"t:{token}", 1.0 + math.log(count))
        for left, right in zip(tokens, tokens[1:], strict=False):
            self._add(vector, f"b:{left}_{right}", 0.5)
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:
            return vector
        return [value / norm for value in vector]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]
