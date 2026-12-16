"""Shared packaged application and tray icon."""
from PySide6.QtGui import QIcon
from ..paths import resource_dir


def app_icon() -> QIcon:
    return QIcon(str(resource_dir() / "assets" / "app.ico"))
