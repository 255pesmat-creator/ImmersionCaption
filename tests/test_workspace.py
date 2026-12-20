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
        assert w.live.selected_model_id() == 'whisper-base'
        settings = w.settings_page
        large = 'whisper-large-v3'
        combo = settings.default_model_card.combo
        from app.config import NO_MODEL
        card = settings.default_model_card
        hw = settings.hardware_card
        with patch.object(w, "_gpu_to_offer", return_value="Test GPU"), patch.object(hw.gpu,"start_download") as start_gpu:
            hw.refresh()
            assert not hw.button.isHidden()
            hw.button.click()
            start_gpu.assert_called_once()
        with patch.object(w,"_gpu_to_offer",return_value=None), patch.object(hw.gpu,"usable",True):
            hw.refresh()
            assert hw.button.isHidden()
        starting = cfg.get(cfg.defaultModel)
        assert combo.findData("whisper-large-v3-turbo") >= 0
        with patch("app.ui.model_settings.is_downloaded", return_value=False), patch.object(w.models_page,"start_download") as transfer:
            combo.setCurrentIndex(combo.findData(large))
            assert card.candidate==large and cfg.get(cfg.defaultModel)==starting
            card.action.click()
            assert transfer.call_args.args[0].id==large
            w.models_page.downloadFinished.emit(large,False)
            assert cfg.get(cfg.defaultModel)==starting and not card.pending
            combo.setCurrentIndex(combo.findData(large))
            card.action.click()
        with patch("app.ui.model_settings.is_downloaded", return_value=True):
            w.models_page.downloadFinished.emit(large,True)
        assert cfg.get(cfg.defaultModel)==large
        assert cfg.get(cfg.liveDefault)=="whisper-base"
        assert not cfg.get(cfg.automaticModel)
        assert w.live.selected_model_id() == 'whisper-base'
        with patch('app.ui.main_window.is_downloaded', return_value=True), patch.object(w.controller,'load_model') as load:
            w.start_captioning()
            assert load.call_args.args[0] == 'whisper-base'
            w._auto_start = False
            w.controller.model_id = None
        w.live.open_immersion.click()
        QTest.qWait(450)
        assert ws.active and not ws.docks.isWindow()
        assert w.live.selected_model_id() == large
        with patch('app.ui.main_window.is_downloaded',return_value=True), patch.object(w.controller,'load_model') as load:
            w.start_captioning()
            assert load.call_args.args[0] == large
            w._auto_start = False
            w.controller.model_id = None
        from app.config import NO_MODEL
        cfg.set(cfg.defaultModel, NO_MODEL)
        assert cfg.get(cfg.liveDefault) == 'whisper-base'
        from app.ui.shortcuts import bindings
        from PySide6.QtGui import QKeySequence
        from app.audio.monitor import DelayLine
        keys = w.settings_page.shortcut_settings
        assert bindings()["play"] == "Space"
        keys.editors["play"].setKeySequence(QKeySequence("K"))
        keys.commit("play")
        keys.editors["mute"].setKeySequence(QKeySequence("K"))
        keys.commit("mute")
        assert bindings()["mute"] == "M"
        keys.clear("video")
        assert not bindings()["video"]
        line = DelayLine(0)
        line.push(b"start")
        line.pull()
        w.controller.timelineChanged.emit(line)
        page.slider.setFocus()
        QTest.qWait(100)
        QTest.keyClick(page.slider, Qt.Key_K)
        assert list(line.commands)==[("pause",0)]
        line.pull()
        assert line.paused
        w.settings_page.present("Shortcuts")
        QTest.qWait(100)
        QTest.keyClick(keys.editors["back"], Qt.Key_K)
        assert not line.commands
        w.settings_page.reject()
        w.controller.timelineChanged.emit(None)
        w.showMinimized()
        QTest.qWait(100)
        assert w.isVisible() and w.isMinimized()
        w.showNormal()
        QTest.qWait(100)
        assert not any(p[k].isVisible() for k in ('video','transport','timeline'))
        ws.toggle('transport', False)
        ws.jump.setCurrentIndex(2)
        ws.crop.setChecked(True)
        custom = ws.snapshot()
        ws.apply('Video')
        assert ws.enabled == {'mixed'} and ws.style_for('mixed') == [24, 0, 1]
        assert not page.hint.isVisible()
        assert ws.media_keys == {'video'}
        from pathlib import Path
        from app.ui.media_player import LocalPlayer
        page.media = LocalPlayer(page)
        ws.attach_player(page.media)
        page.media.path = Path('sample.mp4')
        page.media.controls()
        starts = []
        page.media.startRequested.connect(lambda: starts.append(True))
        assert page.media.play.isEnabled() and page.media.play.accessibleName() == "Play"
        page.media.play.click()
        assert len(starts) == 1
        with patch.object(page.media.player, 'hasVideo', return_value=True):
            page.supported = True
            from PySide6.QtCore import QPoint
            slider = page.media.slider
            slider.setEnabled(True)
            slider.resize(600,26)
            slider.setRange(0,100000)
            with patch.object(page.media,'seek') as seek:
                QTest.mouseClick(slider,Qt.LeftButton,Qt.NoModifier,slider.rect().center())
                assert seek.call_count == 1 and abs(seek.call_args.args[0]-50000)<1800, seek.call_args_list
                seek.reset_mock()
                QTest.mousePress(slider,Qt.LeftButton,Qt.NoModifier,QPoint(slider.width()//4,8))
                QTest.mouseRelease(slider,Qt.LeftButton,Qt.NoModifier,QPoint(3*slider.width()//4,8))
                assert seek.call_count == 1 and 65000<seek.call_args.args[0]<85000, seek.call_args_list
            ws.apply("Movie mode")
            QTest.qWait(100)
            assert ws.movie.isFullScreen() and page.media.video.window() == ws.movie
            page.media.play.click()
            assert len(starts) == 2
            w.controller.stagePhrase.emit(dict(language='ja',text='Film',entries=[]))
            w.controller.final.emit('映画',0.,1.)
            assert ws.movie.caption.text.toPlainText() and ws.movie.caption.isVisible()
            movie = ws.movie
            with patch.object(w.playback_keys, 'invoke') as invoke:
                movie.hide_pointer(True)
                assert page.media.video.cursor().shape() == Qt.BlankCursor
                QTest.mouseClick(page.media.video, Qt.LeftButton)
                QTest.qWait(app.doubleClickInterval()+80)
                invoke.assert_called_once_with("play")
                assert not movie.pointer_hidden
                QTest.mouseClick(movie.caption.text.viewport(), Qt.RightButton)
                invoke.assert_called_once_with("play")
            movie.activateWindow()
            movie.setFocus()
            QTest.qWait(50)
            before = movie.caption.text.toPlainText()
            for index in (1, 0):
                movie.select(index)
                previous = movie.caption.text.toPlainText()
                for target in (movie.caption.text.viewport(), page.media.video, movie.windowHandle()):
                    from PySide6.QtGui import QKeyEvent
                    from PySide6.QtCore import QEvent
                    app.sendEvent(target, QKeyEvent(QEvent.KeyPress, Qt.Key_T, Qt.NoModifier))
                    assert movie.caption.text.toPlainText() == "Film" and not movie.caption.text.lines
                    app.sendEvent(movie, QKeyEvent(QEvent.KeyRelease, Qt.Key_T, Qt.NoModifier))
                    assert movie.caption.text.toPlainText() == previous and movie.caption.text.lines
            QTest.keyPress(movie, Qt.Key_T)
            assert movie.caption.text.toPlainText() == "Film" and page.reveal
            QTest.keyRelease(movie, Qt.Key_T)
            assert movie.caption.text.toPlainText() == before and not page.reveal
            cfg.set(cfg.translationKeyMode, "toggle")
            QTest.keyClick(movie, Qt.Key_T)
            assert movie.caption.text.toPlainText() == "Film" and page.reveal
            QTest.keyClick(movie, Qt.Key_T)
            assert movie.caption.text.toPlainText() == before and not page.reveal
            cfg.set(cfg.translationKeyMode, "hold")
            QTest.keyClick(movie, Qt.Key_Plus, Qt.ShiftModifier)
            assert cfg.get(cfg.movieSize) == 110, (app.focusWidget(), app.activeWindow(), w.playback_keys.actions, page.active, app.activePopupWidget())
            QTest.keyClick(movie, Qt.Key_Minus, Qt.KeypadModifier)
            assert cfg.get(cfg.movieSize) == 100
            movie.buttons[1].click()
            from PySide6.QtWidgets import QSpinBox, QFontComboBox
            movie.editor.findChild(QSpinBox).setValue(130)
            assert cfg.get(cfg.movieSize) == 130
            font = movie.editor.findChild(QFontComboBox)
            from PySide6.QtGui import QFont
            font.currentFontChanged.emit(QFont("Yu Gothic"))
            assert cfg.get(cfg.movieFont) == "Yu Gothic"
            movie.editor.accept()
            movie.activateWindow()
            QTest.qWait(50)
            ws.movie.cycle()
            # Furigana can finish asynchronously. Copy resolves Qt ruby objects
            # to the displayed base characters even when toPlainText cannot.
            browser = movie.caption.text
            browser.selectAll()
            assert browser.createMimeDataFromSelection().text() == '映画'
            ws.movie.cycle()
            assert ws.movie.caption.text.toPlainText() == 'Film', ws.movie.caption.text.toPlainText()
            page.media.player.positionChanged.emit(2999)
            assert ws.movie.caption.isVisible()
            page.media.player.positionChanged.emit(3000)
            assert not ws.movie.caption.isVisible()
            with patch.object(page.media.player, 'position', return_value=3500):
                ws.movie.cycle()
                assert movie.key is None and not movie.caption.isVisible()
                ws.draw()
                assert not movie.caption.isVisible()
                ws.movie.cycle()
                assert not ws.movie.caption.isVisible()
                w.controller.stagePhrase.emit(dict(language='ja', entries=[], timings=((3.5,4.,0,1),)))
                w.controller.final.emit('次',3.5,5.)
                assert ws.movie.caption.isVisible()
                page.media.player.positionChanged.emit(6000)
                assert not ws.movie.caption.isVisible()
            # The offscreen platform can leave focus on the dismissed font editor.
            QApplication.setActiveWindow(ws.movie)
            ws.movie.setFocus()
            QTest.keyClick(ws.movie,Qt.Key_Escape)
            for _ in range(50):
                if ws.movie is None:
                    break
                QTest.qWait(10)
            QTest.qWait(50)
            assert ws.movie is None and not page.english.isChecked()
            w.captions.clear()
            assert ws.movie is None and p["video"].isAncestorOf(page.media.video)
            ws.apply("Video")
            ws.reconcile()
            QTest.qWait(100)
            assert ws.hover_controls.poll.isActive() and p['transport'].isHidden()
            assert ws.hover_controls.isAncestorOf(page.media.volume)
            bar = ws.hover_controls
            for _ in range(2):
                bar.show()
                QTest.mouseClick(bar.fullscreen, Qt.LeftButton)
                QTest.qWait(50)
                assert ws.movie and ws.movie.bar.poll.isActive() and not bar.poll.isActive()
                w.recap.show("Quick recap", "Test")
                assert w.recap.popup.parentWidget() is ws.movie and w.recap.popup.isVisible()
                with patch.object(w.playback_keys, "invoke") as toggle:
                    QTest.mouseClick(page.media.video, Qt.LeftButton)
                    QTest.mouseDClick(page.media.video, Qt.LeftButton)
                    QTest.qWait(app.doubleClickInterval()+80)
                    assert ws.movie is None
                    toggle.assert_not_called()
                assert w.recap.popup is None and bar.poll.isActive()
                assert bar.isAncestorOf(page.media.volume)
            bar.show()
            assert bar.isVisible()
            ws.popup.show()
            assert not bar.isVisible() and not page.media.volume.isVisible()
            bar.track()
            assert not bar.isVisible() and ws.popup.isVisible()
            ws.popup.dismiss()
            ws.toggle('transport', True)
            QTest.qWait(100)
            assert not ws.hover_controls.poll.isActive() and p['transport'].isVisible()
            assert p['transport'].isAncestorOf(page.media.volume)
            assert p['transport'].minimumSizeHint().height() <= 34
            assert ws.docks.dockWidgetArea(p['transport']) == ws.docks.dockWidgetArea(p['mixed'])
            ws.apply('Video', ws.snapshot())
            assert 'transport' in ws.media_keys
            ws.toggle('transport', False)
            ws.apply('Minimal')
            QTest.qWait(100)
            video, mixed, controls = [p[k] for k in ('video', 'mixed', 'transport')]
            assert video.isHidden() and controls.isVisible()
            ws.toggle('video', True)
            QTest.qWait(120)
            assert video.isVisible() and video.geometry().bottom() < mixed.y()
            assert mixed.geometry().bottom() < controls.y()
            assert not ws.hover_controls.poll.isActive()
            ws.apply('Minimal', ws.snapshot())
            assert 'video' in ws.media_keys
            w.resize(910, 735)
            QTest.qWait(150)
            from PySide6.QtCore import QPoint
            def drag(panel, distance):
                start = panel.geometry().bottomLeft() + QPoint(60, 4)
                end = start + QPoint(0, distance)
                QTest.mousePress(ws.docks, Qt.LeftButton, Qt.NoModifier, start)
                QTest.mouseMove(ws.docks, end, 50)
                QTest.mouseRelease(ws.docks, Qt.LeftButton, Qt.NoModifier, end)
                QTest.qWait(100)
            video_height = video.height()
            drag(mixed, -40)
            assert video.height() == video_height
            controls_height = controls.height()
            drag(video, 300)
            assert controls.height() == controls_height and video.height() > video_height
            video_height = video.height()
            drag(mixed, 300)
            assert controls.height() <= 34 and video.height() == video_height
            ws.apply('Standard')
            old = ws.snapshot()
            old.pop('stackedMedia')
            ws.apply('Minimal', old)
            assert 'video' not in ws.media_keys
            ws.toggle('video', True)
            assert ws.docks.dockWidgetArea(video) == ws.docks.dockWidgetArea(controls)
            ws.apply('Video')
        ws.reconcile()
        assert p['transport'].isVisible() and not ws.hover_controls.poll.isActive()
        page.media.path = None
        ws.apply('Standard')
        assert 'transport' in ws.media_keys
        ws.apply('Standard', custom)
        assert 'transport' not in ws.media_keys and ws.jump.currentIndex()==2 and ws.crop.isChecked()
        ws.apply('Standard')
        assert p['mixed'].isVisible() and not p['summary'].isVisible()
        page.activate(True, True)
        ws.picker.setCurrentIndex(1)
        assert p['summary'].isVisible() and 'Settings → Summary → Download engine' in p['summary'].text.toPlainText()
        assert not p['summary'].recap_refresh.isEnabled()
        assert not ws.docks.isWindow()
        ws.summary.click()
        assert not p['summary'].isVisible()
        page.slider.setValue(100)
        token = Token(0, 1, '駅', '駅', 'エキ', '名詞', '普通名詞', False)
        w.controller.stagePhrase.emit(dict(language='ja', text='Station', timings=((0., .8, 0, 1), (1., 2., 1, 3)), entries=[(token, ['station'])]))
        w.controller.final.emit('駅です。', 0., 2.)
        assert 'station' in p['mixed'].text.toPlainText()
        assert 'Station' in p['english'].text.toPlainText()
        from types import SimpleNamespace
        clock = SimpleNamespace(caption_position=.3)
        with patch.object(page.playback, 'timeline', clock):
            ws.follow_speech()
            browser = p['mixed'].text
            assert browser.spoken[0].cursor.selectedText() == 'station'
            clock.caption_position = .9
            ws.follow_speech()
            assert not browser.spoken
            clock.caption_position = 1.2
            ws.follow_speech()
            assert browser.spoken[0].cursor.selectedText() == 'です'
            cfg.set(cfg.spokenHighlight, False)
            assert not browser.spoken and not ws.word_clock.isActive()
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
        assert d.live_model_card.isVisible() and d.default_model_card.isVisible() and not w.live.lang_combo.isVisible()
        d.tabs['Languages'][0].click()
        assert w.live.lang_combo.isVisible() and not d.default_model_card.isVisible()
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
    else:
        from app.ui.shortcuts import bindings
        assert bindings()["play"]=="K" and not bindings()["video"]
        w.settings_page.shortcut_settings.reset()
        assert bindings()["play"]=="Space" and bindings()["video"]=="F"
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
