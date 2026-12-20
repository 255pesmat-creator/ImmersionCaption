from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication
from qfluentwidgets import BodyLabel, PushButton, TitleLabel
from app import browser_host as host


def populate(section):
    section.addWidget(TitleLabel("Browser integration"))
    def label(text):
        item = BodyLabel(text)
        item.setWordWrap(True)
        section.addWidget(item)
        return item

    def button(title, fn):
        item = PushButton(title)
        item.clicked.connect(lambda: fn())
        section.addWidget(item)
        return item

    state = label("")
    label("The YouTube extension starts a local helper on demand. It shares your saved words, "
          "preferences and installed packs. The desktop window can stay closed.")
    def refresh():
        try:
            state.setText(f"Helper · {host.status()}\nBundled extension · {host.package()['version']}\n{host.last_contact()}")
            own = host.owner() == host.MANIFEST
            disable.setEnabled(own)
            enable.setEnabled(own or host.owner() is None)
        except (OSError, ValueError, KeyError, ImportError) as exc:
            state.setText(f"Browser integration unavailable · {exc}")
            enable.setEnabled(False)
            disable.setEnabled(False)

    def change(enabled):
        try:
            host.configure(enabled)
            refresh()
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            state.setText(str(exc))

    enable = button("Register or repair helper", lambda: change(True))
    disable = button("Unregister this helper", lambda: change(False))
    label("One registration supports both the Chrome Web Store and unpacked editions. "
          "Use only one edition per browser profile to avoid duplicate controls. "
          "If the store extension is installed, open its Setup page and check the connection.")
    label("For unpacked testing in Brave, open brave://extensions and enable Developer mode. Choose Load unpacked "
          "and paste the folder path below. For updates, reload the extension and refresh YouTube. "
          "Install Japanese under Pack downloads before using captions.")
    label(str(host.EXT))
    button("Copy extension folder path", lambda: QApplication.clipboard().setText(str(host.EXT)))
    button("Show extension folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(host.EXT))))
    button("Refresh registration status", refresh)
    return refresh
