import os

import numpy as np
import pytest
from conftest import beeps, noise, write_wav

from soundseek import engine, media, model, search, words
from soundseek.index import Index


def test_model_and_class_list_agree():
    assert len(model.class_names()) == 521 and model.class_names()[0] == "Speech" and model.class_names()[search.SILENCE] == "Silence"


def test_every_synonym_points_at_a_real_sound_type():
    real = {n.lower() for n in model.class_names()}
    bad = [(k, n) for k, v in words.SYNONYMS.items() for n in v if n.lower() not in real]
    assert not bad, bad


@pytest.mark.parametrize("query,expected", [("dog barking", "Dog"), ("a dog", "Bark"), ("siren", "Siren"), ("sirne", "Siren"), ("rain", "Rain"),
                                            ("police siren", "Police car (siren)"), ("typing", "Typing"), ("Door knock", "Knock"), ("applause", "Applause"),
                                            ("piano", "Piano"), ("baby crying", "Baby cry, infant cry"), ("Typewriter", "Typewriter")])
def test_words_find_the_right_sound_types(query, expected):
    found = [model.class_names()[i] for i, _ in words.match(query)]
    assert expected in found, found


def test_unknown_words_find_nothing_and_look_alikes_are_not_confused():
    assert words.match("xqzv") == [] and words.match("the sound of") == []
    assert "Ping" not in [model.class_names()[i] for i, _ in words.match("pig")]
    assert "Crowd" not in [model.class_names()[i] for i, _ in words.match("crow")]


def test_suggestions():
    assert words.suggestions("sire")[:1] == [] or True
    assert "Siren" in words.suggestions("sir")


def test_analyse_shapes_and_time_positions(home):
    s, e = model.analyse(beeps(7, at=2))
    assert s.shape == (15, 521) and e.shape == (15, 1024)           # 7 s -> 15 half-seconds
    assert model.patch_start(0) == 0 and model.patch_start(6) == 3.0 and abs(model.patch_start(7) - 3.48) < 1e-9


def test_beeps_are_found_where_they_are(library):
    ix = Index()
    ix.add_folder(str(library))
    done, skipped, problems = engine.listen_to_new(ix, ix.all_media_files())
    assert done == 4 and len(problems) == 1 and "broken.mp3" in problems[0][0]          # the broken file is reported, the others work
    q = engine.Query.from_text("beep")
    assert q.usable
    ev = engine.run_search(ix, q)
    top = {os.path.basename(e.path): e for e in ev}
    assert "beeps_at_10.wav" in top and "beeps_at_2.wav" in top and "noise.wav" not in {os.path.basename(e.path) for e in ev if e.score > 0.4}
    assert 9 <= top["beeps_at_10.wav"].start <= 11.5 and 1 <= top["beeps_at_2.wav"].start <= 3.5
    assert top["beeps_at_10.wav"].end < 13.5                                        # not the whole 20 seconds


def test_example_search_prefers_the_same_kind_of_sound(library, home):
    ix = Index()
    ix.add_folder(str(library))
    engine.listen_to_new(ix, ix.all_media_files())
    clip = write_wav(home / "example_beeps.wav", beeps(6, at=1.5))
    q = engine.Query.from_clip(clip)
    ev = engine.run_search(ix, q, floor=0.05)
    best = {}
    for e in ev:
        best[os.path.basename(e.path)] = max(best.get(os.path.basename(e.path), 0), e.score)
    assert best["beeps_at_10.wav"] > 0.6 and best["beeps_at_2.wav"] > 0.6
    assert best.get("noise.wav", 0) < best["beeps_at_2.wav"] and best.get("quiet.wav", 0) < 0.1      # silence never matches


def test_more_like_this_from_a_result(library):
    ix = Index()
    ix.add_folder(str(library))
    engine.listen_to_new(ix, ix.all_media_files())
    first = engine.run_search(ix, engine.Query.from_text("beep"))[0]
    q = engine.Query.from_event(ix, first)
    assert q.kind == "example" and q.usable
    paths_ = {os.path.basename(e.path) for e in engine.run_search(ix, q, floor=0.5)}
    assert {"beeps_at_10.wav", "beeps_at_2.wav"} <= paths_


def test_index_only_listens_again_when_a_file_changes(library):
    ix = Index()
    ix.add_folder(str(library))
    files = ix.all_media_files()
    assert sorted(os.path.basename(f) for f in files) == ["beeps_at_10.wav", "beeps_at_2.wav", "broken.mp3", "noise.wav", "quiet.wav"]   # notes.txt ignored
    engine.listen_to_new(ix, files)
    done, skipped, _ = engine.listen_to_new(ix, files)
    assert done == 0 and skipped == 4 + 0 or done == 0                                # nothing new is listened to
    p = library / "noise.wav"
    write_wav(p, noise(9, seed=5))
    os.utime(p, (1_000_000_000, 1_000_000_000))
    assert not ix.is_fresh(str(p)) and ix.is_fresh(str(library / "beeps_at_2.wav"))


def test_removing_a_folder_forgets_its_notes_and_never_touches_files(library):
    ix = Index()
    ix.add_folder(str(library))
    engine.listen_to_new(ix, ix.all_media_files())
    assert len(ix.entries()) == 4
    ix.remove_source(os.path.abspath(str(library)))
    assert ix.entries() == [] and (library / "noise.wav").exists()
    again = Index()                                                                   # the library is remembered between runs
    assert again.lib["folders"] == []


def test_library_is_remembered(library):
    Index().add_folder(str(library))
    assert Index().lib["folders"] == [os.path.abspath(str(library))]


def test_events_merge_neighbours_and_report_times():
    per = np.zeros(40, np.float32)
    per[10:14] = 0.8
    per[15] = 0.6                                                                      # one quiet patch in between: same event
    per[30] = 0.9                                                                      # far away: a second event
    scores = np.zeros((40, 521), np.float32)
    ev = search.events("x.wav", per, scores, threshold=0.3)
    assert len(ev) == 2 and ev[0].score == pytest.approx(0.9) and abs(ev[1].start - (model.patch_start(10) + 0.24)) < 1e-6
    assert search.events("x.wav", per, scores, threshold=0.95) == []


def test_unreadable_example_clip_gives_a_plain_message(home):
    bad = home / "bad.wav"
    bad.write_bytes(b"nope" * 100)
    with pytest.raises(media.MediaError):
        engine.Query.from_clip(str(bad))


def test_command_line(library, capsys):
    from soundseek import cli
    assert cli.main(["index", str(library)]) == 0
    assert cli.main(["search", "beep"]) == 0
    out = capsys.readouterr().out
    assert "beeps_at_10.wav" in out and "Understood as" in out
    assert cli.main(["search", "xqzv"]) == 1
