"""Hybrid retrieval: BM25 (exact terms) + TF-IDF cosine (soft overlap), fused with
Reciprocal Rank Fusion. Query terms are expanded with forensic synonyms and clock
times are normalised ('11:47 PM' == '23:47'). Runs fully offline, no API key needed.
"""
from __future__ import annotations

import math
from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .text import expand, tokenize
from .timeparse import time_tokens


def index_tokens(text: str) -> list[str]:
    return tokenize(text) + time_tokens(text)


def query_tokens(q: str) -> list[str]:
    toks = []
    for t in tokenize(q):
        toks.extend(expand(t))
    return toks + time_tokens(q)


class HybridRetriever:
    def __init__(self, k1: float = 1.4, b: float = 0.7):
        self.k1, self.b = k1, b
        self.ids: list[str] = []
        self.docs_tokens: list[list[str]] = []

    def fit(self, items: list[tuple[str, str]]) -> "HybridRetriever":
        self.ids = [i for i, _ in items]
        self.docs_tokens = [index_tokens(t) for _, t in items]
        n = len(self.docs_tokens)
        self.avgdl = sum(map(len, self.docs_tokens)) / max(n, 1)
        df = Counter(t for toks in self.docs_tokens for t in set(toks))
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(toks) for toks in self.docs_tokens]
        self.vec = TfidfVectorizer(analyzer=lambda x: x, sublinear_tf=True, ngram_range=(1, 1))
        self.matrix = self.vec.fit_transform(self.docs_tokens) if n else None
        return self

    def bm25(self, q: list[str]) -> np.ndarray:
        scores = np.zeros(len(self.ids))
        for i, tf in enumerate(self.tf):
            dl = len(self.docs_tokens[i])
            s = 0.0
            for t in set(q):
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            scores[i] = s
        return scores

    def cosine(self, q: list[str]) -> np.ndarray:
        if self.matrix is None:
            return np.zeros(0)
        qv = self.vec.transform([q])
        return (self.matrix @ qv.T).toarray().ravel()

    def search(self, query: str, k: int = 8, rrf_k: int = 60) -> list[dict]:
        if not self.ids:
            return []
        q = query_tokens(query)
        bm, cs = self.bm25(q), self.cosine(q)
        fused = np.zeros(len(self.ids))
        for arr in (bm, cs):
            order = np.argsort(-arr)
            for rank, idx in enumerate(order):
                if arr[idx] > 0:
                    fused[idx] += 1.0 / (rrf_k + rank + 1)
        top = np.argsort(-fused)[:k]
        bm_max = bm.max() or 1.0
        return [
            {"chunk_id": self.ids[i], "fused": float(fused[i]), "bm25": float(bm[i]),
             "bm25_norm": float(bm[i] / bm_max), "cosine": float(cs[i])}
            for i in top if fused[i] > 0
        ]

    def idf_of(self, term: str) -> float:
        return self.idf.get(term, 0.0)
