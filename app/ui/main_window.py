"""Main window: navigation, pages, overlay, tray, and wiring to the controller."""

from __future__ import annotations

import logging
from pathlib import Path
import sys

from PySide6.QtCore import QByteArray, QEvent, QProcess, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QFileDialog
from qfluentwidgets import FluentIcon, FluentWindow, MessageBox, NavigationItemPosition, PushButton, SplashScreen

from ..audio.media import MediaSource
from .. import APP_NAME, __version__
from ..asr import cuda_libs
from ..asr.calibration import PRESETS, alternatives, budget
from ..asr.cuda_setup import legacy_engine_loaded
from ..asr.hardware import cuda_available, nvidia_gpu, refresh_cuda, too_old_for_gpu_support, wants_legacy_engine
from ..config import NO_MODEL, PREVIOUS_MODEL, cfg, native
from ..core.controller import IDLE, MODEL_FAILED, MODEL_LOADING, MODEL_NONE, MODEL_READY, PAUSED, RUNNING, CaptionController
from ..models.catalog import get_model, load_catalog
from ..models.storage import disk_usage, is_downloaded
from ..updates import UpdateChecker, is_newer
from .async_utils import run_async
from .caption_model import CaptionModel
from .model_dialogs import ConfirmDialog
from .download import format_bytes
from .icons import app_icon
from ..paths import resource_dir
from qfluentwidgets.common.icon import FluentIconBase, Theme, getIconColor

from .live_page import LivePage
from .immersion_page import ImmersionPage
from .messages import error_text, notice_text, show_infobar
from .notify import show_tray_message
from .source_picker import selection_summary

log = logging.getLogger(__name__)

APP_TITLE = APP_NAME


def warm_up_native_libraries() -> None:
    """Import CTranslate2/faster-whisper and onnxruntime (Silero VAD) up front."""
    from ..asr.cuda_setup import setup_cuda_dlls

    setup_cuda_dlls()
    try:
        import faster_whisper  # noqa: F401  (loads ctranslate2.dll and cuDNN)

        from ..audio.vad import get_session

        get_session()
    except Exception:  # noqa: BLE001 - reported later when a model loads
        log.exception("warm-up failed")


def probe_gpu(refresh: bool = False) -> tuple[str | None, bool]:
    """(NVIDIA GPU name or None, whether models can run on it). ``refresh``
    looks for the CUDA libraries again, after they were downloaded."""
    usable = refresh_cuda() if refresh else cuda_available()
    gpu = nvidia_gpu()
    return (gpu.name if gpu else None), usable


