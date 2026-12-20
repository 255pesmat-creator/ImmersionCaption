# ImmersionCaption architecture audit · v0.17.0

19 December 2026 · Local development baseline

**Follow-up in v0.17.1** — Findings 1 and 2 were addressed after this baseline. See [Saved identity tests](../tests/test_saved_identity.py). The observations below describe the original v0.17.0 behavior.

**Recommendation.** Keep the desktop application, optional extension and shared Python services. Fix save identity and packaging reproducibility first. Establish a session data contract before building transcript search. A rewrite or a second persistent transcript database would add risk without resolving the observed problems.

## Scope and evidence

Static review covered the active source tree, build metadata, browser bridge, storage, timeline, history and UI boundaries. A syntax pass parsed 133 Python files under app, packs and browser_overlay (23,649 lines). Tests and the browser labs live outside those runtime paths. This review included local database experiments and a recovery rehearsal. It did not measure recognition accuracy, test audio routing on hardware, run a live browser session, modify real decks or certify a Windows installer.

## How data moves

| Path | Current ownership | Boundary to preserve |
| --- | --- | --- |
| System audio | Capture and ASR worker → controller → timed or immediate final events | Audio callbacks own the playback clock. UI and model work stay off callbacks. |
| Local files | Media player and subtitle session → controller → shared caption views | Seek through LocalPlayer.seek. Keep media position in seconds at the data boundary and convert to milliseconds at the player. |
| Desktop captions | CaptionModel, ImmersionPage, Workspace and optional movie view | Share source text and time spans. Keep the user's layout independent of session data. |
| YouTube | Content scripts → service worker → native messaging → Captions and installed pack | Browser owns player time and opt-in capture. Keep SQLite access and AnkiConnect outside the YouTube page. |
| Learning | Learning pack → source definitions and readings. Native pack → assistance language and translation | Keep language rules in packs. Keep timing, storage, shortcuts and navigation generic. |
| Saved and Anki | app/core/saved.py → desktop Saved and browser library → app/core/anki_export.py | Preserve a useful offline library. Sending is explicit. Reviews remain in Anki. |

## Findings in priority order

### 1. Bind delayed results to an immutable save identity · high · reproduced

In app/core/saved.py, attach_sentence matches language, word and sentence. In an isolated database, saving text, deleting it, recreating the identical entry and completing the first capture attached the old audio to the new entry. The existing guard prevents creating a deleted row, but cannot distinguish re-creation. The translation worker also needs a stable identity across asynchronous work.

**Next patch.** Give every new example an immutable opaque ID. Return the ID with the text-save acknowledgement, bind pending work to it, and update only missing fields. Preserve a user's manual translation and trimmed audio. Test deletion, immediate re-creation, navigating away, two tabs, retrying after a missed start and finishing in a different order. Migrate old rows transactionally with a tested rollback.

### 2. Make browser previews and export agree · high · reproduced

browser_overlay/library.py hashes the public row. saved.items returns byte counts for clips. An empty-to-populated clip changed the token in the experiment. Replacing an 800-sample word clip with a different 800-sample clip produced exactly the same token. The current selection can also retain an older token when delayed translation or capture finishes. Rejection on an outdated reference is preferable to exporting unintended data.

**Next patch.** Increment a revision in the same transaction as each update, including replacement of same-sized media. Validate identity and revision again at export. Re-read changed items, preserve unaffected selections, and ask for review of changed previews. Avoid hashing every audio blob on every search. Test exporting during pending audio, manual edits, and duplicate skips.

### 3. Recovery and distribution depend on the working tree · high · confirmed

The pre-change checkout had 135 short-status entries including grouped directories. Git listed no tracked files for browser_overlay, packs, app/core/saved.py or app/ui/immersion_page.py. A commit of tracked changes alone would omit essential behavior. The desktop version was 0.15.10 and the extension 0.16.11. Version metadata is aligned in this milestone. The release download links intentionally remain tied to the older public playtest.

browser_overlay/native.cmd starts a checkout-relative virtual environment. register.py writes a per-user native host manifest with an absolute path. Moving the checkout can break browser startup even when the desktop runs. The unpacked browser and installed desktop may also resolve different model directories.

**Before publishing.** Inventory and review missing source, including pack licenses. Exclude profiles, generated manifests containing local paths, recordings, models and lab data. Build from a fresh checkout. Verify a packaged helper, extension ID and allowed origin, profile resolution, first-run and upgrade. Compare desktop and manifest versions automatically. Do not stage the whole workspace indiscriminately.

### 4. Separate transcript retention from the visible caption window · high for transcript work

