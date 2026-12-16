"""Text-only use:   python -m soundseek.cli index FOLDER    |    python -m soundseek.cli search "dog barking"    |    ... like CLIP.wav"""
import argparse
import sys

from . import engine
from .index import Index


def _t(s):
    return f"{int(s // 60)}:{int(s % 60):02d}"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="soundseek")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("index", help="listen to every sound file in a folder")
    a.add_argument("folder")
    s = sub.add_parser("search", help="find sounds")
    s.add_argument("words", nargs="*", help="what to look for, e.g. dog barking")
    s.add_argument("--like", help="an example sound file instead of words")
    s.add_argument("--min", type=int, default=30, help="smallest match in percent (default 30)")
    s.add_argument("--max", type=int, default=20, help="how many results")
    args = ap.parse_args(argv)
    ix = Index()
    if args.cmd == "index":
        ix.add_folder(args.folder)
        files = ix.all_media_files()
        done, skipped, problems = engine.listen_to_new(ix, files, on_file=lambda p, n, t: print(f"[{n + 1}/{t}] {p}"))
        print(f"Listened to {done} file(s); {skipped} were already up to date.")
        for p, m in problems:
            print("Problem:", p, "-", m)
        return 0
    q = engine.Query.from_clip(args.like) if args.like else engine.Query.from_text(" ".join(args.words))
    if not q.usable:
        print("SoundSeek does not know that word. Try another word, or use --like with an example sound.")
        return 1
    if q.kind == "text":
        print("Understood as:", q.label)
    for e in [e for e in engine.run_search(ix, q) if e.score * 100 >= args.min][:args.max]:
        print(f"{e.score * 100:3.0f}%  {_t(e.start)}-{_t(e.end)}  {e.label:28s} {e.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
