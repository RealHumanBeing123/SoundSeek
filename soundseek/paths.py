"""Where SoundSeek keeps its index (the notes it makes about your sounds) and where its bundled files are."""
import os
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"


def app_home() -> Path:
    """Set SOUNDSEEK_HOME to move it."""
    env = os.environ.get("SOUNDSEEK_HOME")
    if env:
        p = Path(env)
    elif sys.platform.startswith("win"):
        p = Path(os.environ.get("APPDATA", str(Path.home()))) / "SoundSeek"
    elif sys.platform == "darwin":
        p = Path.home() / "Library" / "Application Support" / "SoundSeek"
    else:
        p = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))) / "SoundSeek"
    p.mkdir(parents=True, exist_ok=True)
    return p


def index_dir() -> Path:
    d = app_home() / "index"
    d.mkdir(parents=True, exist_ok=True)
    return d