app/ui/caption_model.py defaults to 200 final lines and removes older time spans. app/ui/immersion_page.py evicts clips over 8 MiB, about 262 seconds of continuous 16 kHz mono 16-bit PCM before other limits. This is a cache, not a guarantee of replay availability. app/core/history.py stores start, end, text and wall time. The controller appends finalized lines and periodically writes a full JSON session. The history rows lack stable media identity and translation fields. app/ui/shortcuts.py already implements sentence replay using recent spans.

**Design.** Subscribe to the final-event path in app/core/controller.py. Keep a session-owned sequence of small records with source ID, generation, row ID, media interval, source text and optional translated text. Index normalized search strings lazily. Use stable media/cue IDs when revisiting a file. Treat repeated speech at different times as distinct. Associate late translations by ID. Render a window of results, with an independent follow/selection cursor. Never search by reparsing display HTML.

For files, request a seek through the existing media controller. For buffered input, query the actual retained range at click time. For plain live audio allow text review only. Keep session clearing independent from explicit bookmarks and clearly distinguish it from deletion of persisted History. Stay within current storage consent. Test 10,000 lines, a seek during search, source replacement, and a summary requested while reviewing earlier dialogue.

### 5. Keep browser processing bounded · medium · code review

extension/sentence.js allocates 640,000 bytes for a 20-second PCM ring per enabled player at 1×. This excludes browser capture overhead, temporary base64 copies and models. It caps pending clips at 16 and clears them on discontinuities. extension/service.js serializes translation requests via a promise chain. There is no explicit queue length or coalescing. Each fallback starts a native helper and loads the local CPU Base model. browser_overlay/saved_translation.py assumes a particular model folder name. Caption timing is estimated when no usable source timing exists.

**Next checks.** Test a burst of 20 saves with missing English, count worker starts, latency and peak memory. Coalesce repeated jobs per entry, bound outstanding work and offer retry. Keep disabled capture idle. Compare actual speech onset and offset against word clips and sentence clips, including background music and overlap. Preserve original manual corrections. Test whether a named local model resolves from installed and source profiles.

### 6. Scale search using evidence · medium · measured

browser_overlay/library.py reads all metadata into Python on each list, search, edit or export request. Only the response is paged to 32 rows. app/ui/saved.py also keeps a client-side list. The following local measurements used synthetic SQLite text rows, no clips, one warmup and the median of five in-process calls to handle. Times exclude helper startup, IPC, browser rendering and real-world dictionary content.

| Rows | First page | No-match query |
| ---: | ---: | ---: |
| 100 | 1.01 ms | 0.98 ms |
| 1,000 | 3.93 ms | 4.68 ms |
| 10,000 | 32.69 ms | 44.72 ms |

Keep substring search for Japanese. Move ID lookups and pagination into shared queries first, measure full interaction latency, and preserve case folding before considering a separate search engine. A standard whitespace token index can miss Japanese substrings. Keep the session transcript independent of Saved.

### 7. Limit UI coupling and language assumptions · medium · code review

app/ui/workspace.py (1,401 lines) combines lookup, dock panels, video controls and layout state. main_window.py (1,186) and immersion_page.py (841) coordinate media, settings, render caches and navigation. These are change hotspots. Start by extracting playback capabilities and session queries behind small tested interfaces. Keep layout persistence unchanged during that work.

The desktop has separate study and native packs, but browser_overlay/model.py selects Japanese explicitly, toggle.js selects Japanese and English, and the translation helper uses the default native pack. Before expanding languages, pass a supported pair and capabilities through the bridge. Test missing packs and disabled controls. Avoid adding a second set of hard-coded language branches.

## Validation and recovery

The pre-change local snapshot contains 14,704 verified archive entries across four archives. SHA-256 was recomputed from uncompressed bytes and profile SQLite backups passed quick_check. A temporary restore of app, packs, browser_overlay and tests recovered 202 files and parsed 168 Python files. Git HEAD is present. This was a sample recovery, not a clean-machine launch. Keep a separate private off-device copy.

The first isolated discovery run ran 272 tests. All 31 errors and three failures came from test_contextual_lookup with no Japanese dictionary installed. The suite needs a documented fixture or an explicit prerequisite check. A clean profile should still test the no-pack path separately.

**Rerun result** — 272 tests passed in 79.6 seconds with a copy of the project's dictionaries in a fresh temporary profile. The runner reported 53 uncollectable objects at interpreter shutdown. Investigate object lifetimes with repeated open/close tests before drawing conclusions about sustained memory use.

To reproduce, point ALC_DATA_DIR at a fresh temporary folder, copy dictionaries into it, set QT_QPA_PLATFORM to offscreen and run `.venv\Scripts\python.exe -B -m unittest discover -s tests -v` from the source root. Keep these overrides local to the test process. The desktop suite does not cover a live YouTube player or real Anki writes.
