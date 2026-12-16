import os
import sys
import wave

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def write_wav(path, x, sr=16000):
    x = np.clip(np.asarray(x, np.float32), -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return str(path)


def beeps(seconds, at=None, sr=16000):
    """Silence, with a 1 kHz beep-beep-beep at `at` seconds (if given)."""
    x = np.zeros(int(seconds * sr), np.float32)
    if at is not None:
        t = np.arange(int(0.25 * sr)) / sr
        for k in range(3):
            s = int((at + k * 0.5) * sr)
            x[s:s + len(t)] += 0.5 * np.sin(2 * np.pi * 1000 * t) * np.hanning(len(t)) ** 0.3
    return x


def noise(seconds, at=None, length=3.0, sr=16000, seed=0):
    rng = np.random.default_rng(seed)
    x = np.zeros(int(seconds * sr), np.float32)
    if at is None:
        return (rng.standard_normal(len(x)) * 0.2).astype(np.float32)
    s = int(at * sr)
    x[s:s + int(length * sr)] = rng.standard_normal(int(length * sr)) * 0.2
    return x


@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SOUNDSEEK_HOME", str(tmp_path / "home"))
    return tmp_path


@pytest.fixture()
def library(home):
    """A folder with: a long file with beeps at 10 s, a noise file, a quiet file, a second beep file, and a text file."""
    d = home / "sounds"
    d.mkdir()
    write_wav(d / "beeps_at_10.wav", beeps(20, at=10))
    write_wav(d / "beeps_at_2.wav", beeps(8, at=2))
    write_wav(d / "noise.wav", noise(8))
    write_wav(d / "quiet.wav", np.zeros(16000 * 6, np.float32))
    (d / "notes.txt").write_text("not a sound")
    (d / "broken.mp3").write_bytes(b"this is not an mp3 at all" * 50)
    return d
