"""Putting it together: listen to new files, and run a search over everything that has been listened to."""
import os

import numpy as np

from . import media, model, search, words
from .index import Index


def listen_to_new(ix: Index, files, cancelled=lambda: False, on_file=None, on_progress=None):
    """Listens to every file that is new or changed. Returns (done, skipped_unchanged, problems[(path, message)])."""
    done = skipped = 0
    problems = []
    todo = [p for p in files if not ix.is_fresh(p)]
    skipped = len(files) - len(todo)
    for n, p in enumerate(todo):
        if cancelled():
            break
        if on_file:
            on_file(p, n, len(todo))
        try:
            ix.analyse_file(p, cancelled=cancelled, progress=(lambda f, n=n: on_progress((n + f) / len(todo))) if on_progress else None)
            done += 1
        except media.Cancelled:
            break
        except media.MediaError as e:
            problems.append((p, str(e)))
        except Exception as e:                                   # one bad file must never stop the others
            problems.append((p, f"Unexpected problem: {e}"))
    return done, skipped, problems


class Query:
    """What is being looked for: a typed description, or an example sound."""

    def __init__(self, kind, text="", classes=None, vector=None, label=""):
        self.kind, self.text, self.classes, self.vector, self.label = kind, text, classes or [], vector, label

    @staticmethod
    def from_text(text):
        classes = words.match(text)
        names = model.class_names()
        return Query("text", text, classes, None, ", ".join(names[i] for i, _ in classes[:4]))

    @staticmethod
    def from_clip(path, cancelled=lambda: False):
        audio = media.load_audio(path, cancelled=cancelled)
        scores, embs = model.analyse(audio)
        return Query("example", os.path.basename(path), None, search.example_vector(embs, scores), os.path.basename(path))

    @staticmethod
    def from_event(ix, event):
        """'Find more like this': the example is the part of an indexed file that the event covers."""
        entry = next((e for e in ix.entries() if e.path == event.path), None)
        if entry is None:
            raise media.MediaError("That file is no longer in the index.")
        scores, embs = ix.load(entry, ("scores", "emb"))
        a = max(0, int(event.start / model.HOP) - 1)
        b = max(a + 1, int(np.ceil(event.end / model.HOP)))
        return Query("example", os.path.basename(event.path), None, search.example_vector(embs[a:b], scores[a:b]),
                     f"{os.path.basename(event.path)} at {event.start:.0f}s")

    @property
    def usable(self):
        return bool(self.classes) if self.kind == "text" else self.vector is not None


def run_search(ix: Index, query: Query, floor=0.10, cancelled=lambda: False, per_file=5):
    """Every event in every listened-to file that matches at least `floor` (0..1). Sorted best first."""
    out = []
    for entry in ix.entries():
        if cancelled():
            break
        if not os.path.exists(entry.path):
            continue
        try:
            scores, embs = ix.load(entry, ("scores", "emb")) if query.kind == "example" else (ix.load(entry, ("scores",))[0], None)
        except Exception:
            continue
        per = search.text_scores(scores, query.classes) if query.kind == "text" else search.example_scores(embs, scores, query.vector)
        out.extend(search.events(entry.path, per, scores, threshold=floor, top_per_file=per_file))
    out.sort(key=lambda e: -e.score)
    return out
