"""Exercise real QDockWidgets and restart with an isolated per-user profile."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class WorkspaceTests(unittest.TestCase):
    def test_layout_and_restore(self):
        with tempfile.TemporaryDirectory() as folder:
            for phase in ("first", "restart"):
                subprocess.run([sys.executable, "-c", SCENARIO, phase],
                               cwd=Path(__file__).resolve().parents[1], timeout=45, check=True,
                               env=dict(os.environ, QT_QPA_PLATFORM="offscreen", ALC_DATA_DIR=folder))


SCENARIO = """
import sys
from unittest.mock import patch
from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
app = QApplication([])
from app.config import cfg
from app.ui.main_window import MainWindow
from app.immersion.packs.ja.japanese import Token
cfg.set(cfg.setupDone, True)
cfg.set(cfg.language, 'ja')
with patch('app.ui.main_window.run_async'), patch('app.ui.main_window.warm_up_native_libraries'):
    w = MainWindow()
w.show()
QTest.qWait(450)
try:
    page = w.immersion
    ws = page.workspace
    p = ws.panels
    if sys.argv[1] == 'first':
        w.live.open_immersion.click()
        QTest.qWait(450)
        assert ws.active and not ws.docks.isWindow()
        assert p['mixed'].isVisible() and not p['summary'].isVisible()
        page.activate(True, True)
        ws.picker.setCurrentIndex(1)
        assert p['summary'].isVisible() and 'PREVIEW' in p['summary'].text.toPlainText()
        assert not ws.docks.isWindow()
        ws.summary.click()
        assert not p['summary'].isVisible()
        page.slider.setValue(100)
        token = Token(0, 1, '駅', '駅', 'エキ', '名詞', '普通名詞', False)
        w.controller.stagePhrase.emit(dict(language='ja', text='Station', entries=[(token, ['station'])]))
        w.controller.final.emit('駅です。', 0., 2.)
        assert 'station' in p['mixed'].text.toPlainText()
        assert 'Station' in p['english'].text.toPlainText()
        p['mixed'].inspect(QUrl('word:0'))
        for _ in range(100):
            QTest.qWait(30)
            if ws.definition:
                break
        assert 'えき' in p['dictionary'].text.toPlainText() and 'エキ' in p['dictionary'].text.toPlainText()
        assert p['dictionary'].isVisible() and '駅' in p['dictionary'].text.toPlainText()
        from app.ui.workspace import definition_html
        checks = w.settings_page.reading_checks
        assert [c.isChecked() for c in checks.values()] == [True, True, False]
        for mask in range(8):
            for bit, check in enumerate(checks.values()):
                check.setChecked(bool(mask & (1 << bit)))
            for value in (p['dictionary'].text.toPlainText(), definition_html(ws.definition, 14, ws.dim, True)):
                for bit, form in enumerate(('えき','エキ','eki')):
                    assert (form in value) == bool(mask & (1 << bit)), (value, mask)
                assert all(label not in value for label in ('Hiragana', 'Katakana', 'Rōmaji'))
        checks['ja.Katakana'].click()
        callbacks = []
        with patch('app.ui.workspace.run_async', side_effect=lambda fn, done, *args: callbacks.append(done)):
            p['mixed'].inspect(QUrl('word:0'))
            ws.apply('Study')
            p['mixed'].lookup(('駅です。', 1, None))
            from app.immersion.languages import MODULES
            callbacks[-1](MODULES['ja'].lookup('駅です。', 1))
            callbacks[0](MODULES['ja'].lookup('駅です。', 0))
            assert ws.definition.word == 'です'
        assert p['original'].isVisible() and p['history'].isVisible()
        page.slider.setValue(0)
        for key, index, word in [('original',0,'駅'), ('mixed',1,'です'), ('history',0,'駅')]:
            browser = p[key].text
            QTest.qWait(60)
            cursor = browser.textCursor()
            cursor.setPosition(index)
            point = browser.cursorRect(cursor).center()
            point.setX(point.x()+3)
            assert browser.target_at(point)[1] == index, (key, point, browser.target_at(point))
            ws.definition = None
            QTest.mouseClick(browser.viewport(), Qt.LeftButton, pos=point)
            for _ in range(100):
                QTest.qWait(20)
                if ws.definition:
                    break
            assert ws.definition and ws.definition.word == word, (key, ws.definition)
        page.freeze.click()
        w.controller.stagePhrase.emit(dict(language='ja', entries=[]))
        w.controller.final.emit('次です。', 2., 3.)
        assert '次' not in p['history'].text.toPlainText()
        page.freeze.click()
        assert '次' in p['history'].text.toPlainText()
        ws.apply('Minimal')
        assert page.compact.isChecked() and page.quick_start.isVisible()
        assert w.live.controls.isHidden() and not page.english.isChecked()
        page.audio_status.click()
        d = w.settings_page
        assert d.isVisible() and d.tabs['Audio'][0].isChecked()
        with patch('app.ui.immersion_page.available_outputs', return_value=['Headphones']):
            page.buffer.setChecked(True)
            page.sync.setChecked(True)
            assert page.routing.isVisible() and page.auto_route.isVisible()
            assert page.audio_status.text().startswith('Synced')
        d.tabs['Transcription'][0].click()
        assert w.live.model_combo.isVisible() and not w.live.lang_combo.isVisible()
        d.tabs['Languages'][0].click()
        assert w.live.lang_combo.isVisible() and not w.live.model_combo.isVisible()
        assert 'Translation' not in d.tabs
        d.accept()
        assert w.live.lang_combo.parentWidget() is w.live.controls
        page.preferences.click()
        assert d.tabs['General'][0].isChecked()
        d.reject()
        page.layout_button.click()
        QTest.qWait(250)
        from qfluentwidgets import RoundMenu
        menu = next(m for m in page.findChildren(RoundMenu) if m.isVisible())
        view = menu.view
        QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=view.visualItemRect(view.item(0)).center())
        QTest.qWait(150)
        assert ws.current == 'Standard' and page.sync.isChecked() and page.buffer.isChecked()
        page.buffer.setChecked(False)
        ws.apply('Minimal')
        p['mixed'].close()
        assert p['mixed'].isVisible()
        ws.apply('Floating')
        assert p['dictionary'].isFloating() and p['summary'].isFloating()
        page.back.click()
        QTest.qWait(400)
        assert not p['summary'].isVisible()
        w.live.open_immersion.click()
        QTest.qWait(400)
        assert p['summary'].isVisible()
        p['summary'].flip()
        assert not p['summary'].isFloating()
        ws.apply('Parallel')
        ws.edit('mixed')
        ws.size_box.setValue(34)
        ws.line_box.setValue(3)
        ws.align.setCurrentIndex(2)
        ws.toggle('dictionary',True)
        p['dictionary'].flip()
        with patch('app.ui.workspace.QInputDialog.getText',return_value=('My desk',True)):
            ws.save_named()
        ws.apply('Standard')
        ws.picker.setCurrentIndex(ws.names.index('My desk'))
        assert ws.style_for('mixed') == [34,3,2]
        assert p['dictionary'].isFloating()
        w.live.captions.clear()
        w.live.lang_combo.setCurrentIndex(w.live._languages.index('es'))
        assert not p['dictionary'].isVisible()
        w.live.lang_combo.setCurrentIndex(w.live._languages.index('ja'))
        QTest.qWait(150)
    assert [c.isChecked() for c in w.settings_page.reading_checks.values()] == [True, False, True]
    assert ws.active and ws.current == 'My desk', ws.current
    assert ws.style_for('mixed') == [34,3,2]
    assert ws.docks.dockWidgetArea(p['english']) == Qt.RightDockWidgetArea
    assert p['dictionary'].isFloating() and p['dictionary'].isVisible()
    assert p['mixed'].isVisible() and p['english'].isVisible()
    assert not w.controller.is_running
finally:
    w.close()
"""
