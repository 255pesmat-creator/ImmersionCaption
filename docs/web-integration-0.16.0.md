# ImmersionCaption v0.16.0 · Brave and YouTube feasibility

**Decision — proceed with an optional companion, starting with playback time and user-supplied captions.** The first useful feature is keeping the existing desktop learning panels in sync with browser media. Automatic transcript access for arbitrary YouTube videos remains unproven. The installed app and its launch shortcuts stay on v0.15.10. This milestone contains research and lab code only.

## What worked

An isolated, headless Windows Brave 159.1.101.66 instance reported Chromium 159 and identified itself as Brave. It loaded a disposable Manifest V3 extension. A generated 12-second, 30 fps WebM carried two external WebVTT tracks containing 12 cues each. All nine local sessions detected both tracks, delivered play, pause, rate-change and seek events and tested 1×, 1.5× and 0.75×. The browser clock held during a 310 ms pause and reported both requested seek times exactly. This tests the reported media clock, not frame-perfect rendering.

The official YouTube IFrame demo was tested separately twice. Both times the API and embedded player reached ready, state 5 (cued) at zero seconds. The player exposed getCurrentTime, seekTo, pauseVideo and getPlaybackRate. There was no autoplay, account, subtitle request or scraping. This test did not connect to a normal youtube.com watch tab or demonstrate continuous YouTube playback, caption availability, audio capture, ads, fullscreen or login behavior.

## Measurements

Three runs per configuration. Entries are medians of per-run summaries. The extension-only path returns messages directly from its worker. The bridge path passes the same clock messages to an authenticated local Python endpoint, then acknowledges them through the worker.

| Measurement | No extension | Extension only | Extension plus Python |
|---|---:|---:|---:|
| Browser private memory at end | 267.2 MiB | 292.3 MiB | 287.5 MiB |
| CPU time as share of one core | 45.1% | 41.7% | 39.0% |
| Typical timeupdate interval | 264.3 ms | 265.5 ms | 264.9 ms |
| Median round trip | — | 0.8 ms | 2.9 ms |
| 95th percentile round trip | — | 2.1 ms | 5.7 ms |
| Replies received | — | 111/111 | 111/111 |

The bridge added about 20 MiB of browser private memory relative to baseline. CPU ranges overlapped, so these short runs cannot establish a reliable CPU cost or saving. Process sampling excludes the Python server and model inference. Absolute memory includes Brave, playback and the fresh profile. The lab measured a 5 Hz heartbeat plus immediate state events, not streaming audio.

The Python clock projected playback from the last received tick and the reported rate. Across 20 steady tick comparisons per bridge run the per-run 95th percentile errors ranged from 1.26 to 2.02 ms. This excludes discontinuities and measures prediction at the next packet. It cannot establish visible subtitle accuracy. In the same runs the median of the per-run 95th percentiles was 9.6 ms for frame timestamp versus currentTime and 10.9 ms for observed cue-start delay. The latter samples only active cues less than 500 ms late and excludes pauses and seeking. An end-to-end display test is still needed.

## Platform boundaries

- [Brave supports Chrome extensions](https://brave.com/learn/using-chrome-extensions-in-brave/). Use [activeTab](https://developer.chrome.com/docs/extensions/develop/concepts/activeTab) and scripting for deliberate per-tab activation on supported pages. The lab used a fixed local fixture path instead.
- [HTML text tracks](https://developer.mozilla.org/en-US/docs/Web/API/TextTrack) and [frame callbacks](https://developer.mozilla.org/en-US/docs/Web/API/HTMLVideoElement/requestVideoFrameCallback) are promising on ordinary HTML5 media. A site showing captions does not guarantee accessible text tracks.
- [YouTube’s IFrame API](https://developers.google.com/youtube/iframe_api_reference) supports an embed the app controls. Its documented caption options cover appearance and reload. It does not expose a transcript feed. [captions.list](https://developers.google.com/youtube/data/reference/rest/v3/captions/list) returns metadata. [captions.download](https://developers.google.com/youtube/data/reference/rest/v3/captions/download) requires permission to edit the captions. A viewer being able to turn CC on is insufficient.
- [YouTube’s embedded-player requirements](https://developers.google.com/youtube/terms/required-minimum-functionality) prohibit covering the embedded player with overlays. Keep the study UI alongside or below it. Follow [YouTube developer policies](https://developers.google.com/youtube/terms/developer-policies) and avoid scraping or undocumented endpoints. The separate question of a watch-page extension requires its own review before rollout.
- [Native messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging) is the preferred production candidate. Brave exposed connectNative in the worker. A working host connection and Windows registration path are unverified. The lab measured HTTP loopback only. No registry changes were made.
- [tabCapture](https://developer.chrome.com/docs/extensions/reference/api/tabCapture) requires user invocation and affects local audio routing. Defer it pending platform review and separate latency, user consent, audio restoration and resource tests. There is no promise of removing the processing buffer for speech without captions.

## Proposed v0.16.1 prototype

1. Make connection voluntary per tab. No extension means no listener or helper process. Start with the local fixture. Validate installation, disconnection and clean removal of a small native host in an isolated Windows environment. Allow only the expected extension ID. Use bounded messages and reject unknown actions.
2. Let the browser own playback. Send session, navigation epoch, sequence, position, rate and state immediately on play, pause, waiting, seek, rate changes and end. Refresh at 5 Hz during playback. Project on the desktop monotonic clock. Invalidate stale packets on a seek or tab change. Freeze on disconnect or stalled playback.
3. Create a desktop clock adapter separate from local audio decoding. Reuse the existing timed-text parser, matching, Japanese pack, T shortcut and vocabulary UI. Start with user-selected SRT/VTT files. Keep Anki, summaries and saved vocabulary local. Disable audio-dependent features when no authorized audio is available.
4. Separately test an app-controlled YouTube embed with a user-initiated play and an authorized bilingual subtitle fixture. Keep the player unobstructed. Verify watch-page compatibility separately before claiming support.
5. Proposed acceptance checks include no stale cues after 100 randomized seeks, visible cue error below 100 ms at the 95th percentile during normal playback, safe pause/resume and recovery from buffering, navigation and worker suspension. Measure for at least 30 minutes and include the helper and desktop renderer in resource accounting. Compare with disconnected idle usage.

The separate workspace folder WebLab0160 contains the scripts, fixture generator, run instructions, raw measurements and verification script. No browser test code is shipped with ImmersionCaption.
