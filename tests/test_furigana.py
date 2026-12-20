"""Pack alignment and the optional native caption controls."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from app.immersion.languages import MODULES
from app.immersion.packs.ja.furigana import align
from app.immersion.packs.ja.japanese import segment
from app.immersion.packs.ja.mix import _render
from app.immersion.contracts import Pick
from app.ui.annotations import projected


class CaptionReadingTests(unittest.TestCase):
    def test_alignment(self):
        self.assertEqual(list(align("取り戻す", "トリモドス")), [(0, 1, "と"), (2, 3, "もど")])
        self.assertEqual(list(align("お金", "オカネ")), [(1, 2, "かね")])
        self.assertEqual(list(align("美味しい", "オイシイ")), [(0, 2, "おい")])
        self.assertEqual(list(align("たべる", "タベル")), [])
        self.assertEqual(list(align("食べる", "ノム")), [])

    def test_substitutions(self):
        ja = MODULES["ja"]
        source = "駅で映画を見ました。"
        line = _render(source, [Pick(segment(source)[0], "station", 0)])
        self.assertEqual(list(projected(line, ja.annotate(source, "Hiragana"))),
                         [(8, 10, "えいが"), (11, 12, "み")])
        self.assertEqual(ja.annotate("東京", "Katakana"), ((0, 2, "トウキョウ"),))
        self.assertEqual(ja.annotate("東京", "Rōmaji"), ((0, 2, "toukyou"),))

    def test_kana_display(self):
        variant = MODULES["ja"].caption_variant
        text = "今日はコーヒーを飲む。"
        out = text
        for a, b, label in reversed(variant.spans(text)):
            out = out[:a] + label + out[b:]
        self.assertEqual(out, "今日 wa koohii o 飲mu。")
        self.assertEqual(variant.spans("ABC 123!"), ())
        self.assertEqual(variant.spans("チケット")[0][2], "chiketto")
        from browser_overlay.model import Captions
        model = Captions([dict(text=text, start=0, end=2000, track=0)])
        tokens = model.render(0, 0)["tokens"]
        self.assertEqual("".join(x for t in tokens for x,_ in t["parts"]), text)
        self.assertEqual("".join(x for t in tokens for x,_ in t.get("alternate", t["parts"])), out)
        self.assertEqual(tokens[0]["alternate"], [["今日", "kyou"]])
        self.assertEqual(model.definition(0, 0, 3).word, "コーヒー")

    def test_pack_controls(self):
        with tempfile.TemporaryDirectory() as folder:
            for phase in ("first", "absent", "restored"):
                subprocess.run([sys.executable, "-c", UI, phase], check=True, timeout=35,
                               cwd=Path(__file__).resolve().parents[1],
                               env=dict(os.environ, ALC_DATA_DIR=folder, QT_QPA_PLATFORM="offscreen"))


UI = """
import sys
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
app = QApplication([])
from app.immersion import packs
phase = sys.argv[1]
if phase == 'absent':
    import os
    packs.__path__ = [os.environ['ALC_DATA_DIR']]
from app.ui.main_window import MainWindow
from app.config import cfg
from app.immersion.languages import MODULES
cfg.set(cfg.setupDone, True)
cfg.set(cfg.language, "ja")
with patch('app.ui.main_window.run_async'), patch('app.ui.main_window.warm_up_native_libraries'):
    w = MainWindow()
