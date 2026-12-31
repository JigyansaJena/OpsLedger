"""Tiny local sentence encoder trained on the policy corpus with latent semantic analysis."""

import hashlib
import os
import re
from pathlib import Path

import numpy as np

# Short alternative descriptions link customer language to policy vocabulary.
aliases = {
    "REF2.1": "deadline send merchandise back how long eligible unwanted goods",
    "REF3.2": "deduction handling charge keep withhold portion money restocking cost",
    "WAR1.1": "fix faulty appliance stopped working servicing manufacturer repair",
    "DEF1.1": "smashed cracked faulty arrived broken inspection",
    "SHP1.2": "parcel late overdue package arrival when arrive",
    "REG1.1": "rural village distant address travelling delivery speed",
    "CAN1.1": "stop purchase before leaves warehouse not yet shipped",
    "ESC1.2": "speak person human agent supervisor open case",
    "FRD1.1": "suspicious transaction frozen payment blocked",
}


def terms(text):
    return [
        t
        for t in re.findall("[a-z]+", text.lower())
        if len(t) > 2
        and t
        not in "the for and from that can with are not may this how what does will have".split()
    ]


def normalize(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


class Encoder:
    def __init__(self, ids, corpus):
        sentences = [s + " " + aliases.get(k, "") for k, s in zip(ids, corpus)]
        key = hashlib.sha256(("lsa-v1" + repr(sentences)).encode()).hexdigest()
        path = Path(os.getenv("VECTOR_CACHE", ".cache")) / (key + ".npz")
        self.words = {
            w: i for i, w in enumerate(sorted({w for s in sentences for w in terms(s)}))
        }
        try:
            with np.load(path, allow_pickle=False) as z:
                self.weights, self.projection, self.vectors = (
                    z["weights"],
                    z["projection"],
                    z["vectors"],
                )
            return
        except FileNotFoundError:
            pass
        matrix = np.array([self.count(s) for s in sentences])
        self.weights = 1 + np.log((len(ids) + 1) / ((matrix > 0).sum(axis=0) + 1))
        matrix = normalize(matrix * self.weights)
        _, _, vt = np.linalg.svd(matrix, full_matrices=False)
        self.projection = vt[:24].T
        self.vectors = normalize(matrix @ self.projection)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(
                path,
                weights=self.weights,
                projection=self.projection,
                vectors=self.vectors,
            )
        except OSError:
            pass

    def count(self, s):
        result = np.zeros(len(self.words))
        for t in terms(s):
            if t in self.words:
                result[self.words[t]] += 1
        return np.log1p(result)

    def cosine(self, s):
        return self.vectors @ normalize(
            (self.count(s) * self.weights) @ self.projection
        )
