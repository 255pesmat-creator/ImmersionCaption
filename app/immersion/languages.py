"""Discover trusted language packs next to the application."""
import importlib
import json
import logging
from pathlib import Path

from . import packs
from .pack_store import CATALOG
from .contracts import LanguageModule


def discover():
    modules = {}
    manifests = {p.parent.name: p for p in Path(packs.__path__[0]).glob("*/pack.json")}
    for release in CATALOG:
        try:
            release.cleanup()
        except OSError:
            logging.getLogger(__name__).exception("Pack removal failed")
        if release.component:
            continue
        if release.disabled:
            manifests.pop(release.code, None)
        elif release.folder.is_dir():
            manifests[release.code] = release.folder / "pack.json"
    for manifest in sorted(manifests.values()):
        try:
            meta = json.loads(manifest.read_text("utf8"))
            code = meta["code"]
            if not code.isidentifier() or code != manifest.parent.name or meta["api"] != 1:
                raise ValueError("Incompatible pack")
            packs.__path__.insert(0, str(manifest.parent.parent))
            try:
                package = importlib.import_module(f"{packs.__name__}.{code}")
                module = package.module
            finally:
                packs.__path__.pop(0)
            if module.code != code or not all(callable(getattr(module, k, None))
                                              for k in ("matches", "lookup", "analyze", "render", "carry")):
                raise ValueError("Incomplete language API")
            # A bundled pack feature can also serve earlier downloaded packs.
            from app.paths import resource_dir
            for folder in (manifest.parent, Path(packs.__path__[0]) / code,
                           resource_dir() / "pack_features" / code):
                if (folder / "caption_variant.py").is_file():
                    if str(folder) not in package.__path__:
                        package.__path__.append(str(folder))
                    module.caption_variant = importlib.import_module(package.__name__ + ".caption_variant")
                    module.caption_readings = {**module.caption_readings,
                                               "variant": (module.caption_variant.title, False)}
                    break
            modules[code] = module
        except Exception:
            logging.getLogger(__name__).exception("Skipping language pack %s", manifest)
    return modules


MODULES: dict[str, LanguageModule] = discover()


def resolve(language, text):
    if language and language != "auto":
        module = MODULES.get(language)
        return module if module and module.matches(text, automatic=False) else None
    candidates = [m for m in MODULES.values() if m.matches(text, automatic=True)]
    return candidates[0] if len(candidates) == 1 else None


def analyze(text, language):
    module = resolve(language, text)
    return module.analyze(text) if module else []


def lookup_word(module, text, offset, pick=None, *, translation=None):
    """Pass only the translation already attached to this specific example."""
    lookup = getattr(module, "lookup_context", None)
    if lookup is None:
        return module.lookup(text, offset, pick)
    if translation is None:
        translation = getattr(text, "subtitle_context", None)
    if translation is None:
        translation = getattr(getattr(text, "example", None), "translation", "")
    return lookup(text, offset, pick, translation or "")
