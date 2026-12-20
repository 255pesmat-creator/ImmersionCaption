import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

import numpy as np

from app.audio.media import MediaSource
from app.core.subtitles import Cue, Tracks, SubtitleSession, read, sidecar
from app.core.controller import AsrWorker


class SubtitleTests(TestCase):
    def test_srt_vtt_and_language_priority(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            media = root / "movie.cut.mkv"
            (root/"movie.cut.ja.srt").write_text(
                "1\n00:00:01,200 --> 00:00:03,450\n<i>こんにちは</i>\n世界\n", "utf-8-sig")
            (root/"movie.cut.vtt").write_text(
                "WEBVTT\n\nname\n00:01.200 --> 00:03.450 align:start\nHi &amp; hello\n", "utf-8")
            self.assertEqual(sidecar(media, ["ja"], True), (Cue(1.2, 3.45, "こんにちは 世界"),))
            self.assertEqual(sidecar(media, [], True), (Cue(1.2, 3.45, "Hi & hello"),))
            self.assertFalse(sidecar(media, ["en"]))
            bad = root/"bad.srt"
            bad.write_bytes(b"\xfe\x00")
            self.assertFalse(read(bad))
            bad.write_text("00:01.000 --> 00:00.300\nBackwards\n")
            self.assertFalse(read(bad))

    def test_resume_clip_and_matching_translation(self):
        track = Tracks("ja", (Cue(0, 1, "前"), Cue(2, 4, "今"), Cue(5, 6, "後")),
                       (Cue(0, 1, "before"), Cue(1.95, 4.05, "now"), Cue(5, 6, "after")))
        segment = MediaSource(3., track).segment
        rows = list(segment.subtitles.feed(np.ones(16000), False))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][:2], (Cue(2, 4, "今"), "now"))
        self.assertEqual(len(rows[0][2]), 32000)

    def test_embedded_seeking_drops_stale_events(self):
        capture = MediaSource(0, Tracks("ja", embedded=0, translated_track=1))
        old = capture.segment
        old.subtitles.original.change(0, "古い")
        capture.seek(7)
        old.subtitles.original.change(1, "")
        self.assertFalse(old.valid)
        session = capture.segment.subtitles
        for stream, text in ((session.original, "新しい"), (session.translated, "new")):
            stream.change(7, text)
            stream.change(8, "")
        rows = list(session.feed(np.zeros(32000), False))
        self.assertEqual([(x.text, t) for x,t,_ in rows], [("新しい","new")])

    def test_worker_does_not_call_whisper_for_dual_subtitles(self):
        worker = Mock()
        worker.capture = MediaSource(0, Tracks("ja", (Cue(0,1,"猫です"),), (Cue(0,1,"Cat"),)))
        worker.capture.push(np.zeros(16000, np.float32))
        worker.capture.segment.ended = True
        worker._finish_phrase.return_value = {}
        AsrWorker._subtitle_step(worker)
        worker.backend.transcribe.assert_not_called()
        _, event, phrase = worker.mediaCaption.emit.call_args.args
        self.assertEqual(phrase["text"], "Cat")
        self.assertEqual(event.text, "猫です")
        self.assertTrue(event.words)
        self.assertEqual(len(event.clip), 32000)

    def test_split_spanning_and_seek(self):
        tracks = Tracks("ja", translation=(Cue(0, 1.05, "previous"), Cue(1, 2, "a"),
                                           Cue(2, 2.5, "a"), Cue(2.5, 5, "b"), Cue(5, 6, "next")))
        media = MediaSource(0, tracks)
        self.assertFalse(media.subtitle_source)
        match = media.segment.subtitles.match
        self.assertEqual(match(1, 4), "a b")
        self.assertEqual(match(4, 5.05), "b")
        self.assertEqual(match(7, 8), "")
        media.seek(1)
        self.assertEqual(media.segment.subtitles.match(1, 2), "a")

    def test_translation_only_skips_translation_pass_and_preserves_clip(self):
        for fallback in (True, False):
            worker = Mock()
            worker.capture = MediaSource(0, Tracks("ja", translation=(Cue(1, 2, "line"),), fallback=fallback))
            worker.segment = worker.capture.segment
            worker._finish_phrase.side_effect = lambda ev: {"audio": ev.audio}
            for start in (1, 3):
                ev = Mock(kind="final", text="source", start=start, end=start+1, audio=b"speech", clip=b"clip")
                AsrWorker._emit_events(worker, [ev])
                _, event, context = worker.mediaCaption.emit.call_args.args
                self.assertEqual(event.clip, b"clip")
                self.assertEqual(context.get("text"), "line" if start == 1 else None)
                self.assertEqual(context["audio"], b"speech" if start == 3 and fallback else None)

    def test_translation_track_alone_requires_speech_model(self):
        worker = Mock(running=False, backend=None)
        route = MediaSource(0, Tracks("ja", translated_track=0))
        AsrWorker._cmd_start(worker, None, "ja", "", route=route)
        worker.error.emit.assert_called_once_with("no_model", "")
        worker._start.assert_not_called()

    def test_independent_modes(self):
        from unittest.mock import patch
        from app.ui.media_player import LocalPlayer, cfg
        with tempfile.TemporaryDirectory() as tmp:
            player = Mock(path=Path(tmp)/"film.mp4", external="", external_translation="")
            player.player.subtitleTracks.return_value = []
            def choose(original, translation):
                with patch.object(cfg, "get", side_effect=lambda key: original if key is cfg.captionSource else translation):
                    LocalPlayer.choose_tracks(player, "ja")
                return player.tracks
            self.assertIsNone(choose("auto", "auto"))
            plain = Path(tmp)/"film.srt"
            plain.write_text("00:00.000 --> 00:01.000\nHello, how are you?")
            self.assertFalse(choose("auto", "auto").has_source)
            self.assertTrue(player.tracks.has_translation)
            (Path(tmp)/"film.jpn.vtt").write_text("00:00.000 --> 00:01.000\nJapanese")
            self.assertTrue(choose("auto", "auto").has_source)
            self.assertTrue(player.tracks.has_translation)
            self.assertFalse(choose("speech", "external").has_source)
            self.assertFalse(choose("external", "speech").has_translation)
            self.assertIsNone(choose("speech", "speech"))
            self.assertIsNone(choose("embedded", "embedded"))

    def test_audio_storage_bounded(self):
        session = SubtitleSession(Tracks("ja"), 0)
        for _ in range(36):
            list(session.feed(np.zeros(16000), False))
        self.assertLessEqual(len(session.pcm), 16*32000)


class ResumeTests(TestCase):
    def test_close_missing_changed_and_disabled(self):
        from unittest.mock import patch
        from app.ui.main_window import MainWindow
        host = Mock()
        with tempfile.TemporaryDirectory() as folder, patch("app.ui.main_window.cfg") as config:
            path = Path(folder)/"test.mp4"
            path.write_bytes(b"test video")
            player = host.immersion.media
            player.path = path
            player.pending_position = 0
            player.external = ""
            player.ended.return_value = False
            player.player.position.return_value = 12345
            config.get.return_value = False
            MainWindow.remember_media(host)
            config.set.assert_not_called()
            config.get.return_value = True
            MainWindow.remember_media(host)
            data = config.set.call_args.args[1]
            config.get.return_value = data
            MainWindow.restore_media(host)
            host.load_media.assert_called_once_with(path,12345,"","")
            host.load_media.reset_mock()
            path.write_bytes(b"replacement")
            MainWindow.restore_media(host)
            host.load_media.assert_not_called()
            config.set.assert_called_with(config.lastMedia, {})
            path.unlink()
            MainWindow.restore_media(host)
            host.load_media.assert_not_called()
