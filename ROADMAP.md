# ImmersionCaption roadmap

**v0.17.4 · [Saved audio benchmark](docs/audio-0174/README.md)**

Next, validate continuous speech, quiet endings and music against hand-marked dialogue.

**v0.17.1 · Saved library reliability**

The next release should make a real listening session more reliable. Keep one modular workspace. Presets are editable layouts. Users decide when to request help, capture audio, save an example or send a card to Anki.

[Architecture audit](docs/architecture-0.17.0.md) · [Brave guide](browser_overlay/BRAVE.md) · [Playtest notes template](docs/playtest-0.17.md)

## What is already available locally

- Live Captions, buffered system audio, local media playback, movie view, movable panels, keyboard shortcuts and source-specific model settings.
- Japanese dictionary and readings, word highlighting, manual inclusion and exclusion, selective hints and full English translation. English is the first native assistance pack.
- Optional local discussion summaries, editable Saved examples, sentence and word audio, card templates, offline Anki packages and optional AnkiConnect sending.
- A Brave extension for YouTube with interactive captions, vocabulary, pronunciation, summaries and shared Saved access. Opt-in audio capture is limited to supported playback at normal speed. Word boundaries can be estimates.

This is a source milestone. The public Windows playtest and previous local executables are separate builds. The old desktop and browser version numbers have been aligned. The audit records what was actually tested.

## 1 · v0.17.x · Reliability and playtesting

- [x] v0.17.0 — Preserve the pre-change workspace, establish a recovery procedure and review the architecture.
- [x] v0.17.1 — Bind pending captures and translations to the original entry, detect same-length audio edits and require review of changed selections before export. See [regression coverage](tests/test_saved_identity.py).
- [ ] First patch — reproduce reported saves using authored and auto-generated Japanese subtitles, with and without English. Cover hover pause, saving before the end, late activation, changing videos, ads, seeks and duplicate saves. Verify both audio buttons, English text and exported media. Make the reason for any missing field visible.
- [ ] Measure timing with hand-marked examples of rapid dialogue, overlapping captions, silence, music and repeated words. Track early cuts and extra speech separately for desktop and YouTube. Preserve editable clips and manual translations.
- [ ] Verify recovery when the helper disconnects or a summary, dictionary, model or audio output is unavailable. Confirm disabling optional features releases their resources. Verify system output restoration after stop, normal close and unexpected exit.
- [ ] Profile a 45-minute session on CPU and GPU. Record caption lag, dropped audio, working memory and growth after repeated seeks. Compare the same media with summaries, translation and audio saving independently disabled and enabled.
- [ ] Check pack-specific context errors against a fixed Japanese phrase set. Keep manual choices in control. Validate both the popup and inline hints.
- [ ] Add automated checks for desktop and extension version agreement, complete source packaging and startup from a clean checkout.

**Exit check** — No known loss of a confirmed save, silent replacement of an edit or failure to restore output. Document any capture limitations. Keep a rollback snapshot and repeat the same session after fixes.

## 2 · v0.18.x · Searchable session transcript and interface

### First feature — searchable session transcript

Build an optional panel alongside the existing captions. A learner who heard a phrase 35 minutes ago should be able to find it, replay it if the source allows, look up a word, save an example and return to their place.

1. **Text first.** Index completed lines in session memory. Show timestamp, original text and an optional translation. Search both languages with Unicode normalization, allow Japanese substring matches and show a result count. Keep the search and selected row still as speech arrives. Offer Follow latest and Clear session.
2. **Playback.** Start with local files. Clicking a timestamp uses the existing seek and sentence replay controls. Preserve the previous position for Return. Buffered audio may only seek inside the retained interval. Label expired audio and keep text usable. Live input without replay is text-only. Never imply a missing recording can be recovered.
3. **Learning.** Reuse the popup dictionary, pronunciation, preferences, Save and existing Anki workflow. Keep notes and confirmed bookmarks when clearing a transcript. Later allow a selected passage to be summarized locally.
4. **Browser follow-up.** Bind results to a video ID and seek with the player. Invalidate old results on navigation. Do not include future dialogue in summaries. Review privacy and retention before offering cross-session search.

Keep the index separate from persisted History and the short display cache. Store references to audio availability, never a second recording of the session. Offer explicit retention choices before persisting anything new.

**Acceptance scenario** — In a 45-minute recording with more than 200 captions, find the first line, search English added later, play a result twice, look up a word, save it and return. Verify repeated phrases at different times stay distinct, seeking does not duplicate lines, and an expired live clip remains searchable. Target under 100 ms for a warm 10,000-line local query on a documented test machine.

### Other interface work

- [ ] Unify setting names, unavailable-state explanations, shortcuts and popup behavior across layouts and Brave. Test compact panels, detached video, scaling and keyboard focus.
- [ ] Simplify first-run choices, add editable layout duplication, naming and portable import/export. Keep machine paths, recordings and history out of shared layouts.
- [ ] Improve Saved search, batch selection and export feedback. Consider A–B looping, speed controls and previous/next sentence shortcuts after replay is reliable.

## 3 · v0.19.x · Windows distribution

- [ ] Build from reviewed source on a clean machine. Verify core transcription without optional packs. Test install, upgrade, rollback, offline launch and uninstall with separate temporary profiles.
- [ ] Package the browser helper independently of the developer virtual environment. Document extension installation and removal, permissions and version compatibility. Review model, voice, cable and browser distribution terms.
- [ ] Plan verified updates with opt-in installation, recovery and modest-hardware checks. Publish a GitHub beta only after a separate release decision.

## 4 · v0.20.x and later · Language expansion

- [ ] Pilot Mandarin Chinese as a learning pack with simplified and traditional scripts, segmentation, tones, pinyin, dictionary and pronunciation. Remove it and verify its settings disappear cleanly.
- [ ] Test a second native assistance language independently. Identify supported translation directions, dictionary coverage and model costs before promising a language pair. Evaluate Korean next.
- [ ] Keep spaced repetition, grading and reviews in Anki. Revisit optional synchronization only with explicit user control and a conflict policy.
