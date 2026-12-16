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
    if sys.argv[1]=='first':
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
        QTest.mouseClick(checks.translation, Qt.LeftButton)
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
