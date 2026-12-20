# Optional discussion engine · v0.14.9

Open Settings → Summary or follow the link in Pack downloads. Download the component, turn on **Enable local summary engine**, then choose **Test with sample**. The fixed example changes a café meeting to a library. The speech bubble checkbox on the left controls the same engine. When grayed out, hover to see where to install it. Turning it on in Immersion opens the discussion panel. Use ↻ to summarize heard captions and ≡ to inspect their source. Press S for a ten-second recap even when the panel is hidden. Change the binding in Settings → Shortcuts.

Hiding the panel preserves on-demand access. Turning the checkbox off clears the last recap, cancels generation, stops the model process and timers, and disconnects the summary service from playback notifications. The downloaded files remain on disk.

The checkbox defaults to off. Enabling it does not start a model until requested. Unload stops the process while preserving the download. Disabling cancels current work. Remove deletes this component's private installation after confirmation. No restart is needed.

## Runtime

The optional download contains [llama.cpp b13358 for Windows x64](https://github.com/ggml-org/llama.cpp/releases/tag/b13358) and [Qwen3 1.7B Q4_K_M](https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/tree/d7f544eead698dbd1f15126ef60b45a1e1933222). component.py pins both artifact sizes and SHA-256 digests. Installation streams the files, validates them, stages selected runtime files, and activates the component by renaming its folder. The files live under the app's local data directory in summary/qwen3-1.7b-b13358. The Windows installed profile normally uses %LOCALAPPDATA%/ImmersionCaption. Portable and source copies can use a different profile.

The server runs on loopback with a random bearer token, no proxy, two lower-priority CPU threads, no GPU offload, a single request slot and a 2,048-token context. It stops after the configured idle interval or on normal application shutdown. No cloud summarization is used. Generation can be wrong.

## Integration boundary

SummaryService.request() reads the existing caption model on demand. It returns a request acceptance flag. The ready signal carries a kind, text and a tuple of source records (ID, start, end, text). The consumer must clear stale results on invalidated and label earlier recaps and brief topic fallbacks separately. The sample path uses synthetic text. The session path checks playback position, audio output latency, rewind and source changes. It uses up to ten records and 900 characters from the 90 seconds ending at the latest heard phrase. Paused playback can include a word-timed prefix. A question is reported without answering it. A rejected output gets one retry with earlier dialogue or a shorter prompt. If needed, the service reuses a valid earlier recap or extracts topic terms. One verified recap is cached in memory. No additional conversation log is stored.

## Performance

Settings → Summary saves the performance preference and idle unload interval (1, 5, 10 or 30 minutes, default 5).

- **Balanced** starts when the engine is free unless the file is buffering or active audio playback is stalled.
- **Responsive** starts as soon as the worker is free even if playback is buffering.
- **Conservative** also defers new work for low file readiness and for five seconds after a latency or scheduling warning.

Requests capture only speech already heard at the time of the request. The ten-second popup countdown starts when the result arrives. The same input reuses an active job. Changed input replaces the single pending request. An older result is suppressed when a newer request is pending. Ordinary timing warnings never cancel a running generation. The queue retries every 200 ms and when the preference changes. Seeking, clearing captions, disabling the engine or rewinding before the captured text can invalidate a request. Paused playback bypasses pressure deferral. When playing, pressure delays are limited to two seconds for Balanced and five for Conservative, excluding time spent waiting for an active generation.

The English native pack supplies the prompt. Automatic periodic recaps and cumulative summaries remain future work.

