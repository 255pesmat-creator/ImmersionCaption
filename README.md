# ImmersionCaption

Practice Japanese with audio from your Windows PC. See the original captions, add English hints to selected words, or show a full English translation alongside them.

**[Download Setup for Windows x64](https://github.com/255pesmat-creator/ImmersionCaption/releases/download/v0.9.2/ImmersionCaption-0.9.2-Setup.exe)** · [Core ZIP and checksums](https://github.com/255pesmat-creator/ImmersionCaption/releases/tag/v0.9.2)

## First session

1. Run the installer. Setup installs for your Windows account and creates a Start menu entry and an optional desktop shortcut. No Python installation is needed.
2. Choose Japanese to install dictionary and reading tools. Add Mei for offline pronunciation. Select Live for immediate listening. The separate synchronized mode requires VB-CABLE.
3. Select **Automatic → Set up** or choose a smaller speech model. Large V3 and the NVIDIA libraries can require about 4 GB of downloads. Watch progress in Models. Setup tests the loaded model with a synthetic Japanese clip.
4. Open **Immersion**, select system audio and press **Start** while Japanese speech is playing. Hover over a word for a preview or click for the dictionary. Press **Listen** for a synthesized reading.
5. Adjust hint density in the session bar. Stop capture when finished.

## Installation and upgrades

- **Setup** is recommended. Close the app and run a newer installer in the same folder to update. Windows Settings → Apps removes the application and keeps your profile.
- **Core ZIP** contains the same application without installation. Extract the whole folder before opening ImmersionCaption.exe.
- **Pack downloads** installs Japanese and Mei on demand. For offline installation, select the [unchanged v0.9.1 release archives](https://github.com/255pesmat-creator/ImmersionCaption/releases/tag/v0.9.1) using Install from ZIP. Restart after adding Japanese from Settings. The first-launch wizard loads new packs immediately.
- **Upgrading from the previous Windows ZIP** reuses normal Windows profile settings, downloaded models and GPU support. If the previous copy bundled Japanese or Mei, install them once from Pack downloads. Separate portable profiles remain separate.
- **Settings → About** checks GitHub for updates. Daily startup checks are optional. Installing an update requires you to open the release and run the installer.

Keep portable paths short. Windows may fail to load native pronunciation libraries in deeply nested folders. See [the setup guide](START-HERE.txt) for audio routing and troubleshooting.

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

## Build a Windows release

Install Inno Setup 6, prepare the Python environment and dictionary as above, and run the following command.

```powershell
.\.venv\Scripts\python.exe tools/release.py
```

The script runs the tests and builds an installer, Core ZIP and SHA256.txt in a new version directory under dist. It refuses to replace an existing build. The language pack catalog pins the separate Japanese and voice releases. See the [language pack guide](app/immersion/README.md).

For maintainers, update the version, README, release notes and setup guide together. Verify a fresh install, upgrade, uninstall and relaunch. Push the tested commit and its matching v-prefixed tag to the project repository. With GitHub CLI authenticated, run the following command from that clean checkout to create a draft, upload and verify the three files, then publish the release.

```powershell
.\.venv\Scripts\python.exe tools/release.py --publish
```

## Credits and license

ImmersionCaption is an independent fork of [AppLiveCaption by Ender Yang](https://github.com/EnderDragonEP/AppLiveCaption), based on revision a1e134e. The fork adds the immersion workspace, buffered playback, language packs and pronunciation. See the [GNU GPL v3 license](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md) for attribution and component terms, including JMdict, Sudachi and the Mei voice.
