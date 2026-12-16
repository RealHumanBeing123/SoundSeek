"""The SoundSeek window."""
import csv
import os
import shutil
import sys
import threading
import traceback

from PySide6.QtCore import QSettings, QStringListModel, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCompleter, QDialog, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QListWidget, QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton,
                               QRadioButton, QSlider, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import __version__, engine, media, model, paths, theme, words
from .index import Index

ORG = "SoundSeek"


def fmt_time(s):
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{(s % 3600) // 60:02d}:{s % 60:02d}"


class ListenWorker(QThread):
    file = Signal(str, int, int)          # path, number, total
    progress = Signal(float)
    done = Signal(int, int, list)         # listened, already up to date, problems

    def __init__(self, ix, files):
        super().__init__()
        self.ix, self.files, self._stop = ix, files, False

    def stop(self):
        self._stop = True

    def run(self):
        try:
            d, s, p = engine.listen_to_new(self.ix, self.files, lambda: self._stop, lambda *a: self.file.emit(*a), lambda f: self.progress.emit(f))
        except Exception as e:                                    # pragma: no cover
            d, s, p = 0, 0, [("", f"Unexpected problem: {e}")]
        self.done.emit(d, s, p)


class SearchWorker(QThread):
    found = Signal(list, object)          # events, the query that was used
    failed = Signal(str)

    def __init__(self, ix, query_factory):
        super().__init__()
        self.ix, self.factory, self._stop = ix, query_factory, False

    def stop(self):
        self._stop = True

    def run(self):
        try:
            q = self.factory()
            ev = engine.run_search(self.ix, q, cancelled=lambda: self._stop) if q.usable else []
            self.found.emit(ev, q)
        except media.MediaError as e:
            self.failed.emit(str(e))
        except Exception as e:
            self.failed.emit(f"Something went wrong: {e}")


class SoundTypesDialog(QDialog):
    """All the sound types the AI knows, with a filter box. Double-click one to search for it."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Sound types the AI knows")
        self.resize(420, 560)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Type to filter. Double-click a sound type to search for it."))
        self.box = QLineEdit(placeholderText="Filter...")
        self.list = QListWidget()
        self.list.addItems(model.class_names())
        self.box.textChanged.connect(self.filter)
        self.list.itemDoubleClicked.connect(lambda it: (setattr(self, "chosen", it.text()), self.accept()))
        lay.addWidget(self.box)
        lay.addWidget(self.list)
        self.chosen = None

    def filter(self, text):
        t = text.lower().strip()
        for i in range(self.list.count()):
            self.list.item(i).setHidden(t not in self.list.item(i).text().lower())


class MainWindow(QMainWindow):
    def __init__(self, ix=None):
        super().__init__()
        self.setWindowTitle(f"SoundSeek {__version__}")
        self.resize(1180, 720)
        self.setAcceptDrops(True)
        self.settings = QSettings(ORG, ORG)
        self.ix = ix or Index()
        self.events = []
        self.query = None
        self.listener = None
        self.searcher = None
        self.player = None
        self.stop_timer = QTimer(self, singleShot=True)
        self.stop_timer.timeout.connect(self.stop_play)
        self.example_path = None
        self._build()
        theme.add_menu(self, self.settings)
        self.refresh_sources()
        self.refresh_status()
        self.restore()

    # ------------------------------------------------------------------ layout
    def _build(self):
        split = QSplitter()
        self.setCentralWidget(split)
        # ---- left: the library
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.addWidget(self._title("1. Your sounds"))
        hint = QLabel("Add folders with audio or video files. SoundSeek listens to them once; after that searching is instant.")
        hint.setWordWrap(True)
        lv.addWidget(hint)
        self.sources = QListWidget()
        self.sources.setSelectionMode(QAbstractItemView.ExtendedSelection)
        lv.addWidget(self.sources, 1)
        row = QHBoxLayout()
        self.add_folder_btn = QPushButton("Add folder...")
        self.add_files_btn = QPushButton("Add files...")
        self.remove_btn = QPushButton("Remove")
        for b in (self.add_folder_btn, self.add_files_btn, self.remove_btn):
            row.addWidget(b)
        lv.addLayout(row)
        self.listen_btn = QPushButton("Listen to new and changed files")
        lv.addWidget(self.listen_btn)
        self.stop_btn = QPushButton("Stop listening")
        self.stop_btn.setVisible(False)
        lv.addWidget(self.stop_btn)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        lv.addWidget(self.bar)
        self.status = QLabel()
        self.status.setWordWrap(True)
        lv.addWidget(self.status)
        split.addWidget(left)
        # ---- right: search and results
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.addWidget(self._title("2. What do you want to find?"))
        modes = QHBoxLayout()
        self.mode_text = QRadioButton("Describe the sound")
        self.mode_example = QRadioButton("Find sounds like an example clip")
        self.mode_text.setChecked(True)
        modes.addWidget(self.mode_text)
        modes.addWidget(self.mode_example)
        modes.addStretch()
        rv.addLayout(modes)
        trow = QHBoxLayout()
        self.text = QLineEdit(placeholderText="for example: dog barking, applause, siren, rain, typing, door knock ...")
        completer = QCompleter(sorted(set(model.class_names()) | set(words.SYNONYMS)), self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        self.text.setCompleter(completer)
        self.types_btn = QPushButton("Sound types...")
        self.types_btn.setToolTip("Browse everything the AI can recognise")
        trow.addWidget(self.text, 1)
        trow.addWidget(self.types_btn)
        rv.addLayout(trow)
        erow = QHBoxLayout()
        self.example_btn = QPushButton("Choose example clip...")
        self.example_label = QLabel("No clip chosen. You can also drop a sound file here.")
        erow.addWidget(self.example_btn)
        erow.addWidget(self.example_label, 1)
        rv.addLayout(erow)
        self.find_btn = QPushButton("Find")
        self.find_btn.setDefault(True)
        rv.addWidget(self.find_btn)
        self.understood = QLabel("")
        self.understood.setWordWrap(True)
        rv.addWidget(self.understood)
        srow = QHBoxLayout()
        srow.addWidget(QLabel("Show matches of at least:"))
        self.strict = QSlider(Qt.Horizontal)
        self.strict.setRange(5, 95)
        self.strict.setValue(30)
        self.strict_label = QLabel("30%")
        self.strict_label.setMinimumWidth(36)
        srow.addWidget(self.strict, 1)
        srow.addWidget(self.strict_label)
        rv.addLayout(srow)
        rv.addWidget(self._title("3. Results"))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Match", "File", "Where", "The AI hears", "Folder"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        for i, w in enumerate((70, 260, 110, 190)):
            self.table.setColumnWidth(i, w)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        rv.addWidget(self.table, 1)
        brow = QHBoxLayout()
        self.play_btn = QPushButton("Play")
        self.more_btn = QPushButton("Find more like this")
        self.folder_btn = QPushButton("Show file")
        self.copy_btn = QPushButton("Copy files to...")
        self.csv_btn = QPushButton("Save list (.csv)")
        for b in (self.play_btn, self.more_btn, self.folder_btn, self.copy_btn, self.csv_btn):
            brow.addWidget(b)
        rv.addLayout(brow)
        self.result_note = QLabel("")
        rv.addWidget(self.result_note)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([330, 850])
        # ---- connections
        self.add_folder_btn.clicked.connect(self.add_folder)
        self.add_files_btn.clicked.connect(self.add_files)
        self.remove_btn.clicked.connect(self.remove_sources)
        self.listen_btn.clicked.connect(self.start_listening)
        self.stop_btn.clicked.connect(lambda: self.listener and self.listener.stop())
        self.types_btn.clicked.connect(self.show_types)
        self.example_btn.clicked.connect(self.choose_example)
        self.find_btn.clicked.connect(self.find)
        self.text.returnPressed.connect(self.find)
        self.strict.valueChanged.connect(self.strict_changed)
        self.mode_text.toggled.connect(self.mode_changed)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.cellDoubleClicked.connect(lambda *_: self.play_selected())
        self.table.customContextMenuRequested.connect(self.menu)
        self.play_btn.clicked.connect(self.toggle_play)
        self.more_btn.clicked.connect(self.more_like_selected)
        self.folder_btn.clicked.connect(self.show_file)
        self.copy_btn.clicked.connect(self.copy_files)
        self.csv_btn.clicked.connect(self.save_csv)
        m = self.menuBar().addMenu("&File")
        for text, key, fn in (("Add folder...", QKeySequence("Ctrl+O"), self.add_folder), ("Add files...", None, self.add_files),
                              ("Choose example clip...", None, self.choose_example), ("Quit", QKeySequence("Ctrl+Q"), self.close)):
            a = QAction(text, self)
            if key:
                a.setShortcut(key)
            a.triggered.connect(fn)
            m.addAction(a)
        h = self.menuBar().addMenu("&Help")
        for text, fn in (("Tips", self.tips), ("Open SoundSeek's data folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.app_home())))), ("About", self.about)):
            a = QAction(text, self)
            a.triggered.connect(fn)
            h.addAction(a)
        self.mode_changed()
        self.update_buttons()

    @staticmethod
    def _title(text):
        lab = QLabel(f"<b>{text}</b>")
        return lab

    def restore(self):
        try:
            self.strict.setValue(int(self.settings.value("strict_text", 30)))
        except Exception:
            pass

    # ------------------------------------------------------------------ the library
    def refresh_sources(self):
        self.sources.clear()
        for f in self.ix.lib["folders"]:
            self.sources.addItem("📁 " + f)
        for f in self.ix.lib["files"]:
            self.sources.addItem("🎵 " + f)

    def refresh_status(self):
        n = len(self.ix.entries())
        total = sum(e.duration for e in self.ix.entries())
        files = len(self.ix.all_media_files())
        fresh = sum(1 for p in self.ix.all_media_files() if self.ix.is_fresh(p))
        if not files:
            self.status.setText("Nothing added yet. Click \"Add folder...\".")
        else:
            todo = files - fresh
            self.status.setText(f"{n} file(s) listened to ({fmt_time(total)} of sound)." + (f" {todo} new or changed: press \"Listen\"." if todo else " Everything is up to date."))
        self.listen_btn.setEnabled(self.listener is None and files > 0)

    def add_folder(self):
        f = QFileDialog.getExistingDirectory(self, "Choose a folder with audio or video files", str(self.settings.value("last_dir", os.path.expanduser("~"))))
        if f:
            self.settings.setValue("last_dir", f)
            self.add_paths([f])

    def add_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Choose audio or video files", str(self.settings.value("last_dir", os.path.expanduser("~"))),
                                                "Sound and video (" + " ".join("*" + e for e in sorted(media.MEDIA_EXTS)) + ");;All files (*)")
        if files:
            self.settings.setValue("last_dir", os.path.dirname(files[0]))
            self.add_paths(files)

    def add_paths(self, paths_):
        for p in paths_:
            if os.path.isdir(p):
                self.ix.add_folder(p)
            elif media.is_media(p):
                self.ix.add_file(p)
        self.refresh_sources()
        self.refresh_status()
        if self.listener is None:
            QTimer.singleShot(0, self.start_listening)

    def remove_sources(self):
        for it in self.sources.selectedItems():
            self.ix.remove_source(it.text()[2:])
        self.refresh_sources()
        self.refresh_status()

    def start_listening(self):
        if self.listener is not None:
            return
        files = [p for p in self.ix.all_media_files() if not self.ix.is_fresh(p)]
        if not files:
            self.refresh_status()
            return
        self.listener = ListenWorker(self.ix, self.ix.all_media_files())
        self.listener.file.connect(lambda p, n, t: self.status.setText(f"Listening to file {n + 1} of {t}:\n{os.path.basename(p)}"))
        self.listener.progress.connect(lambda f: self.bar.setValue(int(f * 1000)))
        self.listener.done.connect(self.listening_done)
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.setVisible(True)
        self.stop_btn.setVisible(True)
        self.listen_btn.setEnabled(False)
        self.listener.start()

    def listening_done(self, done, skipped, problems):
        w, self.listener = self.listener, None
        w.wait(3000)
        self.bar.setVisible(False)
        self.stop_btn.setVisible(False)
        self.refresh_status()
        if problems:
            text = "\n".join(f"- {os.path.basename(p)}: {m}" for p, m in problems[:12])
            QMessageBox.information(self, "Some files could not be used", f"{len(problems)} file(s) were skipped:\n\n{text}" + ("\n..." if len(problems) > 12 else ""))
        self.status.setText(self.status.text() + (f"\n{len(problems)} file(s) skipped." if problems else ""))

    # ------------------------------------------------------------------ searching
    def mode_changed(self):
        text = self.mode_text.isChecked()
        self.text.setEnabled(text)
        self.types_btn.setEnabled(text)
        self.example_btn.setEnabled(not text)
        self.example_label.setEnabled(not text)
        self.strict.setValue(30 if text else 50)
        (self.text if text else self.example_btn).setFocus()

    def show_types(self):
        d = SoundTypesDialog(self)
        if d.exec() and d.chosen:
            self.text.setText(d.chosen)
            self.find()

    def choose_example(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose an example sound", str(self.settings.value("last_dir", os.path.expanduser("~"))),
                                           "Sound and video (" + " ".join("*" + e for e in sorted(media.MEDIA_EXTS)) + ");;All files (*)")
        if f:
            self.set_example(f)
            self.find()

    def set_example(self, path):
        self.example_path = path
        self.mode_example.setChecked(True)
        self.example_label.setText(os.path.basename(path))

    def find(self):
        if self.searcher is not None:
            return
        if self.mode_text.isChecked():
            text = self.text.text().strip()
            if not text:
                return
            factory = lambda: engine.Query.from_text(text)
        else:
            if not self.example_path:
                self.choose_example()
                return
            path = self.example_path
            factory = lambda: engine.Query.from_clip(path)
        self.start_search(factory)

    def start_search(self, factory):
        if not self.ix.entries():
            QMessageBox.information(self, "Nothing to search yet", "Add a folder with sounds first (left side). SoundSeek listens to them once, then you can search.")
            return
        self.find_btn.setEnabled(False)
        self.find_btn.setText("Searching...")
        self.searcher = SearchWorker(self.ix, factory)
        self.searcher.found.connect(self.show_results)
        self.searcher.failed.connect(self.search_failed)
        self.searcher.start()

    def _end_search(self):
        w, self.searcher = self.searcher, None
        if w:
            w.wait(3000)
        self.find_btn.setEnabled(True)
        self.find_btn.setText("Find")

    def search_failed(self, message):
        self._end_search()
        QMessageBox.warning(self, "Search", message)

    def show_results(self, events, query):
        self._end_search()
        self.query, self.events = query, events
        if query.kind == "text":
            if not query.usable:
                self.understood.setText("SoundSeek does not know that word. Try another word (like \"dog\", \"siren\" or \"rain\"), pick from \"Sound types...\", "
                                        "or use \"Find sounds like an example clip\".")
            else:
                self.understood.setText(f"Looking for: {query.label}")
        else:
            self.understood.setText(f"Looking for sounds like: {query.label}")
        self.fill_table()

    def strict_changed(self, v):
        self.strict_label.setText(f"{v}%")
        if self.query is not None:
            self.settings.setValue("strict_text" if self.query.kind == "text" else "strict_example", v)
            self.fill_table()

    def visible_events(self):
        floor = self.strict.value() / 100
        return [e for e in self.events if e.score >= floor]

    def fill_table(self):
        shown = self.visible_events()
        self.table.setRowCount(0)
        self.table.setSortingEnabled(False)
        for e in shown[:1000]:
            r = self.table.rowCount()
            self.table.insertRow(r)
            vals = [f"{e.score * 100:.0f}%", os.path.basename(e.path), f"{fmt_time(e.start)} - {fmt_time(e.end)}", e.label, os.path.dirname(e.path)]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setData(Qt.UserRole, r)
                if c == 4:
                    it.setToolTip(e.path)
                self.table.setItem(r, c, it)
        self.current = shown[:1000]
        files = len({e.path for e in shown})
        if not self.events and self.query is not None and self.query.usable:
            self.result_note.setText("Nothing matched at all. Try other words, or use an example clip.")
        elif not shown and self.events:
            self.result_note.setText(f"No result reaches {self.strict.value()}%. Move the slider to the left to see weaker matches ({len(self.events)} available).")
        else:
            self.result_note.setText(f"{len(shown)} match(es) in {files} file(s)." + (" Showing the first 1000." if len(shown) > 1000 else ""))
        self.update_buttons()

    def selected_events(self):
        rows = sorted({i.row() for i in self.table.selectedItems()})
        return [self.current[r] for r in rows if r < len(self.current)]

    def update_buttons(self):
        sel = self.selected_events() if hasattr(self, "current") else []
        one = len(sel) == 1
        self.play_btn.setEnabled(one)
        self.more_btn.setEnabled(bool(sel))
        self.folder_btn.setEnabled(one)
        has = bool(getattr(self, "current", []))
        self.copy_btn.setEnabled(has)
        self.csv_btn.setEnabled(has)
        self.more_btn.setText("Find more like these" if len(sel) > 1 else "Find more like this")

    def menu(self, pos):
        m = QMenu(self)
        for text, fn in (("Play", self.play_selected), ("Find more like this", self.more_like_selected), ("Show file", self.show_file)):
            m.addAction(text, fn)
        m.exec(self.table.viewport().mapToGlobal(pos))

    def more_like_selected(self):
        sel = self.selected_events()
        if not sel:
            return
        ix = self.ix

        def factory():
            qs = [engine.Query.from_event(ix, e) for e in sel[:8]]
            import numpy as np
            from . import search
            v = search.normalise(np.mean([q.vector for q in qs], axis=0))
            return engine.Query("example", "", None, v, qs[0].label + (f" (+{len(qs) - 1} more)" if len(qs) > 1 else ""))
        self.mode_example.setChecked(True)
        self.example_label.setText("(from your selection)")
        self.start_search(factory)

    # ------------------------------------------------------------------ playing
    def play_selected(self):
        sel = self.selected_events()
        if len(sel) != 1:
            return
        e = sel[0]
        try:
            from PySide6.QtCore import QUrl as _U
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            self.stop_play()
            if self.player is None:
                self.player = QMediaPlayer(self)
                self.audio = QAudioOutput(self)
                self.player.setAudioOutput(self.audio)
            self.player.setSource(_U.fromLocalFile(e.path))
            start = max(0, int((e.start - 0.5) * 1000))
            self._seek = start

            def when(status):
                if status == QMediaPlayer.LoadedMedia and self._seek is not None:
                    self.player.setPosition(self._seek)
                    self._seek = None
                    self.player.play()
            try:
                self.player.mediaStatusChanged.disconnect()
            except Exception:
                pass
            self.player.mediaStatusChanged.connect(when)
            self.play_btn.setText("Stop")
            self.stop_timer.start(int(min(20.0, e.end - e.start + 1.5) * 1000 + 600))
        except Exception:
            QDesktopServices.openUrl(QUrl.fromLocalFile(e.path))          # no sound output: open it in the normal player

    def stop_play(self):
        if self.player is not None:
            try:
                self.player.stop()
            except Exception:
                pass
        self.play_btn.setText("Play")

    def toggle_play(self):
        if self.play_btn.text() == "Stop":
            self.stop_play()
        else:
            self.play_selected()

    def show_file(self):
        sel = self.selected_events()
        if len(sel) == 1:
            p = sel[0].path
            if sys.platform.startswith("win"):
                import subprocess
                subprocess.Popen(["explorer", "/select,", os.path.normpath(p)])
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(p)))

    # ------------------------------------------------------------------ saving results
    def copy_files(self):
        files = list(dict.fromkeys(e.path for e in self.visible_events()))
        if not files:
            return
        dest = QFileDialog.getExistingDirectory(self, f"Copy {len(files)} file(s) to which folder?", str(self.settings.value("last_dir", os.path.expanduser("~"))))
        if not dest:
            return
        n = 0
        for p in files:
            target = unique_path(os.path.join(dest, os.path.basename(p)))
            try:
                shutil.copy2(p, target)
                n += 1
            except OSError:
                pass
        QMessageBox.information(self, "Copied", f"Copied {n} of {len(files)} file(s) to:\n{dest}\n\nYour originals were not changed.")

    def save_csv(self):
        shown = self.visible_events()
        if not shown:
            return
        f, _ = QFileDialog.getSaveFileName(self, "Save the list", str(self.settings.value("last_dir", os.path.expanduser("~"))) + "/soundseek-results.csv", "Spreadsheet (*.csv)")
        if not f:
            return
        with open(unique_path(f), "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["Match %", "File", "Start (s)", "End (s)", "The AI hears", "Full path"])
            for e in shown:
                w.writerow([round(e.score * 100), os.path.basename(e.path), e.start, e.end, e.label, e.path])

    # ------------------------------------------------------------------ small things
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        local = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if self.mode_example.isChecked() and len(local) == 1 and os.path.isfile(local[0]) and media.is_media(local[0]) and \
                self.childAt(self.mapFromGlobal(self.cursor().pos())) in (self.example_label, self.example_btn):
            self.set_example(local[0])
            self.find()
        else:
            self.add_paths(local)

    def tips(self):
        QMessageBox.information(self, "Tips", (
            "- Describe the sound with a simple word: dog, bark, siren, rain, applause, typing, door knock, piano, engine, baby crying...\n"
            "- Not sure of the word? Press \"Sound types...\" to browse the 521 sounds the AI knows.\n"
            "- A sound with no word (a can opening, a mouse click)? Use \"Find sounds like an example clip\", or select a result and press "
            "\"Find more like this\". Select several good results first to make the search sharper.\n"
            "- The slider sets how strict SoundSeek is. Too few results: move it left. Too many wrong ones: move it right.\n"
            "- \"Where\" shows the minute and second inside the file, so you can jump straight to it. Double-click a result to hear it.\n"
            "- SoundSeek never changes your files. Its notes live in its own folder (Help > Open SoundSeek's data folder)."))

    def about(self):
        QMessageBox.about(self, "About SoundSeek", f"<b>SoundSeek {__version__}</b><br>Find sounds in your own audio and video files by describing them "
                          "or by giving an example. Everything runs on your computer.<br><br>Sound AI: YAMNet by Google (Apache-2.0), 521 sound types.")

    def closeEvent(self, ev):
        for w in (self.listener, self.searcher):
            if w is not None:
                w.stop()
                w.wait(5000)
        self.stop_play()
        super().closeEvent(ev)


def unique_path(path):
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(f"{base} ({n}){ext}"):
        n += 1
    return f"{base} ({n}){ext}"


def install_crash_log():
    import faulthandler
    import time
    log = paths.app_home() / "crash.log"
    try:
        faulthandler.enable(open(log, "a", buffering=1))
    except Exception:
        pass

    def report(kind, value, tb):
        text = "".join(traceback.format_exception(kind, value, tb))
        try:
            with open(log, "a", encoding="utf-8") as f:
                f.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n{text}")
        except Exception:
            pass
        sys.stderr.write(text)
        try:
            if QApplication.instance() and threading.current_thread() is threading.main_thread():
                QMessageBox.critical(None, "SoundSeek hit a problem", f"Something went wrong, but SoundSeek is still running.\n\n{kind.__name__}: {value}\n\nDetails were saved in:\n{log}")
        except Exception:
            pass
    sys.excepthook = report
    threading.excepthook = lambda a: report(a.exc_type, a.exc_value, a.exc_traceback)
    return log


def run():
    app = QApplication(sys.argv)
    install_crash_log()
    theme.init(QSettings(ORG, ORG))
    w = MainWindow()
    w.show()
    return app.exec()
