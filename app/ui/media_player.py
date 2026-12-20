"""Local files only. Silent audio read-ahead and synchronized A/V playback."""
from pathlib import Path

import numpy as np
from PySide6.QtCore import QLocale, QTimer, QSize, Qt, QUrl, Signal
from PySide6.QtMultimedia import QAudioBufferOutput, QAudioFormat, QAudioOutput, QMediaPlayer, QVideoSink, QMediaMetaData
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QSizePolicy, QSlider, QToolButton, QStyle, QStyleOptionSlider
from qfluentwidgets import FluentIcon, CaptionLabel, ProgressBar, TransparentToolButton

from ..audio.media import MediaSource
from ..config import cfg, native
from ..core.subtitles import Tracks, read, sidecar
from .playback import timestamp


class SeekSlider(QSlider):
    """Click the groove to scrub from that point. Commit once on release."""
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            opt = QStyleOptionSlider()
            self.initStyleOption(opt)
            handle = self.style().subControlRect(QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, self)
            if not handle.contains(event.position().toPoint()):
                self.scrub(event)
                return
        super().mousePressEvent(event)

    def scrub(self, event):
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        rect = lambda part: self.style().subControlRect(QStyle.CC_Slider, opt, part, self)
        groove = rect(QStyle.SC_SliderGroove)
        width = rect(QStyle.SC_SliderHandle).width()
        pos = round(event.position().x() - groove.left() - width / 2)
        self.scrubbing = True
        self.setSliderDown(True)
        self.setSliderPosition(QStyle.sliderValueFromPosition(
            self.minimum(), self.maximum(), pos, max(1, groove.width()-width), opt.upsideDown))
        event.accept()

    scrubbing = False

    def mouseMoveEvent(self, event):
        if self.scrubbing:
            self.scrub(event)
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.scrubbing and event.button() == Qt.LeftButton:
            self.scrub(event)
            self.scrubbing = False
            self.setSliderDown(False)
        else:
            super().mouseReleaseEvent(event)


class Transport(QWidget):
    """Reclaim label space before shrinking interactive targets."""
    def __init__(self, player):
        super().__init__(player)
        self.media = player
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(210)
        self.show_percent = True

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.adapt()

    def adapt(self):
        m = self.media
        width = self.width()
        m.clock.setVisible(width >= 420)
        m.percent.setVisible(self.show_percent and width >= 500)
        m.notice.setVisible(width >= 310 and self.height() >= 54)
        m.volume.setMaximumWidth(110 if width >= 500 else 65 if width >= 300 else 38)
        for button, sign in ((m.back, "−"), (m.next, "+")):
            button.setText(f"{sign}{m.jump}" + (" s" if width >= 350 else ""))
            button.setFixedWidth(46 if width >= 350 else 34)
        self.controls.setSpacing(6 if width >= 440 else 2)


