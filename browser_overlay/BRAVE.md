# v0.17.8 · Brave extension

## Distribution

The unpacked test extension stays in `browser_overlay/extension`. Use a separate profile for the store edition. Run `python tools/build_web_store.py` from the project root with Pillow installed to build the draft. See [the submission guide](STORE.md) before uploading. Windows v0.17.8 supports both the unpacked ID and the assigned Web Store ID. The store listing is still a draft. Keep the two editions in separate profiles. An older installed helper needs an upgrade and registration repair before the store identity can connect.

## Setup on Windows

1. Leave the YouTube helper checked in Setup. Install Japanese during setup
   or from Pack downloads. No separate Python installation is required.
2. Open Settings > Browser integration. If using the portable build,
   register the helper there. Choose Copy extension folder path.
3. Open brave://extensions in Brave. Enable Developer mode, choose
   Load unpacked and paste the folder path into the folder picker.
4. Refresh YouTube and click IC on a video with Japanese captions.
   The desktop window can stay closed. Opening Saved also tests the helper.
5. Refresh registration status to see the last extension contact time.
   After upgrades, reload the extension and refresh open YouTube tabs.
   Before moving a portable build, unregister its helper. Remove the
   extension in Brave when you no longer use it.

The Windows installer registers the helper for the current account using the extension's fixed ID. The executable runs in native messaging mode only for that extension origin. The app keeps the last reported extension version and contact time locally. Registration status does not indicate an active tab. Uninstalling Setup removes its own registration. A different installation's registration is preserved. To change copies, unregister the previous helper first and load the new extension folder.

## Saved library

New saves use the desktop audio trimmer, including when the capture finishes later. Existing clips stay intact. Check word timing manually when speech runs together.

The first access to Saved assigns existing examples permanent IDs and revisions in one local transaction. Restart the desktop app and refresh open YouTube and Saved tabs after updating. If another window changes a selected entry, review and reselect that entry before export. Other selections are retained. A pending clip cannot attach to a deleted and recreated example.

With sentence audio enabled, vocabulary saves also extract a word clip from the recording. The extension uses timed subtitle segments when available and estimates boundaries otherwise. Use **Word audio** in desktop Saved to correct an estimate. Overlapping captions are capped at the next start, and the app trims excess silence on new saves.

Matched English subtitles take priority. If English is missing and a recording is available, a temporary local CPU helper uses installed Whisper Base. It never downloads a model. Refresh Saved after translation finishes. Manual translations and existing recordings are preserved.

Refresh existing YouTube tabs once after reloading the extension. T for English starts with Japanese visible on each video. Choose Hold or Toggle in Shortcuts.

Click the bookmark beside IC in the YouTube player or press **Alt+Shift+L**. The local extension tab uses the desktop Saved database. Play a word or sentence on demand. Missing recordings have disabled controls. Search, edit definitions, translations and notes, or select entries with Ctrl-click and Shift-click. Shift ranges apply to the current page. Select all results includes every page. Refresh clears the selection and loads the latest entries.

Use the checkboxes below the selected word or open **Inclusions & exclusions**. Search or filter by assistance type, focus or hover over a word to see its definition, and adjust translation priority or reading visibility. Reset restores default assistance for that word.

**Set word timing** opens a sentence recording. Drag over the waveform or enter start and end times, preview the result, then save a 0.05–10 second word clip. This updates only that example's word audio. **Delete example** asks for confirmation and removes the displayed example and its recordings from the shared library. Other selected examples, word preferences and cards already imported into Anki stay unchanged.

Use the updated desktop build for two-way preferences. The shared helper imports legacy browser rules once, retaining desktop translation choices in a conflict and preserving hidden readings from either source. Isolated test and portable profiles remain independent.

In **Anki**, place each field on Front, Back, Both or Off, including the two recordings independently. Check the preview and select **Save template & deck**. Refresh desktop Saved to pick up the changes. Export a package to the configured folder without opening Anki, or open Anki with AnkiConnect, load decks and confirm a direct send. Sending is one-way. Folder selection and the desktop connection mode remain desktop settings.

**Learning → Save sentence audio** is off by default. Enabling it remembers your choice for future overlays. It buffers only the active video element at normal speed, using a 20-second in-memory ring (640,000 bytes of mono PCM). Save from the dictionary or Shift-click a word. Text is saved immediately. Let playback reach the end of the caption to attach its audio. This follows subtitle boundaries, which may split a sentence or include background sound. Refresh the desktop Saved page to see the clip and choose Play sentence.

Only capture audio you have permission to use. No microphone or system mix is used. Seeking, changing speed, ads, changing videos and disabling capture discard incomplete clips. If you missed the start, replay from just before the caption and save again to fill missing audio. Existing audio stays intact. Unavailable or protected streams, silence and captions longer than the buffer fall back to text. Turning buffering off also stops capture in other open overlays.

