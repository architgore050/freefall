# RSI-G round 1 — failure modes from EVAL-G suite → generalized fixes

Fixer round (orchestrator spawns the independent re-audit separately; fixer ≠ auditor).
Suite data: `eval-g-agentvenus.md` (same dir). Transfers checked on profile A
where cheap (stored-raw reparse + live spot-checks; no A-only quirks adopted).

## G failure-mode inventory (from suite)

| # | Failure mode | Evidence | Class |
|---|---|---|---|
| G1 | Native `<tool_call>` dialect leaks in text mode → parse errors | SS G-off PE 15/15 dialect (12 product-parser-rescuable clicks, all hits); A-off PE also has computer_use dialect blocks (4+/11) | **harness/parser — FIXED (RSI-G1)** |
| G2 | Thinking-on degrades grounding clicks (near-misses) | G SS on 77.1 vs off 86.9, miss dist median 50px (on) vs 520px (off); F same direction (73.9 vs 88.6) | model-bound; product default thinking=off already correct — no change |
| G3 | Far wrong-element parsed misses (off) | 25 items, median 520px to box | model-bound (perception/grounding tail; A has 10, F 11) |
| G4 | MMVP fine-grained perception weak off | 67.0 vs A 78.3 (F 61.3); b-bias 63% | model-bound |
| G5 | Prefill ~2× slower than F same protocol | 4,018 vs 8,280 tok/s p50; decode comparable 186 vs 203 | pack/engine (21.76GB Q8_0 PLE); no harness fix |
| G6 | Repeat tendency | RAM-blocked (valid n=6 F1-t01 slice only, 6/6 v2+ anecdote); Basalt G RAM footprint (~15.7 GB RSS) cannot coexist with the VM guest on this host — see eval-g doc | infra-blocked; rerun command in eval-g doc |

## RSI-G1 — native dialect click adapter (ADOPTED)

- **Hypothesis:** Qwen-family models trained on `<tool_call>` dialect answer
  text prompts in that dialect; canonicalizing *click* blocks to the plain
  `click X Y` line (shared bounds validation) recovers those turns in the
  product text parser, without guessing at other verbs.
- **Freefall** (`commands.py`, commit b91d045): `parse()` canonicalizes
  `<tool_call>`/`<function=…>` click blocks (coordinate `[x, y]`, x/y
  `<parameter>` pairs incl. stray trailing commas, `computer_use`
  `left_click`, JSON-in-toolcall) to `click X Y`; `click [x, y]` /
  `click(x, y)` line alias before verb dispatch. Click-only scope;
  unrecognized forms keep the existing error path. Tools mode untouched
  (grammar-enforced; Venus tool-call probe passed pre-fix).
- **Bench** (`quality.py`, commit dc9d063): dialect patterns added to
  `parse_click_lenient` only — strict headline unchanged (comparability
  with all prior cells preserved).
- **Offline delta** (stored raws, `rsi_adapter_delta.py` →
  `engines/results/G-agentvenus/rsi-adapter-delta.json`):

| cell | PE | strict | +product parser | +bench lenient(new) |
|---|---|---|---|---|
| G-off-few | 15 | 86.9% | **90.8%** (12 rescued, 12 hits) | 91.8% (15/15 hits) |
| A-off-few | 11 | 93.1% | **95.1%** (6 rescued, 6 hits) | 96.7% (11/11) |
| F-off-few | 24 | 88.6% | 88.6% (0 rescued) | 91.2% lenient hits unchanged (8) |
| G-on / F-on / F-low | 0 | — | unchanged | unchanged |

- **Transfer verdict (A):** POSITIVE — adapter rescues 6 A PE items (all
  hits) in the product parser and all 11 under bench-lenient; A live-trace
  bracket-form failures (`click [x, y]`, overfit-audit probe) are covered
  by the line alias. F specificity: 0 false rescues in product parser.
- **Tests:** freefall 278 passed (5 new RSI-G1 tests in test_commands.py);
  bench 26 passed (incl. dialect lenient-but-not-strict assertions).
- **Live spot-checks (done):** G-off-fewshot limit-100 live pass counts
  identical to stored first-100 (91 hit / 8 miss / 1 PE, lenient 92; the
  live PE was a `double_click` JSON form, lenient-rescued — no dialect
  instance occurred in that pass); A-off-fewshot limit-100 after restore
  also identical (92/4/4, lenient 96). Live checks confirm wiring/no
  regression; the adapter delta itself is measured exactly by stored-raw
  reparse above (deterministic function of the same raws).

## Rejected / deferred hypotheses

- **G2 thinking-off grounding prompt tweak** ("answer immediately, no
  deliberation"): not adopted — would be a prompt change aimed at a
  mode (thinking-on grounding) the product already defaults off; F and G
  both degrade with thinking on, so the lever is the existing default,
  not new prompt text. Revisit only if a thinking-on grounding mode is
  ever productized.
- **Snap/clamp for near-misses:** already swept by SNAP-SWEEP lane on
  stored predictions (oracle bounds quantified; PE gap irreducible).
  Not re-litigated here.
- **MMVP perceptual aids (crop/zoom second look):** IMPROVE-F crop probe
  net-negative extrapolated; no new evidence from G to reopen.

## SIM ledger

One entry appended per adopted fix in `docs/sim-ledger.md` (RSI-G1).
Prediction was: dialect PE items are true clicks in dialect clothing →
adapter rescues ≈ all G PE as hits, ≥ some A PE as hits, 0 F product
rescues. Observed: exactly that (see table).
