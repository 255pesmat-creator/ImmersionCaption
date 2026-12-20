"""Hidden-panel translation policy and requests, without loading a model."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from app.asr.calibration import prepare_translations
from app.ui.immersion_page import ImmersionPage


class TranslationProcessingTests(TestCase):
    def test_automatic_never_increases_the_default_buffer(self):
        fast = dict(asr=.545, english=.45, lookup=.036)
        limit = dict(asr=.8, english=.6, lookup=.1)
        self.assertTrue(prepare_translations("auto", fast))
        self.assertTrue(prepare_translations("auto", limit))
        for result in (None, {}, dict(limit, english=.61), dict(limit, english=None)):
            self.assertFalse(prepare_translations("auto", result))
            self.assertTrue(prepare_translations("instant", result))
        self.assertFalse(prepare_translations("demand", fast))

    def setUp(self):
        self.page = SimpleNamespace(
            active=True, reveal=True, requested_clip=None, failed_clip=None,
            busy=False, supported=True, display=SimpleNamespace(latest=4),
            translations={}, clips={4:b"visible", 5:b"future"}, modules={4:"ja"},
            generation=7, _current=lambda n: n in (4,5), translationRequested=Mock(),
            refresh=Mock(), freeze=Mock(isChecked=lambda:False))

    def test_only_displayed_clip_once_and_reuse_after_release(self):
        page = self.page
        ImmersionPage._request_visible(page)
        ticket = page.requested_clip
        self.assertEqual(ticket["clip"], b"visible")
        ImmersionPage._request_visible(page)
        page.reveal = False
        ImmersionPage.receive_translation(page, ticket, "translation")
        page.reveal = True
        ImmersionPage._request_visible(page)
        page.translationRequested.emit.assert_called_once()
        self.assertEqual(page.translations, {4:"translation"})

    def test_matching_subtitles_and_no_audio_skip_model(self):
        page = self.page
        page.translations[4] = "subtitle"
        ImmersionPage._request_visible(page)
        page.translations.clear()
        page.clips.clear()
        ImmersionPage._request_visible(page)
        page.translationRequested.emit.assert_not_called()

    def test_stale_and_failed_requests_do_not_loop(self):
        page = self.page
        ImmersionPage._request_visible(page)
        page.generation += 1
        ImmersionPage.receive_translation(page, page.requested_clip, "stale")
        self.assertFalse(page.translations)
        ImmersionPage._request_visible(page)
        ImmersionPage.receive_translation(page, page.requested_clip, "")
        ImmersionPage._request_visible(page)
        self.assertEqual(page.translationRequested.emit.call_count, 2)
        self.assertFalse(page.translations)
