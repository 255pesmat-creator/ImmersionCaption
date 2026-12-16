"""Exercise the real navigation and caption signals without recording audio."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ImmersionTests(unittest.TestCase):
    def test_shared_session(self):
        # Keep QApplication, global settings and Qt threads out of the unit test runner.
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(
                [sys.executable, "-c", SCENARIO], cwd=Path(__file__).resolve().parents[1],
                env=dict(os.environ, QT_QPA_PLATFORM="offscreen", ALC_DATA_DIR=folder),
                timeout=45, check=True,
            )


SCENARIO = """
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
app = QApplication([])
from app.ui.main_window import MainWindow
with patch('app.ui.main_window.run_async'), patch('app.ui.main_window.warm_up_native_libraries'):
    window = MainWindow()
window.show()
try:
    QTest.qWait(350)
    live, study = window.live, window.immersion
    controller = window.controller
    controller.final.emit('original', 0., 1.)
    for button, page in [(live.open_immersion, study), (study.back, live), (live.open_immersion, study)]:
        button.click()
        QTest.qWait(400)
        assert window.stackedWidget.currentWidget() is page
        assert live.controls.parentWidget() is page and live.controls.isVisible() == (page is live)
        assert live.status.parentWidget() is page and live.status.isVisible()
        assert controller is window.controller
    assert study.display.mixed.finals[-1] == 'original'
    with patch('app.ui.immersion_page.available_outputs', return_value=['Headphones']), patch('app.audio.monitor.OutputLease') as guard:
        study.buffer.click()
        assert not study.route().auto_route
        study.sync.click()
        assert study.route().synchronized and study.route().delay_ms == 9000
        assert not study.delay.isEnabled()
        study.sync.click()
        assert study.delay.isEnabled() and study.route().delay_ms == 2000
        study.auto_route.click()
        assert study.route().auto_route
        assert not guard.called
        study.auto_route.click()
        study.buffer.click()
        assert study.route() is None
    study.freeze.click()
    controller.partial.emit('next', '')
    assert live.captions.partial == 'next' and not study.display.mixed.partial
    controller.final.emit('second', 1., 2.)
    assert study.display.mixed.finals[-1] == 'original'
    study.freeze.click()
    assert list(study.display.mixed.finals) == ['original', 'second']
    study.freeze.click()
    live.captions.clear()
    assert not study.freeze.isChecked() and not study.display.mixed.finals
    from app.immersion.packs.ja.japanese import Token
    from types import SimpleNamespace
    token = Token(0, 2, '映画', '映画', '', '名詞', '普通名詞', False)
    study.activate(True, True)
    study.original.setChecked(True)
    study.english.setChecked(True)
    study.slider.setValue(100)
    with patch('app.ui.immersion_page.analyze', return_value=[(token, ['movie; film'])]):
        controller.final.emit('映画です。', 2., 3.)
        backend = SimpleNamespace(transcribe=lambda *args: SimpleNamespace(text='A film.'))
        controller.worker.studyAudio.emit(backend, None, 'ja', '映画です。')
        for _ in range(100):
            QTest.qWait(20)
            if not study.busy and not study.pending:
                break
    assert list(study.display.original.finals) == ['映画です。']
    assert list(study.display.mixed.finals) == ['filmです。']
    assert list(study.display.english.finals) == ['A film.']
    assert [label for label, _ in study.overlay.rows] == ['Original', 'Immersion', 'English']
    calls = []
    with patch('app.ui.immersion_page.run_async', side_effect=lambda fn, done, *args: calls.append(done)):
        controller.partial.emit('駅に', '')
        controller.partial.emit('映画を', '')
        assert len(calls) == 1
        calls.pop(0)([])
        assert len(calls) == 1
        calls.pop(0)([(token, ['movie; film'])])
        assert study.display.mixed.partial == 'movieを'
        assert study.overlay.mixed.partial.spans == ((0, 5),)
        assert study.display.original.partial == '映画を'
        assert not study.display.english.partial
        assert study.offset == 1
        controller.partial.emit('映画を見た', '映画')
        assert study.display.mixed.partial == 'movieを見た'
        study.slider.setValue(0)
        assert study.overlay.mixed.partial == '映画を見た'
        study.slider.setValue(100)
        calls.pop(0)([(token, ['movie; film'])])
        study.original.click()
        assert [label for label, _ in study.display.rows] == ['Immersion', 'English']
    controller.partial.emit('', '')
    assert window.overlay.model is study.overlay
    assert list(live.captions.finals) == ['映画です。']
    from app.asr.streaming import CaptionEvent
    from app.audio.monitor import DelayLine
    clock = DelayLine(2000)
    event = CaptionEvent('final', text='test', language='ja', end=1.)
    with patch('app.ui.immersion_page.run_async', side_effect=lambda fn, done, *args: done('translated')):
        controller._schedule(clock, 1., event, backend)
        assert 'translated' not in study.display.english.finals
        clock.playhead = 49
        controller._present()
        assert live.captions.finals[-1] != 'test'
        clock.playhead = 50
        controller._present()
        assert live.captions.finals[-1] == 'test'
        assert study.display.english.finals[-1] == 'translated'
    sync = DelayLine(9000, True)
    event = CaptionEvent('final', text='同期', language='ja', start=0., end=6.)
    controller._schedule(sync, -.3, event, {'text': 'sync', 'entries': []})
    assert live.captions.finals[-1] != '同期'
    controller.worker.playbackStarted.emit(sync)
    sync.written = 225
    strip = study.playback
    strip.refresh()
    assert strip.timer.isActive() and strip.bar.value() == 500
    assert "4.5 s" in strip.delay.text()
    study.workspace.meter.click()
    assert not strip.timer.isActive() and not study.workspace.snapshot()["timeline"]
    study.workspace.meter.click()
    sync.paused = True
    sync.written = 450
    controller._present()
    assert live.captions.finals[-1] != '同期'
    sync.paused = False
    controller.timelineChanged.emit(None)
    assert strip.isHidden() and not strip.timer.isActive()
    sync.written = 435
    controller._present()
    assert live.captions.finals[-1] == '同期'
    assert live.captions.spans[live.captions.final_count] == (0., 6.)
    assert study.display.english.finals[-1] == 'sync'
    study.freeze.click()
    controller.partial.emit('new text', '')
    assert study.overlay.mixed.partial == 'new text' and not study.display.mixed.partial
    live.captions.clear()
    calls.clear()
    with patch('app.ui.immersion_page.run_async', side_effect=lambda fn, done, *args: calls.append(done)):
        study.slider.setValue(25)
        controller.final.emit('映画です。', 0., 1.)
        controller.final.emit('映画です。', 1., 2.)
        calls[1]([(token, ['movie'])])
        assert study.offset == 0
        calls[0]([(token, ['movie'])])
        assert study.offset == 2
        assert list(study.display.mixed.finals) == ['movieです。', '映画です。']
        controller.final.emit('映画です。', 2., 3.)
        live.captions.clear()
        calls[2]([(token, ['movie'])])
        assert not study.selections and not study.words and study.offset == 0
    study.back.click()
    QTest.qWait(400)
    assert window.overlay.model is live.captions
finally:
    window.close()
"""
