# ImmersionCaption

Practice Japanese with audio from your Windows PC. See the original captions, add English hints to selected words, or show a full English translation alongside them.

**[Download ImmersionCaption for Windows x64](https://github.com/255pesmat-creator/ImmersionCaption/releases/download/v0.9.1/ImmersionCaption-0.9.1-Windows.zip)** · [All downloads and checksums](https://github.com/255pesmat-creator/ImmersionCaption/releases/tag/v0.9.1)

## First session

1. Extract the entire Windows ZIP to a folder you can write to. Open **ImmersionCaption.exe** inside it. Keep the other files beside it.
2. Select **Automatic** and **Set up**. Allow time and disk space for the speech model and optional NVIDIA libraries. You can use a CPU. The Windows ZIP includes the Japanese dictionary and Mei voice. No Python installation is required.
3. Open **Immersion**. In **Settings → Languages**, choose Japanese. Select system audio, play Japanese speech, then press **Start**.
4. Adjust hint density in the session bar. Hover over a word for a preview or click for the dictionary. Press **Listen** to hear a synthesized reading.
5. Stop capture when finished. Use **Layout → Edit layout and modules** to choose which panels appear next time.

## Which download?

| Asset | When to choose it |
| --- | --- |
| Windows ZIP | Recommended. Includes Japanese and the offline Mei voice. |
| Core ZIP | Smaller installation. Add Japanese and Mei through **Pack downloads** in the main menu or **Settings → Languages → Download language packs**. Restart after adding Japanese. |
| Japanese 1.5.0 and Mei 1.0 ZIPs | For offline installation. Leave the archives intact and select **Install from ZIP** in Pack downloads. The filenames retain 0.9.0 because these components are unchanged. |
| Source code | For development. GitHub's automatic source archives do not include the Windows executable. |

The speech model is a separate download in both editions. The Core app supports transcription without a study pack. Japanese is the only study pack in this release. Recordings can be added locally. No speaker recording collection is included.

## Audio, privacy and limitations

Live mode works without a virtual audio cable. Optional synchronized mode buffers audio for 9–12 seconds while captions are processed. It requires a separately installed VB-CABLE driver and compatible 48 kHz stereo devices. It does not delay video. Read the [audio setup guide](START-HERE.txt) before enabling automatic Windows output switching.

Transcription, dictionary lookup and synthesis run locally. Setup and pack downloads need an internet connection. System audio can include sounds from other apps. The app saves transcript history on disk. Windows builds use the ImmersionCaption folders under %APPDATA% and %LOCALAPPDATA%. Create an empty ImmersionCaption.portable file next to the executable before launch for a separate profile.

Machine translations, word boundaries and pitch can be inaccurate. Discussion summaries are a preview. This is an early, unsigned Windows release.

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

To build the executable, run the following command. Copy pack-host.txt next to the resulting executable to enable the release download source.

```powershell
.\.venv\Scripts\python.exe -m PyInstaller AppLiveCaption.spec
```

The [language pack guide](app/immersion/README.md) describes the pack API. The release build also uses the optional Mei component. Set ALC_JA_VOICE_WHEEL to the path of the pyopenjtalk-plus 0.4.1.post10 CPython 3.12 Windows x64 wheel before building to include it. The packaging script checks the wheel digest.

## Credits and license

ImmersionCaption is an independent fork of [AppLiveCaption by Ender Yang](https://github.com/EnderDragonEP/AppLiveCaption), based on revision a1e134e. The fork adds the immersion workspace, buffered playback, language packs and pronunciation. See the [GNU GPL v3 license](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md) for attribution and component terms, including JMdict, Sudachi and the Mei voice.
