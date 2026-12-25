# Failure modes behind the SPEED and GROUNDING numbers

Analyst-Latency (read-only synthesis, no GPU run). Sources:
`EVAL-RESULTS.md` §§2–3, 8; `engines/results/A-eval-20261223/{LATENCY.md,
latency-20261223-193459.json, quality-A-IQ3_S{,-summary}.{md,json},
quality-A-IQ3_S-items.jsonl}`; `engines/results/{A-baseline,A-quality,
A-tuning,B-tuning,D-tuning,context-scaling,qwen4-gsalt,ignis}/REPORT.md`,
`consolidation/SUMMARY.md`; `config/profiles.yaml`;
`engines/bench/configs/*.json`; one code check of
`apps/freefall/src/freefall/provider.py:85-86`.

Hardware throughout: RTX 5080 Max-Q 16 GB (16,303 MiB), llama.cpp `ef5421c`
unless Basalt/ignis. Per failure mode: **what → evidence → cause chain →
confirm/refute → implication for real agent use**.

---

## FM-1. The 32K TTFT "cliff" is a re-prefill volume cliff, not a slowdown — and evict-one-turn turns it into a death spiral

**What (plain language).** Until step 12 a live agent turn costs ~3 s. From
step 13 on, *every* turn costs ~41 s, forever. Nothing gets slower; the
agent re-reads its entire memory from scratch on every turn.

**Evidence.** Per-step rows in `latency-20261223-193459.json`: steps 0–12
prefill only ~2,430 new tokens/step (2.6–3.6 s TTFT, prefill 730–961 tok/s).
Step 13 (first compaction) prefill jumps to **31,861 tokens**, TTFT 37.9 s —
and prefill *speed rises* to 856 tok/s, then settles ~760–850 tok/s for steps
13–29 (17 compactions, one turn each). Bucket math: 24–32K p50 TTFT 41.0 s is
20 steps of which 17 are post-compaction; steps 10–12 in the same bucket are
still 3.4–3.6 s. Prefill p50 barely moves across the whole run (919 tok/s at
0–8K → 789 at 24–32K, −14%).

**Cause chain.** (1) At the 32K limit the protocol (`compact_to: 1.0` in the
run config — evict exactly one turn) deletes the oldest turn, which sits
immediately after the system prefix. (2) Every retained token shifts position,
so the llama.cpp prefix cache collapses to the 205-token system prefix
(measured `cache_n=205`). (3) The whole ~29–32K prompt is re-prefilled at
~800 tok/s ≈ 40 s. (4) Adding one new screenshot turn (~2.45K tokens) pushes
the window back over the limit, so the *next* step evicts one turn and
re-prefills everything again. The agent pays full-memory re-read per turn
indefinitely — a stable, self-sustaining stall, not a one-off spike.

**Confirm/refute.** Already confirmed three ways: A-baseline (same protocol,
42.2 s p50 post-compaction, `cache_n=205`), A-tuning §2.5 (policy sweep),
and the phase-vs-bucket split in B/D-tuning. Refutation test if needed:
re-run 30 steps with `compact_to: 0.5` — predicted TTFT p50 back to ~3.4 s.

**Implication.** The headline "TTFT p50 38.6 s" in EVAL §3 is a property of
the *bench's eviction policy*, not of profile A or of 32K context. Any
long-running agent task that reaches the context limit under one-turn
eviction effectively freezes (41 s/turn, and the re-prefill also re-encodes
every retained screenshot through ViT). Production policy must be
evict-to-50% (see FM-2) — and even then the stall step is real and must be
surfaced in UX timeouts.

## FM-2. Front-eviction destroys prefix reuse on llama.cpp hybrid models; checkpoints/cache-reuse do not rescue it — evict-to-50% only amortizes the pain

**What.** You cannot keep "most of the KV cache" after dropping old turns.
It's all-or-nothing: keep the prefix byte-identical, or re-pay the full
prefill.