This optional unpacked extension works in normal YouTube watch tabs. The earlier disposable-window launcher remains available. The packaged helper shares the desktop runtime and Japanese pack. Basic subtitle overlays require no speech model.

## Use

Click IC in YouTube player controls, use the toolbar action, or press Alt+Shift+I. Click again to stop. An ellipsis indicates loading. IC? means no Japanese captions could be loaded. IC! means the local helper disconnected. Reload any YouTube tabs that were already open at installation.

Hover the overlay IC control to adjust inline hints, density, furigana, dictionary, estimated word timing and English. Settings are stored in extension-local storage. T switches English when a translation exists. Shift-click a word to save it in the source application's library. Audio is optional. Activation is per tab and resets on full reload. YouTube in-page navigation retains activation and clears the old video.

## Components

The extension reads available Japanese and English tracks from the current YouTube player on activation. It accepts only the same site's timed text path for the current video. No generic website access, open localhost listener, background transcription, provider extension or account credentials are required. Track availability depends on YouTube. No subtitles means no overlay. There is no automatic audio fallback. The native messaging process imports the existing pack and renders requested lines. It exits when its port closes. Only an explicit save writes study material.

For source development only, run register.py using the project virtual environment and load the extension directory in Brave's extension manager. Registration is per user and tied to this extension's ID. Keep the project and virtual environment in place. Removing the extension stops browser access. The native registration is under HKCU Software/Google/Chrome/NativeMessagingHosts/org.immersioncaption.overlay (shared Chromium lookup). The initial test also registered the same host under HKCU Software/BraveSoftware/Brave-Browser/NativeMessagingHosts/org.immersioncaption.overlay. The generated native-host.json is machine specific. Do not publish it.


## v0.16.5 · Shared word preferences

Hover over a word, then move onto the popup to save its example, prioritize it, hide its inline hint or hide furigana. The popup stays on the original word as playback moves on. Click a checked option to undo it. Priority competes for available hint slots at your chosen density. It cannot generate an unavailable definition. Shift-click remains available for quick saves.

The desktop source app and extension helper share word-preferences.sqlite3 in their local data directory. On first use, legacy WordExclusions are imported once, without removing the original config. Each change updates only the relevant flags. The desktop checks for external changes every 1.2 seconds and visible active browser tabs every 1.8 seconds. Existing profiles with separate data directories are independent. Restart an already-running desktop app after upgrading. Refresh existing YouTube pages after extension reload.

## v0.16.6 · Listen and hover pause

Choose Listen in the dictionary popup to hear the word. The desktop pronunciation resolver checks personal recordings, native clips, then the installed pack voice (Mei for Japanese). The helper returns a short mono clip. Brave plays it through an on-demand audio context. It does not record the video. Hover the IC toolbar and select Pause to enable optional pause while reading a definition. Leaving the word and popup resumes only a player paused by this feature. A manual play or seek clears ownership.

This development checkout uses a local .shared-saved marker so the source helper writes to the installed Windows Saved library. The marker is ignored by Git. ALC_DATA_DIR retains precedence for tests. Previous portable libraries stay intact. The source desktop watches for Saved changes while visible. On older builds, leave Saved and return to refresh it. Clear search filters to see new entries.

## v0.16.7 · Discussion summary

With IC enabled, press S or hover IC and choose Summary. The in-player panel recaps up to ten completed Japanese cues from the last 90 seconds of dialogue, anchored to the last completed line. It works while paused and during silence. Seeking clears the result. A recap can describe dialogue before the current position even if you skipped it. It excludes unfinished and later captions. Press Escape or × to close. S during generation cancels the request.

The existing local CPU model loads only on request and stops after inference. The browser extension allows one generation at a time across tabs, independently of the desktop app. A repeat request for identical dialogue can reuse the most recent successful result in that tab. No recap is written to disk. Topic hints are a fallback when the engine is busy, missing, or cannot produce a validated answer. The browser needs a Japanese caption track. No additional browser permissions are required.

## v0.16.8 · Player settings

Enable IC and click the gear next to it in the player controls or press Shift+I. The gear replaces the previous upper-left hover bar.

- Learning controls include hint density, readings, dictionary hover, word highlighting, English, pause on hover and hold for English. A timeout of zero keeps the recap open. Reset summary window restores the initial geometry.
- Captions offers font, text and highlight colors, background opacity, vertical position and size. Use + or = to enlarge and - to shrink.
- Shortcuts lets you select an action and press a replacement key combination. Backspace unbinds, Escape cancels. S requests a summary and T shows English by default. Change Alt+Shift+I separately in Brave's extension keyboard shortcuts. Browser-reserved commands may take precedence.

Drag the recap title bar and use the lower-right corner to resize. The 10-second default starts when the answer is ready and restarts when the pointer leaves. Layout is stored relative to the player. Preferences apply on the next overlay activation in other tabs.
