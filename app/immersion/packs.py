"""Namespace for trusted, application-local Python packs. Never scan user data or cwd."""
from app.paths import app_dir

__path__ = [str(app_dir() / "packs")]
