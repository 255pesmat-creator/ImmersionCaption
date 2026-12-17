"""Run the two summary toggles against a temporary app profile and a fake worker."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

UI = """
from unittest.mock import patch, Mock
from PySide6.QtWidgets import QApplication, QToolTip
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QHelpEvent
from PySide6.QtTest import QTest
app = QApplication([])
from app.ui.main_window import MainWindow
from app.config import cfg
cfg.set(cfg.setupDone,True)
with patch('app.ui.main_window.run_async'), patch('app.ui.main_window.warm_up_native_libraries'):
    w=MainWindow()
w.show()
try:
    w.switchTo(w.immersion)
    QTest.qWait(400)
    service=w.summary_service
    rail=w.immersion.quick
    quick=rail.summary
    live=w.live.words.quick.summary
    ws=w.immersion.workspace
    panel=w.settings_page.summary_panel
    assert quick.isVisible() and not quick.isEnabled() and not live.isEnabled()
    assert 'Settings → Summary → Download engine' in quick.toolTip()
    host=rail.summary_host
    center=host.rect().center()
    app.sendEvent(host,QHelpEvent(QEvent.ToolTip,center,host.mapToGlobal(center)))
    assert 'Download engine' in QToolTip.text(),QToolTip.text()
    QToolTip.hideText()
    assert not service.watch.isActive() and not service.listening and not service.engine
    assert not w.playback_keys.invoke('recap')
    with patch('app.summary.component.installed',return_value=True):
        panel.refresh()
        assert quick.isEnabled() and not quick.isChecked()
        quick.click()
        assert panel.enabled.isChecked() and live.isChecked() and service.listening
        assert 'summary' in ws.enabled and not service.loaded
        w.controller.final.emit('How was the interview?',0.,1.)
        service.engine=Mock(loaded=True)
        with patch('app.ui.summary_service.run_async',side_effect=lambda f,done,*_:done(('Someone asks how the interview went.', 'stop'))):
            w.recap.panel.recap_refresh.click()
            assert 'Someone asks' in w.recap.html() and 'How was' not in w.recap.html()
        w.controller.final.emit('I got the job.',1.,2.)
        ws.toggle('summary',False)
        service.engine=Mock(loaded=True)
        with patch('app.ui.summary_service.run_async',side_effect=lambda f,done,*_:done(('They got the job.', 'stop'))):
            assert w.playback_keys.invoke('recap')
            assert w.recap.popup.isVisible() and 'got the job' in w.recap.popup.text()
            assert 'summary' not in ws.enabled
        with patch('app.ui.summary_service.run_async') as task:
            w.recap.request(True)
            assert not task.called and "got the job" in w.recap.popup.text()
        w.recap.sources()
        assert 'interview' in w.recap.html()
        assert panel.priority.currentText() == 'Balanced'
        assert service.idle.interval()==300000
        panel.idle_time.setCurrentIndex(1)
        assert service.idle.interval()==60000
        panel.priority.setCurrentText('Conservative')
        with patch('app.ui.summary_service.run_async') as task:
            w.controller.captionPressure.emit()
            w.recap.request(True)
            assert service.pending and not service.job and not task.called
            assert 'Queued' in w.recap.popup.text() and not w.recap.timeout.isActive()
            w.controller.final.emit('Another conversation.',2.,3.)
            w.recap.request(True)
            pinned=service.pending
            assert pinned.text.endswith('Another conversation.')
            for i in range(12):
                w.controller.final.emit(f'Later speech {i}',3.+i,4.+i)
            service.slow_until=0.
            service.check()
            assert service.job[1] is pinned and not service.pending
            assert 'Later speech' not in service.job[1].text
            w.controller.captionPressure.emit()
            assert not service.job[0].is_set()
            task.call_args.args[1](('Original selection.', 'stop'))
            assert w.recap.records==pinned.captions and not w.recap.waiting
            w.recap.request(True)
            assert service.pending
            panel.priority.setCurrentText('Responsive')
            assert not service.pending and service.job
            count=task.call_count
            w.recap.request(True)
            assert task.call_count==count and not service.pending
            w.controller.final.emit('Final update.',16.,17.)
            w.recap.request(True)
            assert service.pending.text.endswith('Final update.')
            task.call_args.args[1](('Outdated result.', 'stop'))
            assert service.job and 'Outdated result' not in w.recap.html()
            task.call_args.args[1](('Updated result.', 'stop'))
            assert w.recap.text=='Updated result.'
            w.controller.final.emit('Extra context.',17.,18.)
            w.recap.request(True)
            task.call_args.args[1](("Someone arrived at 999.", "stop"))
            assert service.job and "Extra context" not in service.job[1].text
            task.call_args.args[1](("Earlier speech was discussed.", "stop"))
            assert w.recap.label=="Earlier recap" and w.recap.text=="Earlier speech was discussed."
            w.recap.request(True)
            task.call_args.args[1](None)
            assert w.recap.label=="Earlier recap" and w.recap.text=="Earlier speech was discussed."
            panel.priority.setCurrentText('Conservative')
            w.recap.request(True)
            assert service.pending
            service.deadline=0
            service.check()
            assert not service.pending and service.job
            task.call_args.args[1](("Fresh recap.", "stop"))
            w.controller.final.emit("Another phrase.",18.,19.)
            w.recap.request(True)
            assert service.pending
            w.captions.clear()
            assert not service.pending and not w.recap.waiting
            panel.priority.setCurrentText('Balanced')
            w.controller.final.emit('New session.',0.,2.)
            w.controller.captionPressure.emit()
        worker=service.engine
        with patch('app.ui.summary_service.run_async') as task:
            w.recap.request(True)
            token=service.job[0]
            quick.click()
            assert token.is_set() and not service.listening
            worker.stop.assert_called()
            assert not service.engine and not service.watch.isActive() and not service.idle.isActive()
            assert not w.recap.timeout.isActive() and not w.recap.popup.isVisible()
            task.call_args.args[1](('stale','stop'))
            assert not w.recap.text and not w.recap.records and not service.job
        assert not panel.enabled.isChecked() and not live.isChecked()
        panel.enabled.click()
        assert quick.isChecked() and live.isChecked()
        live.click()
        assert not quick.isChecked() and not panel.enabled.isChecked()
    panel.refresh()
    assert not quick.isEnabled() and not live.isEnabled()
finally:
    w.close()
"""

class RecapTests(unittest.TestCase):
    def test_optional_engine_and_shared_toggle(self):
        with tempfile.TemporaryDirectory() as root:
            subprocess.run([sys.executable, '-c', UI], check=True, timeout=45,
                           cwd=Path(__file__).resolve().parents[1],
                           env=dict(os.environ, ALC_DATA_DIR=root, QT_QPA_PLATFORM='offscreen'))