w.show()
try:
    QTest.qWait(350)
    d = w.settings_page
    assert cfg.get(cfg.spokenHighlight)
    w.switchTo(w.live)
    QTest.qWait(350)
    words = w.live.words
    w.controller.final.emit("映画です。", 0., 2.)
    if phase == "absent":
        assert w.live.view.isVisible() and not words.isVisible()
        assert not words.quick.isVisible()
    if phase == "first":
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QCursor
        b = words.text
        def wait_for(predicate):
            for _ in range(300):
                if predicate():
                    return
                QTest.qWait(30)
            assert predicate()
        wait_for(lambda: b.readings.offsets)
        from PySide6.QtGui import QFontInfo
        old_size = cfg.get(cfg.captionFontSize)
        for size in (36, old_size):
            cfg.set(cfg.captionFontSize, size)
            cur = b.textCursor()
            for index in (1, 2):
                cur.setPosition(index)
                assert QFontInfo(cur.charFormat().font()).pixelSize() == QFontInfo(w.live.view.font_).pixelSize()
        b.selectAll()
        assert b.createMimeDataFromSelection().text() == "映画です。"
        b.setTextCursor(b.cursorForPosition(QPoint(0,0)))
        pt = QPoint(12,25)
        QCursor.setPos(b.viewport().mapToGlobal(pt))
        QTest.mouseMove(b.viewport(),pt)
        wait_for(words.popup.isVisible)
        assert "映画" in words.popup.info.text()
        w.captions.set_partial("次", "")
        assert b.target_at(QPoint(10,b.viewport().height()-5)) is None
        w.controller.final.emit("次です。", 2., 3.)
        assert words.popup.isVisible() and len(b.lines)==2
        words.quick.dictionary.click()
        assert not words.popup.isVisible() and not w.immersion.quick.dictionary.isChecked()
        QCursor.setPos(b.viewport().mapToGlobal(pt))
        QTest.mouseClick(b.viewport(), Qt.LeftButton, pos=pt)
        wait_for(words.popup.isVisible)
        assert words.popup.listen.isVisible() and words.popup.checks.isVisible()
        words.popup.dismiss()
        words.quick.dictionary.click()
    w.captions.clear()
    if phase == 'absent':
        assert not w.immersion.quick.readings and w.immersion.quick.dictionary.isHidden()
        assert not w.immersion.quick.highlight.isHidden()
        assert not MODULES and not d.annotation_controls and not d.vocabulary_controls
        assert 'Captions' not in d.tabs and 'Dictionary' not in d.tabs and 'Vocabulary' not in d.tabs
    else:
        p = w.immersion
        if not p.workspace.active:
            w.live.open_immersion.click()
            QTest.qWait(400)
        ws = p.workspace
        ws.apply('Study')
        p.slider.setValue(0)
        vocab = d.vocabulary_controls['ja']
        if phase == 'first':
            assert vocab.currentText() == 'All vocabulary'
            vocab.setCurrentText('Skip common words')
        assert vocab.currentText() == 'Skip common words'
        d.present('Captions')
        c = d.annotation_controls['ja']
        assert len(c) == 6 and all(widget.isVisible() for widget in c.values())
        if phase == 'first':
            assert c['enabled'].isChecked()
            c['script'].setCurrentText('Katakana')
            c['size'].setValue(65)
            c['opacity'].setValue(75)
            c['feeds'].setCurrentText('Immersion')
        assert c['enabled'].isChecked() and c['script'].currentText() == 'Katakana'
        assert c['size'].value() == 65 and c['opacity'].value() == 75
        assert c['feeds'].currentText() == 'Immersion'
        d.close()
        sentence = '昨日は友達と映画を見ました。'
        w.controller.final.emit(sentence,0.,1.)
        mixed, original = [ws.panels[k].text for k in ('mixed','original')]
        for _ in range(150):
            if mixed.readings.offsets: break
            QTest.qWait(20)
        assert mixed.readings.offsets and not original.readings.offsets
        mixed.selectAll()
        assert mixed.createMimeDataFromSelection().text() == sentence
        cursor = mixed.textCursor()
        cursor.setPosition(2)
        mixed.setTextCursor(cursor)
        point = mixed.cursorRect(cursor).center()
        point.setX(point.x()+2)
        assert mixed.target_at(point)[1] == 3, mixed.target_at(point)
        QTest.mouseClick(mixed.viewport(), Qt.LeftButton, pos=point)
        for _ in range(100):
            if ws.definition: break
            QTest.qWait(20)
        assert ws.definition.word == '友達'
        c['feeds'].setCurrentText('Original')
        assert original.readings.offsets and not mixed.readings.offsets
        c['feeds'].setCurrentText('Both')
        assert original.readings.offsets and mixed.readings.offsets
        c['enabled'].click()
        assert mixed.toPlainText() == sentence and not original.readings.offsets
        roman = p.quick.variants["ja"]
        assert not roman.isChecked()
        roman.click()
        assert c["variant"].isChecked() and words.quick.variants["ja"].isChecked()
        for _ in range(150):
            if mixed.readings.offsets and original.readings.offsets: break
            QTest.qWait(20)
        assert mixed.readings.offsets and original.readings.offsets
        from app.ui.annotations import LABEL, SCALE
        cursor = mixed.textCursor()
        cursor.setPosition(3)
        assert cursor.charFormat().property(LABEL).strip() == "wa"
        assert cursor.charFormat().property(SCALE) == 0
        mixed.selectAll()
        assert mixed.createMimeDataFromSelection().text() == sentence
        mixed.setTextCursor(cursor)
        roman.click()
        assert not c["variant"].isChecked()
        assert mixed.toPlainText() == sentence
        quick = p.quick
        assert not quick.readings['ja'].isChecked()
        quick.readings['ja'].click()
        assert c['enabled'].isChecked() and original.readings.offsets and mixed.readings.offsets
        assert all(b.toolTip() for b in (quick.readings['ja'], quick.dictionary, quick.highlight))
        quick.dictionary.click()
        assert not d.hover_preview.isChecked() and not cfg.get(cfg.hoverPreview)
        d.hover_preview.click()
        assert quick.dictionary.isChecked()
        quick.highlight.click()
        assert not cfg.get(cfg.spokenHighlight)
        cfg.set(cfg.spokenHighlight, True)
        assert quick.highlight.isChecked()
        c['feeds'].setCurrentText('Immersion')
finally:
    w.close()
"""
