# ImmersionCaption Brave overlay v0.16.3 (experimental)

From the project root, run the following with the desktop app's Python environment and an independently obtained [asbplayer Chrome 1.25.0 package](https://github.com/asbplayer/asbplayer/releases/tag/v1.25.0).

    .venv\Scripts\python.exe -B -m browser_overlay --crx PATH_TO_CRX

Supply a video ID as a positional argument for noninteractive launch. Add --bilingual only for videos with Japanese and English subtitle tracks. Omit the ID for the Windows video and track dialogs. This is an optional source launcher, separate from the installed desktop executable. The local workspace launcher points at the verified provider under BrowserDependencies.

The launcher verifies the package digest, then configures a temporary unpacked copy and a separate overlay extension in a fresh Brave profile. Allow a few seconds for startup. Use one video per window. Close the temporary Brave window to finish. The regular profile is untouched. Avoid signing in or browsing unrelated sites in this session. Temporary directory cleanup is best effort after exit.

Hover IC for controls. Click IC to hide or show captions. Hints switches the original and assisted text. The slider controls density. あ controls readings, 辞 controls dictionary hover and ◉ controls the estimated active word. EN or T toggles the English line where available. T takes precedence over YouTube theater mode on translated lines. Shift-click a word to save it with its sentence in the source app's library. Saves are text only. No audio, Whisper, translation fallback, discussion summary or direct Anki operations run in the extension.

The bridge is local to this computer and uses one-time loopback URLs. The content script clocks captions from the video. The desktop pack renders requested lines and caches up to 32 results. The adapter expects Japanese first and English second. It does not support arbitrary track orders. Timings use reading weights, not audio alignment. Settings are session-local. The overlay does not write a transcript file. External software can have its own cache behavior.

If no captions appear, check that the requested tracks exist, close the temporary window and retry Japanese only. Startup and provider failures are still possible. This experiment has not been cleared for distribution.