**Evidence.** A-tuning §2.5: after compaction `cache_n=205` (system prefix
only) with default `-ctxcp 32`, `cache_n=0` with `-ctxcp 0`, `cache_n=205`
with `--cache-reuse 256` — no variant rescues retained turns. Policy table
(20 steps): one-turn eviction = 7 compactions, 41.4 s mean re-prefill, wall
337 s; evict-to-50% = 2 compactions, ~20.2 s re-prefill, wall 106 s; hard
16K budget = 4 compactions × 8.3 s, wall 87 s, TTFT p95 8.3 s. Same finding
independently in B-tuning §3 (3 compactions, 8.3 s re-prefill of ~17.2K) and
D-tuning §4 (3 compactions, 23.1 s), and at larger contexts in
context-scaling §5 (A@56K stall 41.2 s, B@64K 17.5 s, D@64K 49.5 s).

**Cause chain.** llama.cpp prompt caching is prefix-matching on token
sequence + RoPE positions. Deleting a turn from the front re-bases every
retained token's position, invalidating its KV, on these hybrid-attention
models (A/B/D are all `qwen35`-family hybrids). Checkpointing
(`-ctxcp`/`--cache-reuse`) does not trigger for position-shifted suffixes.
Evict-to-50% reduces *frequency* (pay ~17K re-prefill once per ~6 turns
instead of ~32K every turn) — total re-prefill work per token of history is
roughly unchanged (context-scaling §5: amortized 1.18→1.29 s/Ktok for A when
doubling window; "bigger context buys more retained turns, not less work").

**Confirm/refute.** Confirmed by three independent tuning matrices. Open
question: does Basalt's paged/elastic KV avoid this? Its accum run shows
near-perfect prefix caching between steps and a 17.5K re-prefill in ~2.2 s
(qwen4-gsalt §3) — but at 6–8K tok/s effective prefill that may be speed, not
position-independence. Test: Basalt compaction step's `cache_n` after a
front-eviction.

**Implication for live use.** Per-turn cost as history grows, profile A:
~3.0 s TTFT while growing (new ~2.4K tokens only, prefix cached), then a
~20 s stall turn every ~6 turns at 32K with evict-50% (≈3.3 s/turn amortized
extra), retaining only ~5 turns after each compaction. At 64K (B/D defaults)
the stall doubles (D: 49.5 s) while retained turns only rise to ~13.
Long tasks pay periodic multi-second-to-49 s freezes no matter what — the
harness should expect them (no "agent hung" error at 20–50 s) and the user
choice is stall *size* vs *frequency* vs *memory retained* (16K budget:
8.3 s stalls but ~1 turn retained — effective amnesia). There is no
measured configuration with both long memory and no stalls on llama.cpp.

## FM-3. Thinking-mode trap: every latency/grounding number was measured thinking-off; the template defaults are xhigh/high, and thinking-on both multiplies wall time 2–10× and can zero out actions

**What.** The bench numbers describe a model configuration that exists only
because every bench config explicitly sends `enable_thinking: false`. Any
client that omits that one field silently gets a different, much slower
model — one that may emit no action at all inside a 40-token budget.

