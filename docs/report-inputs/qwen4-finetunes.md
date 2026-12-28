# Qwen4 computer-use fine-tunes — shortlist (research lane, 2026-12-28)

Scope: fine-tunes built on Qwen4, plus adjacent Qwen3.6 / Qwen3-VL bases where
Qwen4-specific ones are scarce. Every score below is the **creator's own**
published number (model card / technical report / newsroom), with the source.
Numbers I could not tie to a per-size table are flagged. No local serving was
done by this lane (GPU :8080 owned by another lane; `/v1/models` showed
`A-holo4-27b` loaded — untouched).

Local baseline to beat (profile **F**): raw `Qwen4-35B-A3B` NVFP4 on Basalt —
best perception, worst clicking, cycles heavily. Local strict ScreenSpot:
**68.0% zero-shot (thinking on) → 73.9% few-shot**; repeat tendency **82%**.
Those are internal-protocol numbers; creator ScreenSpot numbers below use
different protocols (single-pass point-in-box, sometimes +Zoom-In crops), so
they are directional, not directly subtractable.

Host facts checked 2026-12-28: RTX 5080-class **16,303 MiB VRAM**, 30 GiB RAM,
disk **134 GB free** on `/` (re-checked; task context said ~170 GB earlier).

## Candidate table

| # | Model (creator, date, license) | Base | Published creator scores (source) | Quant options + sizes (download) | Engine (creator / local fit) | 16 GB VRAM fit incl. mmproj |
|---|---|---|---|---|---|---|
| 1 | **Agent-Venus-35BA3B** (Ant Group Venus / inclusionAI, HF 2026-12-22, arXiv:2612.39625, **Apache-2.0**) | **Qwen4-35B-A3B** (direct) | **OSWorld-Verified 83.1 vs base 61.2 (+21.9)**; OSWorld 2.1 68.5 vs 60.1; WeaveBench 79.0 vs 55.7 (model card table). No ScreenSpot / AndroidWorld published. | BF16 safetensors 113.65 GB; community GGUF smallest IQ1_M 20.8–21.8 GB, IQ3_XXS 26.3 GB (mradermacher i1) / 27.9 GB (bartowski), Sakura IQ3_XXS 26.09 GB **+ mmproj-F16 0.899 GB**; Basalt NVFP4 33.83 GB (ramachandrajoshi) / 34.38 GB (FP8Enjoyer) | Creator: vLLM BF16, 256K, temp 1.0/top_p .95/top_k 20, reasoning `xhigh`, `--tool-call-parser qwen4`. Local: Basalt NVFP4 pack = same engine as F. GGUF/llama.cpp unproven at 16 GB. | **No (as GGUF download)**: weights alone ≥20.8 GB > VRAM; needs expert/n-gram CPU offload (untested, 30 GiB RAM risky). Basalt NVFP4 fits by design (as F does) but 33.8 GB download > lane ≤15 GB cap. |
| 2 | **GUI-Owl-1.5-8B-Instruct** (mPLUG/X-PLUG, Mobile-Agent-v3.5, HF 2026-02-14, arXiv:2602.16855, **MIT**) | Qwen3-VL-8B (card: "built on Qwen3-VL", arch `qwen3_vl`) | **OSWorld-Verified 52.3, AndroidWorld 69.0, WindowsAgentArena 31.7**, OSWorld-MCP 41.8 (card + paper Table 1); **ScreenSpot-V2 93.7 overall** (desktop text 96.4 / icon 90.7), **ScreenSpot-Pro 71.1** (77.8 only +Zoom-In crop), OSWorld-G 65.8, OSWorld-G-Refine 69.3 (paper Tables 4–7) | BF16 17.53 GB. GGUF (mradermacher): Q4_K_M 5.03 GB, Q5_K_M 5.85 GB, **Q6_K 6.73 GB**, Q8_0 8.71 GB + mmproj-Q8_0 0.752 GB / **mmproj-f16 1.159 GB** | Creator: vLLM. Local: llama.cpp GGUF (community, MIT-labelled repo) | **Yes, comfortable**: Q6_K + mmproj-f16 = 7.88 GB weights; +q8_0 KV@32K ≈4.7 GB (dense 36-layer KV est.) + compute ≈14–15 GB peak. Use 32K q8_0 KV; 64K won't fit dense-8B KV. |
| 3 | **MAI-UI-8B** (Tongyi-MAI, HF 2025-12-25, arXiv:2512.22047, **Apache-2.0**) | Qwen3-VL-8B-Instruct (arch `qwen3_vl`) | Per-size (paper): **AndroidWorld 70.7**, MobileWorld 40.7, **ScreenSpot-Pro 65.8** (70.9 +Zoom-In), **OSWorld-G 60.1** (64.2 +Zoom-In). ⚠️ Headline card numbers 73.5 SSP / 70.9 OSWorld-G / 76.7 AndroidWorld are the **32B(+Zoom)/larger** variants, *not* 8B. No desktop OSWorld end-to-end published. | BF16 17.53 GB. GGUF (Mungert/mradermacher): Q4_K_M 5.03 GB, Q5_K_M 6.25 GB, Q6_K 6.73 GB, Q8_0 8.71 GB + mmproj-Q8_0 0.752 GB / f16 1.159 GB | Creator: vLLM. Local: llama.cpp GGUF | Yes, same envelope as #2 (Q6_K+f16 = 7.88 GB; 32K q8_0 KV). |
| 4 | **EvoCUA-8B-20260105** (Meituan LongCat, HF 2026-01-13, arXiv:2601.15876, **Apache-2.0**) | Qwen3-VL-8B-Thinking (per paper lineage) | **OSWorld 46.1%** (50 steps, temp 0.01; sister 32B: 56.7 OSWorld, 56.48 WindowsAgentArena vs base 42.9). No creator ScreenSpot found. | BF16 17.53 GB. GGUF (doldolggi): Q4_K_M 5.03 GB, Q6_K 6.73 GB, Q8_0 8.71 GB + mmproj-f16 1.159 GB | Creator: vLLM. Local: llama.cpp GGUF | Yes, same envelope as #2. Thinking backbone ⇒ slower decode. |
| 5 | **UI-Venus-1.5-8B** (inclusionAI Venus, 2026-02, arXiv:2602.09082, **Apache-2.0**) | Qwen3-VL series | **ScreenSpot-Pro 68.4 for 8B** (scaling 57.7→68.4→69.6 for 2B/8B/30B-A3B). ⚠️ AndroidWorld 77.6 / SSv2 96.2 headlines are the **30B-A3B**, not 8B. No 8B desktop OSWorld number in card text (chart image only). | BF16 (8B class). GGUF exists (mradermacher/noctrex UI-Venus-1.5-8B-GGUF; exact per-quant sizes not re-fetched — same ~5–7 GB Q4/Q6 class as #2) | Creator: vLLM. Local: llama.cpp GGUF | Yes (8B class, same estimate as #2), sizes unverified. |
| 6 | **Holo4-35B-A3B / Holo4-27B** (H Company, 2026-09; 35B **Apache-2.0**, 27B **CC-BY-NC-4.0**) | Qwen3.6-35B-A3B / Qwen3.8-27B (**not Qwen4**) | OSWorld (newsroom table): **35B 80.8%, 27B 85.2%**; OSWorld 2.0: 30.9% / 61.7%. No ScreenSpot/AndroidWorld in card text (benchmark table is an image) | Official 35B Q4 GGUF 21.30 GB + mmproj-f16 0.899 GB (too big); community IQ3_XXS 13.62 GB (already local as profile B) | Local: llama.cpp (already running A/B) | 27B IQ3_S already local fits 16 GB (measured SSv2 desktop **96.4%**); 35B IQ3_XXS fits full-GPU (measured, local SSv2 **81.7%**) |
| — | Qwen-UI-Agent (Tongyi-MAI, arXiv:2607.28227, Jul 2026) — **watchlist, not downloadable** | 27B primary; also 35B-A3B & 4B variants "initialized from base checkpoints" (base for 35B-A3B not confirmed Qwen4 in text read) | OSWorld-Verified 79.5, ScreenSpot-Pro 81.5, WebArena 73.6 (27B headline) | ⚠️ No HF weights found for Qwen-UI-Agent sizes in search; GitHub release lists only predecessor MAI-UI-8B/2B. Treat as **unreleased/unverified availability**. | — | — (27B/35B class would need IQ3-class quants anyway) |

UI-TARS lineage note: UI-TARS-1.5-7B (Qwen2.5-VL-7B, Apache-2.0, F32 safetensors
33.2 GB) is superseded on every creator-published axis above at 8B scale
(GUI-Owl-1.5-8B-Instruct beats it in its own paper's tables); not shortlisted.

## Ranked picks

1. **Agent-Venus-35BA3B — best on paper, infeasible under this lane's rules.**
   Only direct Qwen4 fine-tune found, and the creator's head-to-head vs the
   exact F base is the largest verified delta anywhere in this search:
   OSWorld-Verified **61.2 → 83.1**. But every ≤-VRAM artifact exceeds the
   ≤15 GB download cap (GGUF ≥20.8 GB, Basalt NVFP4 33.8 GB, BF16 113.6 GB),
   and GGUF/llama.cpp at 16 GB would need untested CPU offload. **If the cap
   is lifted, the Basalt NVFP4 pack (33.83 GB, same engine as F) is the
   single most promising swap** — it removes the offload unknown.
2. **GUI-Owl-1.5-8B-Instruct — DOWNLOADED (top feasible).** Only candidate
   with *both* desktop end-to-end (OSWorld-Verified 52.3, WindowsAA 31.7)
   *and* creator grounding at scale (SSv2 93.7, SSP 71.1 single-pass) in the
   8B/≤15 GB/llama.cpp envelope, MIT licence. Instruct (not Thinking —
   Thinking collapses SSP to 57.6 / OSWorld-G to 55.0 in the same tables).
3. **MAI-UI-8B** — grounding/mobile specialist (AndroidWorld 70.7 creator
   per-size, OSWorld-G 60.1); no desktop end-to-end evidence. Try only if
   GUI-Owl's clicking disappoints and mobile-style grounding is wanted.
   UI-Venus-1.5-8B (SSP 68.4) is the alternate #3 on grounding alone.

## What creator analysis predicts vs F baseline (68.0→73.9% strict, 82% repeat)

- **Agent-Venus (#1):** +21.9 OSWorld-Verified over the *identical* base is
  creator-measured task completion, and its efficiency table shows fewer
  generated tokens on 11/16 benchmarks — consistent with less cycling.
  Caveat, creator's own warning: "The backbone model's default GUI action
  space may degrade performance" — scores were obtained with Venus's **19
  native desktop tools** + `qwen4` tool parser. If Freefall sends generic
  actions, the +21.9 may not transfer. No ScreenSpot published ⇒ clicking
  gain is **inferred, not verified**.
- **GUI-Owl-1.5-8B-Instruct (#2, downloaded):** SSv2 desktop 96.4 text /
  90.7 icon (93.7 overall) and SSP 71.1 single-pass are creator-measured
  click accuracy near ceiling on those protocols — directionally predicts
  strict-clicking **well above F's 68–74%**, modulo protocol mismatch and
  Q6_K quant loss (unmeasured; local 2-point gate applies). Multi-turn RL
  (MRPO) training + OSWorld-Verified 52.3 end-to-end predicts **less
  cycling than raw Qwen4**, but no repeat-rate metric is published —
  unverifiable from creator data; must be measured locally. Action-format
  compatibility with the Freefall harness (coordinate space/prompt) is the
  main transfer risk, as with #1.
- **MAI-UI-8B (#3):** OSWorld-G 60.1 (desktop-style grounding set) < GUI-Owl
  65.8; predicts clicking better than F but weaker than #2 on desktop.
  Mobile navigation strength (70.7) doesn't evidence desktop cycling.
- **Cautionary local datapoint (Holo4):** fine-tuning alone does not fix
  clicking — locally, Holo4-27B (profile A) grounds at 96.4% SSv2-desktop
  while Holo4-35B-A3B (profile B) manages only 81.7%, despite creator
  OSWorld 85.2/80.8. Creator OSWorld ≠ local ScreenSpot; measure #2 before
  trusting any row above.

## Download record

- **Downloaded:** `~/models/skydive/G-guiowl15-8b/` —
  `GUI-Owl-1.5-8B-Instruct.Q6_K.gguf` (6,725,900,960 B) +
  `GUI-Owl-1.5-8B-Instruct.mmproj-f16.gguf` (1,159,029,952 B) from
  mradermacher/GUI-Owl-1.5-8B-Instruct-GGUF (MIT), total 7,884,930,912 B
  ≤15 GB. Resumable `curl -C -`, log `logs/guiowl-download.log`.
  **Not served / not smoke-tested** (another lane owns :8080).
  Byte sizes verified against HF tree API at completion (see SETUP_LOG entry
  appended by this lane for the verified sizes).
- **Not downloaded:** Agent-Venus (all artifacts >15 GB — see #1);
  MAI-UI-8B (second-choice; max-2 cap kept in reserve, GUI-Owl was the
  desktop-evidence pick).

## Sources

- Agent-Venus: HF `inclusionAI/Agent-Venus-35BA3B` card + GitHub
  `inclusionAI/Agent-Venus` benchmarks; GGUF trees: bartowski /
  mradermacher i1 / Sakura; Basalt: ramachandrajoshi / FP8Enjoyer repos.
- GUI-Owl-1.5: HF `mPLUG/GUI-Owl-1.5-8B-Instruct` card; arXiv:2602.16855
  Tables 1, 4–7 (HTML). GGUF: mradermacher/GUI-Owl-1.5-8B-Instruct-GGUF.
- MAI-UI: HF `Tongyi-MAI/MAI-UI-8B` card; arXiv:2512.22047 per-size tables.
- EvoCUA: HF `meituan/EvoCUA-8B-20260105` card; arXiv:2601.15876.
- UI-Venus-1.5: HF `inclusionAI/UI-Venus-1.5-8B` raw README; arXiv:2602.09082.
- Holo4: HF `Hcompany/Holo4-35B-A3B[-GGUF]`, `Holo4-27B` cards;
  hcompany.ai/newsroom/holo4 benchmark table.
- Qwen-UI-Agent: arXiv:2607.28227 abstract/results; Tongyi-MAI/MAI-UI GitHub
  (weights release list).
