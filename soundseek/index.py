"""The index: for every file, what the AI heard (kept in SoundSeek's own folder, never next to your files).

Searching is quick because the listening is done once, here. A file is listened to again only when it changes."""
import hashlib
import json
import os
from dataclasses import dataclass

import numpy as np

from . import media, model, paths


def _key(path):
    return hashlib.sha1(os.path.normcase(os.path.abspath(str(path))).encode("utf-8")).hexdigest()[:20]


@dataclass
class Entry:
    path: str
    duration: float
    key: str


class Index:
    def __init__(self, root=None):
        self.dir = (root or paths.index_dir())
        os.makedirs(self.dir, exist_ok=True)
        self.lib_file = os.path.join(self.dir, "library.json")
        self.lib = {"folders": [], "files": []}
        try:
            with open(self.lib_file, encoding="utf-8") as f:
                self.lib.update(json.load(f))
        except Exception:
            pass

    # ------------------------------------------------------------ what is in the library
    def save(self):
        tmp = self.lib_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.lib, f, indent=1)
        os.replace(tmp, self.lib_file)

    def add_folder(self, folder):
        folder = os.path.abspath(folder)
        if folder not in self.lib["folders"]:
            self.lib["folders"].append(folder)
            self.save()

    def add_file(self, path):
        path = os.path.abspath(path)
        if path not in self.lib["files"]:
            self.lib["files"].append(path)
            self.save()

    def remove_source(self, source):
        for k in ("folders", "files"):
            if source in self.lib[k]:
                self.lib[k].remove(source)
        self.save()
        self.forget_missing()

    def all_media_files(self):
        """Every media file in the library's folders and single files (sorted, no duplicates)."""
        seen, out = set(), []
        for folder in self.lib["folders"]:
            for root, _dirs, files in os.walk(folder):
                for name in files:
                    p = os.path.join(root, name)
                    if media.is_media(p) and p not in seen:
                        seen.add(p)
                        out.append(p)
        for p in self.lib["files"]:
            if p not in seen and os.path.isfile(p) and media.is_media(p):
                seen.add(p)
                out.append(p)
        return sorted(out, key=lambda s: s.lower())

    # ------------------------------------------------------------ the notes for one file
    def _file(self, path):
        return os.path.join(self.dir, _key(path) + ".npz")

    def is_fresh(self, path):
        f = self._file(path)
        if not os.path.exists(f):
            return False
        try:
            st = os.stat(path)
            with np.load(f, allow_pickle=False) as z:
                meta = json.loads(str(z["meta"]))
            return meta["size"] == st.st_size and meta["mtime"] == st.st_mtime_ns and meta["v"] == 1
        except Exception:
            return False

    def analyse_file(self, path, cancelled=lambda: False, progress=None):
        """Listen to one file and store the result. Raises media.MediaError with a plain message when it cannot."""
        audio = media.load_audio(path, cancelled=cancelled)
        try:
            scores, embs = model.analyse(audio, cancelled=cancelled, progress=progress)
        except InterruptedError:
            raise media.Cancelled()
        st = os.stat(path)
        meta = {"path": os.path.abspath(path), "size": st.st_size, "mtime": st.st_mtime_ns, "duration": len(audio) / media.SAMPLE_RATE, "v": 1}
        tmp = self._file(path) + ".tmp.npz"
        np.savez_compressed(tmp, scores=scores.astype(np.float16), emb=embs.astype(np.float16), meta=np.array(json.dumps(meta)))
        os.replace(tmp, self._file(path))
        return Entry(meta["path"], meta["duration"], _key(path))

    def entries(self):
        """Everything that has been listened to: [Entry]."""
        out = []
        for name in os.listdir(self.dir):
            if name.endswith(".npz") and not name.endswith(".tmp.npz"):
                try:
                    with np.load(os.path.join(self.dir, name), allow_pickle=False) as z:
                        meta = json.loads(str(z["meta"]))
                    out.append(Entry(meta["path"], meta["duration"], name[:-4]))
                except Exception:
                    continue
        return out

    def load(self, entry, what=("scores",)):
        with np.load(os.path.join(self.dir, entry.key + ".npz"), allow_pickle=False) as z:
            return tuple(z[w].astype(np.float32) for w in what)

    def forget_missing(self):
        """Throws away notes about files that are no longer in the library (or no longer exist)."""
        keep = {_key(p) for p in self.all_media_files()}
        removed = 0
        for e in self.entries():
            if e.key not in keep or not os.path.exists(e.path):
                try:
                    os.remove(os.path.join(self.dir, e.key + ".npz"))
                    removed += 1
                except OSError:
                    pass
        return removed
