"""Scoring every half second of every file, and turning the scores into 'events' (start, end, how good a match)."""
from dataclasses import dataclass

import numpy as np

from . import model


@dataclass
class Event:
    path: str
    start: float
    end: float
    score: float            # 0..1
    label: str = ""         # what the AI thinks it is (best sound type in this event)


SILENCE = 494                  # index of the "Silence" sound type


def text_scores(scores, classes):
    """scores [N,521] (the AI's answers) and classes [(index, weight)] -> one 0..1 number per half second.
    Several matching sound types support each other ("Rain" + "Raindrop" + "Rain on surface" together beat any one alone)."""
    if not classes:
        return np.zeros(len(scores), np.float32)
    idx = [i for i, _ in classes]
    w = np.array([w for _, w in classes], np.float32)
    x = np.clip(scores[:, idx] / 0.8 * w, 0, 0.999)                 # 0.8 from the AI means "certain"
    return (1 - np.prod(1 - x, axis=1)).astype(np.float32)


def normalise(e):
    e = np.asarray(e, np.float32)
    return e / np.maximum(np.linalg.norm(e, axis=-1, keepdims=True), 1e-9)


def example_vector(embeddings, scores):
    """One fingerprint for a whole example clip: the average of its half seconds, where the silent parts count for (almost) nothing."""
    w = np.clip((1 - scores[:, SILENCE]) - 0.2, 0, 1) + 1e-6
    return normalise((normalise(embeddings) * w[:, None]).sum(axis=0))


def example_scores(embeddings, scores, vector, smooth=2):
    """How alike each half second is to the example, 0..1 (silent parts never match).
    Measured on 50 kinds of sound: the same kind of sound usually lands above 0.6 here, a different kind rarely above 0.3."""
    sim = normalise(embeddings) @ vector
    sim = np.where(scores[:, SILENCE] > 0.6, 0.0, sim)
    if smooth > 1 and len(sim) >= smooth:
        sim = np.convolve(sim, np.ones(smooth, np.float32) / smooth, mode="same")
    return np.clip((sim - 0.45) / 0.40, 0, 1).astype(np.float32)


def events(path, per_patch, scores, threshold=0.25, join_gap=2, min_patches=1, top_per_file=5):
    """Neighbouring half seconds above the threshold become one event."""
    above = np.where(per_patch >= threshold)[0]
    if len(above) == 0:
        return []
    groups, cur = [], [above[0]]
    for i in above[1:]:
        if i - cur[-1] <= join_gap:
            cur.append(i)
        else:
            groups.append(cur)
            cur = [i]
    groups.append(cur)
    names = model.class_names()
    out = []
    for g in groups:
        if len(g) < min_patches:
            continue
        a, b = g[0], g[-1]
        start = model.patch_start(a) + (0.24 if a else 0)             # the middle of the first half second's listening window
        end = model.patch_start(b) + model.PATCH_LEN
        top = int(scores[a:b + 1].mean(axis=0).argmax())
        out.append(Event(path, round(start, 2), round(end, 2), float(per_patch[a:b + 1].max()), names[top]))
    out.sort(key=lambda e: -e.score)
    return out[:top_per_file]
