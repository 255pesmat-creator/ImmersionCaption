"""Role-specific speech defaults and the shared hardware status in Settings."""
from PySide6.QtCore import Qt
from qfluentwidgets import ComboBox, FluentIcon, PushButton, SettingCard

from ..asr import cuda_libs
from ..asr.hardware import wants_legacy_engine
from ..components import BASE, LARGE
from ..config import NO_MODEL, PREVIOUS_MODEL, cfg, native
from ..models.catalog import get_model, load_catalog
from ..models.storage import is_downloaded
from .download import format_bytes


class DefaultModelCard(SettingCard):
    def __init__(self, window, live, parent):
        self.live = live
        self.setting = cfg.liveDefault if live else cfg.defaultModel
        self.recommended = BASE if live else LARGE
        title = "Live Captions" if live else "Immersion"
        super().__init__(FluentIcon.ROBOT, title, " ", parent)
        self.role = title
        self.host = window
        self.models = window.models_page
        self.candidate = None
        self.pending = None
        self.action = PushButton(self)
        self.action.clicked.connect(self.transfer)
        self.combo = ComboBox(self)
        self.combo.setFixedWidth(148)
        self.combo.setMaxVisibleItems(9)
        self.combo.setPlaceholderText("Change model")
        self.combo.currentIndexChanged.connect(self.choose)
        for widget in (self.action, self.combo):
            self.hBoxLayout.addWidget(widget, 0, Qt.AlignRight)
            self.hBoxLayout.addSpacing(12)
        self.models.downloads.progress.connect(self.progress)
        self.models.downloadFinished.connect(self.finished)
        self.setting.valueChanged.connect(self.changed)
        self.refresh_models()

    def refresh_models(self):
        self.combo.blockSignals(True)
        self.combo.clear()
        for info in sorted(load_catalog(), key=lambda m: m.id != self.recommended):
            tags = []
            if info.id == self.recommended:
                tags.append("Recommended")
            if not self.live and not native.supports(info):
                tags.append("Transcription only")
            tags.append("Installed" if is_downloaded(info) else f"Download {info.size_mb} MB")
            self.combo.addItem("  ·  ".join([info.name, *tags]), userData=info.id)
        self.combo.addItem("Previous selection", userData=PREVIOUS_MODEL)
        self.combo.addItem("None", userData=NO_MODEL)
        self.combo.setCurrentIndex(-1)
        self.combo.blockSignals(False)
        self.describe()

    def describe(self):
        key = self.pending or self.candidate or cfg.get(self.setting)
        info = get_model(key)
        title = info.name if info else "Previous selection" if key == PREVIOUS_MODEL else "None"
        self.setTitle(f"{self.role}   ·   {title}")
        missing = info and not is_downloaded(info)
        self.action.setVisible(bool(missing or self.pending))
        self.action.setText("Cancel" if self.pending else "Download")
        self.combo.setEnabled(not self.pending)
        if self.pending:
            detail = "Downloading…"
        elif missing:
            detail = f"{info.size_mb} MB · Download to use"
        elif info:
            detail = "Installed" + (" · Recommended" if key == self.recommended else "")
        else:
            detail = "Use last model" if key == PREVIOUS_MODEL else "Choose a model before starting"
        if info and not self.live and not native.supports(info):
            detail += f" · No {native.name} translation"
        self.setContent(detail)
        self.setToolTip(f"{self.role} · {title}\n{detail}")

    def changed(self, *_):
        self.candidate = None
        self.describe()

    def choose(self, index):
        if index < 0 or self.pending:
            return
        key = self.combo.itemData(index)
        self.combo.setCurrentIndex(-1)
        info = get_model(key)
        if info and not is_downloaded(info):
            self.candidate = key
            self.describe()
        else:
            self.apply(key)

    def apply(self, key):
        self.candidate = None
        if not self.live:
            cfg.set(cfg.automaticModel, False)
        if cfg.get(self.setting) == key:
            self.host._reset_choice(not self.live)
        else:
            cfg.set(self.setting, key)
        self.describe()

    def transfer(self):
        if self.pending:
            self.models.downloads.cancel(self.pending)
            return
        info = get_model(self.candidate or cfg.get(self.setting))
        if info:
            self.pending = info.id
            self.describe()
            # A background install must not replace the other role's running session.
            self.models.start_download(info)

    def progress(self, key, event):
        if self.pending == key and event.total:
            self.setContent(f"Downloading · {event.done * 100 // event.total}%")

    def finished(self, key, ok):
        if self.pending != key:
            return
        self.pending = None
        if ok and get_model(key) and is_downloaded(get_model(key)):
            self.apply(key)
        else:
            self.candidate = None
            self.describe()
            self.setContent("Download stopped · Default unchanged")


class HardwareCard(SettingCard):
    def __init__(self, window, parent):
        super().__init__(FluentIcon.SPEED_HIGH, "Acceleration", "Checking hardware…", parent)
        self.host = window
        self.gpu = window.models_page.gpu_card
        self.button = PushButton(self)
        self.button.hide()
        self.button.clicked.connect(self.transfer)
        self.hBoxLayout.addWidget(self.button)
        self.hBoxLayout.addSpacing(12)
        self.gpu.progress.valueChanged.connect(self.progress)
        cfg.device.valueChanged.connect(self.refresh)

    def transfer(self):
        if self.gpu.downloading:
            self.gpu.cancel_download()
        elif self.host._gpu_to_offer():
            self.gpu.start_download()
        self.refresh()

    def progress(self, value):
        if self.gpu.downloading:
            self.setContent(f"Installing NVIDIA support · {value // 10}%")

    def refresh(self, *_):
        card = self.gpu
        cpu = cfg.get(cfg.device) == "cpu"
        offer = self.host._gpu_to_offer()
        self.button.setVisible(bool(offer or card.downloading))
        self.setTitle(card.gpu_name or "Hardware acceleration")
        if card.downloading:
            self.button.setText("Cancel")
            self.progress(card.progress.value())
            return
        if offer:
            size = cuda_libs.download_size(wants_legacy_engine(card.gpu))
            self.button.setText(f"Install GPU support · {format_bytes(size)}")
        controller = self.host.controller
        if not self.host._setup_checked and not card.gpu_name and not cpu:
            detail = "Checking hardware…"
        elif self.host._checking_gpu:
            detail = "Checking GPU support…"
        elif cpu:
            detail = "CPU selected · INT8"
        elif card.usable:
            detail = "GPU ready · Automatic precision"
        elif offer:
            detail = "CPU in use until GPU support is installed"
        elif card.gpu_name:
            detail = "CPU fallback · Check GPU support in Models"
        else:
            detail = "CPU · No NVIDIA GPU detected"
        if controller.model_id and controller.compute_type and controller.device:
            detail += f" · Active {controller.device.upper()} ({controller.compute_type})"
        self.setContent(detail)
        self.setToolTip(detail)
