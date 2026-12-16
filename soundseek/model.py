"""The sound AI (YAMNet by Google, Apache-2.0, 16 MB, bundled: nothing to download).

It listens to 3 seconds of sound at a time and, for every half second, gives two things:
  * scores     - how much it sounds like each of 521 everyday sound types (dog bark, siren, rain, speech ...)
  * embedding  - a 1024-number "fingerprint" of the sound. Two sounds that sound alike have fingerprints that point the same way.
"""
import numpy as np

from . import paths

SAMPLE_RATE = 16000
WINDOW = 48000                 # 3 seconds
PATCHES = 6                    # per window
HOP = 0.48                     # seconds between two patches
PATCH_LEN = 0.96               # seconds of sound each patch listens to
_state = {}


def class_names():
    if "names" not in _state:
        _state["names"] = [l.strip() for l in (paths.DATA / "classes.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
    return _state["names"]


def _session():
    if "sess" not in _state:
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        opts.intra_op_num_threads = max(1, min(4, (__import__("os").cpu_count() or 2)))
        _state["sess"] = ort.InferenceSession(str(paths.DATA / "yamnet_3s.onnx"), opts, providers=["CPUExecutionProvider"])
    return _state["sess"]


def analyse(audio, cancelled=lambda: False, progress=None):
    """audio: float32 mono 16 kHz. Returns (scores [N,521], embeddings [N,1024]) with one row per half second."""
    audio = np.asarray(audio, np.float32)
    sess = _session()
    n_windows = max(1, -(-len(audio) // WINDOW))
    scores, embs = [], []
    for k in range(n_windows):
        if cancelled():
            raise InterruptedError()
        chunk = audio[k * WINDOW:(k + 1) * WINDOW]
        if len(chunk) < WINDOW:
            chunk = np.pad(chunk, (0, WINDOW - len(chunk)))
        emb, _spec, sc = sess.run(None, {"new_input": chunk[None]})
        scores.append(sc)
        embs.append(emb)
        if progress:
            progress((k + 1) / n_windows)
    scores, embs = np.concatenate(scores), np.concatenate(embs)
    duration = len(audio) / SAMPLE_RATE
    keep = max(1, int(np.ceil(duration / HOP - 1e-6)))       # drop the patches that only listen to the padding
    keep = min(keep, len(scores))
    return scores[:keep].astype(np.float32), embs[:keep].astype(np.float32)


def patch_start(i):
    """Start time (seconds) of patch number i. Patches come in groups of 6 per 3-second window."""
    return (i // PATCHES) * 3.0 + (i % PATCHES) * HOP
