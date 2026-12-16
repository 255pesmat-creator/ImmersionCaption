# ImmersionCaption

Practice Japanese with English help while watching a video, listening to a podcast or following live audio. Save words with the sentence you heard, then review them locally or send them to Anki.

**[Windows playtest · 0.13.3 Alpha](https://github.com/255pesmat-creator/ImmersionCaption/releases/tag/v0.13.3-alpha)** · [Stable release](https://github.com/255pesmat-creator/ImmersionCaption/releases/latest) · [First session](START-HERE.txt) · [Give feedback](https://github.com/255pesmat-creator/ImmersionCaption/issues/new?template=playtest.md)

![Japanese captions with inline English hints and readings](docs/immersion.png)

## Getting started

1. Download the **Portable ZIP** and extract it to a writable folder, or run **Setup** for your Windows account. Both builds are unsigned. Compare the SHA-256 hash of the download with the release checksums. Python is included.
2. Pick Japanese, Live and Whisper Base for a first session. The app downloads study tools and speech recognition separately. Larger models need more memory and disk space.
3. Open an audio or video file in Immersion. Choose a layout, adjust the hint density and toggle furigana or spoken-word highlighting. Hover to look up a word. Click to keep its definition visible.
4. Save a word from the dictionary or right-click a completed caption to save the whole sentence. Open **Saved** to edit notes and meanings, hear the sentence or trim the word recording.
5. Optional. Choose **Cards & deck** to preview a card, then export an Anki package. For direct sending, install [AnkiConnect](https://ankiweb.net/shared/info/2055492159), restart Anki and choose a test deck. Shift-click for a range or Ctrl-click to select individual cards. Clear filters to send the entire library.

![Customizable Anki card with a Japanese word and sentence](docs/cards.png)

## Requirements and limitations

- Windows 10 or 11 x64 with an audio output. A CPU can run Base (about 150 MB of model data). A compatible NVIDIA GPU can speed up larger models. Allow several GB for Large V3 and acceleration libraries. Performance depends on your hardware and other running programs.
- Live audio and local files work without a virtual audio driver. Synchronized system capture requires [VB-CABLE](https://vb-audio.com/Cable/) and a 48 kHz stereo output. If you enable automatic routing, Stop should restore the previous output. Check Windows audio settings if playback goes silent.
- [Discussion summaries](app/summary/README.md) use a separate CPU runtime and Qwen3 model (about 1.1 GB). They are disabled by default. Optional native recordings and the Mei voice are in Settings → Languages.
- Captions, definitions, timing and summaries can contain mistakes. Review saved material before studying it. Japanese is the featured learning pack and English is the assistance language.
- Updating from 0.9.2? Back up both profile folders first. Install Japanese 1.5.1 from Settings → Languages if prompted. Older packs and settings can remain on disk. The stable update channel skips alpha builds.

## Privacy and storage

Speech recognition and optional summaries run locally. Setup, component downloads and optional update checks contact their download hosts. Direct Anki export connects to AnkiConnect on this PC. Anki has its own sync settings. History, notes and saved recordings can contain personal information. Exported files can include notes and recordings.

Setup stores data in %APPDATA%\ImmersionCaption and %LOCALAPPDATA%\ImmersionCaption. Uninstalling leaves that data in place. Portable keeps its profile beside the executable when writable. Keep the portable marker file and back up the entire folder before replacing it. Do not share a used portable directory. Share the original release ZIP.

## Run from source

Use Windows x64 and Python 3.12. Run these commands in PowerShell from the project folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-ja.txt
.\.venv\Scripts\python.exe -m app.immersion.packs.ja.jmdict --install
.\.venv\Scripts\python.exe AppLiveCaption.pyw
```

Install Mei from **Pack downloads**. For the automated tests, run the following command.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Build a Windows release

Install Inno Setup 6, prepare the Python environment and dictionary as above, and run the following command.

```powershell
.\.venv\Scripts\python.exe tools/release.py
```

This builds Setup, the portable ZIP and checksums. The app pins separately hosted language and voice archives by digest. For this alpha the Japanese archive is a separate release asset. See [language pack architecture](app/immersion/README.md).

## Credits and license

ImmersionCaption is an independent fork of [AppLiveCaption by Ender Yang](https://github.com/EnderDragonEP/AppLiveCaption), based on revision a1e134e. The fork adds the immersion workspace, buffered playback, language packs and pronunciation. See the [GNU GPL v3 license](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md) for attribution and component terms, including JMdict, Sudachi and the Mei voice.
