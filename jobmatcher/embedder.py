"""The embedding model: text in, 384 numbers out (a position on the "map of meaning").

Both the Job Processor side (job requirement lines) and the Resume Reader use
this same model, so jobs and resumes land on the same map and can be compared.

Vectors are normalised to length 1, so the cosine similarity of two lines is
just their dot product.
"""

import numpy as np

from jobmatcher.interfaces import EmbeddingModel

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DIMENSIONS = 384


class SentenceTransformerEmbedder(EmbeddingModel):
    """The real model: all-MiniLM-L6-v2 through the sentence-transformers library."""

    def __init__(self, model_name=MODEL_NAME):
        self.model_name = model_name
        self._model = None  # loaded on first use: it takes ~15 s and ~90 MB

    def encode(self, texts) -> np.ndarray:
        """Return a (len(texts), 384) float32 array of unit-length vectors."""
        texts = list(texts)
        if not texts:
            return np.zeros((0, DIMENSIONS), dtype=np.float32)
        if self._model is None:
            self._model = self._load()
        vectors = self._model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vectors, dtype=np.float32)

    def _load(self):
        """Use the downloaded copy without touching the internet; download only the first time.

        Offline loading matters for privacy: at search time nothing should leave
        the laptop, not even a "which model version is current?" request.
        """
        from sentence_transformers import SentenceTransformer

        try:
            return SentenceTransformer(self.model_name, local_files_only=True)
        except OSError:  # not downloaded yet
            return SentenceTransformer(self.model_name)