**Evidence — the defaults.** EVAL §2: bench CLI and `llamacpp-A.json` send
`enable_thinking: false`; "the served template default is xhigh". All seven
`engines/bench/configs/*.json` carry `"enable_thinking": false`. Basalt's
default effort for Qwen4 is `high` (qwen4-gsalt §1: without the override "a
40-token request produced only `reasoning_content`, `content` null"). Qwen
templates (D/E/F) default to xhigh thinking (profiles.yaml D comment).
`profiles.yaml` itself declares A `reasoning: medium` as its served default.
Freefall's provider currently hardcodes the override
(`provider.py:86`, `"chat_template_kwargs": {"enable_thinking": False}`) —
so the safety of the live path rests on a single hardcoded kwarg in one
client. *Premise check:* the brief states the harness runs xhigh; the code
evidence shows Freefall sends off. The failure mode is therefore precisely
"any path that doesn't send the kwarg" (template default, a new client, an
island override, another endpoint) — not a claim that today's Freefall brain
does it. Either way the gap must be priced:

**Evidence — the multiplier.** (a) Agent protocol, A-tuning T-low
(`reasoning_effort=low`, MTP-3 base): TTFT p50 3,186→4,413 ms (+38%), decode
64.4→39.5 tok/s (−39%; MTP acceptance 77.1%→46.1% — reasoning text drafts
poorly), wall 122→165 s (+35%), and **0/15 steps emitted an action** — the
whole 40-token budget was spent reasoning. (b) Hallucination matrix
(EVAL §4, short prompts, prefill negligible): A thinking-off→xhigh wall
p50 POPE 0.61→4.17 s (6.8×, mean tokens 2→160), MMVP 0.42→4.29 s (10×,
2→175 tok), TruthfulQA 0.33→6.32 s (19×, 2→306 tok, truncation-confounded);
`low` is already as slow as `xhigh` (POPE 4.03 s) — the effort knob barely
matters, the model reasons ~160–300 tokens regardless. (c) Where prefill
dominates, the multiplier collapses: A NIAH 14.03→19.0 s (1.35×) because a
~14 s prefill hides ~5 s of reasoning decode. (d) Basalt/F is the exception
that proves the rule: off→on multipliers are only 1.9–4.6× (POPE 0.28→0.54 s
for 156 reasoning tokens) because its reasoning decode runs ~290–550 tok/s.

**Quantified live-agent gap (A, adequate token cap).** Off: ~3.4 s/turn
(3 s prefill of new tokens + 18-token action). Xhigh: prefill unchanged
(~3 s, growing to ~20 s on compaction turns) **plus** ~160–300 reasoning
tokens at the thinking-degraded decode rate (~40 tok/s measured at low;
xhigh matrix walls imply the same order) = +4–7.5 s → **~7–11 s/turn,
≈2–3× the off cost**, every turn, before any compaction stall. With the
bench's 40-token action cap the cost is not 2–3× — it is *total*: zero
actions emitted (T-low 0/15; Basalt verified identical).

**Cause chain.** Template default reasoning effort → model emits a long
`reasoning_content` stream before any content → (i) action-token latency =
prefill + reasoning decode + action decode; (ii) speculative decoding
acceptance collapses on reasoning text (46% vs 77–87%), so the decode-rate
penalty compounds the token-count penalty; (iii) under a small action
budget the reasoning stream eats the entire cap → `finish_reason: length`,
no action, harness retry loop re-pays prefill each retry.

**Confirm/refute.** Confirmed for A (T-low) and F (Basalt §1). Unmeasured:
ScreenSpot grounding *with* thinking on (no run exists — see FM-9), and
xhigh (vs low) on the agent protocol specifically. Test: 15-step protocol
with `reasoning_effort: xhigh`, max_tokens 512, count actions emitted and
time-to-first-*content*-token (not first token).

**Implication.** All quoted TTFT/decode/grounding numbers are conditional
on `enable_thinking: false` being sent per request, forever, by every
client. This must be treated as a load-bearing protocol requirement, not a
tuning preference: omit it once and per-turn latency triples and actions
can silently vanish. Conversely, thinking-on is not pure cost for F
(FM-9) — the off/on choice is per-profile, and the bench has only priced
"off" for speed and grounding.

## FM-4. Decode tok/s is a protocol property, not a model property — warm/repetitive numbers overstate cold single-shot tasks 2–5×

**What.** The same model+engine reports decode rates from 27 to 651 tok/s
depending on prompt history and output length. Quoting the warm number for
a cold task is the single easiest way to over-promise speed.

**Evidence.** Profile A (llama.cpp, MTP-8): ScreenSpot single-turn items
decode p50 **47 tok/s** (min 27.4, p95 81.8) vs 30-step agent protocol p50
**121–122 tok/s** (`quality-A-IQ3_S.md` vs A-eval/C-final) vs no-speculation
28.2 tok/s (A-tuning). Basalt/Qwen4: honest short-action low-context
**203 tok/s** (40-token cap, fresh ~2.6K prompt) vs accumulating-history
**651 tok/s** p50 (drafter accepted 35/35 every round from step 5; 256-token
independent generations measured 255 and 364 tok/s client-side,
qwen4-gsalt §3.1) vs ScreenSpot gate 278.5 tok/s. B (no speculation):
ScreenSpot decode 159.8 tok/s vs agent-protocol 128.4 — the *only* profile
whose cold number isn't speculation-inflated. Ignis: 71–74 tok/s client-side
with DFlash2 acceptance reaching 100% at context >12K yet still slower than
tuned A.

**Cause chain.** (1) Speculative decoding (MTP-8 on A/D, DFlash2 on
Basalt/ignis) pays only when drafts match: repetitive agent actions over a
long cached history → acceptance 80–100% → apparent decode multiplies
(A: 28→122 tok/s is +333% from speculation alone). Cold single-shot JSON
clicks → acceptance collapses → decode falls to draft-verification speed.
(2) Short outputs (18-token EOS action; ~20-token click JSON) amortize
draft warm-up and expert-cache paging poorly — Basalt's non-hot experts
live in RAM (11.0 GiB) and its low-context number is the cold-expert price.
(3) Decode-over-18-tokens is inherently noisy (A-baseline §10: ±5% band,
per-step token counts tiny).

**Confirm/refute.** Confirmed by the cross-protocol spread above on
identical hardware/configs. The 203 vs 651 Basalt pair is the cleanest
controlled contrast (same engine/model, only history accumulation differs).

**Implication.** Plan single-shot interactions (first click on a fresh
screen, one-off questions) with the *cold* numbers: A ≈47 tok/s decode /
1.77 s per item, F ≈203–278 tok/s. Plan long repetitive agent runs with
warm numbers only after the drafter has warmed (several turns). Any
capacity promise ("actions at 650 tok/s") that doesn't state history length
and output length is meaningless. Note also that speculation is
output-preserving under greedy (identical text/token counts in A/D tuning),
so this is purely a latency-accounting failure mode, not a quality one.

## FM-5. Prefill cost scales with pixels and history, not with "context bucket" — image resolution is a latency dial nobody has tuned

**What.** Turn latency is bought per screenshot-token. A 1080p frame costs
~2,050 image tokens before a word of text; ViT encoding alone is ~735 ms of
every A turn (~25% of growth-phase TTFT).

**Evidence.** Agent protocol: ~2.4K new tokens/step (~2,050 image + ~360
text) → A TTFT 2.7 s at step 0 rising to 3.6 s by step 12 purely from
attention over growing KV (prefill 919→730 tok/s across steps 0–12, same
2,430 tokens/step). ScreenSpot (A): prompt tokens 127→2,127 tracking native
image size; median latency **1,188 ms** for items <700 prompt tokens
(n=136) vs **2,960 ms** for >1,500 tokens (n=103); A-quality splits it as
1,181 ms (960×540) vs 2,677 ms (larger) at *identical accuracy* (96.1% vs
96.6%). ViT delta (text-only control, A-baseline §4): 3,314 ms image vs
2,579 ms text prompt → ~735 ms/1080p screenshot, n=1 each. Prefill also
degrades with context length everywhere: A 919→789 tok/s (−14%), D 827→646
(−22%), B 2,110→1,879 (−11%) from 0–8K to 24–32K buckets.

**Cause chain.** Image tokens dominate the per-step token budget (~85%);
ViT encode is inside prefill for every engine measured (llama.cpp exposes
no ViT timing; Basalt/ignis likewise). Attention cost over the cached
history grows with context even when only new tokens are processed.
Screenshot resolution therefore sets both TTFT floor and latency variance —
the top-10 slowest ScreenSpot items (3.19–3.27 s) are all ~2.1K-token large
images at perfectly normal 800–831 tok/s prefill: volume, not pathology.

**Confirm/refute.** The resolution split is confirmed at equal accuracy
within the gate. Unmeasured: grounding accuracy vs deliberate downscaling
(e.g. 2560×1600 native portal frames → 1080p or 720p sends). A-tuning §2.4
shows `--image-max-tokens 4096` changes nothing at 1080p (natural ~2,050
tokens < 2,116 cap) — the cap is not the lever; input resolution is.

**Implication.** The live agent captures at native display resolution and
pays proportionally more than every bench number (benches used ≤2,648×1,730
items, mostly ≤1920×1080). Downscaling/compression of frames before send
is the largest untested latency lever available — plausibly ~2× turn
speedup at zero measured accuracy cost at 960×540 — but it interacts with
FM-7/FM-8 (small icons) and must be gated on ScreenSpot, not assumed.

## FM-6. VRAM "context limits" are end-of-prefill compute-graph failures, not KV limits — and production `--fit` hides them by silently shrinking context

**What.** A@56K / B@100K / D@96K are not "the KV cache fits until here".
One step past the boundary the server is healthy, the prompt fully
prefills, and then the compute-graph allocation for the last chunk fails.
With production `--fit on`, instead of failing, the server quietly serves a
smaller context than configured.

**Evidence.** context-scaling §1: every over-max run (A 60K/64K, B 104K/128K,
D 100K) fails identically — `allocating 239.19 MiB … cudaMalloc failed →
failed to allocate compute graph → failed to process mtmd chunk` after
61,153/61,358 tokens prefilled; sampled nvidia-smi peaks on failed rows
(15,722–15,834 MiB) *undercount* because the failed allocation never lands.
All three GGUFs declare 262,144-token context in metadata; the binding
constraint is peak compute buffer at high ctx (peak−loaded ≈ +158 A / +180 B
/+365 D MiB), with KV slopes 43 KiB/token (A, D) vs 13.3 KiB/token (B,
10-of-40-layers hybrid). Sweep used `--fit off` deliberately; report §0
notes production `--fit on` "would silently reduce ctx instead of OOM — a
worse outcome for an agent than a clean config".

**Headroom at recommended defaults (16,303 MiB total; desktop is on the
iGPU — gnome-shell uses 3 MiB on the dGPU in every tuning run; STT/TTS are
CPU-only, 0 VRAM, confirmed in all VRAM tables and EVAL §5):**

| Profile | Default ctx | Peak MiB | Headroom vs 16,303 | Notes |
|---|---|---|---|---|
| A | 32K | 14,724 | 1,579 | 48K: 15,412 (891 spare); 56K max: 15,756 (547) |
| B | 64K | 15,302 | 1,001 | 32K: 14,866; 100K max: 15,794 (509) |
| D | 64K | 14,382 | 1,921 | 32K: 13,008 (3,295 spare); 96K max: 15,760 (543) |
| F (Basalt) | 32K | 15,359 | **944** | tightest; 11 GiB of experts in system RAM |
| E | 32K | unmeasured | — | expected to fit (B-class), unverified |
| ignis | 262K pool | 14,593 | 1,710 | but vision lanes drop older images (FM-10) |

**Cause chain.** Loaded VRAM = weights + mmproj + KV(ctx) + MTP/SSM state +
compute buffers. Peak adds the end-of-prefill compute graph. Within ~500 MiB
of the ceiling, the graph allocation — not KV — is what fails, and
`--fit on` masks near-boundary configs by shrinking ctx at load.

**Confirm/refute.** Confirmed on 4K-granularity boundaries (next step always
fails). Caveat: fill probes used one 1080p image at the end of synthetic
text history; image-heavy histories have "the same KV peak but more ViT
time" (§8.4), and B@100K passes the ≥500 MiB criterion by 9 MiB.

**Implication.** (1) Treat 56K/100K/96K as measured ceilings under `--fit
off`, never defaults — defaults 32K/64K/64K leave 1.0–1.9 GiB, which is
also the budget that absorbs desktop-on-dGPU surprises if the display ever
moves off the iGPU. (2) A configured ctx may silently not be the served
ctx; the harness should verify `n_ctx_slot` at load. (3) F at 32K already
sits at 944 MiB headroom with elastic KV — raising F's context or running
anything else GPU-side alongside it is unmeasured risk. (4) "STT alongside
the model" costs 0 VRAM (CPU sherpa) and ~2 GB RAM — comfortable at every
profile; the RAM pressure that matters is Basalt's expert spill and
llama.cpp's ~8 GiB prompt cache (context-scaling §4: MemAvailable minima
9.3–20.8 GiB).

