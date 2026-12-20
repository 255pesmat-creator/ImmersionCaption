# Adding a language module

Keep Whisper transcription and the English pass independent of local dictionaries.
Create packs/<code>/pack.json (api 1) and __init__.py exporting module.
The application loads trusted code from its own packs directory at startup.
Do not import from a download folder, profile or the working directory.
The Japanese implementation lives in packs/ja. Source development uses
requirements-ja.txt and dictionaries/jmdict.sqlite3. Run from the project root.

    python -m app.immersion.packs.ja.jmdict --install
    python tools/package_packs.py ja build/staging

The second command produces build/staging/packs/ja without compiling the app.
Deploy to a fresh directory beside the executable and restart. Package only
trusted dependencies for the same Python ABI and platform as the host.
The Windows build includes available packs unless ALC_CORE_ONLY=1.
Pack files run with the same permissions as the host. The download manager validates archives against SHA-256 hashes in app/immersion/pack_store.py. Only distribute trusted packs.

Follow LanguageModule in app/immersion/contracts.py. The UI calls lookup on
a worker with the original sentence, a Python character offset and an optional
Pick. Return a Definition with ordered (label, reading) pairs and meanings,
or None for punctuation. For optional readings, set Definition.language
to the pack code and expose reading_defaults on the module, a mapping of
pronunciation label to default visibility. Labels appear only in Settings.
Keep labels stable across upgrades because they key saved preferences.
The Japanese 1.1 pack requires host 0.8.5 or later.
 Preserve StudyLine.source for offset mapping.

- matches checks whether a caption has usable content. For automatic detection,
  require distinctive evidence. Ambiguous text stays unchanged until Whisper
  supplies a language. Unknown languages retain the source and English feeds.
- analyze returns ordered Entry records with a token and its senses. Token
  spans are Python character indices in the original caption, end exclusive.
  Keep resources lazy and tokenizer or database handles thread-local. Live
  lookups run on background tasks, synchronized lookups on the ASR worker.
- render takes analyzed entries, density, offset, English context and recent
  selections. Return a StudyLine with picks and highlight spans relative to the
  displayed string, or the original text. Keep rendering free of disk access.
- carry preserves only picks still valid in a revised partial caption.
- Preferences use the selected language code. Auto-detect has one profile.
  Avoid global language-specific settings. Do not change playback routing.
- Declare dictionary files and native dependencies in pack.json. Test an
  explicit language, auto-detection, switching while work is pending, missing
  resources, the frozen executable, and both live and buffered playback.

## Optional caption annotations
Japanese pack 1.2 requires host 0.8.6. A module can export caption_readings
with a title and five control specs (label, default, optional choices or bounds).
The feeds choices map display strings to workspace feed IDs. See
packs/ja/furigana.py. The host stores preferences per module and only displays
categories for installed providers. The worker calls annotate(source, script)
for visible lines when enabled. Return ordered, non-overlapping Python offsets
(start, end, label). The host skips replacements and handles wrapping, copy
and word lookup. Keep the script and feed names stable for saved preferences.

## Optional vocabulary filters
Japanese pack 1.3 targets app 0.8.7. A pack supplies vocabulary_choices
(default first), vocabulary_help and filter_entries(entries, choice).
Keep the method cheap and preserve source offsets. The app retains raw
entries for current captions and recalculates density when the filter changes.
Use python tools/evaluate_hints.py for a local warm replay with JMdict installed.

## Optional manual exclusions
Japanese pack 1.4 targets app 0.8.8. The pack implements word_key(token)
and supplies the same stable key plus original start and end offsets in
Definition. A module providing annotated_words(text, script) returns
(start, end, label, keys) records. Any matching reading exclusion suppresses
the span. Language-specific normalization belongs in the pack. The host
stores only explicit flags in Immersion.WordExclusions, grouped by pack code
and word key (1 hide inline hints, 2 hide readings, 4 prefer inline hints).
Flags 1 and 4 are mutually exclusive. Packs with supports_priority = True
accept a preferred keyword argument on render containing eligible word keys.
The pack controls ranking and spacing. Clearing all flags removes the
record. The controls disappear when a provider is absent. Exclusions do not
modify source text, sentence translations or dictionary lookup.

## Optional contextual lookup

A pack can implement lookup_context(text, offset, pick, translation). The host
passes the translation already attached to the same example, or an empty
string. This hook runs in the lookup worker and must not request a translation.
Return a Definition with context_gloss set only when supported by the sentence.
Keep all dictionary meanings for the expanded view. Packs without this hook
continue using lookup(text, offset, pick).
