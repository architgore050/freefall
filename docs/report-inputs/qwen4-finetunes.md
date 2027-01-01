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

> **REDIRECT UPDATE (user, 2026-12-28, supersedes the ≤15 GB / GGUF framing
> below):** the user wants a **Qwen4 fine-tune at high precision (original
> BF16 weights)** because they will reformat to Basalt NVFP4 themselves later.
> GGUF sizes / pre-conversion VRAM fit are **not** selection criteria (n-gram
> inflation; raw Qwen4 not fitting VRAM before conversion is expected). The
> GUI-Owl-1.5-8B GGUF download was stopped and its partial files deleted.
> New target: **Agent-Venus-35BA3B BF16 originals** (see "Download record
> (redirected)" + criteria matrix below). The original shortlist table is kept
> for provenance; where it says GUI-Owl was "DOWNLOADED", read as superseded.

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
2. **GUI-Owl-1.5-8B-Instruct — download superseded/deleted by redirect (see
   addendum + Download record).** Only candidate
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

## Download record (redirected)

- **GUI-Owl download STOPPED & DELETED (user redirect):** curl killed,
  `~/models/skydive/G-guiowl15-8b/` partials (~24 MB+) removed and verified
  absent. Rationale (user): 8B GGUF was the wrong class — target is a Qwen4
  fine-tune at original precision for later Basalt NVFP4 reformatting by the
  user; GGUF size/VRAM-fit are not criteria.
- **Agent-Venus chosen — selection justified against the criteria matrix
  below:** direct Qwen4-35B-A3B fine-tune; strongest retention evidence in
  the shortlist (creator-measured vs identical base on 20 capability +
  11 safety benchmarks); billion-token-scale training data (LR unreported —
  see matrix caveats); mature artifacts (paper, GitHub benchmark/efficiency
  CSVs, honest action-space caveat).
- **Repo (verified exact, public/not gated):**
  `inclusionAI/Agent-Venus-35BA3B` @ commit
  `b462b7c093d38d35e2fb877cf90a160667fc4a34`, Apache-2.0, created 2026-12-22.
  No publisher FP8 repo exists under `inclusionAI/` (author search returns
  only the BF16 35BA3B + 125BA6B repos); community NVFP4/Basalt packs are
  *already-quantized* artifacts, wrong starting point for user reformatting.
- **Precision choice + disk math:** publisher **BF16 originals** —
  166 files, **113,676,521,681 B total** (141 safetensors shards;
  56,823,261,843 params incl. the ~20B n-gram table, BF16;
  `totalFileSize=113,646,871,661` per HF metadata). This is larger than the
  redirect's ~75 GB estimate (which assumed 35B×2B) because Qwen4-35B
  carries the n-gram table. Disk at launch: **132 GiB free** → BF16
  (105.9 GiB) fits with **~26 GiB headroom**; download script aborts if free
  space drops below 3 GiB. FP8 fallback not taken: no publisher FP8 artifact
  exists, and precision loss before user-side NVFP4 conversion would be
  double-quantization.
- **Downloading (background, resumable):**
  `~/models/skydive/agent-venus-35ba3b-bf16/` via
  `logs/agent-venus-download.sh` (`curl -L --http1.1 --retry-all-errors -C -`
  per file, skip-if-size-matches, manifest at
  `agent-venus-35ba3b-bf16/manifest.json` with per-file sizes + Git-LFS
  SHA-256 oids from the HF tree API; publisher provides no SHA256SUMS file,
  so LFS oids are the hash source — verified per file after download, size
  only for the 22 small non-LFS files). Log: `logs/agent-venus-download.log`.
  At ~1 MB/s hostel Wi-Fi this is a many-hour resumable transfer; it is
  **in progress, not complete**, at time of writing.
  **Not served / not smoke-tested** (another lane owns :8080; no GPU use).
- **Not downloaded:** GUI-Owl (deleted, above); MAI-UI-8B / others (8B class
  rejected by redirect rationale).

## Criteria matrix — top-3 vs post-training quality checklist (user criteria)

Evidence from each creator's paper/card/GitHub (checked 2026-12-28).
"FP" = full fine-tune. Absence of a term in a paper is reported as such.

| Criterion | Agent-Venus-35BA3B (Qwen4-35B-A3B) | GUI-Owl-1.5-8B-Instruct (Qwen3-VL-8B) | MAI-UI-8B (Qwen3-VL-8B) |
|---|---|---|---|
| 1. Intelligence-retention evidence | **Strong (broad, not academic):** creator measured vs identical base on **20 capability benchmarks — beats Qwen4 base on 19, ties WebArena-Verified; mean 64.3 vs 57.3** — plus 11 safety + token-efficiency tables (card/paper §5). ⚠️ No MMLU/GPQA/HumanEval/MATH suite found (0 hits in paper); retention is agentic-suite retention, not classic academic retention. Held-out perplexity mentioned qualitatively for Stage-3 replay design. | Weak: reports GUI/mobile/web suites only; no base-model retention comparison or general suite found ("retention" hits = in-context memory). | Weak: grounding/mobile suites only; no general-retention suite found. Data pipeline includes iterative rejection sampling + online RL (quality positive), but no retention measurement. |
| 2. Training method (prefer LoRA/QLoRA) | **Full fine-tune** ("full-scale training", 3-stage mid-train→SFT→safety-annealing; no LoRA/QLoRA hits as method). Compensated by criterion-1 evidence per the user's rule. | Full FT + RL (MRPO) implied; no LoRA evidence found. | SFT + online RL; no LoRA evidence found. |
| 3. Dataset scale vs LR stability | **Scale: very large** — mid-training up to **2B trainable tokens/domain × 4 domains**, SFT up to 1B/domain, safety annealing w/ capability replay (paper §4.2). ⚠️ LR schedule/epochs **not reported** (0 "learning rate" hits) — stability inferred from scale, not verified. | Trajectory datasets described qualitatively (virtual-env production, hard-case mining); no token/example counts or LR found in paper text checked. | Trajectory synthesis + rejection sampling described; counts/LR not found in text checked. |
| 4. Creator maturity / honest reporting | **High:** arXiv report + GitHub `benchmarks/` CSVs (capability, efficiency), codebook, base-model head-to-head on headline metric, explicit caveat that default GUI action space may degrade perf, efficiency (token counts) reported alongside scores. ⚠️ No contamination discussion found (0 hits); benchmarks are public eval sets, training data from own Environment Engine. | Medium-high: full paper w/ per-size tables, honest Instruct-vs-Thinking splits (Thinking grounding collapse visible). No retention/base-delta reporting. | Medium-high: full paper, per-size tables (headline numbers are larger variants — easy to misread, but tables are honest). No retention reporting. |
| 5. Expert checklist (curation/dedup/filtering/contamination) | **Strongest in set:** Environment/Harness/Curation engines; adversarially verified executable tasks; joint utility–safety verification per trajectory; **action-level loss masking** (bad turns masked, recovery kept); **prefix deduplication**; turn-level supervision; capability replay to prevent forgetting/over-refusal. ⚠️ Eval-contamination care not stated. | Moderate: hard-case-aligned supervision, multi-agent/framework data, virtual-env trajectory production; dedup/filtering detail thin. | Moderate: iterative rejection sampling, verifier-based task design, scalable RL envs; dedup/contamination detail thin. |

**Verdict under the new criteria:** Agent-Venus **passes enough to proceed** —
it fails criterion 2 literally (full-FT, not LoRA) but supplies exactly the
compensating retention evidence criterion 2 demands, at a scale (criterion 3)
where an aggressive LR would be unnecessary, with the most mature reporting
(criterion 4) and curation discipline (criterion 5) in the shortlist.
Residual risks to state plainly: (a) no classic academic retention suite
(MMLU/GPQA-style) — general intelligence retention is evidenced on agentic
suites only; (b) LR/epochs unreported; (c) contamination care unstated;
(d) creator scores need Venus's 19-tool action space to transfer. GUI-Owl and
MAI-UI fail criteria 1–3 on absence of evidence (and are the wrong class
under the redirect in any case).

## Conversion to Basalt NVFP4 (user directive, 2026-12-28)

Route: Basalt's CPU least-squares NVFP4 conversion from the BF16 checkpoint
(`tools/convert/convert.py --checkpoint`, routed experts → NVFP4 via
`nvfp4_quantize`: per-16 UE4M3 scale of least squared error; dense projections
→ Q6_K/Q8_0 least-squares). The binary distribution
(`engines/gsalt/basalt-v0.10.0-linux-x64`) ships no converter; the source tree
`engines/src/basalt` (jesdga95/basalt @ a4cfc94) has it.

**Memory audit finding:** upstream already streams boundedly per tensor
(header-only index, memmap/fromfile slices, `VALUES_PER_JOB` chunks; the 113.7 GB
checkpoint is never resident). The blocker is *disk*, not RAM: the ~31.7 GiB
NVFP4 pack partial cannot coexist with the complete BF16 tree (~26 GiB free
after download). So the fork adds per-shard staging rather than rewriting the
quantizers:

- **Fork:** `~/projects/ai-stack/engines/src/basalt-fork` (copy of upstream with
  history; remote `upstream` = https://github.com/jesdga95/basalt; branch
  `streaming-bf16-convert`; commit **`11e8126`** "Add streaming BF16->NVFP4
  conversion for Qwen4-MoE checkpoints"; nothing pushed). New file
  `tools/convert/qwen4_bf16_stream.py` + `test_qwen4_bf16_stream.py` + README
  section "Fork addition". No upstream code modified.
- **Design:** `plan` (headers only; pre-stages vision mmproj/text_vocab, MTP
  experts/index, shard fingerprints) → `stage` per shard (upstream quantization
  jobs per tensor into `<shard>.frag` + sha256 manifest; BF16 shard deleted
  only after frag verification, logged) → `assemble` (upstream Job/ModelWriter
  in upstream section order, `ModelFile.verify()` on every section). Disk guard:
  pauses (exit 3) below 8 GiB free, resumable by re-running. Workers default 4.
- **RAM design/bound:** one tensor/job at a time; largest transient is the
  embedding-sized dense tensor through `CheckpointDense.bytes` (~1 GB BF16 →
  a few GiB transient), far under the 20 GiB target. Measured only on the tiny
  fixture so far (50 MB RSS under `/usr/bin/time -v`); full-model RSS to be
  measured with `/usr/bin/time -v` at conversion time.
- **Tests (run 2026-12-28):** fork test passes — on tiny BF16-experts and
  fused-experts fixtures the streamed pack's sections are **byte-identical to
  upstream `convert.py --checkpoint`** (meta converter fields aside), shard
  deletion + resume verified; upstream `test_checkpoint_qwen4moe.py` (35 tests)
  still passes in the fork. Real-checkpoint scope validated on shard 0's header:
  fused BF16 experts (`gate_up_proj`/`down_proj`), BF16 throughout, vision tower
  present. Full-model e2e conversion is **not yet run** — blocked on download.

**Exact conversion + serve commands (run when download completes):**

```bash
# 1) convert (streaming; deletes each BF16 shard only after its frag verifies)
python3 ~/projects/ai-stack/engines/src/basalt-fork/tools/convert/qwen4_bf16_stream.py convert \
  --checkpoint ~/models/skydive/agent-venus-35ba3b-bf16 \
  --staging  ~/models/skydive/agent-venus-35ba3b-basalt.staging \
  --out      ~/models/skydive/agent-venus-35ba3b-basalt/Agent-Venus-35BA3B-NVFP4.basalt \
  --name Agent-Venus-35BA3B --workers 4 --delete-source
#    (target dir must exist; --delete-source off = keep BF16 shards, needs ~34 GB more disk)

# 2) verify pack metadata + section hashes (assemble already verifies; re-check standalone)
python3 - <<'PY'
import sys; sys.path.insert(0,"/home/archit-gore/projects/ai-stack/engines/src/basalt-fork/tools")
from model_file import ModelFile
mf = ModelFile("/home/archit-gore/models/skydive/agent-venus-35ba3b-basalt/Agent-Venus-35BA3B-NVFP4.basalt", one_file=True)
print(mf.names()); print([n for n in mf.names() if not mf.verify(n)])
PY

# 3) GPU smoke-serve — SKIPPED per GPU HOLD (user, 2026-12-28): user needs the GPU for another
#    project; do NOT serve/smoke-test or run evals on this pack. When the user gives explicit GPU
#    go-ahead (tracked in TODO.md), serve under the coordination `gpu.lock`
#    (hardware-coordination skill) and restore profile A after:
#      mkdir ~/.local/share/agent-coordination/resources/gpu.lock && write owner.json  # atomic acquire; rm -rf the dir to release
#      PACK=~/models/skydive/agent-venus-35ba3b-basalt/Agent-Venus-35BA3B-NVFP4.basalt \
#        bash ~/projects/ai-stack/engines/gsalt/serve-qwen4.sh   # basalt serve <pack> --kv int8 --max-context 32768 --ple-io direct --vision dynamic --port 8080
#      curl -s http://127.0.0.1:8080/v1/models
```

Output pack path: `~/models/skydive/agent-venus-35ba3b-basalt/Agent-Venus-35BA3B-NVFP4.basalt`

**DONE (2026-12-30): pack produced and verified.** Download completed
(first pass 165/166 after SSL-reset exhaustion on shard 45; resumable restart
finished shard 45, `DONE fail=0`; independent check 166/166 size-OK,
113,676,521,681 B, shard-45 SHA-256 == LFS oid). Conversion ran CPU-only in
1h34m (exit 0): **pack = 45,373,403,612 B**, 17 sections, all
`ModelFile.verify()` hashes pass (re-verified standalone after assembly);
meta: name `Agent-Venus-35BA3B`, arch `qwen4exp`, 902 tensors, experts
`weight (BF16)` → NVFP4 least-squares repack. Max RSS **1.36 GiB**
(`/usr/bin/time -v`, main process). All 141 BF16 shards deleted after their
frag SHA-256 verified (source dir now 29 MB of small files); staging frags
retained at `~/models/skydive/agent-venus-35ba3b-basalt.staging` (42 GB,
deletable to reclaim). Disk after: 114 GB free.
Size note: 45.37 GB vs the official raw-Qwen4 pack's 34.38 GB is expected —
this pack uses upstream defaults (Q8_0 PLE table = 21.76 GB of it, plus
dense+gguf duplicate copies); an iq4_nl PLE / one-copy variant would be
smaller but needs the BF16 source (now deleted) or a re-pack pass.

**GPU HOLD (user, 2026-12-28):** no GPU serving/smoke/evals were run —
lane stops at pack-ready per assignment. Eval suite runs later only on the
user's explicit GPU go-ahead (TODO.md).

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
