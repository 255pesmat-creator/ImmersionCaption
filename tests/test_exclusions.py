"""Check explicit exclusions using an isolated Qt profile and real pointer events."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from app.immersion.languages import MODULES


class Exclusions(unittest.TestCase):
    def test_identity_and_compounds(self):
        ja = MODULES["ja"]
        for form in ("食べた", "食べる", "食べます", "食べない"):
            self.assertEqual(ja.lookup(form, 0).key, "食べる")
            readings = ja.annotated_words(form, "Hiragana")
            self.assertIn("食べる", readings[0][3])
        for a,b,label,keys in ja.annotated_words("新幹線", "Hiragana"):
            self.assertIn("新幹線", keys)

    def test_long_session_hover(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([sys.executable, "-c", SCENARIO, "long"], check=True, timeout=60,
                           cwd=Path(__file__).resolve().parents[1],
                           env=dict(os.environ, ALC_DATA_DIR=folder, QT_QPA_PLATFORM="offscreen"))

    def test_manual_choices(self):
        with tempfile.TemporaryDirectory() as folder:
            for phase in ("first","restart"):
                subprocess.run([sys.executable, "-c", SCENARIO, phase], check=True, timeout=40,
                               cwd=Path(__file__).resolve().parents[1],
                               env=dict(os.environ, ALC_DATA_DIR=folder, QT_QPA_PLATFORM="offscreen"))


SCENARIO = """
import sys
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication([])
from app.config import cfg
from app.ui.main_window import MainWindow
from app.immersion.packs.ja.japanese import Token
cfg.set(cfg.setupDone, True)
cfg.set(cfg.language, 'ja')
with patch('app.ui.main_window.run_async'), patch('app.ui.main_window.warm_up_native_libraries'):
    w=MainWindow()
def wait(condition):
    for _ in range(150):
        QTest.qWait(20)
        if condition(): return
    raise AssertionError(condition)
