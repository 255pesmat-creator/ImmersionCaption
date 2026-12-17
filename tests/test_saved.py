"""Exercise saving in a disposable profile using the real UI."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class SavedTests(unittest.TestCase):
    def test_save_and_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            for phase in ("first", "restart"):
                subprocess.run([sys.executable, "-c", SCENARIO, phase],
                               cwd=Path(__file__).resolve().parents[1], timeout=45, check=True,
                               env=dict(os.environ, QT_QPA_PLATFORM="offscreen", ALC_DATA_DIR=folder))


SCENARIO = """
import sys
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtTest import QTest
app = QApplication([])
from app.config import cfg
from app.core import saved
from app.ui.main_window import MainWindow
from app.immersion.languages import MODULES
from app.ui.workspace import source_target
cfg.set(cfg.setupDone, True)
cfg.set(cfg.language, "ja")
with patch("app.ui.main_window.run_async"), patch("app.ui.main_window.warm_up_native_libraries"):
    w = MainWindow()
w.show()
QTest.qWait(350)
try:
    page = w.immersion
    library = w.saved_page
    if sys.argv[1] == "first":
        w.controller.stagePhrase.emit(dict(language="ja", text="Station", clip=b"ab"*16000))
        w.controller.final.emit("駅です。", 0., 1.)
        w.live.words.draw()
        live = w.live.words.text
        assert live.examples[0].pcm == b"ab"*16000
        page.slider.setValue(0)
        w.live.open_immersion.click()
        QTest.qWait(350)
        w.controller.stagePhrase.emit(dict(language="ja", text="Another station", clip=b"cd"*16000, timings=((1.1,1.4,0,1),)))
        w.controller.final.emit("駅です。", 1., 2.)
        panel = page.workspace.panels["mixed"]
        source = source_target(panel.text.lines[-1], 0)[0]
        assert source.example.translation == "Another station"
        assert source.example.pcm == b"cd"*16000
        entry = MODULES["ja"].lookup(source, 0)
        button = page.workspace.popup.save_word
        button.bind(entry, source)
        button.click()
        button.click()
        assert len(saved.items()) == 1
        assert saved.save(source.example, audio=False)
        assert not saved.clip(saved.items()[0]["id"])
        assert len(saved.items()) == 2
    w.switchTo(library)
    QTest.qWait(200)
    assert library.listing.count() == 2
    library.kind.setCurrentIndex(1)
    assert library.listing.count() == 1 and library.play.isEnabled()
    assert saved.clip(library.current["id"]) == b"cd"*16000
    from PySide6.QtGui import QCursor
    from PySide6.QtCore import Qt
    popup = library.examples.popup
    def hover(browser, point):
        QCursor.setPos(browser.viewport().mapToGlobal(point))
        QTest.mouseMove(browser.viewport(),point)
        for _ in range(100):
            QTest.qWait(20)
            if popup.isVisible(): break
        assert popup.isVisible(), (browser,point,app.widgetAt(QCursor.pos()),library.detail.lines)
        assert popup.checks.key == "駅" and not popup.save_word.isVisible()
    QTest.qWait(250)
    if sys.argv[1]=="first":
        listing=library.listing
        point=listing.visualItemRect(listing.item(0)).center()
        point.setX(5)
        hover(listing,point)
        popup.checks.prefer.click()
        assert cfg.get(cfg.exclusions)["ja"]["駅"] == 4
        popup.dismiss()
        detail=library.detail
        def at(cursor):
            point=detail.cursorRect(cursor).center()
            point.setX(point.x()+2)
            return point
        c=detail.textCursor()
        c.setPosition(0)
        hover(detail,at(c))
        assert popup.checks.prefer.isChecked()
        popup.checks.translation.click()
        popup.dismiss()
        c.setPosition(detail.document().begin().next().position())
        hover(detail,at(c))
        assert popup.checks.translation.isChecked()
        popup.checks.reading.click()
        library.tabs.setCurrentItem("preferences")
        assert not popup.isVisible()
        library.tabs.setCurrentItem("examples")
        cfg.set(cfg.hoverPreview,False)
        cfg.set(cfg.hoverPreview,True)
        assert detail.lines
        c.setPosition(detail.document().find("Another station").selectionStart())
        assert detail.target_at(at(c)) is None
        pending=[]
        with patch("app.ui.saved_dictionary.run_async",side_effect=lambda fn,done,*_:pending.append((fn,done))):
            library.examples.lookup((detail.lines[0],0,None))
        library.kind.setCurrentIndex(2)
        fn,done=pending[0]
        done(fn())
        assert not popup.isVisible()
        assert not library.current["word"]
        c=detail.textCursor()
        c.setPosition(0)
        hover(detail,at(c))
        assert popup.checks.translation.isChecked() and popup.checks.reading.isChecked()
        library.kind.setCurrentIndex(1)
        assert not popup.isVisible()
    else:
        assert cfg.get(cfg.exclusions)["ja"]["駅"]==3
    from app.ui.word_audio import WordAudio
    assert library.word_play.isEnabled()
    if sys.argv[1]=="first":
        clip = saved.word_clip(library.current["id"])
        assert len(clip) == 12480, len(clip)
        editor = WordAudio(library.current, library)
        editor.start.setValue(.15)
        editor.end.setValue(.35)
        editor.commit()
        library.reload()
    assert len(saved.word_clip(library.current["id"])) == 6400
    from app.ui import saved as ui
    from PySide6.QtMultimedia import QtAudio
    from PySide6.QtGui import QTextDocument
    example = dict(library.current, sentence="駅<&駅です。", word_start=3,
                   translation="Another station", meanings="station")
    html = ui.example_html(example)
    assert '駅&lt;&amp;<b' in html and '>駅</b>です。' in html
    assert '>station</b>' in html and '<br>Another' in html
    doc = QTextDocument()
    doc.setHtml(html)
    cursor = doc.find("駅", doc.find("駅<&").selectionEnd())
    assert cursor.charFormat().fontWeight() >= 700
    assert '>駅</b>&lt;' in ui.example_html(dict(example, word_start=None))
    assert 'stationary</b>' not in ui.example_html(dict(example, translation="stationary"))
    if sys.argv[1] == "first":
        from types import SimpleNamespace
        with saved.connect() as db:
            db.execute("UPDATE examples SET translation='' WHERE word!=''")
        library.reload()
        backend = SimpleNamespace(transcribe=lambda *args: SimpleNamespace(text="Another station"))
        with patch.object(w.controller, "model_state", "ready"), patch.object(w.controller.worker, "backend", backend), patch.object(w.controller.worker, "model", SimpleNamespace(translate=True)):
            library.translate_missing()
            for _ in range(60):
                QTest.qWait(25)
                if not library.translating:
                    break
            assert library.current["translation"] == "Another station"
            assert "Another station" in library.detail.toPlainText()
    with patch.object(ui, "QAudioSink") as factory, patch.object(ui, "QMediaDevices") as devices:
        with patch.object(page.buffer, "isChecked", return_value=False):
            devices.defaultAudioOutput.return_value.isNull.return_value = False
            factory.return_value.error.return_value = QtAudio.Error.NoError
            library.play.click()
            assert library.sink is not None and library.buffer.size() == 32000
            with patch.object(library, "sender", return_value=library.sink):
                library.sink.state.return_value = QtAudio.State.IdleState
                library.finished()
            assert library.sink is None
    library.search.setText("unrelated")
    assert not library.listing.count()
    library.search.setText("STATION")
    assert library.current["word"] == "駅"
    if sys.argv[1] == "first":
        from PySide6.QtCore import QTimer
        def change():
            dialog = app.activeModalWidget()
            dialog.fields["meanings"].setPlainText("railway station")
            dialog.fields["notes"].setPlainText("train <platform> & exit")
            dialog.fields["translation"].setPlainText("")
            dialog.accept()
        QTimer.singleShot(50, change)
        library.edit.click()
        assert library.current["manual_translation"]
        assert not saved.remember_translation(library.current["id"], b"cd"*16000, "unwanted")
        editor = ui.ExampleEditor(library.current, library)
        editor.fields["notes"].setPlainText("discard")
        editor.reject()
    library.search.setText("platform")
    assert library.listing.count() == 1
    assert "train <platform> & exit" in library.detail.toPlainText()
    assert library.current["meanings"] == "railway station" and not library.current["translation"]
    assert saved.clip(library.current["id"]) == b"cd"*16000
    if sys.argv[1] == "restart":
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            library.delete.click()
        assert len(saved.items()) == 1 and not library.listing.count()
        from PySide6.QtCore import Qt
        from app.ui.anki_export import Templates, settings
        for i in range(5):
            saved.save(saved.Example(f"card {i}", translation=f"answer {i}"))
        library.kind.setCurrentIndex(0)
        library.search.setText("card")
        library.reload()
        QTest.qWait(100)
        box = library.listing
        def select(i, modifier=Qt.NoModifier):
            point = box.visualItemRect(box.item(i)).center()
            QTest.mouseClick(box.viewport(), Qt.LeftButton, modifier, point)
        select(0)
        select(3, Qt.ShiftModifier)
        assert library.anki.selection() == [0,1,2,3], library.anki.selection()
        select(1, Qt.ControlModifier)
        select(4, Qt.ControlModifier)
        assert library.anki.selection() == [0,2,3,4]
        assert not library.delete.isEnabled()
        dialog = Templates(library.current,library)
        dialog.choices["sentence"].setCurrentIndex(3)
        dialog.accept()
        template = settings()["templates"]["Context"]
        assert "sentence" in template["front"] and "sentence" in template["back"]
        assert Templates(library.current, library).choices["sentence"].currentText()=="Both"
        library.anki.cfg.update(direct=True,deck="Trial")
        with patch("app.core.anki_export.send_many", return_value=(4,0,"")) as send, patch.object(QMessageBox, "question",return_value=QMessageBox.Yes):
            for button, count in [(library.anki.export,4),(library.anki.all,5)]:
                button.click()
                for _ in range(100):
                    QTest.qWait(15)
                    if not library.anki.busy:
                        break
                assert len(send.call_args.args[0])==count
finally:
    w.close()
"""
