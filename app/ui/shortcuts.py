"""Single-chord playback shortcuts limited to the immersion workspace and its docks."""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QComboBox, QGridLayout,
                               QKeySequenceEdit, QLineEdit, QPlainTextEdit, QTextEdit)
from qfluentwidgets import CaptionLabel, PushButton, TitleLabel

from ..config import cfg


ACTIONS = {
    "play": ("Play / pause", "Space"),
    "back": ("Skip back", "Left"),
    "forward": ("Skip forward", "Right"),
    "louder": ("Volume up 5%", "Up"),
    "quieter": ("Volume down 5%", "Down"),
    "mute": ("Mute / unmute file", "M"),
    "video": ("Detach / dock video", "F"),
    "sentence": ("Replay sentence", "R"),
    "normal": ("Catch up buffered audio", "End"),
    "open": ("Open local file", "Ctrl+O"),
    "session": ("Start / stop session", "Ctrl+Return"),
    "freeze": ("Freeze / unfreeze text", "Ctrl+Shift+F"),
    "larger": ("Movie captions larger", "+"),
    "smaller": ("Movie captions smaller", "-"),
    "recap": ("Quick recap", "S"),
}
PORTABLE = QKeySequence.PortableText


def bindings():
    saved = cfg.get(cfg.shortcuts)
    result = {}
    for action, (_, default) in ACTIONS.items():
        value = saved.get(action, default)
        if not isinstance(value, str):
            value = default
        seq = QKeySequence.fromString(value, PORTABLE)
        text = seq.toString(PORTABLE) if seq.count() == 1 else ""
        result[action] = text if text not in result.values() else ""
    return result


class ShortcutSettings:
    def __init__(self, section, parent):
        section.addWidget(TitleLabel("Keyboard shortcuts", parent))
        help_text = CaptionLabel("Click a field and press a key or combination. Shortcuts work in Immersion "
                                 "and detached panels. Volume and mute control local files only.", parent)
        help_text.setWordWrap(True)
        section.addWidget(help_text)
        self.message = CaptionLabel(parent)
        self.message.setWordWrap(True)
        self.message.hide()
        section.addWidget(self.message)
        grid = QGridLayout()
        grid.setColumnStretch(0, 1)
        section.addLayout(grid)
        self.editors = {}
        values = bindings()
        for i, (name, (label, _)) in enumerate(ACTIONS.items()):
            edit = QKeySequenceEdit(QKeySequence(values[name]), parent)
            edit.setMaximumSequenceLength(1)
            edit.setAccessibleName(label)
            edit.setMinimumWidth(148)
            self.editors[name] = edit
            edit.editingFinished.connect(lambda n=name: self.commit(n))
            clear = PushButton("Clear", parent)
            clear.setAccessibleName("Clear " + label)
            clear.clicked.connect(lambda _, n=name: self.clear(n))
            grid.addWidget(CaptionLabel(label, parent), i, 0)
            grid.addWidget(edit, i, 1)
            grid.addWidget(clear, i, 2)
        reset = PushButton("Restore default shortcuts", parent)
        reset.clicked.connect(self.reset)
        section.addWidget(reset, 0, Qt.AlignLeft)

    def commit(self, name):
        edit = self.editors[name]
        text = edit.keySequence().toString(PORTABLE)
        values = bindings()
        if text == values[name]:
            return
        conflict = next((n for n, value in values.items() if text and value == text), None)
        if conflict:
            self.message.setText(f"{text} is assigned to {ACTIONS[conflict][0]}. Clear that shortcut first.")
            self.message.show()
            edit.setKeySequence(QKeySequence(values[name]))
            return
        self.message.hide()
        cfg.set(cfg.shortcuts, {**cfg.get(cfg.shortcuts), name: text})

    def clear(self, name):
        self.editors[name].clear()
        self.commit(name)

    def reset(self):
        cfg.set(cfg.shortcuts, {})
        for name, (_, default) in ACTIONS.items():
            self.editors[name].setKeySequence(QKeySequence(default))
        self.message.hide()


