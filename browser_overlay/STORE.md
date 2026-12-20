# ImmersionCaption 0.17.7 · Chrome Web Store submission guide

**Status · unpublished Web Store draft.** The uploaded extension is 0.17.7. The 0.17.8 Windows companion accepts its assigned ID and the separate unpacked ID. Keep it out of review until the assigned store ID works with the published companion, the privacy policy is public and the content permissions below have been resolved.

## Suggested listing

**Name** · ImmersionCaption

**Summary** · Study Japanese on YouTube with furigana, word lookups and saved examples. Requires the ImmersionCaption Windows app.

**Category** · Education / learning, using the closest dashboard category. Start with unlisted distribution. Anyone with the listing URL can install it.

### Description

Learn Japanese with the sentences you hear on YouTube. ImmersionCaption adds interactive study captions to videos that already have Japanese subtitles.

Requires the ImmersionCaption Windows companion with Web Store support and the Japanese language pack. The Windows helper runs on demand. You can close the desktop window while you watch.

• Click IC on a YouTube watch page. Choose how often to see inline English hints.
• Read kanji with furigana or switch kana to rōmaji.
• Hover over a word to check its meaning. Save it with the sentence, or choose how often you want help with it.
• Switch to full English when an English subtitle track is available.
• Revisit examples in Saved, customize card layouts and export to Anki. Direct sending requires AnkiConnect.
• Install optional pronunciation and discussion summary components in the desktop app.

The overlay uses available caption tracks, including supported automatic Japanese captions. Accuracy and availability vary. It does not transcribe YouTube videos without Japanese captions.

Caption processing uses the local companion. Optional sentence audio is initially off. If enabled, it buffers up to 20 seconds of player audio at normal speed and can save clips with your examples. Only use material you are authorized to access and save.

ImmersionCaption is an independent learning tool. It is not affiliated with YouTube, Google or Anki.

## Privacy and permissions worksheet

Single purpose — Help people study Japanese vocabulary in context using interactive captions and a local review library.

| Request | Why the extension uses it |
|---|---|
| storage | Remember caption consent, display preferences, audio option, recap placement and shortcuts locally. |
| nativeMessaging | Connect to the installed Windows helper for the Japanese pack, local definitions, pronunciation, summaries, saved examples and user-requested Anki operations. |
| scripting | Run a bundled function in the YouTube player page context to locate the current video's Japanese and English caption tracks. |
| https://www.youtube.com/* | Place player controls and follow watch-page changes within YouTube's single-page navigation. Read the active video ID, timing and selected subtitle tracks when studying, and access player audio only if enabled. |

All extension scripts are bundled. The injected function is packaged in service.js. Track XML is read as data. No extension executable code is fetched remotely. The separate required native program can install its own language packs, models and components. Disclose that dependency in the listing and to reviewers.

Review the dashboard against the actual data flows. Relevant categories include web history (current video address and ID), website content (captions and optional audio), user activity (playback, hover, controls and assigned shortcuts), and user-entered study content. The browser uses its normal YouTube session for same-site caption requests. No developer analytics or advertising service. Local storage also requires disclosure. Review the text in privacy.html against the release and host it over public HTTPS before entering its URL. Verify public contact details and all dashboard attestations.

## Draft to unlisted release

1. Build with Python 3.12 and Pillow using python tools/build_web_store.py. Only upload the Chrome ZIP in dist/v0.17.7/web-store. Screenshots, the Windows executable, the development manifest key and machine-specific native-host.json stay outside the ZIP.
2. Reuse the existing draft faonihhkkbbllpbgpdikbeehcoloehcl in the [developer dashboard](https://chrome.google.com/webstore/devconsole). Do not create another item.
3. The assigned ID in app/browser_host.py was verified against the dashboard public key. Keep the unpacked extension key unchanged. The helper accepts only the two explicit origins. Test the dashboard public key in a temporary copy of the store build to reproduce its ID before review.
4. Rebuild the Windows installer, install in a clean Windows account and verify setup, repair, uninstall and recognition of both IDs in separate profiles. The old v0.15.3 installer and a build with an empty STORE_ID cannot connect to the store version. Publish a compatible Windows companion, source and checksums. Verify the setup page's releases link and the Japanese download. Provide a direct Windows installer URL and an authorized sample video in reviewer instructions.
5. Host privacy.html publicly, check the support page and attach the four 1280×800 images. They show the extension UI using an original sample lesson and synthetic library entries. Use an accurate caption for each. Do not present them as footage from a third-party channel.
6. Resolve rights before submission. The build requests full tracks through the player-provided timed-text endpoint on activation and may repeat this on video changes. It also includes optional local audio clipping. Review [YouTube's terms](https://www.youtube.com/static?gl=US&template=terms) on automated access and copying, and [Web Store policies](https://developer.chrome.com/docs/webstore/program-policies/policies) on unauthorized downloading. Local processing, user consent and unlisted visibility do not establish permission. Obtain the necessary authorization or redesign affected features before review. Rebuild, retest and update disclosures for any change.
7. Select unlisted distribution and deferred publication. Review all declarations, then submit only when authorized. Upload updates to the same item with an increased version.

## Reviewer steps

Use Windows 10/11 x64 and a clean Chrome profile. Install the compatible companion with browser registration enabled, then install Japanese. Leave the unpacked copy disabled in this profile. Open the store extension setup page. Click Check connection, confirm Japanese ready and choose Allow local caption processing. No ImmersionCaption account is required.

Open the authorized Japanese-captioned sample on a normal YouTube watch page. Refresh the tab if it was open before installation. Click IC, hover a word and save it. Open Saved with Alt+Shift+L or the bookmark control. Verify the sentence and the word. Open Setup from Saved to withdraw consent and confirm the overlay stops. Optional audio, speech models, summaries and Anki are unnecessary for this basic check.

## Official references

[Store submission](https://developer.chrome.com/docs/webstore/publish) · [Image specifications](https://developer.chrome.com/docs/webstore/images) · [Extension identity](https://developer.chrome.com/docs/extensions/reference/manifest/key) · [Native messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging) · [Data disclosure](https://developer.chrome.com/docs/webstore/program-policies/user-data-faq) · [Distribution](https://developer.chrome.com/docs/webstore/cws-dashboard-distribution)
