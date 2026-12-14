"""One-screen setup using the same downloads and hardware probe as Models."""
from dataclasses import dataclass
from pathlib import Path
import shutil

from qfluentwidgets import BodyLabel, CaptionLabel, CheckBox, ComboBox, MessageBoxBase, SubtitleLabel

from ..asr import cuda_libs
from ..asr.calibration import PRESETS, recommend
from ..asr.hardware import wants_legacy_engine
from ..models.catalog import get_model
from ..models.storage import is_downloaded, models_dir
from ..paths import local_data_dir
from .download import format_bytes


@dataclass
class SetupChoices:
    gpu_support: bool
    model_id: str
    default_model: str
    automatic: bool


class FirstRunDialog(MessageBoxBase):
    def __init__(self, gpu_offer, gpu_usable, gpu, default_model, parent=None):
        super().__init__(parent)
        self.widget.setMinimumWidth(520)
        self.gpu = gpu
        self.usable = gpu_usable
        self.offer = bool(gpu_offer)
        self.viewLayout.addWidget(SubtitleLabel(self.tr("Speech model and acceleration"), self))
        hardware = f"{gpu.name}  ·  {gpu.total_mb / 1024:.1f} GB VRAM" if gpu else self.tr("CPU mode")
        self.viewLayout.addWidget(BodyLabel(hardware, self))
        self.gpu_box = CheckBox(self.tr("Include NVIDIA GPU support"), self)
        self.gpu_box.setChecked(self.offer)
        self.gpu_box.setVisible(self.offer)
        self.viewLayout.addWidget(self.gpu_box)
        self.mode = ComboBox(self)
        self.mode.addItem(self.tr("Automatic (recommended)"))
        self.ids = [mid for mid in PRESETS if get_model(mid)]
        for mid in self.ids:
            self.mode.addItem(f"{PRESETS[mid]}  ·  {get_model(mid).name}")
        self.viewLayout.addWidget(self.mode)
        self.detail = BodyLabel("", self)
        self.detail.setWordWrap(True)
        self.viewLayout.addWidget(self.detail)
        self.guide = CaptionLabel(self.tr(
            "Setup downloads missing files and tests the model with a local Japanese clip. "
            "Follow progress in Models. You can change the model later in Settings → Speech & Translation."), self)
        self.guide.setWordWrap(True)
        self.viewLayout.addWidget(self.guide)
        self.yesButton.setText(self.tr("Set up"))
        self.cancelButton.setText(self.tr("Skip"))
        self.gpu_box.toggled.connect(self.refresh)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def choices(self):
        index = self.mode.currentIndex()
        install = self.offer and self.gpu_box.isChecked()
        mid = recommend(self.gpu, self.usable or install)
        if index > 0:
            mid = self.ids[index-1]
        elif mid not in self.ids:
            mid = self.ids[-1] if self.ids else ""
        return SetupChoices(install, mid, mid, index <= 0)

    def refresh(self, *_):
        choice = self.choices()
        info = get_model(choice.model_id)
        self.yesButton.setEnabled(bool(info))
        if not info:
            self.detail.setText(self.tr("Restore the default model list in Settings to use setup."))
            return
        size = 0 if is_downloaded(info) else info.size_mb * 2**20
        gpu_size = 0
        if choice.gpu_support:
            gpu_size = cuda_libs.download_size(wants_legacy_engine(self.gpu)) or cuda_libs.DOWNLOAD_SIZE
        reserve = 0
        note = ""
        if choice.automatic and info.id != "whisper-base":
            base = get_model("whisper-base")
            if base and not is_downloaded(base):
                reserve = base.size_mb * 2**20
            note = self.tr("Automatic can switch to a smaller installed model or download Base if needed.")
        device = "GPU" if self.usable or choice.gpu_support else "CPU"
        lines = [f"{info.name}  ·  {device}", self.tr("Estimated download  ") + format_bytes(size + gpu_size)]
        if reserve:
            lines.append(self.tr("Optional fallback  +") + format_bytes(reserve))
        if note:
            lines.append(note)
        try:
            required = {}
            for path, amount in [(models_dir(), size + reserve), (local_data_dir(), gpu_size)]:
                if amount:
                    drive = Path(path.resolve().anchor)
                    required[drive] = required.get(drive, 0) + amount
            for drive, amount in required.items():
                free = shutil.disk_usage(drive).free
                lines.append(f"{drive}  {format_bytes(free)} free")
                if free < amount * 1.1:
                    self.yesButton.setEnabled(False)
                    lines.append(self.tr("Free up space or pick a smaller model."))
        except OSError:
            lines.append(self.tr("Could not check free space. Check the download folder."))
        self.detail.setText("\n".join(lines))
