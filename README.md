# Freefall

Bare-bones local computer-use brain: text prompt -> OpenAI-compatible provider -> parsed command lines -> dry-run executor -> loop until done.

## Evals

Profile A (Holo4-27B IQ3_S + mmproj) served by llama.cpp on `127.0.0.1:8080`, 32K ctx, MTP-8, q8_0 KV, `-fa on`, `-b 2048 -ub 512`. Measured 2026-12-23 with `engines/bench` (see `engines/results/A-eval-20261223/`).

| Benchmark | Metric | Profile A score | Reference / notes |
|---|---|---|---|
| ScreenSpot-v2 desktop (306 items) | click accuracy | **96.4%** (295/306, 0 parse errors) | Old-stack A: 96.4%. Thinking off - the bench CLI default, and `engines/bench/configs/llamacpp-A.json` also sends `enable_thinking: false`; the served template default is xhigh |
| ScreenSpot-v2 desktop | latency / item p50 | 1.77 s (p95 3.13 s) | TTFT p50 1.42 s, prefill p50 809 tok/s |
| 30-step agent protocol (32K ctx, 40-token actions, 1080p image per step) | TTFT p50 | 38.6 s all steps; 2.7-3.3 s below 24K, 41.0 s at 24-32K | Context compaction evicts one turn per step at the 32K limit (`compact_to=1.0`), so the 24-32K bucket re-prefills nearly the full prompt each step |
| 30-step agent protocol | decode tok/s p50 | 117.3 | Old-stack decode ~121 tok/s |
| 30-step agent protocol | prefill tok/s p50 | 794.4 | 919 at 0-8K, 789 at 24-32K |

Full protocol rows by context bucket, per-item records and raw JSON are in `engines/results/A-eval-20261223/` (`LATENCY.md`, `latency-20261223-193459.json`, `quality-A-IQ3_S.md`, `-summary.json`, `-items.jsonl`).
