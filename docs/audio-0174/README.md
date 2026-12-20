# Saved audio benchmark · v0.17.4

The desktop and browser helper now use the same save-time clip boundaries. A 5 ms energy envelope and a noise-relative threshold locate likely pauses. Timings constrain inward cuts, and contiguous starts can shed long trailing pauses. Partial alignments cannot justify discarding unaligned sentence text. No change to playback or existing clips.

## Paired validation

Seed 4170 was run after tuning on seed 174. The lab used 96 isolated Japanese recordings from the pronunciation pack, trimming at 1.2% of individual peak amplitude before arranging 120 three-word sequences with known placement. Random gain, additive noise, leading and trailing silence and word gaps of 0, 35, 95, 200 or 430 ms. Each sequence used precise timestamps, ±100 ms jitter, start-only intervals and no timestamps. The same PCM and hints were given to both releases. These are constructed phrases, without natural coarticulation, music, overlapping speakers or capture drift.

| Metric | v0.17.3 | v0.17.4 |
|---|---:|---:|
| Words returned | 1440 | 1440 |
| Mean absolute word edge error | 103.85 ms | 47.67 ms |
| Word cuts losing >40 ms at either edge | 15.49% | 10.21% |
| Sentences returned | 480 | 480 |
| Mean absolute sentence edge error | 76.17 ms | 44.69 ms |
| Sentence cuts losing >40 ms at either edge | 28.33% | 6.25% |
| Median time per word and sentence | 183.4 µs | 180.6 µs |
| P95 time | 470.5 µs | 309.9 µs |

Timing includes alignment and slicing only. Small median differences may be noise. Start-only mean word edge error fell from 235.11 to 42.65 ms but >40 ms truncation rose from 0 to 5%. For gaps up to 35 ms the word truncation rate rose from 16.49% to 18.58%. Precise word intervals had zero truncation in both versions. Manual word adjustment remains useful for continuous speech.

[Raw results](4170-pair.json) list count, returned, mean absolute edge error, mean excess, mean missing, percent losing over 40 ms on either edge and P95 absolute error averaged across both edges. Times are milliseconds except us, which contains median and P95 microseconds.
