import os
import time

import pytest
from conftest import beeps, write_wav
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from soundseek import theme, ui


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    theme.init(QSettings("soundseek-test", "soundseek-test"))
    return a


def spin(app, cond, limit=60):
    t = time.time()
    while not cond() and time.time() - t < limit:
        app.processEvents()
        time.sleep(0.02)
    return cond()


@pytest.fixture()
def win(app, library, monkeypatch):
    boxes = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: boxes.append(a[2])))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: boxes.append(a[2])))
    w = ui.MainWindow()
    w.boxes = boxes
    w.show()
    yield w
    w.close()


def listen(app, w, folder):
    w.add_paths([str(folder)])
    spin(app, lambda: w.listener is not None)
    assert spin(app, lambda: w.listener is None)


def test_add_folder_listens_reports_the_broken_file_and_searches(app, win, library):
    listen(app, win, library)
    assert "4 file(s) listened to" in win.status.text() and any("broken.mp3" in b for b in win.boxes)
    win.text.setText("beep")
    win.find()
    assert spin(app, lambda: win.searcher is None)
    assert win.table.rowCount() >= 2 and "Looking for" in win.understood.text()
    assert win.table.item(0, 0).text().endswith("%")
    n = win.table.rowCount()
    win.strict.setValue(95)
    assert win.table.rowCount() <= n                                                   # the slider filters without searching again


def test_unknown_word_explains_itself(app, win, library):
    listen(app, win, library)
    win.text.setText("xqzv")
    win.find()
    spin(app, lambda: win.searcher is None)
    assert "does not know that word" in win.understood.text() and win.table.rowCount() == 0


def test_searching_before_adding_anything_says_what_to_do(app, win):
    win.text.setText("dog")
    win.find()
    assert win.searcher is None and win.boxes and "Add a folder" in win.boxes[0]


def test_example_mode_find_more_and_saving_results(app, win, library, home, monkeypatch):
    listen(app, win, library)
    clip = write_wav(home / "ex.wav", beeps(5, at=1))
    win.set_example(clip)
    win.find()
    assert spin(app, lambda: win.searcher is None) and win.table.rowCount() >= 2
    win.table.selectRow(0)
    assert win.more_btn.isEnabled() and win.play_btn.isEnabled()
    win.more_like_selected()
    assert spin(app, lambda: win.searcher is None) and win.table.rowCount() >= 1
    from PySide6.QtWidgets import QFileDialog
    dest = home / "copies"
    dest.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(dest)))
    win.copy_files()
    assert len(list(dest.iterdir())) >= 2 and (library / "beeps_at_10.wav").exists()
    csv_path = home / "out.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(csv_path), "")))
    win.save_csv()
    assert "Match %" in csv_path.read_text(encoding="utf-8-sig")


def test_remove_source_and_types_dialog(app, win, library):
    listen(app, win, library)
    win.sources.setCurrentRow(0)
    win.sources.item(0).setSelected(True)
    win.remove_sources()
    assert win.sources.count() == 0 and "Nothing added" in win.status.text()
    d = ui.SoundTypesDialog(win)
    assert d.list.count() == 521
    d.box.setText("siren")
    assert sum(not d.list.item(i).isHidden() for i in range(d.list.count())) >= 4


def test_errors_are_logged_not_fatal(home, monkeypatch, app):
    import sys
    old = sys.excepthook
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    try:
        log = ui.install_crash_log()
        sys.excepthook(ValueError, ValueError("boom"), None)
        assert "boom" in log.read_text(encoding="utf-8")
    finally:
        sys.excepthook = old
