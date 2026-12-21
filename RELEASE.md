# ImmersionCaption 0.17.8 · Windows playtest

**[Download Windows Setup](https://github.com/255pesmat-creator/ImmersionCaption/releases/download/v0.17.8-alpha/ImmersionCaption-0.17.8-Setup.exe)** · [Portable ZIP](https://github.com/255pesmat-creator/ImmersionCaption/releases/download/v0.17.8-alpha/ImmersionCaption-0.17.8-Portable.zip) · [Checksums](https://github.com/255pesmat-creator/ImmersionCaption/releases/download/v0.17.8-alpha/SHA256.txt)

For Windows 10 or 11 x64. Both builds include Python and are unsigned. For a normal installation choose Setup. Back up your profile and close the previous version before upgrading. For portable use, extract the entire ZIP into a writable folder. Keep the portable marker beside the executable.

## What's new since 0.15.3

- Study Japanese captions in Brave with dictionary lookups, saved vocabulary, pronunciation, optional summaries and Anki export. The Windows helper runs on demand.
- Switch kana to rōmaji in the Japanese pack, customize word assistance and reuse your saved examples across desktop and browser.
- Adjust saved word audio and review the sentence translation. Audio boundaries are estimates and may need manual adjustment.
- Use available subtitles for local playback, change the level of English assistance and switch temporarily to English with T.

## Enable the YouTube extension

### First, connect the Windows app

1. Install **ImmersionCaption 0.17.8** with the optional YouTube helper selected. If you use the portable ZIP, extract it to a permanent writable folder first.
2. Install **Japanese** during first-run setup or in **Settings → Pack downloads**. You don't need Python, a speech model or a virtual audio cable for the subtitle overlay.
3. Open **Settings → Browser integration**. Check that the helper is registered for your Windows account. For portable installs or a missing registration, click **Register or repair helper**.

Choose **one** of the following methods per browser profile. If you switch editions, disable the previous one first to avoid duplicate controls. Both use the same Windows study library.

### Option A · Chrome Web Store (after approval and publication)

The extension has been submitted for review. If the link isn't available yet, use Option B.

1. In Brave or Chrome, open [ImmersionCaption in the Chrome Web Store](https://chromewebstore.google.com/detail/immersioncaption/faonihhkkbbllpbgpdikbeehcoloehcl). Use the direct link for the unlisted edition.
2. Choose **Add to Brave** or **Add to Chrome**, review the permissions and confirm **Add extension**.
3. On the extension's Setup page, click **Check connection**. When it reports **Japanese ready**, review the [privacy policy](https://255pesmat-creator.github.io/ImmersionCaption/privacy.html) and select **Allow local caption processing** if you agree. To reopen Setup, open **Saved → Setup**.

### Option B · Load the local copy now

1. In the Windows app, open **Settings → Browser integration** and click **Copy extension folder path**.
2. Enter `brave://extensions` in Brave or `chrome://extensions` in Chrome. Enable **Developer mode** and click **Load unpacked**.
3. Paste the copied path into the folder picker and click **Select Folder**. Choose the folder containing `manifest.json`, not the ZIP, installer or GitHub source archive.
4. Confirm **ImmersionCaption** is enabled. Leave the folder in place. After updating the Windows app, reload the unpacked extension on the extensions page.

### Check that it works

Refresh any YouTube tabs that were already open. Play a video with Japanese captions, including supported auto-generated captions. Click **IC** in the player or press **Alt+Shift+I**. Hover over a word to see its definition, then click **Save**. Press **Alt+Shift+L** to open **Saved**. Click **IC** again to stop. The desktop window can stay closed.

- **IC?** — Check that the video offers Japanese captions. Videos without a supported track won't show the overlay.
- **IC!** — Check the Windows helper registration and Japanese pack, then refresh the video. If another installation owns the helper, unregister it there before registering this copy.
- **Audio** — Optional sentence audio starts off. Only use material you're authorized to access and save.

[Privacy policy](https://255pesmat-creator.github.io/ImmersionCaption/privacy.html) · [Report a problem](https://github.com/255pesmat-creator/ImmersionCaption/issues/new?template=playtest.md)

Japanese 1.6.0 is unchanged and retains its original archive name. Existing installations can reuse it. Summaries, voices and speech models are separate downloads. This public playtest stays outside the stable update channel.
