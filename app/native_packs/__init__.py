"""Trusted native packs ship with the app. No imports from user settings."""
from types import MappingProxyType

from .en import PACK as DEFAULT

PACKS = MappingProxyType({DEFAULT.code: DEFAULT})


def resolve(code):
    return PACKS.get(code, DEFAULT) if isinstance(code, str) else DEFAULT
