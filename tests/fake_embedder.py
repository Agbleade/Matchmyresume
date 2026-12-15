"""A stand-in for the real model: fast, no download, same output shape.

Each word gets a fixed random direction; a line's vector is the normalised sum
of its words. So lines sharing words are similar and unrelated lines are not,
which is enough to test the plumbing without the 15-second model load.
"""

import hashlib

import numpy as np

from jobmatcher.embedder import DIMENSIONS
from jobmatcher.interfaces import EmbeddingModel


class FakeEmbedder(EmbeddingModel):
    def __init__(self):
        self.calls = []  # every batch of texts it was asked to encode

    def encode(self, texts):
        texts = list(texts)
        self.calls.append(texts)
        vectors = np.zeros((len(texts), DIMENSIONS), dtype=np.float32)
        for i, text in enumerate(texts):
            for word in text.lower().split():
                seed = int.from_bytes(hashlib.sha256(word.encode()).digest()[:4], "little")
                vectors[i] += np.random.default_rng(seed).standard_normal(DIMENSIONS)
            norm = np.linalg.norm(vectors[i])
            if norm:
                vectors[i] /= norm
        return vectors
