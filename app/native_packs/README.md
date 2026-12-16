# Native assistance packs in v0.11.0

English ships inside the executable. It uses the loaded Whisper backend and requires no downloads. Settings → Languages shows the active native language. UI localization, spoken language detection and the Japanese learning pack retain their own settings.

## Startup and compatibility

The registry in __init__.py contains trusted bundled packs only. The configuration reads Assistance.NativeLanguage once at startup. Missing or unknown codes resolve to English. Keep English first in the options list for validation. A saved code never supplies a Python import path.

Existing panel IDs, signals, calibration fields and saved profiles retain their English identifiers. The Japanese vocabulary resources still provide English meanings. The preview panel displays the target language. No summarization engine runs.

## Extending the registry

Define a NativePack with a unique code, display name, translation provider and summary instruction. Register the pack explicitly and test with a separate profile. The provider target must match the pack code. The current live translation flag selects Whisper's English task. A different live target needs a corresponding translation implementation before enabling it.

Verify bilingual dictionary coverage, inline word selection and model calibration before shipping another language. Downloads, switching during setup and full interface localization remain separate work. The mock second provider in tests/test_native_packs.py only exercises the contract.

