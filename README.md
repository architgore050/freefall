# Freefall

Bare-bones local computer-use brain: text prompt -> OpenAI-compatible provider -> parsed command lines -> dry-run executor -> loop until done.

## Evals

### Hardware

Every number below was recorded on this exact machine - do not compare them with other hardware:

- **Laptop**: MSI Vector 16 HX AI
- **GPU**: NVIDIA RTX 5080 Max-Q Laptop, **16 GB VRAM** (16,303 MiB), driver 580.196.11, CUDA 13.0
- **CPU**: Intel Core Ultra 9 275HX
- **RAM**: 30 GiB
- **OS**: Ubuntu 26.04.1, GNOME/Wayland (Mutter)

### Profiles

| Profile | Model | Status |
|---|---|---|
| A | Holo4-27B IQ3_S + mmproj | **measured below** |
| B | Holo4-35B-A3B IQ3_XXS | not yet measured on the new stack |
| C | Holotron4-30B-A3B | skipped - does not fit 16 GB VRAM |
| D | Qwen3.8-27B IQ3_XXS | not yet measured on the new stack |

Profile A serve config: llama.cpp on `127.0.0.1:8080`, 32K ctx, MTP-8, q8_0 KV, `-fa on`, `-b 2048 -ub 512`, mmproj on GPU.

### Grounding quality - ScreenSpot-v2 desktop (306 items)

| Profile | Accuracy | Latency / item | Notes |
|---|---|---|---|
| A | **96.4%** (295/306, 0 parse errors) | p50 1.77 s, p95 3.13 s (TTFT p50 1.42 s) | Old-stack A: 96.4%. **Thinking off** - the bench CLI default and `engines/bench/configs/llamacpp-A.json` send `enable_thinking: false`; the served template default is xhigh |

### Latency - 30-step agent protocol (32K ctx, 40-token actions, 1080p image per step)

| Profile | TTFT p50 | Decode tok/s p50 | Prefill tok/s p50 |
|---|---|---|---|
| A | 38.6 s all steps - 2.7-3.3 s below 24K, 41.0 s at 24-32K | 117.3 | 794.4 (919 at 0-8K, 789 at 24-32K) |

TTFT p95 42.9 s. The 24-32K jump is context compaction: it evicts one turn per step at the 32K limit, so that bucket re-prefills nearly the full prompt every step. Old-stack A decode reference: ~121 tok/s.

Full protocol rows by context bucket, per-item records and raw JSON: `engines/results/A-eval-20261223/` (`LATENCY.md`, `latency-20261223-193459.json`, `quality-A-IQ3_S.md`, `-summary.json`, `-items.jsonl`).