w.show()
try:
    page=w.immersion
    ws=page.workspace
    QTest.qWait(450)
    if not ws.active:
        w.live.open_immersion.click()
        QTest.qWait(420)
    page.activate(True,True)
    ws.apply("Standard")
    page.slider.setValue(100)
    cfg.set(cfg.annotations, {"ja.enabled":True})
    token=Token(0,2,'映画','映画','エイガ','名詞','普通名詞',False)
    w.controller.stagePhrase.emit(dict(language='ja',text='A movie',entries=[(token,['movie'])]))
    w.controller.final.emit('映画です。',0.,1.)
    browser=ws.panels['mixed'].text
    manager=w.settings_page.manager
    if sys.argv[1]=='long':
        from pathlib import Path
        from app.ui.media_player import LocalPlayer
        page.media = LocalPlayer(page)
        ws.attach_player(page.media)
        page.media.path = Path("test.mp4")
        def hover(b):
            QTest.qWait(120)
            c=b.textCursor()
            c.setPosition(2)
            point=b.cursorRect(c).center()
            QCursor.setPos(b.viewport().mapToGlobal(point))
            b.clear_emphasis()
            with patch.object(b.viewport(), "underMouse", return_value=False):
                b.emphasize_at(point)
                assert b.emphasis, (b.toPlainText(), point, b.target_at(point), b.isVisible())
                with patch.object(QApplication, "widgetAt", return_value=w):
                    QTest.qWait(380)
                    assert not ws.popup.isVisible() and not b.hover_timer.isActive()
                b.emphasize_at(point)
                assert b.hover_timer.isActive()
                wait(ws.popup.isVisible)
                assert ws.popup.browser is b and ws.popup.checks.key=="映画"
                if not ws.movie:
                    ws.popup.dismiss()
                # Pin a different word, then finish a preview as the dock is closed.
                c.setPosition(5)
                other=b.cursorRect(c).center()
                other.setX(other.x()+2)
                QCursor.setPos(b.viewport().mapToGlobal(other))
                ws.definition=None
                QTest.mouseClick(b.viewport(), Qt.LeftButton, pos=other)
                wait(lambda: ws.definition and ws.panels["dictionary"].isVisible())
                assert ws.definition.key != "映画", ws.definition
                QTest.qWait(100)
                c.setPosition(2)
                point=b.cursorRect(c).center()
                QCursor.setPos(b.viewport().mapToGlobal(point))
                b.emphasize_at(point)
                from PySide6.QtCore import QEvent
                app.sendEvent(b.viewport(), QEvent(QEvent.Leave))
                wait(ws.popup.isVisible)
                assert ws.popup.checks.key=="映画" and ws.definition.key!="映画"
                if ws.movie:
                    return  # Exit with the pinned dictionary and movie popup both visible.
                ws.popup.dismiss()
                b.emphasize_at(point)
                pending=[]
                with patch("app.ui.workspace.run_async",side_effect=lambda fn, done, *_: pending.append((fn,done))):
                    b.preview()
                fn,done=pending[0]
                ws.toggle("dictionary",False)
                c.setPosition(2)
                point=b.cursorRect(c).center()
                QCursor.setPos(b.viewport().mapToGlobal(point))
                b.emphasize_at(point)
                done(fn())
                assert ws.popup.isVisible() and ws.popup.checks.key=="映画"
                ws.popup.dismiss()
        with patch.object(page.media.player, "hasVideo", return_value=True):
            ws.apply("Video")
            for i in range(240):
                w.controller.stagePhrase.emit(dict(language="ja",text="A movie",entries=[(token,["movie"])]))
                w.controller.final.emit("映画です。", i*5., i*5.+3.)
            wait(lambda: not ws.annotations.busy)
            original_popup = ws.popup
            for _ in range(2):
                ws.apply("Movie mode")
                assert ws.popup is not original_popup and ws.popup.parentWidget() is ws.movie
                hover(ws.movie.caption.text)
                ws.movie.leave()
                assert cfg.get(cfg.hoverPreview) and ws.popup is original_popup
                assert ws.panels["dictionary"].isVisible() and not ws.popup.isVisible()
                hover(browser)
                w.captions.clear()
                w.controller.stagePhrase.emit(dict(language="ja",text="A movie",entries=[(token,["movie"])]))
                w.controller.final.emit("映画です。", 10.,13.)
    elif sys.argv[1]=='first':
        assert not cfg.get(cfg.exclusions)
        wait(lambda: 'movie' in browser.toPlainText() and not ws.annotations.busy)
        c=browser.textCursor()
        c.setPosition(2)
        point=browser.cursorRect(c).center()
        def geometry():
            probe=browser.textCursor()
            rects=[]
            for i in range(browser.document().characterCount()):
                probe.setPosition(i)
                rects.append(browser.cursorRect(probe))
            return browser.document().size(), rects
        before=geometry()
        QCursor.setPos(browser.viewport().mapToGlobal(point))
        QTest.mouseMove(browser.viewport(),point)
        assert browser.emphasis and not ws.popup.isVisible()
        a,b,original = browser.emphasis[0]
        c.setPosition(a+1)
        assert c.charFormat()==original
        assert before==geometry()
        selections=browser.extraSelections()
        assert selections[0].cursor.selectedText()=="movie"
        assert c.charFormat().background()==original.background()
        assert selections[0].format.background().style()==Qt.NoBrush
        wait(ws.popup.isVisible)
        assert before==geometry() and not cfg.get(cfg.exclusions)
        checks=ws.popup.checks
        QCursor.setPos(ws.popup.mapToGlobal(ws.popup.rect().center()))
        QTest.mouseClick(checks.prefer, Qt.LeftButton)
        assert cfg.get(cfg.exclusions)=={'ja':{'映画':4}}
        assert checks.prefer.isChecked() and not checks.translation.isChecked()
        QTest.mouseClick(checks.translation, Qt.LeftButton)
        assert not checks.prefer.isChecked()
        wait(lambda: browser.readings.offsets)
        assert ws.popup.isVisible() and cfg.get(cfg.exclusions)=={'ja':{'映画':1}}
        QTest.mouseClick(checks.reading, Qt.LeftButton)
        assert browser.toPlainText()=='映画です。'
        assert cfg.get(cfg.exclusions)=={'ja':{'映画':3}}
        ws.popup.dismiss()
        assert not browser.extraSelections()
        w.settings_page.hover_preview.click()
        assert not cfg.get(cfg.hoverPreview)
        c.setPosition(0)
        point=browser.cursorRect(c).center()
        point.setX(point.x()+3)
        QCursor.setPos(browser.viewport().mapToGlobal(point))
        QTest.mouseMove(browser.viewport(),point)
        wait(lambda: browser.hover_word == (0,(0,2),False))
        QTest.qWait(450)
        assert not browser.hover_timer.isActive() and not ws.popup.isVisible()
        QTest.mouseClick(browser.viewport(),Qt.LeftButton,pos=point)
        wait(lambda: ws.definition is not None)
        assert ws.definition.key=='映画' and ws.panels['dictionary'].checks.reading.isChecked()
        ws.panels['dictionary'].checks.translation.click()
        assert cfg.get(cfg.exclusions)=={'ja':{'映画':2}}
        assert 'movie' in browser.toPlainText()
        ws.panels['dictionary'].checks.translation.click()
    else:
        assert cfg.get(cfg.exclusions)=={'ja':{'映画':3}}
        assert browser.toPlainText()=='映画です。'
        assert not w.settings_page.hover_preview.isChecked()
        w.settings_page.present('Exclusions')
        manager.search.setText('映画')
        manager.list.setCurrentRow(0)
        assert manager.checks.key=='映画'
        manager.checks.prefer.click()
        assert cfg.get(cfg.exclusions)=={'ja':{'映画':6}}
        assert manager.checks.reading.isChecked() and not manager.checks.translation.isChecked()
        library=w.saved_page
        w.switchTo(library)
        library.tabs.setCurrentItem("preferences")
        wait(library.preferences.isVisible)
        prefs=library.preferences
        assert not library.listing.isVisible()
        for i in (1,2):
            prefs.kind.setCurrentIndex(i)
            assert prefs.list.item(0).data(Qt.UserRole)=="映画"
        def hover_pref():
            QTest.qWait(100)
            QTest.mouseMove(prefs.list.viewport(),prefs.list.viewport().rect().center())
            point=prefs.list.visualItemRect(prefs.list.item(0)).center()
            point.setX(5)
            QCursor.setPos(prefs.list.viewport().mapToGlobal(point))
            QTest.mouseMove(prefs.list.viewport(),point)
            if cfg.get(cfg.hoverPreview):
                assert prefs.hover.timer.isActive(),(prefs.hover.target(),prefs.list.item(0).text(),point,app.widgetAt(QCursor.pos()))
        QTest.qWait(160)
        hover_pref()
        QTest.qWait(400)
        assert not prefs.popup.isVisible()
        cfg.set(cfg.hoverPreview,True)
        hover_pref()
        wait(prefs.popup.isVisible)
        assert prefs.popup.checks.key=="映画" and prefs.popup.checks.prefer.isChecked()
        assert not prefs.popup.save_word.isVisible()
        assert not prefs.list.selectedItems()
        prefs.popup.checks.reading.click()
        assert prefs.popup.isVisible() and cfg.get(cfg.exclusions)=={"ja":{"映画":4}}
        prefs.popup.checks.reading.click()
        QTest.mouseClick(prefs.popup.checks.prefer, Qt.LeftButton)
        assert not prefs.popup.isVisible()
        assert not prefs.list.item(0).data(Qt.UserRole)
        assert not manager.checks.prefer.isChecked()
        page.set_exclusion("ja","風邪を引く",4)
        hover_pref()
        wait(prefs.popup.isVisible)
        assert prefs.popup.checks.key=="風邪を引く", prefs.popup.checks.key
        assert "catch a cold" in prefs.popup.info.text()
        prefs.popup.checks.translation.click()
        assert cfg.get(cfg.exclusions)["ja"]=={"映画":2,"風邪を引く":1}
        prefs.kind.setCurrentIndex(1)
        prefs.search.setText("風邪")
        hover_pref()
        wait(prefs.popup.isVisible)
        assert prefs.popup.checks.translation.isChecked()
        library.tabs.setCurrentItem("examples")
        assert not prefs.popup.isVisible()
        page.set_exclusion("ja","風邪を引く",0)
        wait(library.listing.isVisible)
        manager.remove.click()
        assert not cfg.get(cfg.exclusions)
        assert 'movie' in browser.toPlainText()
        page.set_exclusion('ja','猫',1)
        page.set_exclusion('other','猫',2)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.No):
            manager.reset.click()
        assert cfg.get(cfg.exclusions)['ja']=={'猫':1}
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
            manager.reset.click()
        assert cfg.get(cfg.exclusions)=={'other':{'猫':2}}
finally:
    w.close()
"""