class MainWindow(FluentWindow):
    def __init__(self, auto_start: bool = False):
        super().__init__()
        self._auto_start = auto_start
        self._study_models = False
        self._choices = {}
        self._loading_study = False
        self._download_study = False
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(app_icon())
        self.resize(1080, 720)
        self.setMinimumSize(820, 520)
        saved = cfg.get(cfg.mainGeometry)
        if cfg.get(cfg.rememberWindow) and isinstance(saved, str) and saved:
            self.restoreGeometry(QByteArray.fromBase64(saved.encode("ascii", "ignore")))
        self.setMicaEffectEnabled(cfg.get(cfg.micaEnabled))
        cfg.micaEnabled.valueChanged.connect(self.setMicaEffectEnabled)

        # Show a splash screen while native libraries load: their imports hold
        # the GIL, so doing it later would freeze the UI for a moment.
        self.splash = SplashScreen(self.windowIcon(), self)
        self.splash.setIconSize(QSize(96, 96))
        self.show()
        QApplication.processEvents()
        warm_up_native_libraries()

        self.captions = CaptionModel(parent=self)
        self.controller = CaptionController(self)
        self._gpu_name = ""
        self._testing = None
        self._speed_failed = False
        self._timings = None
        self._force_test = False
        self._checking_gpu = False
        self.controller.worker.calibrated.connect(self._on_calibrated)
        self._pending_model: str | None = None  # model to switch to once its download finishes
        self._after_unload = None  # runs once the controller has released the model (see _reset_catalog)
        self._load_after_gpu: str | None = None  # a downloaded model waiting for GPU support's download
        self._launched_with_start = auto_start
        self._setup_checked = False  # first-time setup was considered (it's offered at the first GPU probe)
        self._setup_open = False
        self._translate_warned: set[str] = set()  # models already warned that they may not translate

        # Pages
        self.live = LivePage(self.captions, self)
        self.addSubInterface(self.live, FluentIcon.QUICK_NOTE, self.tr("Live captions"))
        self.immersion = ImmersionPage(self.live, self)
        from .live_words import LiveWords
        self.live.words = LiveWords(self.live, self.immersion)
        self.immersion.open_file.clicked.connect(self.open_media)
        self._auto_start_file = False
        self.controller.timelineChanged.connect(self.immersion.playback.bind)
        self.controller.timelineChanged.connect(self.live.words.draw)
        self.controller.timelineChanged.connect(lambda _: self.immersion.workspace.reconcile())
        self.addSubInterface(self.immersion, FluentIcon.LANGUAGE, self.tr("Immersion"))
        self._expanded_geometry = None
        self._full_minimum = None
        self.immersion.compact.toggled.connect(self._compact_changed)
        video = self.immersion.workspace.panels["video"]
        video.visibilityChanged.connect(self._compact_video_changed)
        video.topLevelChanged.connect(self._compact_video_changed)
        self.live.open_immersion.clicked.connect(lambda: self.switchTo(self.immersion))
        self.immersion.english.toggled.connect(self._update_budget)
        self.immersion.back.clicked.connect(lambda: self.switchTo(self.live))
        self._create_pages()
        self._fit_navigation()

        # Live page -> controller
        self.live.startRequested.connect(self.start_captioning)
        self.live.stopRequested.connect(self.controller.stop)
        self.live.modelRequested.connect(self._manual_model)
        self.live.languageChanged.connect(self._update_budget)
        self.live.languageChanged.connect(lambda c: self.controller.set_language(None if c == "auto" else c))
        self.live.selectionChanged.connect(self._on_selection_changed)
        self.live.overlayToggled.connect(self.set_overlay_visible)
        self.live.translateToggled.connect(self._on_translate_toggled)
        cfg.chineseOutput.valueChanged.connect(self.controller.set_chinese_output)

        # Controller -> UI
        c = self.controller
        c.partial.connect(self.captions.set_partial)
        c.worker.studyAudio.connect(self.immersion.translate_audio)
        self.immersion.translationRequested.connect(lambda ticket: c.worker.post("translate_clip", ticket=ticket))
        c.worker.translationReady.connect(self.immersion.receive_translation)
        c.stagePhrase.connect(self.immersion.stage_phrase)
        c.prepareEnglish.connect(self.immersion.prepare_english)
        c.presentEnglish.connect(self.immersion.present_english)
        self._buffering = False
        cfg.spokenHighlight.valueChanged.connect(lambda on: c.worker.post("timing", enabled=on))
        c.worker.post("timing", enabled=cfg.get(cfg.spokenHighlight))
        self.immersion.englishChanged.connect(lambda on: c.worker.post("study", english=on))
        c.final.connect(self.captions.add_final)
        c.latency.connect(self.live.set_latency)
        c.modelState.connect(self._on_model_state)
        c.deviceChanged.connect(self._on_device_changed)
        c.runState.connect(self._on_run_state)
        c.error.connect(self._on_error)
        c.notice.connect(self._on_notice)
        c.languagesChanged.connect(self._on_languages)
        c.levels.connect(self.live.set_levels)

        self._setup_overlay_and_tray()
        self.immersion.overlay.changed.connect(self.overlay.update)
        run_async(probe_gpu, self._on_gpu_probe, self)
        self.splash.finish()
        if cfg.get(cfg.rememberWindow) and cfg.get(cfg.lastStudy):
            self.switchTo(self.immersion)
        if not auto_start and cfg.get(cfg.resumeMedia):
            self.restore_media()
        QTimer.singleShot(0, self._load_initial_model)
        if cfg.get(cfg.setupDone) and not auto_start and cfg.get(cfg.updateChecks):
            QTimer.singleShot(5000, self._daily_check)

    # -- pages that depend on later milestones ----------------------------------
    NAV_EXPANDED_WIDTH = 200  # wide enough for "Live captions" with its icon

    def _fit_navigation(self) -> None:
        """Size the navigation panel and the window minimum to the content.

        A hard-coded minimum let the Live page's toolbar get narrower than its
        widgets, so the loading spinner was drawn on top of the model dropdown.
        """
        nav = self.navigationInterface
        nav.setExpandWidth(self.NAV_EXPANDED_WIDTH)
        pages = [self.stackedWidget.widget(i) for i in range(self.stackedWidget.count())]
        content = max(p.minimumSizeHint().width() for p in pages)
        collapsed = nav.width() or 48
        min_width = max(820, content + collapsed + 8)
        self.setMinimumWidth(min_width)
        # The expanded panel sits beside the pages only when they still fit next
        # to it; in narrower windows it opens over them instead.
        nav.setMinimumExpandWidth(max(1008, min_width + self.NAV_EXPANDED_WIDTH - collapsed))

    def _create_pages(self) -> None:
        from .history_page import HistoryPage
        from .keyword_service import KeywordService
        from .keywords_page import KeywordsPage
        from .models_page import ModelsPage
        from .settings_page import SettingsPage

        # Live captions and Immersion share one controller and one overlay.
        self.keywords = KeywordService(self.captions, self)
        self.keywords_page = KeywordsPage(self.keywords, self)
        self.keywords_page.testNotificationRequested.connect(self._test_keyword_notification)
        self.addSubInterface(self.keywords_page, FluentIcon.TAG, self.tr("Keywords"))
        self.models_page = ModelsPage(self)
        self.addSubInterface(self.models_page, FluentIcon.LIBRARY, self.tr("Models"))
        from .saved import SavedPage
        self.saved_page = SavedPage(self)
        class BookmarkIcon(FluentIconBase):
            def path(self, theme=Theme.AUTO):
                return str(resource_dir() / "assets" / f"bookmark-{getIconColor(theme)}.svg")

        self.addSubInterface(self.saved_page, BookmarkIcon(), self.tr("Saved"))
        self.history_page = HistoryPage(self.controller.history, self.keywords, self)
        self.addSubInterface(self.history_page, FluentIcon.HISTORY, self.tr("History"))
        self.keywords.changed.connect(self.history_page.mark_keywords)
        self.keywords.heard.connect(self._on_keyword_heard)
        from .summary_service import SummaryService
        self.summary_service = SummaryService(self)
        self.settings_page = SettingsPage(self)
        from .recap import Recap
        self.recap = Recap(self)
        from .shortcuts import PlaybackKeys
        self.playback_keys = PlaybackKeys(self)
        cfg.translationProcessing.valueChanged.connect(self._update_budget)
        self.navigationInterface.addItem("packDownloads", FluentIcon.DOWNLOAD, self.tr("Pack downloads"),
                                         onClick=lambda: self.settings_page.present("Pack downloads"),
                                         selectable=False, position=NavigationItemPosition.BOTTOM)
        self.navigationInterface.addItem("settingsPage", FluentIcon.SETTING, self.tr("Settings"),
                                         onClick=lambda: self.settings_page.present(),
                                         selectable=False, position=NavigationItemPosition.BOTTOM)
        self.immersion.settingsRequested.connect(self.settings_page.present)

        self.models_page.useRequested.connect(self._manual_model)
        self.models_page.unloadRequested.connect(self.unload_model)
        self.models_page.downloadRequested.connect(self.download_model)
        self.models_page.modelsChanged.connect(self.live.refresh_models)
        self.models_page.modelsChanged.connect(self.settings_page.refresh_models)
        self.models_page.downloadFinished.connect(self.on_download_finished)
        self.models_page.gpuSupportInstalled.connect(self._on_gpu_support_installed)
        self.models_page.gpu_card.downloadEnded.connect(self._on_gpu_download_ended)
        self.models_page.catalogChanged.connect(self._on_catalog_changed)
        self.settings_page.resetCatalogRequested.connect(self._reset_catalog)
        self.settings_page.setupRequested.connect(self.show_first_run_setup)
        self.settings_page.languageChanged.connect(self._offer_restart)
        self.history_page.refreshRequested.connect(self._reload_history)
        cfg.liveDefault.valueChanged.connect(lambda _: self._reset_choice(False))
        cfg.defaultModel.valueChanged.connect(lambda _: self._reset_choice(True))
        self.settings_page.deviceChanged.connect(self._on_device_setting)
        self.settings_page.modelFolderChanged.connect(self._on_model_folder)
        self.settings_page.about_card.clicked.connect(self.check_for_updates)
        self.stackedWidget.currentChanged.connect(self._on_page_changed)

    def _on_device_setting(self, device: str) -> None:
        # Reload the current model on the newly chosen device.
        if self.controller.model_id and self.controller.model_state == MODEL_READY:
            self.controller.load_model(self.controller.model_id, device)

    # -- the model list ---------------------------------------------------------------
    def _on_catalog_changed(self) -> None:
        """Models were added, removed or restored: bring the other pages in line."""
        self._forget_removed_default()
        self.settings_page.refresh_models()
        c = self.controller
        if get_model(c.model_id or "") is None and c.model_state in (MODEL_READY, MODEL_LOADING):
            c.unload_model()  # the model in use is no longer in the list
        self.live.refresh_models()  # a selected model that left the list: "Select a model"

    def _forget_removed_default(self) -> bool:
        """Settings → Default model is a model that's no longer in the list: make it None, instead of a
        blank choice that quietly loads the model used last. Returns whether it changed."""
        live = cfg.get(cfg.liveDefault)
        if live not in (NO_MODEL, PREVIOUS_MODEL) and not get_model(live):
            cfg.set(cfg.liveDefault, "whisper-base" if get_model("whisper-base") else NO_MODEL)
        default = cfg.get(cfg.defaultModel)
        if default in (NO_MODEL, PREVIOUS_MODEL) or get_model(default) is not None:
            return False
        cfg.set(cfg.defaultModel, NO_MODEL)
        return True

    def _reset_catalog(self) -> None:
        """Settings → Reset model list: the presets come back, the models the user added are removed."""
        if self._after_unload is not None:
            return  # a reset is already waiting for the model in use to be released
        if self.models_page.downloads.any_active():
            show_infobar("warning", self.tr("A download is running"),
                         self.tr("Wait for it to finish (or cancel it) before resetting the model list."), self)
            return
        added = [m for m in load_catalog() if m.custom]
        files = sum(disk_usage(m) for m in added)
        content = self.tr("The preset models come back in the list.")
        if added:
            content += " " + self.tr("The {n} model(s) you added are removed from it.").format(n=len(added))
        dialog = ConfirmDialog(self.tr("Reset the model list?"), content, self.tr("Reset"),
                               option=(self.tr("Also delete the files of the models you added ({size})")
                                       .format(size=format_bytes(files)) if files else ""), parent=self)
        if not dialog.exec():
            return
        delete_files = dialog.option_checked
        in_use = self.controller.model_id
        if in_use and any(m.id == in_use for m in added) and self.controller.model_state in (MODEL_READY, MODEL_LOADING):
            # Release the model first: Windows won't delete a file that is loaded.
            self._after_unload = lambda: self.models_page.reset_catalog(delete_files)
            self.controller.unload_model()
        else:
            self.models_page.reset_catalog(delete_files)

    def _on_model_folder(self, _folder: str) -> None:
        self.models_page.refresh()
        self.live.refresh_models()
        self.settings_page.refresh_models()

    def _compact_video_changed(self, *_):
        if self.immersion.compact.isChecked() and self._expanded_geometry is not None:
            self._compact_window(True)

    def _compact_changed(self, enabled):
        if self.stackedWidget.currentWidget() is self.immersion:
            self._compact_window(enabled)

    def _compact_window(self, enabled):
        if enabled and self._expanded_geometry is None:
            self._expanded_geometry = self.saveGeometry()
            self._full_minimum = self.minimumSize()
            self.setMinimumSize(675, 275)
            if not self.isMaximized():
                self._size_compact()
                # Windows can retain the old height while the dock layout is changing.
                QTimer.singleShot(100, self._size_compact)
        if enabled:
            ws = self.immersion.workspace
            video = ws.panels["video"]
            docked = not video.isHidden() and not video.isFloating()
            needs_room = docked and ws.stacked_media
            shrink = (not needs_room and self.minimumHeight() == self.height() == 475
                      and ws.current == "Minimal" and not self.isMaximized())
            self.setMinimumHeight(475 if needs_room else 275)
            if shrink:
                self.resize(self.width(), 330)
        elif self._expanded_geometry is not None:
            self.setMinimumSize(self._full_minimum)
            self.restoreGeometry(self._expanded_geometry)
            self._expanded_geometry = None

    def _size_compact(self):
        if self._expanded_geometry is None or self.isMaximized() or self.isMinimized():
            return
        ws = self.immersion.workspace
        target = 330 if ws.current == "Minimal" else 475
        height = max(target, self.minimumHeight())
        self.resize(850, height)
        if self.isVisible() and self.height() != height:
            # Break Windows vertical snap before reapplying the compact bounds.
            area = self.screen().availableGeometry()
            y = max(area.top()+8, min(self.y()+1, area.bottom()-height-8))
            self.setGeometry(self.x(), y, 850, height)

    def _on_page_changed(self, _index: int) -> None:
        self.settings_page.close()
        widget = self.stackedWidget.currentWidget()
        studying = widget is self.immersion
        self.immersion.workspace.activate(studying)
        self._compact_window(studying and self.immersion.compact.isChecked())
        if widget in (self.live, self.immersion):
            self.live.place_controls(widget)
            if studying:
                self.immersion.compact_changed(self.immersion.compact.isChecked())
            self._study_models = studying
            self._show_choice()
            cfg.set(cfg.lastStudy, studying)
            if studying and self.controller.is_running and not self._buffering:
                self.immersion.set_session_buffer(False)
            self.live.source_btn.setVisible(not (self._buffering or studying and self.immersion.buffer.isChecked()))
            self.live.translate_btn.setVisible(not studying)
            info = get_model(self.controller.model_id or "")
            self.immersion.activate(studying, native.supports(info))
            self.controller.set_translate(not studying and cfg.get(cfg.translate) and native.provider.live_translate)
            self.overlay.model = self.immersion.overlay if studying else self.captions
            self.overlay.update()
        elif widget is self.history_page:
            self._reload_history()
        elif widget is self.models_page:
            self.models_page.refresh()

    def _reload_history(self) -> None:
        self.controller.save_history()  # include lines captioned since the last periodic save
        self.history_page.reload()

    # -- models ---------------------------------------------------------------
    def _choice(self):
        study = self._study_models
        if study in self._choices:
            return self._choices[study]
        choice = cfg.get(cfg.defaultModel if study else cfg.liveDefault)
        if choice == PREVIOUS_MODEL or (choice == NO_MODEL and self._auto_start):
            choice = cfg.get(cfg.modelId if study else cfg.livePrevious)
        return choice if get_model(choice) else None

    def _reset_choice(self, study):
        self.live.refresh_models()
        self._choices.pop(study, None)
        if study == self._study_models:
            self._show_choice()

    def _show_choice(self):
        if not self.controller.is_running:
            self.live.select_model(self._choice())

    def _load_initial_model(self) -> None:
        """Load Settings → Default model: none, the one used last time, or a model (or else the
        last one used) if it's downloaded."""
        if self._forget_removed_default():
            self.settings_page.refresh_models()
        if not self._study_models or (self.immersion.file_selected and not self._auto_start):
            self._show_choice()
            if self._auto_start:
                self._auto_start = False
                self.start_captioning()
            return
        default = cfg.get(cfg.defaultModel)
        if default == NO_MODEL and self._auto_start:
            default = PREVIOUS_MODEL  # --start: caption with the model used last time
        if default == NO_MODEL:
            candidates = []
        elif default == PREVIOUS_MODEL:
            candidates = [cfg.get(cfg.modelId)]
        else:
            candidates = [default, cfg.get(cfg.modelId)]
        chosen = next((m for m in candidates if get_model(m) and is_downloaded(get_model(m))), None)
        if chosen:
            self._loading_study = True
            self._choices[True] = chosen
            cfg.set(cfg.modelId, chosen)
            self.live.select_model(chosen)
            self.controller.load_model(chosen, cfg.get(cfg.device))
            return
        # Nothing to load: show the chosen model if it isn't downloaded (Start then offers to download
        # it), else "Select a model". --start is dropped too: it would otherwise start captioning as soon
        # as the user loads a model later.
        self._auto_start = False
        self.live.select_model(next((m for m in candidates if get_model(m)), None))
        self.live.set_device(self.tr("No model loaded"))

    # -- first-time setup ---------------------------------------------------------
    def _gpu_to_offer(self) -> str | None:
        """The NVIDIA GPU that downloading GPU support would let models run on, if that's worth offering."""
        gpu = self.models_page.gpu_card
        if (gpu.gpu_name and not gpu.usable and cfg.get(cfg.device) != "cpu" and not gpu.downloading
                and not too_old_for_gpu_support(gpu.gpu) and not cuda_libs.removal_scheduled()
                and cuda_libs.to_download(wants_legacy_engine(gpu.gpu))):
            return gpu.gpu_name
        return None

    def show_first_run_setup(self) -> None:
        """Ask for GPU support, a model and the model at start-up (first start, or Settings → First-time setup)."""
        from .setup_dialog import FirstRunDialog

        if self._setup_open:
            return
        if self.controller.is_running or self._testing:
            show_infobar("info", self.tr("Setup"), self.tr("Finish calibration or stop playback before setup."), self)
            return
        self._setup_open = True
        try:
            dialog = FirstRunDialog(self._gpu_to_offer(), bool(self._gpu_name) and cfg.get(cfg.device) != "cpu", nvidia_gpu(),
                                    cfg.get(cfg.defaultModel), self)
            accepted = dialog.exec()
            cfg.set(cfg.setupDone, True)  # skipped counts too: it isn't shown at start-up again
            if accepted:
                self._apply_setup(dialog.choices())
        finally:
            self._setup_open = False

    def _apply_setup(self, choices) -> None:
        cfg.set(cfg.automaticModel, choices.automatic)
        self._force_test = True
        self._download_study = True
        cfg.set(cfg.defaultModel, choices.default_model)
        self.settings_page.refresh_models()
        downloads = []
        if choices.gpu_support and self._gpu_to_offer():
            self.models_page.gpu_card.start_download()
            downloads.append(self.tr("GPU support"))
        info = get_model(choices.model_id or "")
        if info is not None:
            if is_downloaded(info):
                if self.models_page.gpu_card.downloading:
                    self._load_after_gpu = info.id
                elif self.controller.model_id == info.id and self.controller.model_state == MODEL_READY:
                    self._test_model(info.id)
                else:
                    self.request_model(info.id, study=True)
            else:
                cfg.set(cfg.modelId, info.id)  # "the model I used last" from now on
                self.live.select_model(info.id)
                self.download_model(info.id, study=True)
                downloads.append(info.name)
        if downloads:
            self.switchTo(self.models_page)
            show_infobar("info", self.tr("Downloading {what}").format(what=self.tr(" and ").join(downloads)),
                         self.tr("Follow the progress here. The model loads when it's ready.") if info and
                         not is_downloaded(info) else self.tr("Follow the progress here."), self)

    def _manual_model(self, model_id):
        if self._study_models:
            cfg.set(cfg.automaticModel, False)
        if get_model(model_id) and is_downloaded(get_model(model_id)):
            self._choices[self._study_models] = model_id
            cfg.set(cfg.modelId if self._study_models else cfg.livePrevious, model_id)
        self.request_model(model_id)

    def _test_model(self, model_id):
        if self.controller.is_running or self._testing:
            return
        self._testing = model_id
        self.live.set_model_loading(True)
        self.live.set_device(self.tr("Checking Japanese transcription and translation speed…"))
        self.controller.worker.post("calibrate", model_id=model_id, force=self._force_test)
        self._force_test = False

    def _update_budget(self, *_):
        from ..asr.calibration import prepare_translations
        page = self.immersion
        page.preload_translation = page.translation_shortcut and prepare_translations(
            cfg.get(cfg.translationProcessing), self._timings)
        self.settings_page.shortcut_settings.processing_status(page.translation_shortcut, page.preload_translation)
        page.englishChanged.emit(page.active and page.wants_translation and page.supported)
        if self.controller.is_running:
            return
        if self._timings is None:
            self.immersion.set_calibration(9, self.tr("Speed unverified. ") if self._speed_failed else "")
            return
        seconds = budget(self._timings, self.immersion.wants_translation)
        warning = ""
        if seconds is None:
            warning = self.tr(f"{native.name} test failed. Try another model. ")
        elif seconds > 12:
            warning = self.tr(f"Captions may arrive late. Choose a smaller model or disable {native.name}. ")
        self.immersion.set_calibration(min(seconds or 9, 12), warning)

    def _on_calibrated(self, mid, device, result):
        c = self.controller
        if self._testing != mid or c.model_id != mid or c.device != device:
            return
        self._testing = None
        self.live.set_model_loading(False)
        self._timings = result
        self._speed_failed = not result
        self._update_device_label()
        self._update_budget()
        if not result:
            self.immersion.set_calibration(9, self.tr("Speed unverified. "))
            show_infobar("warning", self.tr("Speed check failed"), self.tr(
                "You can still use live captions. Run setup again to retry."), self)
        else:
            english = budget(result, True)
            required = budget(result, self.immersion.wants_translation)
            if (required is None or required > 12) and self._loading_study and cfg.get(cfg.automaticModel):
                candidates = [get_model(m) for m in alternatives(mid)]
                smaller = next((m for m in candidates if m and is_downloaded(m)), None)
                if smaller is None and candidates:
                    smaller = get_model("whisper-base")
                if smaller and not c.is_running:
                    show_infobar("warning", self.tr("Switching to a faster model"),
                                 self.tr("The timing test exceeded the playback budget. Trying ") + smaller.name,
                                 self, duration=10000)
                    cfg.set(cfg.defaultModel, smaller.id)
                    self.settings_page.refresh_models()
                    if is_downloaded(smaller):
                        self.request_model(smaller.id, study=True)
                    else:
                        self.download_model(smaller.id, study=True)
                        self.switchTo(self.models_page)
                    return
            detail = self.tr("Japanese {ja:.2f} s  ·  {target} {en}  ·  Suggested buffer {delay} s").format(target=native.name,
                ja=result["asr"], en=f'{result["english"]:.2f} s' if english else "unavailable",
                delay=self.immersion.sync_seconds)
            if result["lookup"] is None:
                detail += self.tr("  ·  Dictionary unavailable")
            warning = self.immersion.sync_warning
            show_infobar("warning" if warning else "success", self.tr("Speed check") + " · " + device.upper(),
                         warning + detail, self, duration=8500)
        if self._auto_start and not c.is_running:
            self._auto_start = False
            self.start_captioning()

    def request_model(self, model_id: str, study=None) -> None:
        """The user picked a model: load it, or show its card on the Models page to download it."""
        info = get_model(model_id)
        if info is None:
            return
        c = self.controller
        if model_id == c.model_id and c.model_state in (MODEL_READY, MODEL_LOADING):
            return  # already in use
        if is_downloaded(info):
            self._loading_study = self._study_models if study is None else study
            self.live.select_model(model_id)
            c.load_model(model_id, cfg.get(cfg.device))
            return
        # Keep the dropdown on the model that is actually in use, and show the
        # model's card so the user can read about it and download it from there.
        self.live.select_model(c.model_id if c.model_state in (MODEL_READY, MODEL_LOADING) else None)
        self.offer_download(info, self.tr("Download it here, and the app switches to it when it's done."))

    def unload_model(self, model_id: str) -> None:
        """The in-use card's Unload: release the model; the dropdown shows "Select a model" until one is picked."""
        c = self.controller
        if model_id == c.model_id and c.model_state == MODEL_READY:
            c.unload_model()

    def show_model_card(self, model_id: str) -> None:
        self.switchTo(self.models_page)
        self.models_page.show_model(model_id)

    def offer_download(self, info, what_next: str) -> None:
        """The model isn't downloaded: show its card, highlighted, and say so."""
        self.show_model_card(info.id)
        show_infobar("info", self.tr("{name} isn't downloaded").format(name=info.name), what_next, self)

    def download_model(self, model_id: str, study=None) -> None:
        info = get_model(model_id)
        if info is None:
            return
        self._download_study = self._study_models if study is None else study
        self._pending_model = model_id
        self.models_page.start_download(info)

    def on_download_finished(self, model_id: str, ok: bool) -> None:
        self.live.refresh_models()
        if not ok and self._pending_model == model_id:
            self._pending_model = None
            self._auto_start = False
            self._force_test = False
        if ok and self._pending_model == model_id:
            self._pending_model = None
            if self.models_page.gpu_card.downloading or self._checking_gpu:
                # GPU support is on its way (first-time setup starts both): load the model once it's there,
                # rather than on the CPU now, with a "too slow" warning, and again on the GPU later.
                self._load_after_gpu = model_id
                return
            self.request_model(model_id, study=self._download_study)

    def _on_gpu_download_ended(self, ok: bool) -> None:
        self._checking_gpu = ok
        self.settings_page.hardware_card.refresh()
        if ok or self._load_after_gpu is None:
            return  # (installed: _on_gpu_support_probed loads the waiting model, on the GPU)
        model_id, self._load_after_gpu = self._load_after_gpu, None
        self.request_model(model_id, study=self._download_study)  # GPU support failed or was cancelled: use the CPU

    def _on_model_state(self, state: str, model_id: str) -> None:
        info = get_model(model_id)
        self.settings_page.hardware_card.refresh()
        self.immersion.activate(self.immersion.active, native.supports(info))
        self.live.set_model_loading(state == MODEL_LOADING, info)
        if state == MODEL_LOADING:
            self._speed_failed = False
            self._testing = self._timings = None
            self._update_budget()
            # Its files are open: keep them from being deleted (or the model removed) until it's loaded.
            self.models_page.set_current_model(model_id, loading=True)
        elif state == MODEL_READY:
            self._show_choice()
            self.models_page.set_current_model(model_id)
            self._update_device_label()
            self._warn_if_cant_translate()
            if self._loading_study and model_id in PRESETS and not self.controller.is_running:
                self._test_model(model_id)
                return
            if self._auto_start and not self.controller.is_running:
                self._auto_start = False
                self.start_captioning()
        elif state in (MODEL_FAILED, MODEL_NONE):
            self._testing = self._timings = None
            self._update_budget()
            self.models_page.set_current_model(None)
            self.live.set_device(self.tr("No model loaded"))
            self._auto_start = False  # (it waited for this model)
            if state == MODEL_NONE:
                self.live.select_model(None)  # "Select a model"
            if state == MODEL_NONE and self._after_unload:
                after, self._after_unload = self._after_unload, None
                after()

    def _on_device_changed(self, _device: str, _compute: str) -> None:
        self.settings_page.hardware_card.refresh()
        self._update_device_label()

    def _on_gpu_probe(self, result) -> None:
        name, usable = result
        self._gpu_name = name if usable else ""
        self._update_device_label()
        self.models_page.set_gpu(name, usable)
        if not self._setup_checked:
            # First start: the setup needs to know about the GPU, so it opens once the GPU was probed. (Not for
            # a start minimized at sign-in or with --start: it waits for the next normal start.)
            self._setup_checked = True
            if (cfg.get(cfg.setupDone) and not cfg.get(cfg.welcomeDone) and not self._launched_with_start
                    and not self.isMinimized()):
                self._upgrade_packs()
            if not cfg.get(cfg.setupDone) and not self._launched_with_start and not self.isMinimized():
                QTimer.singleShot(300, self.show_first_run_setup)

        self.settings_page.hardware_card.refresh()

    def _upgrade_packs(self):
        from ..immersion.pack_store import CATALOG
        cfg.set(cfg.welcomeDone, True)
        if any(not item.component and item.available_folder().is_dir() for item in CATALOG):
            return
        bar = show_infobar("info", "Add study tools",
                           "This installation uses separate language packs. Your existing settings are preserved.",
                           self, duration=-1, with_buttons=True)
        button = PushButton("Pack downloads", bar)
        button.clicked.connect(lambda: self.settings_page.present("Pack downloads"))
        bar.addWidget(button)

    def _on_gpu_support_installed(self) -> None:
        run_async(lambda: probe_gpu(refresh=True), self._on_gpu_support_probed, self)

    def _on_gpu_support_probed(self, result) -> None:
        self._checking_gpu = False
        name, usable = result
        self._on_gpu_probe(result)
        if self._load_after_gpu is not None:
            model_id, self._load_after_gpu = self._load_after_gpu, None
            if self.controller.model_id == model_id and self.controller.model_state == MODEL_READY:
                self.controller.load_model(model_id, cfg.get(cfg.device))
            else:
                self.request_model(model_id, study=self._download_study)
            if usable:
                return
        if not usable and cuda_libs.legacy_dll() is not None and not legacy_engine_loaded():
            # The engine for an older GPU is used from the next start: CTranslate2 is already loaded.
            bar = show_infobar("success", self.tr("GPU support installed"), self.tr(
                "Restart the app to run models on your {gpu}.").format(gpu=name), self, duration=-1, with_buttons=True)
            button = PushButton(self.tr("Restart now"), bar)
            button.clicked.connect(self.restart)
            bar.addWidget(button)
            return
        if not usable:
            show_infobar("warning", self.tr("GPU support installed, but the GPU can't be used"), self.tr(
                "Update the NVIDIA graphics driver, then restart the app. Models keep running on the CPU."),
                self, duration=12000)
            return
        show_infobar("success", self.tr("GPU support installed"),
                     self.tr("GPU support is ready for {gpu}.").format(gpu=name), self)
        c = self.controller
        if c.model_id and c.model_state == MODEL_READY and c.device == "cpu" and cfg.get(cfg.device) != "cpu":
            c.load_model(c.model_id, cfg.get(cfg.device))  # move the loaded model to the GPU

    def _update_device_label(self) -> None:
        c = self.controller
        if c.model_state != MODEL_READY:
            return
        info = get_model(c.model_id or "")
        if c.device == "cuda":
            dev = self.tr("GPU") + (f" · {self._gpu_name}" if self._gpu_name else "")
        else:
            dev = self.tr("CPU")
        self.live.set_device(f"{info.name if info else ''}  ·  {dev}  ·  {c.compute_type}")

    def _on_languages(self, codes: list) -> None:
        self.live.set_languages(codes, get_model(self.controller.model_id or ""))
        language = self.live.selected_language()
        if language != self.immersion.profile:
            self.immersion.load_profile(language)
            self._update_budget()

    # -- captioning -------------------------------------------------------------
    def open_media(self):
        if self.immersion.file_selected:
            self.close_media()
            return
        self.choose_media()

    def choose_media(self):
        if self.controller.is_running:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open local audio or video", "",
            "Media (*.mp4 *.mkv *.webm *.mov *.avi *.m4v *.mp3 *.m4a *.aac *.wav *.ogg *.opus *.flac);;All files (*)")
        if path:
            self.load_media(path)

    def remember_media(self):
        media = self.immersion.media
        if media is None or not media.path or not cfg.get(cfg.resumeMedia):
            return
        try:
            info = media.path.stat()
        except OSError:
            return
        position = 0 if media.ended() else media.pending_position or media.player.position()
        cfg.set(cfg.lastMedia, dict(path=str(media.path.absolute()), position=position,
                                    size=info.st_size, modified=info.st_mtime_ns, external=media.external,
                                    translation=getattr(media, "external_translation", "")))

    def restore_media(self):
        data = cfg.get(cfg.lastMedia)
        if not data:
            return
        try:
            path = Path(data["path"])
            if not path.is_absolute() or not path.is_file():
                raise ValueError
            info = path.stat()
            if (info.st_size, info.st_mtime_ns) != (data["size"], data["modified"]):
                raise ValueError
            position = max(0, min(2**53, int(data["position"])))
            translation = data.get("translation", "")
            if not isinstance(translation, str) or not translation or not Path(translation).is_file():
                translation = ""
            external = data.get("external", "")
            if not isinstance(external, str) or not external or not Path(external).is_file():
                external = ""
        except (KeyError, ValueError, TypeError, OSError, OverflowError):
            cfg.set(cfg.lastMedia, {})
            return
        self.load_media(path, position, external, translation)

    def play_media(self):
        if not self.immersion.file_selected or self.controller.is_running or self.immersion.media.source:
            return
        if not self.immersion.active:
            self.switchTo(self.immersion)
        self.start_captioning()

    def load_media(self, path, position=0, external="", translation=""):
        study = self.immersion
        if self.controller.is_running:
            return
        if study.media is None:
            from .media_player import LocalPlayer
            study.media = LocalPlayer(study)
            study.workspace.attach_player(study.media)
            study.media.failed.connect(self.media_error, Qt.QueuedConnection)
            study.media.seeked.connect(self.captions.clear)
            study.media.startRequested.connect(self.play_media)
        self._auto_start_file = False
        self.summary_service.reset()
        study.media.load(path, position, external, translation)
        study.open_file.setText("Close file")
        study.open_file.setToolTip("Stop playback and return to system audio")
        study.workspace.reconcile()
        study.refresh()

    def close_media(self):
        cfg.set(cfg.lastMedia, {})
        self.summary_service.reset()
        if self.immersion.media.source:
            self.controller.stop()
        self.immersion.media.unload()
        self.immersion.open_file.setText("Open file…")
        self.immersion.open_file.setToolTip("Choose a local audio or video file, then press Play or Start")
        self.immersion.workspace.reconcile()
        if self._auto_start_file:
            self._auto_start = False
        self._auto_start_file = False
        self.immersion.refresh()

    def media_error(self, reason):
        if self.immersion.file_selected:
            self.close_media()
            show_infobar("error", "Cannot play local file", reason, self, duration=10000)

    def start_captioning(self) -> None:
        if self.immersion.active and self.immersion.file_selected:
            self._auto_start_file = True
        if self.immersion.file_selected and not self.immersion.active and self._auto_start_file:
            self.switchTo(self.immersion)
        media = self.immersion.media if self.immersion.active and self.immersion.file_selected else None
        direct = False
        if media:
            from PySide6.QtMultimedia import QMediaPlayer
            if media.player.mediaStatus() == QMediaPlayer.LoadingMedia:
                media.start_when_loaded = True
                return
            media.choose_tracks(self.live.selected_language())
            missing_source = (cfg.get(cfg.captionSource) in ("embedded", "external")
                              and not (media.tracks and media.tracks.has_source))
            missing_translation = (cfg.get(cfg.translationSource) in ("embedded", "external")
                                   and self.immersion.english.isChecked()
                                   and self.live.selected_language() != native.code
                                   and not (media.tracks and media.tracks.has_translation))
            if missing_source or missing_translation:
                role = "original captions" if missing_source else f"{native.name} translation"
                show_infobar("warning", "No matching subtitles", f"Check {role} in Settings → Audio.", self)
                self._auto_start_file = False
                return
            if media.tracks and media.tracks.has_source:
                translate = ((self.immersion.english.isChecked() or self.immersion.translation_shortcut)
                             and not media.tracks.has_translation
                             and media.tracks.language != native.code)
                selected = get_model(self._choice() or "")
                direct = not (translate and native.supports(selected) and is_downloaded(selected))
        if self._testing and not direct:
            self._auto_start = True
            show_infobar("info", self.tr("Checking speed"), self.tr("Playback will start after calibration."), self)
            return
        c = self.controller
        choice = self._choice()
        if not direct and c.model_state == MODEL_LOADING:
            self._auto_start = True
            return
        if not direct and (c.model_state != MODEL_READY or choice != c.model_id):
            info = get_model(choice or "")
            if info is None and load_catalog():  # no model selected
                show_infobar("info", self.tr("Select a model first"),
                             self.tr("Pick one in the Model dropdown, then press Play or Start."), self)
                return
            if info is None:  # the list is empty
                self.switchTo(self.models_page)
                return
            if not is_downloaded(info):
                # First run: show where to download the selected model instead of failing.
                self.offer_download(info, self.tr("Download it here, then press Play or Start."))
                return
            # Selected but not loaded (its loading failed before): load it, then start.
            self._auto_start = True
            cfg.set(cfg.modelId if self._study_models else cfg.livePrevious, info.id)
            self.request_model(info.id)
            return
        sel = self.live.selection
        try:
            route = self.immersion.route()
        except ValueError as exc:
            self._on_error("buffer", str(exc))
            return
        self._auto_start_file = False
        file_mode = isinstance(route, MediaSource)
        if route and not file_mode and route.synchronized and self.immersion.sync_warning:
            show_infobar("warning", self.tr("Synchronized playback"),
                         self.immersion.sync_warning, self, duration=10000)
        self._buffering = route is not None
        lang = self.live.selected_language()
        self.captions.clear()
        if file_mode:
            if media.tracks:
                self.immersion.activate(True, media.tracks.has_translation or media.tracks.language == native.code
                                        or native.supports(get_model(c.model_id or "")))
            label = self.immersion.media.path.name
            self.immersion.open_file.setEnabled(False)
        else:
            label = f"VB-CABLE → {route.output}" if route else selection_summary(sel)
        self.controller.start(sel, None if lang == "auto" else lang, cfg.get(cfg.chineseOutput), label,
                              translate=not self.immersion.active and cfg.get(cfg.translate) and native.provider.live_translate, route=route)

    def _on_translate_toggled(self, on: bool) -> None:
        cfg.set(cfg.translate, on)
        self.controller.set_translate(on and native.provider.live_translate)
        self._warn_if_cant_translate()

    def _warn_if_cant_translate(self) -> None:
        """Translation is on with a model that wasn't trained for it: say so, once per model."""
        c = self.controller
        info = get_model(c.model_id or "") if c.model_state == MODEL_READY else None
        if not self.immersion.active and cfg.get(cfg.translate) and info is not None and not native.supports(info) and info.id not in self._translate_warned:
            self._translate_warned.add(info.id)
            self._on_notice("translate_unsupported", {"model": info.name})

    def _on_selection_changed(self, sel) -> None:
        if self.controller.is_running and not (self.immersion.media and self.immersion.media.source):
            self.controller.set_selection(sel, selection_summary(sel))

    def _on_run_state(self, state: str) -> None:
        if state == IDLE:
            self._buffering = False
            self._show_choice()
            self._update_budget()
        study = self.immersion
        study.open_file.setEnabled(state == IDLE or study.file_selected)
        if study.file_selected and study.media.source:
            if state == RUNNING:
                study.media.run()
            elif state == PAUSED:
                study.media.suspend()
            else:
                study.media.stop()
        if state == IDLE:
            study.set_session_buffer(cfg.get(cfg.buffered))
        study.buffer.setEnabled(state == IDLE)
        study.routing.setEnabled(state == IDLE)
        study.auto_route.setEnabled(state == IDLE)
        self.live.source_btn.setVisible(not (self._buffering or study.active and study.buffer.isChecked() and state == IDLE))
        self.live.set_running(state in (RUNNING, PAUSED), paused=state == PAUSED)
        study.quick_start.setText(self.live.start_btn.text())
        self.immersion.refresh()
        if hasattr(self, "tray"):
            self.tray.set_running(state != IDLE)

    def toggle_captioning(self) -> None:
        if self.controller.is_running:
            self.controller.stop()
        else:
            self.start_captioning()

    # -- errors and notices -------------------------------------------------------
    def _on_error(self, kind: str, detail: str) -> None:
        if kind == "buffer":
            show_infobar("error", self.tr("Buffered playback unavailable"), detail, self, duration=10000)
            return
        log.warning("error %s: %s", kind, detail)
        if kind == "language_unsupported":
            self.live.reset_language()
            self.immersion.load_profile("auto")
        title, content = error_text(kind, detail)
        show_infobar("error", title, content, self, duration=10000)

    def _on_notice(self, kind: str, payload: dict) -> None:
        msg = notice_text(kind, payload)
        if msg:
            level, title, content = msg
            show_infobar(level, title, content, self, duration=8000 if level != "error" else 12000)

    # -- overlay and tray --------------------------------------------------------------
    def _setup_overlay_and_tray(self) -> None:
        from .overlay import CaptionOverlay
        from .tray import TrayIcon

        self.overlay = CaptionOverlay(self.captions)
        self.overlay.closed.connect(lambda: self.set_overlay_visible(False))
        self.tray = TrayIcon(self)
        self.tray.showWindowRequested.connect(self.show_and_raise)
        self.tray.overlayToggled.connect(self.set_overlay_visible)
        self.tray.captionToggled.connect(self.toggle_captioning)
        self.tray.clickThroughToggled.connect(lambda on: cfg.set(cfg.overlayClickThrough, on))
        self.tray.updateCheckRequested.connect(self._check_updates_from_tray)
        self.tray.quitRequested.connect(self.close)
        self.tray.messageClicked.connect(self.show_and_raise)  # a keyword notification
        self.tray.show()
        if cfg.get(cfg.overlayVisible):
            QTimer.singleShot(300, lambda: self.set_overlay_visible(True))

    def set_overlay_visible(self, on: bool) -> None:
        cfg.set(cfg.overlayVisible, on)
        self.overlay.setVisible(on)
        self.live.set_overlay_checked(on)
        self.tray.set_overlay_checked(on)

    # -- updates -------------------------------------------------------------------
    def _daily_check(self):
        from datetime import date
        from ..updates import update_due
        today = date.today().isoformat()
        if (not self.controller.is_running and self.isVisible() and not self.isMinimized()
                and not self._setup_open and update_due(cfg.get(cfg.updateChecks), cfg.get(cfg.lastCheck), today)):
            self.check_for_updates(automatic=True)

    def check_for_updates(self, *_, automatic=False) -> None:
        button = self.settings_page.about_card.button
        if not button.isEnabled():
            return  # a check is already running
        self._quiet_check = automatic
        if not hasattr(self, "updates"):
            self.updates = UpdateChecker(self)
            self.updates.finished.connect(self._on_update_checked)
            self.updates.failed.connect(self._on_update_failed)
        self._set_checking(True)
        self.updates.check()

    def _check_updates_from_tray(self) -> None:
        self.show_and_raise()  # the result is shown in the window
        self.check_for_updates()

    def _set_checking(self, checking: bool) -> None:
        button = self.settings_page.about_card.button
        button.setEnabled(not checking)
        button.setText(self.tr("Checking…") if checking else self.tr("Check for updates"))

    def _on_update_checked(self, release) -> None:
        self._set_checking(False)
        from datetime import date
        cfg.set(cfg.lastCheck, date.today().isoformat())
        if release is None or not is_newer(release.version):
            if self._quiet_check:
                return
            show_infobar("success", self.tr("You're up to date"),
                         self.tr("Version {version} is the latest version.").format(version=__version__), self, 3000)
            return
        if self._quiet_check and (self.controller.is_running or not self.isVisible()):
            return
        box = MessageBox(self.tr("Version {version} is available").format(version=release.version),
                         self.tr("You have version {version}. Open the download page on GitHub?").format(version=__version__),
                         self)
        box.yesButton.setText(self.tr("Download"))
        box.cancelButton.setText(self.tr("Later"))
        if box.exec():
            QDesktopServices.openUrl(QUrl(release.url))

    def _on_update_failed(self, message: str) -> None:
        self._set_checking(False)
        if self._quiet_check:
            return
        show_infobar("warning", self.tr("Couldn't check for updates"), message, self, 5000)

    def show_and_raise(self) -> None:
        """Bring the window back (from the tray, a notification, ...) as it was: maximized stays maximized."""
        self.setWindowState((self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
        self.show()
        self.raise_()
        self.activateWindow()

    # -- keywords ---------------------------------------------------------------
    def _on_keyword_heard(self, keywords: str, line: str) -> None:
        """Keywords page: a Windows notification while the app is in the background (at most one every
        NOTIFY_GAP seconds; with Windows' sound only when "Play a sound" is on), else the alert sound."""
        background = not self.isVisible() or self.isMinimized() or not self.isActiveWindow()
        sound = cfg.get(cfg.keywordSound)
        if cfg.get(cfg.keywordNotify) and background and self.tray.isVisible() and self.keywords.may_notify():
            show_tray_message(self.tray, self.tr("Keyword detected: {keywords}").format(keywords=keywords), line,
                              app_icon(), silent=not sound)
        elif sound:
            self.keywords.play_sound()

    def _test_keyword_notification(self) -> None:
        """The Keywords page's Show button: a sample alert, with the first keyword in the list."""
        keyword = next((k["text"] for k in cfg.get(cfg.keywords) if k.get("enabled", True)), self.tr("keyword"))
        show_tray_message(self.tray, self.tr("Keyword detected: {keywords}").format(keywords=keyword),
                          self.tr("This is how a keyword alert looks."), app_icon(), silent=not cfg.get(cfg.keywordSound))

    # -- language ---------------------------------------------------------------
    def _offer_restart(self) -> None:
        """Settings → Language changed: it applies when the app starts, so offer to restart now."""
        if getattr(self, "_restart_bar", None) is not None:
            self._restart_bar.close()  # (one bar, however often the language is changed)
        bar = self._restart_bar = show_infobar(
            "info", self.tr("Restart to change the language"),
            self.tr("The new language is used the next time the app starts."), self, duration=-1, with_buttons=True)
        button = PushButton(self.tr("Restart now"), bar)
        button.clicked.connect(self.restart)
        bar.addWidget(button)
        bar.closedSignal.connect(lambda: setattr(self, "_restart_bar", None))

    def restart(self) -> None:
        """Quit and start a new copy of the app (as it was started, without --start or --minimized). The new
        copy starts only once this one has shut down (closeEvent): the model released and everything saved."""
        args = [a for a in sys.argv[1:] if a not in ("--start", "--minimized")]
        if not getattr(sys, "frozen", False):
            args = [sys.argv[0], *args]  # from source: the script (app/main.py or AppLiveCaption.pyw)
        self._restart_args = args
        self.close()

    def changeEvent(self, e):  # noqa: N802 - Qt override
        super().changeEvent(e)
        # Settings → Minimize to tray: a minimized window leaves the taskbar; the tray icon brings it back.
        if (e.type() == QEvent.Type.WindowStateChange and self.isMinimized() and cfg.get(cfg.minimizeToTray)
                and hasattr(self, "tray") and self.tray.isVisible()):
            QTimer.singleShot(0, self._hide_to_tray)  # (after Windows has finished minimizing it)

    def _hide_to_tray(self) -> None:
        if (not self.isMinimized() or not cfg.get(cfg.minimizeToTray)
                or not self.tray.isVisible() or not self.tray.isSystemTrayAvailable()):
            return
        self.hide()
        if not cfg.get(cfg.trayHintShown):
            cfg.set(cfg.trayHintShown, True)
            self.tray.showMessage(APP_NAME, self.tr("Minimized to tray. You can change it in Settings."),
                                  app_icon(), 6000)

    def closeEvent(self, e):  # noqa: N802
        self.settings_page.summary_panel.abort()
        self.summary_service.disable()
        self.settings_page.close()
        if cfg.get(cfg.rememberWindow):
            cfg.set(cfg.mainGeometry, bytes((self._expanded_geometry or self.saveGeometry()).toBase64()).decode("ascii"))
        if self.immersion.media:
            self.remember_media()
            self.immersion.media.unload()
        self.immersion.workspace.shutdown()
        self.overlay.save_geometry()
        self.overlay.close()
        self.tray.hide()
        self.models_page.shutdown()
        self.controller.shutdown()
        super().closeEvent(e)
        if getattr(self, "_restart_args", None) is not None and not QProcess.startDetached(sys.executable,
                                                                                            self._restart_args):
            log.error("Couldn't restart: %s %s", sys.executable, self._restart_args)
        QApplication.quit()