class PlaybackKeys(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.reload()
        cfg.shortcuts.valueChanged.connect(self.reload)
        QApplication.instance().installEventFilter(self)

    def reload(self, *_):
        self.actions = {text: name for name, text in bindings().items() if text}

    def eventFilter(self, obj, event):
        if event.type() != QEvent.KeyPress:
            return False
        page = self.window.immersion
        if (QApplication.activeModalWidget() or QApplication.activePopupWidget()
                or self.window.settings_page.isVisible()):
            return False
        focus = QApplication.focusWidget() or QApplication.activeWindow()
        if focus is None or obj is not focus:
            return False
        if (isinstance(focus, (QLineEdit, QKeySequenceEdit, QComboBox, QAbstractSpinBox))
                or isinstance(focus, (QTextEdit, QPlainTextEdit)) and not focus.isReadOnly()):
            return False
        top = focus.window()
        if not page.active or self.window.stackedWidget.currentWidget() is not page:
            if (self.window.stackedWidget.currentWidget() is self.window.live and top is self.window
                    and self.actions.get(QKeySequence(event.keyCombination()).toString(PORTABLE)) == "recap"
                    and cfg.get(cfg.summaryEnabled)):
                return event.isAutoRepeat() or self.invoke("recap")
            return False
        if top not in (self.window, page.workspace.hover_controls, page.workspace.movie,
                       getattr(page.workspace.movie, "bar", None), getattr(page.workspace.movie, "caption", None)) and top not in page.workspace.panels.values():
            return False
        chord = QKeySequence(event.keyCombination()).toString(PORTABLE)
        action = self.actions.get(chord)
        if page.workspace.movie and not action and event.key() in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
            if not event.modifiers() & ~(Qt.KeypadModifier | Qt.ShiftModifier):
                action = self.actions.get("-" if event.key() == Qt.Key_Minus else "+")
        if not action or (action == "recap" and not cfg.get(cfg.summaryEnabled)):
            return False
        if event.isAutoRepeat() and action not in ("louder", "quieter", "larger", "smaller"):
            return True
        return self.invoke(action)

    def invoke(self, action):
        page = self.window.immersion
        media = page.media if page.file_selected else None
        strip = page.playback
        line = strip.timeline
        if action in ("larger", "smaller"):
            movie = page.workspace.movie
            if not movie:
                return False
            movie.resize_captions(10 if action == "larger" else -10)
            return True
        if action == "recap":
            if not cfg.get(cfg.summaryEnabled):
                return False
            self.window.recap.request(True)
        elif action == "session":
            page.live.start_btn.click()
        elif action == "open" and not self.window.controller.is_running:
            self.window.choose_media()
        elif action == "freeze" and page.freeze.isEnabled():
            page.freeze.click()
        elif action == "video" and media and media.player.hasVideo():
            ws = page.workspace
            ws.toggle("video", True)
            ws.panels["video"].flip()
        elif media and action in ("louder", "quieter", "mute"):
            if action == "mute":
                media.mute.click()
            else:
                media.volume.setValue(media.volume.value() + (5 if action == "louder" else -5))
                media.audio.setMuted(False)
        elif media and not media.source and action == "play":
            page.live.start_btn.click()
        elif media and media.source and action in ("play", "back", "forward", "sentence"):
            if action == "sentence":
                now = media.player.position() / 1000
                start = next((s for s, _ in reversed(page.live.captions.spans.values()) if s <= now), None)
                if start is not None:
                    media.seek(round(start * 1000))
                    if not media.wanted:
                        media.toggle()
            else:
                getattr(media, action if action != "forward" else "next").click()
        elif line and line.started and action in ("play", "back", "forward", "normal", "sentence"):
            if action == "sentence":
                start = next((s for _, s in strip.available() if s <= line.caption_position), None)
                if start is not None:
                    strip.command("sentence", start)
            elif action in ("back", "forward"):
                strip.command("jump", -10 if action == "back" else 10)
            else:
                strip.command("pause" if action == "play" else "normal")
        else:
            return False
        return True