class LocalPlayer(QWidget):
    failed = Signal(str)
    videoChanged = Signal(bool)
    seeked = Signal()
    startRequested = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.source = None
        self.path = None
        self.pending_position = 0
        self.external = ""
        self.external_translation = ""
        self.tracks = None
        self.translation_reader = None
        self.start_when_loaded = False
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.reader = None
        self.wanted = False
        self.tick = QTimer(self)
        self.tick.setInterval(35)
        self.tick.timeout.connect(self.pump)
        self.target = 9
        self.video = QVideoWidget(self)
        self.video.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.video.setMinimumSize(236, 90)
        self.player.setVideoOutput(self.video)
        self.transport = Transport(self)
        self.sound = QWidget(self)
        self.jump = 10
        layout = QVBoxLayout(self.transport)
        layout.setContentsMargins(4, 1, 4, 2)
        layout.setSpacing(1)
        row = self.transport.controls = QHBoxLayout()
        layout.addLayout(row)
        self.preparing = QWidget(self.transport)
        progress = QHBoxLayout(self.preparing)
        progress.setContentsMargins(0, 0, 0, 0)
        self.notice = CaptionLabel(self.preparing)
        self.fill = ProgressBar(self.preparing)
        self.fill.setRange(0, 100)
        self.fill.setFixedHeight(3)
        self.fill.setAccessibleName("Preparing captions")
        progress.addWidget(self.notice)
        progress.addWidget(self.fill, 1)
        layout.addWidget(self.preparing)
        self.preparing.hide()
        self.back = QToolButton(self)
        self.next = QToolButton(self)
        for button in (self.back, self.next):
            button.setAutoRaise(True)
            button.setFixedHeight(26)
        self.play = TransparentToolButton(FluentIcon.PLAY_SOLID, self)
        self.play.setIconSize(QSize(14, 14))
        self.play.setFixedSize(26, 26)
        self.slider = SeekSlider(Qt.Horizontal, self)
        self.slider.setAccessibleName("Media position")
        self.slider.setMinimumWidth(32)
        self.clock = CaptionLabel(self)
        self.volume = QSlider(Qt.Horizontal, self)
        self.volume.setAccessibleName("Media volume")
        self.volume.setRange(0, 100)
        self.mute = TransparentToolButton(FluentIcon.VOLUME, self.sound)
        self.mute.setFixedSize(26, 26)
        self.mute.setIconSize(QSize(16, 16))
        self.mute.clicked.connect(lambda: self.audio.setMuted(not self.audio.isMuted()))
        self.audio.mutedChanged.connect(self.update_mute)
        self.update_mute(False)
        self.percent = CaptionLabel(self.sound)
        self.volume.setValue(cfg.get(cfg.mediaVolume))
        self.volume.valueChanged.connect(self.set_volume)
        self.save_volume = QTimer(self)
        self.save_volume.setSingleShot(True)
        self.save_volume.timeout.connect(cfg.save)
        self.volume.valueChanged.connect(lambda _: self.save_volume.start(300))
        self.set_volume(self.volume.value())
        sound = QHBoxLayout(self.sound)
        sound.setContentsMargins(0, 0, 0, 0)
        sound.setSpacing(2)
        self.volume.setMaximumWidth(110)
        self.volume.setMinimumWidth(30)
        sound.addWidget(self.mute)
        sound.addWidget(self.volume, 1)
        sound.addWidget(self.percent)
        for item in (self.back, self.play, self.next, self.slider, self.clock, self.sound):
            row.addWidget(item, int(item is self.slider))
        self.back.clicked.connect(lambda: self.seek(self.player.position() - self.jump * 1000))
        self.next.clicked.connect(lambda: self.seek(self.player.position() + self.jump * 1000))
        self.play.clicked.connect(self.toggle)
        self.slider.sliderReleased.connect(lambda: self.seek(self.slider.value()))
        self.slider.actionTriggered.connect(self.slider_action)
        self.slider.sliderMoved.connect(self.time_label)
        self.player.positionChanged.connect(self.position)
        self.player.durationChanged.connect(self.duration)
        self.player.playbackStateChanged.connect(self.controls)
        self.player.seekableChanged.connect(self.controls)
        self.player.hasVideoChanged.connect(self.videoChanged)
        self.player.mediaStatusChanged.connect(self.status)
        self.player.errorOccurred.connect(lambda _, reason: self.failed.emit(reason or "Cannot decode this file."))
        self.hide()

    def slider_action(self, action):
        if not self.slider.isSliderDown() and self.slider.sliderPosition() != self.player.position():
            self.seek(self.slider.sliderPosition())

    def load(self, path, position=0, external="", external_translation=""):
        self.path = Path(path).absolute()
        self.external = external
        self.external_translation = external_translation
        self.pending_position = position
        self.start_when_loaded = False
        self.tracks = None
        self.transport.setToolTip(str(self.path))
        self.duration(0)
        self.player.setSource(QUrl.fromLocalFile(str(self.path)))
        self.controls()

    def set_volume(self, value):
        self.audio.setVolume(value / 100)
        self.percent.setText(f"{value}%")
        self.volume.setToolTip(f"Volume {value}%")
        cfg.set(cfg.mediaVolume, value, save=False)

    def update_mute(self, muted):
        self.mute.setIcon(FluentIcon.MUTE if muted else FluentIcon.VOLUME)
        self.mute.setAccessibleName("Unmute" if muted else "Mute")
        self.mute.setToolTip(self.mute.accessibleName())

    def customize(self, fit, jump, percent):
        self.video.setAspectRatioMode(Qt.KeepAspectRatioByExpanding if fit else Qt.KeepAspectRatio)
        self.jump = jump
        for button, direction in ((self.back, "Back"), (self.next, "Forward")):
            button.setAccessibleName(f"{direction} {jump} seconds")
            button.setToolTip(button.accessibleName())
        self.transport.show_percent = percent
        self.transport.adapt()

    def choose_tracks(self, language):
        from ..immersion.languages import MODULES
        mode = cfg.get(cfg.captionSource)
        output = cfg.get(cfg.translationSource)
        self.tracks = None
        language = language if language and language != "auto" else ""
        metadata = self.player.subtitleTracks()
        languages = [QLocale.languageToCode(m.value(QMediaMetaData.Language))
                     if isinstance(m.value(QMediaMetaData.Language), QLocale.Language) else ""
                     for m in metadata]

        def tagged(code):
            if not code:
                return ()
            lang = QLocale(code).language()
            return sidecar(self.path, [code, QLocale.languageToCode(lang, QLocale.ISO639Part2T),
                                       QLocale.languageToString(lang)])

        def embedded(code):
            def rank(i):
                title = str(metadata[i].value(QMediaMetaData.Title) or "").lower()
                return any(word in title for word in ("forced", "signs", "commentary", "songs"))
            return min((i for i, lang in enumerate(languages) if lang == code and code),
                       key=rank, default=-1)

        source = translated = ()
        original = target = -1
        plain = sidecar(self.path, (), plain=True) if {mode, output} & {"auto", "external"} else ()
        sample = " ".join(c.text for c in plain[:40])
        native_text = bool(sample and getattr(native.provider, "matches_subtitles", lambda _: False)(sample))
        if mode in ("auto", "external"):
            if self.external:
                source = read(self.external)
            else:
                if not language:
                    choices = [(key, cues) for key in MODULES if key != native.code and (cues := tagged(key))]
                    if len(choices) == 1:
                        language, source = choices[0]
                source = source or tagged(language)
                if not source and plain:
                    matches = [key for key, module in MODULES.items()
                               if module.matches(sample, automatic=False)]
                    if not language and len(matches) == 1 and not native_text:
                        language = matches[0]
                    if (language in matches or (language == native.code and native_text)
                            or (mode == "external" and not native_text)):
                        source = plain
        if not source and mode in ("auto", "embedded"):
            if not language:
                options = set(languages) - {"", "C", "und", native.code}
                if len(options) == 1:
                    language = options.pop()
            original = embedded(language)
            if mode == "embedded" and languages in ([""], ["C"], ["und"]):
                original = 0
        if language != native.code:
            if output in ("auto", "external"):
                translated = read(self.external_translation) if self.external_translation else tagged(native.code)
                if not translated and not self.external_translation and native_text:
                    translated = plain
                if source and translated == source:
                    if self.external_translation and not self.external:
                        source = ()
                    else:
                        translated = ()
            if not translated and output in ("auto", "embedded"):
                target = embedded(native.code)
                if output == "embedded" and original < 0 and languages in ([""], ["C"], ["und"]):
                    target = 0
        tracks = Tracks(language, source, translated, original, target, fallback=output == "auto")
        if tracks.has_source or tracks.has_translation:
            self.tracks = tracks

    def begin(self):
        offset = self.pending_position or self.player.position()
        self.source = MediaSource(offset / 1000, self.tracks)
        self.target = 1.5 if self.source.subtitle_source else max(9, min(12, self.parentWidget().sync_seconds))
        return self.source

    def suspend(self):
        self.tick.stop()
        self.player.pause()
        self.discard_reader()

    def run(self):
        if self.source:
            if self.source.segment.decoded > self.source.segment.offset:
                self.source.seek(self.player.position() / 1000)
                self.seeked.emit()
            self.wanted = True
            self.prepare()
            self.controls()

    def discard_reader(self):
        other, self.translation_reader = self.translation_reader, None
        if other:
            other.stop()
            other.deleteLater()
        reader, self.reader = self.reader, None
        if reader:
            reader.stop()
            reader.deleteLater()

    def prepare(self):
        self.discard_reader()
        segment = self.source.segment
        # A separate renderer without speakers or video output can decode faster
        # than playback. A new tap per seek isolates late decoder callbacks.
        reader = self.reader = QMediaPlayer(self)
        fmt = QAudioFormat()
        fmt.setSampleRate(16000)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.Float)
        tap = QAudioBufferOutput(fmt, reader)
        reader.setAudioBufferOutput(tap)
        tap.audioBufferReceived.connect(lambda buf: self.samples(segment, buf))

        session = segment.subtitles
        # Seeking directly into a subtitle skips its opening packet on some containers.
        preroll = 6 if session and (session.tracks.embedded >= 0 or session.tracks.translated_track >= 0) else 0
        decode_from = max(0, round((segment.offset-preroll)*1000))

        def attach(player, track, stream):
            sink = QVideoSink(player)
            player.setVideoSink(sink)
            player.setActiveVideoTrack(-1)
            player.setActiveSubtitleTrack(track)
            def changed(text):
                if segment.valid and self.reader is reader:
                    stream.change(max(segment.offset, player.position()/1000), text)
            sink.subtitleTextChanged.connect(changed)

        if session and session.tracks.embedded >= 0 and session.tracks.translated_track >= 0:
            other = self.translation_reader = QMediaPlayer(self)
            other.setAudioBufferOutput(QAudioBufferOutput(fmt, other))
            def translated(state):
                if self.translation_reader is not other or not segment.valid:
                    return
                if state == QMediaPlayer.LoadedMedia:
                    attach(other, session.tracks.translated_track, session.translated)
                    other.setPosition(decode_from)
                    other.play()
                elif state == QMediaPlayer.EndOfMedia:
                    session.translated.change(other.duration()/1000, "")
            other.mediaStatusChanged.connect(translated)
            other.setPlaybackRate(6.)
            other.setSource(self.player.source())

        def status(state):
            if self.reader is not reader or not segment.valid:
                return
            if state == QMediaPlayer.LoadedMedia:
                if not reader.hasAudio():
                    segment.ended = True
                    return
                if session and session.tracks.embedded >= 0:
                    attach(reader, session.tracks.embedded, session.original)
                elif session and session.tracks.translated_track >= 0:
                    attach(reader, session.tracks.translated_track, session.translated)
                reader.setPosition(decode_from)
                reader.play()
            elif state == QMediaPlayer.EndOfMedia:
                if session:
                    session.original.change(reader.duration()/1000, "")
                    if session.tracks.embedded < 0:
                        session.translated.change(reader.duration()/1000, "")
                segment.ended = True

        reader.mediaStatusChanged.connect(status)
        reader.errorOccurred.connect(lambda _, text: self.failed.emit(text) if reader is self.reader else None)
        reader.setPlaybackRate(6.)
        reader.setSource(self.player.source())
        self.tick.start()
        self.pump()

    def stop(self):
        self.tick.stop()
        self.wanted = False
        self.preparing.hide()
        if self.source:
            self.source.stop()
            self.source = None
        self.discard_reader()
        if self.path and not self.ended():
            self.player.pause()
        else:
            self.player.stop()
        self.controls()

    def unload(self):
        self.stop()
        self.path = None
        self.pending_position = 0
        self.external = ""
        self.external_translation = ""
        self.tracks = None
        self.start_when_loaded = False
        self.player.setSource(QUrl())
        self.hide()

    def samples(self, segment, buf):
        if not segment.valid or segment.ended or not buf.isValid():
            return
        fmt = buf.format()
        if (fmt.sampleRate(), fmt.channelCount(), fmt.sampleFormat()) != (16000, 1, QAudioFormat.Float):
            self.failed.emit("The media decoder could not provide mono audio at 16 kHz.")
            return
        audio = np.frombuffer(buf.constData(), dtype=np.float32, count=buf.frameCount())
        # Decoders may start on a packet just before the requested timestamp.
        if buf.startTime() >= 0:
            delta = round((buf.startTime() / 1e6 - segment.decoded) * 16000)
            if delta < 0:
                audio = audio[-delta:]
            elif delta > 0:
                if delta > 16000 * 20:
                    self.failed.emit("The file has a discontinuous audio timeline.")
                    return
                self.source.push(np.zeros(delta, np.float32))
                segment.decoded += delta / 16000
        if audio.size:
            self.source.push(audio.copy())
            segment.decoded += audio.size / 16000

    def pump(self):
        if not self.source:
            return
        segment = self.source.segment
        pos = self.player.position() / 1000
        reader = self.reader
        other = self.translation_reader
        if other:
            lead = other.position()/1000 - segment.decoded
            if lead > 4 and other.isPlaying():
                other.pause()
            elif lead < 2 and other.playbackState() == QMediaPlayer.PausedState:
                other.play()
        if segment.subtitles:
            for stream, clock in ((segment.subtitles.original, reader), (segment.subtitles.translated, other or reader)):
                if clock and stream.open and clock.position()/1000 - stream.open[0] > 12:
                    stream.change(clock.position()/1000, "")
        if reader and not segment.ended:
            queued = segment.output.samples / 16000
            ahead = segment.decoded - pos
            limit = 16 if self.source.subtitle_source else self.target + 8
            if reader.isPlaying() and (ahead >= limit or queued > 3):
                reader.pause()
            elif (reader.playbackState() == QMediaPlayer.PausedState
                  and ahead < limit - 3 and queued < 1):
                reader.play()
        playable = segment.playable(pos, self.target)
        segment.caption_position = pos
        segment.paused = not self.wanted or not playable
        if self.wanted and playable and not self.player.isPlaying() and not self.ended():
            self.player.play()
        elif segment.paused and self.player.isPlaying():
            self.player.pause()
        self.preparing.setVisible(not playable)
        if not playable:
            progress = max(0., segment.processed - pos)
            goal = min(self.target, max(.01, self.player.duration() / 1000 - pos))
            self.fill.setValue(min(99, int(100 * progress / goal)))
            self.notice.setText(f"Preparing captions  ·  {min(progress, goal):.1f} / {goal:g} s")
        if segment.complete and reader:
            self.discard_reader()

    def controls(self, *_):
        active = self.source is not None
        self.play.setEnabled(bool(self.path))
        for widget in (self.slider, self.next, self.back):
            widget.setEnabled(active and self.player.isSeekable())
        label = "Play" if not active else "Replay" if self.ended() else "Pause" if self.wanted else "Resume"
        self.play.setAccessibleName(label)
        self.play.setToolTip(label)
        self.play.setIcon({"Pause": FluentIcon.PAUSE_BOLD, "Replay": FluentIcon.SYNC,
                           "Resume": FluentIcon.PLAY_SOLID, "Play": FluentIcon.PLAY_SOLID}[label])

    def ended(self):
        return self.player.mediaStatus() == QMediaPlayer.EndOfMedia

    def status(self, status):
        if status == QMediaPlayer.LoadedMedia and self.path:
            if self.pending_position:
                target, self.pending_position = self.pending_position, 0
                if self.player.isSeekable() and target < self.player.duration():
                    self.player.setPosition(target)
                    self.player.pause()
            if self.start_when_loaded:
                self.start_when_loaded = False
                QTimer.singleShot(0, self.startRequested.emit)
        if status == QMediaPlayer.EndOfMedia and self.source:
            self.wanted = False
            self.source.segment.caption_position = self.player.duration() / 1000
            self.tick.stop()
        self.controls()

    def toggle(self):
        if not self.source:
            if self.path:
                self.startRequested.emit()
            return
        if self.ended():
            self.wanted = True
            self.seek(0)
        else:
            self.wanted = not self.wanted
            self.pump()
        self.controls()

    def seek(self, position):
        if not self.source or not self.player.isSeekable():
            return
        self.player.pause()
        target = max(0, min(position, self.player.duration()))
        self.source.seek(target / 1000)
        self.seeked.emit()
        self.player.setPosition(target)
        self.prepare()

    def duration(self, ms):
        self.slider.setRange(0, max(0, ms))
        self.position(self.player.position())

    def position(self, ms):
        if self.source and self.player.isPlaying():
            self.source.segment.caption_position = ms / 1000
        if not self.slider.isSliderDown():
            self.slider.setValue(ms)
            self.time_label(ms)

    def time_label(self, ms):
        self.clock.setText(f"{timestamp(ms/1000)} / {timestamp(self.player.duration()/1000)}")
        self.slider.setToolTip(self.clock.text())
