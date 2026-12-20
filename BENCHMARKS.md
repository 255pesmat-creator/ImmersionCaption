# ImmersionCaption diagnostics v0.10.7

Developer milestone for measuring the unchanged v0.10.6 Windows app. Nothing in the runtime imports these scripts. Run from the project root with the development environment. Use a new output directory for each run. The scripts refuse to overwrite model runs.

[Read the measured baseline and conclusions](benchmarks/v0.10.7/README.md)

## Reproduce

Requires local Base and Large V3 models, the development CUDA bundle, Japanese pack, JMdict, the native clip database and Mei. No online services or microphone are used. The default component path points to the v0.10.6 local build. Keep the other app instance closed for comparable GPU readings.

```powershell
$python = ".\.venv\Scripts\python.exe"
$run = "build/benchmark-$(Get-Date -Format yyyyMMdd-HHmmss)"
& $python tools/test_benchmark107.py
foreach ($model in ("base","large-v3")) {
    & $python tools/benchmark107.py $model $run --repeat 2
    if ($LASTEXITCODE) { throw "Replay failed for $model" }
    & $python tools/report107.py "$run/$model"
}
& $python tools/playback107.py $run
& $python tools/timestamp_probe107.py $run
& $python tools/compare107.py $run
```

The main replay also accepts `--device cpu`, `--int8` for the experimental GPU variant, and `--components PATH` for a different Japanese component folder. The two follow-up probes use the original fixture location and the timestamp probe uses CUDA. Each run writes raw data and markdown. Compare the same cases, hashes, device, compute type and available memory. The output folder contains transcripts and timing data only for these fixtures.

## What the measurements mean

- Four isolated native clips are also joined with shorter gaps. Mei synthesizes six sentences from explicit kana readings. Clean, 1.4× voice speed, continuous, deterministic white noise, a delayed overlapping copy and 15 seconds of silence cover specific failure cases. The overlap reference contains only foreground speech. No music, real conversations or independent overlapping speakers were scored.
- The engine reads 16 kHz mono samples in simulated real time. Input advances in 20 ms increments or by the time spent working when longer. Each case starts a fresh stream. Live includes draft decoding. Synchronized and file configurations use seven-second segmentation, word timing, a separate English pass and Japanese lookup. File replay measures inference on the same input clock. It excludes decoding, seeking and the player's actual prefetch policy.
- Character edits ignore punctuation and spaces. Kana, kanji and spelling alternatives count as different even for the same pronunciation. Insertions can take the rate above 100%. Inspect raw text before classifying an error as an invented phrase. Punctuation and translations are available for human review.
- First draft latency starts at the first trimmed speech sample. Final readiness uses the engine's segment end. Modeled delay equals elapsed readiness minus segment start plus 300 ms of caption lead. It excludes device latency and rendering. A maximum from a short test cannot guarantee smooth playback on new content.
- The muted two-minute Qt replay uses a fixed precomputed Base caption schedule, the application's scheduler, a 35 ms position update and a 40 ms simulated highlight check. Sentence lateness is measured against target times on the player clock. Word errors compare to amplitude-trimmed clip starts. This isolates scheduling from inference. It does not measure speaker latency, actual screen paint time or long-session ASR drift.
- Fixed-clip comparisons re-decode the same sample ranges without prompt history. They change only the word timestamp option. Raw segment arrays retain evidence of additional decoded text.
- Resource samples begin after warmup. CPU is process utilization in logical core equivalents. RAM is process working set. GPU utilization and memory are device-wide NVIDIA samples. Other processes affect both. The GPU monitor runs about twice a second and can miss peaks. Audio hashes and individual outputs are saved for paired comparisons.


## v0.10.8 regression check

[Read the paired results](benchmarks/v0.10.8/README.md). After running the suite and timestamp probe in a fresh output folder, run `python tools/verify_timing108.py OUTPUT` and `python tools/delta108.py benchmarks/v0.10.7 OUTPUT` from the development environment.