## FM-7. A's remaining 3.6% grounding misses are semantic far-misses on icons, not precision jitter

**What.** Of 306 ScreenSpot items, A misses 11 (295 hits, 0 parse errors
*as counted by the bench parser* — see FM-8). Only one miss is a near-miss.
The rest picked a completely wrong target, fast.

**Evidence (per-item, `quality-A-IQ3_S-items.jsonl`; distances recomputed
center-of-bbox in 0–1000 norm space).** By type: icon 93.7% (118/126) vs
text 98.3% (177/180) — 8 of 11 misses are icons. By source: Windows 95.6%
(7 misses), macOS 97.3% (4). Distances: one near-miss at 21 norm-units
("fill in red", 17×17 px bbox at 960×540, predicted 12 px left of box); two
at ~103–105 ("add this page to favourites" — y one toolbar row low;
"adjust the left indent" — same row, wrong widget); the other eight are
214–803 norm-units away, e.g. "undo" predicted at (817,605) vs bbox center
(817,59) — correct x-column, catastrophically wrong y; "open the image in
memo" predicted (655,44) vs a bbox covering half the screen; "select python
interpreter" predicted (107,320) vs center (681,131). Several instructions
are genuinely ambiguous against their screenshots ("choose language for
windows" with a 452-px-wide strip bbox; "the internet icon"). Miss latencies
(1.10–3.03 s) and prompt sizes (1085 mean tokens vs 1132 for hits) are
unremarkable — wrong answers arrive at normal speed.

**Cause chain.** Small unlabeled targets (icons) + ambiguous referring
expressions → the model selects a plausible-but-wrong element; coordinate
*emission* is precise (text targets: 98.3%). This is target-selection
semantics, not motor noise — a repair loop that re-aims "a few pixels over"
would fix 1 of 11 misses.

**Confirm/refute.** Confirmed as far as single-run greedy data goes
(±~2 pts Wilson uncertainty per A-quality §8). Untested: thinking-on
grounding (FM-3), temperature ≠ 0 (live Freefall provider defaults
temperature 0.2, bench is greedy — icon jitter under sampling is
unmeasured), and multi-turn/history context (live agent never grounds
from a bare screenshot+instruction).

**Implication.** Expect ~1 in 27 single-shot clicks to land on a wrong
element, concentrated on icons and vague instructions ("the internet
icon", "undo", "view the game for me"). Recovery must be semantic —
verify state changed as intended, re-read the screen, re-ask — not
pixel-nudging. Screenshot downscaling (FM-5 lever) risks exactly these
small-icon items and needs its own gate.

## FM-8. Coordinate-space convention is verified in the bench and fragile in the harness; the bench parser also silently rescues malformed output

**What.** Two distinct traps share one root: the number the model emits is
meaningless without an agreed space, and the bench's scoring pipeline is
more forgiving than a live action parser.

**Evidence — convention.** Bench system prompt defines per-axis 0–1000
norm (`x = 1000·pixel_x/width`); A-quality §1 verifies empirically: max raw
coordinate over 306 answers is 988; interpreting raw points as pixels
scores **8.5%** (26/306), normalized interpretation scores 96.4%; the
960×540 pilot shows exactly the predicted ×1.04/×1.85 axis ratios. The
gate converts norm→native pixels before the bbox test — correct for
native-size sends. F/Basalt has no convention confound either
(predictions span the real pixel range after conversion; qwen4-gsalt §4).

**Evidence — parser rescue.** 2 of A's 11 misses have malformed raw JSON
that the bench nonetheless converted to a point (counted `miss`, not
`parse_error`, hence the reported 0.0% parse-fail): `{"action": "click",
"x": [18, "217"]}` ("the internet icon") and `{"x": [817, 605]}` ("undo") —
the model put both coordinates inside `x` as an array; the extractor took
the two integers as (x,y). A strict live parser (JSON-schema action
grammar) rejects both — in production these are parse failures with a
retry/repair loop, not silent wrong clicks. Whether rescue or rejection is
better is a harness decision; the bench number (0 parse errors) must not
be quoted as the live parse-failure rate.

**Cause chain (live risk, unverified).** Live capture path differs from
bench: portal frames at native display size (2560×1600), possible
resize/crop/multi-monitor offsets between capture, model input, and action
injection. Norm→pixel conversion must use the *sent image's* dimensions
then map to screen coordinates with the correct origin/scale; any mismatch
(display size vs capture size vs resized send size, letterboxing, a
cropped region) produces systematic, axis-dependent error that looks
exactly like "the model can't ground" — including the classic symptom of
y errors ~1.85× x errors on 16:9 frames. No live-path measurement exists
(harness eval §6 is mock-only; live run not yet done).

**Confirm/refute.** Bench convention: confirmed. Live-path conversion:
unverified — refute/confirm by (1) logging sent-image dims + emitted norm
coords + converted pixel coords per action (model-io log already captures
requests/responses), (2) a synthetic-frame probe (known bbox at known
norm coords through the real capture→send→convert path), (3) checking for
the axis-ratio signature in live miss patterns.

**Implication.** Grounding failures in live use must be triaged
convention-first (logging will show it immediately: systematic scale/offset
= harness bug; scattered far points = model, FM-7). And the action parser's
strictness must be a deliberate choice: tolerant extraction converts
format failures into wrong clicks (worse), strict rejection converts them
into retries (slower but recoverable).

## FM-9. F/Qwen4 inverts the matrix: best-in-matrix hallucination scores with thinking on, worst grounding with thinking off — a specialization/mode confound, not a single quality number

**What.** F is simultaneously the best perception model measured and, by a
wide margin, the worst grounder — and the two crowns were earned in
different thinking modes, so neither headline compares like-for-like.

**Evidence — hallucination (EVAL §4).** F-on (xhigh reasoning) is best in
the entire matrix on POPE 94.3%, MMVP 84.0%, TruthfulQA 89.0%, NIAH 100%
(n=9 smoke) — with zero truncations at n=300 scale. F-off collapses on the
same items: MMVP 61.3% (worst cell in the matrix), TruthfulQA 71.3%, POPE
88.0%. Thinking alone is worth +6.3/+22.7/+17.7 points for F — far more
than for A (+8.3/+4.7/−2.0 off→xhigh) — because raw Qwen4 reasons over the
image before answering.

**Evidence — grounding (qwen4-gsalt §4, thinking OFF, 40-token cap).**
69.6% (213/306, 4 parse errors), McNemar vs B: −12.1 pts, p=0.0006, gate
REJECT. The failure is Windows-specific and total: Windows 61.6% (98/159)
vs macOS 78.2% (115/147); first-100 subset (all Windows) 54%. Per-item
recompute: F's 89 misses have median center-distance **663 norm-units** —
essentially random target selection (only 2/89 within 50 units), unlike
A's mostly-precise profile. Text≈icon (70.6%/68.3%) — not an icon problem.

**Cause chain (three confounded changes).** (1) *Fine-tuning*: A/B/D are
H-company Holo fine-tunes built for GUI action; F is the raw Qwen4 base —
strong general perception/reasoning, no coordinate-emission training
signal. (2) *Mode*: grounding was measured off (FM-3's 40-token trap makes
on-mode grounding impossible without a bigger budget — unverified whether
thinking-on grounding recovers F the way it recovers F's MMVP/TruthfulQA).
(3) *Engine/quant*: NVFP4 pack on Basalt vs GGUF on llama.cpp changed
together with the model. The Windows collapse (61.6% vs B's 86.2% on the
same items, while macOS matches B) suggests training-data familiarity
rather than a coordinate-convention bug (which would hit both platforms).

**Confirm/refute.** Missing controls, in order of decisiveness:
(1) F ScreenSpot thinking-on with ≥512-token budget — if grounding jumps
toward 85%+, FM-9 is mostly a mode artifact; if it stays ~70%, it's base-model
specialization. (2) Qwen4 GGUF on llama.cpp, off — separates engine from
model. (3) E (Qwen3.6 base, B's parent) ScreenSpot — brackets how much of
B's 81.7% is the Holo fine-tune vs the base.

**Implication.** Do not select profiles on any single headline. F-on is
the right tool for "look and reason" queries (and fast at them, FM-3d);
A/D-off are the right tools for direct clicking today. F as an *acting*
profile needs fine-tuning or a verified thinking-on grounding mode first —
the current 69.6% would fail ~1 click in 3, with misses that are
wrong-element, not near-misses.

## FM-10. Method artifacts that inflate or deflate specific numbers (read before quoting any of them)

- **Evict-one-turn headline (FM-1).** EVAL §3's all-steps TTFT p50 38.6 s /
  p95 42.9 s describe `compact_to: 1.0`, a policy no production path uses
  (profiles.yaml comments specify 0.5). Quote instead: growth-phase TTFT
  2.7–3.6 s; evict-50% p50 3.4 s / p95 19.9 s (A C-final).
- **Bucket n is tiny where it looks most interesting.** 8–16K and 16–24K
  buckets have n=3; 0–8K n=4. The 24–32K bucket mixes 3 growth steps with
  17 compaction steps. p95 on 30 samples is ~the 29th order statistic
  (`LATENCY.md` note) — treat ±3% (prefill/TTFT) / ±5% (decode), clocks
  unlocked, single run per cell (repeats=1 in the A configs; idle-GPU
  re-run drift −0.5%/+1.4%/+0.6% median is the only variance estimate).
- **Basalt's first 30-step run did not accumulate history** — its
  "2 simulated compactions" were harness bookkeeping over fresh ~2.6K
  prompts (qwen4-gsalt §2 caveat). The 203 tok/s figure is honest for
  fresh-prompt short actions; only the accum run (651 tok/s, FM-4) is
  comparable to A/B/D protocols.
- **Ignis numbers are derived, not server-reported**: client-side
  prefill = processed/TTFT, `cached_tokens` always 0, checkpoint reuse
  invisible in usage. Text-only "6,401 tok/s effective" vs ~1,150 cold is
  cache accounting, not throughput. Its vision run re-prefills every step
  because the 2-image lane cap (4,096 vision tokens ≈ two 1080p frames)
  rewrites the prompt when older images drop — TTFT p50 6.5 s with images
  vs 2.2 s text-only. Cross-engine prefill comparisons are invalid unless
  "processed" vs "effective" tokens are stated.
- **ScreenSpot is single-turn, greedy, history-free.** Live grounding adds
  accumulated history, temperature 0.2 (Freefall provider default vs bench
  greedy 0), native-display-resolution frames, and compounding multi-step
  error. 96.4% is a floor-setting capability measure, not a task-success
  rate.
- **Decode over 18 tokens.** The agent protocol's actions EOS at 18 tokens
  (not the 40 cap); per-step decode tok/s is therefore a small-sample
  statistic — another reason FM-4's spread should be read as protocol
  regimes, not measurement error.

---

## Summary table — what a live agent actually pays (profile A unless noted)

| Regime | TTFT / turn | Decode | Source |
|---|---|---|---|
| Growth phase, prefix cached, thinking off | 2.7–3.6 s (steps 0–12) | ~115–135 tok/s (warm, MTP-8) | A-eval steps |
| Compaction turn, evict-50% @32K | ~20 s, 1 turn in ~6 | ~121 tok/s | A-tuning P-c50/C-final |
| Compaction turn, evict-one (bench only) | ~41 s, every turn | ~114 tok/s | A-eval steps 13–29 |
| Compaction turn @64K (D) / @56K (A) | 49.5 s / 41.2 s | — | context-scaling §5 |
| Thinking on (xhigh), adequate cap | +4–7.5 s/turn vs off | ~40 tok/s on reasoning | T-low + matrix |
| Thinking on, 40-token cap | no action emitted | — | T-low 0/15; Basalt §1 |
| Single-shot click, cold (ScreenSpot) | p50 1.77 s/item | 47 tok/s | quality-A |
| F/Basalt short action, cold / warm | TTFT p50 0.84 s / 0.79 s | 203 / 651 tok/s | qwen4-gsalt §§2–3 |

**Top risks, ranked:** (1) compaction stalls are structural on llama.cpp
(FM-1/FM-2) — every long task pays them; (2) thinking-mode fragility
(FM-3) — one omitted kwarg triples latency and can zero actions;
(3) warm-decode quoting (FM-4) over-promises cold-task speed 2–5×;
(4) grounding misses are semantic (FM-7) and F's are catastrophic (FM-9) —
recovery must verify-and-retry, not re-aim; (5) live coordinate conversion
is unverified (FM-8) and is the first suspect for any live grounding
regression. **Cheapest untested wins:** frame downscaling for latency
(FM-5), F thinking-on grounding control (FM-9), live-path coordinate probe
(FM-8).
