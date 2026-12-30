# Snap-sweep: would snapping clicks to the nearest UI element center fix profile F's ScreenSpot strict failures?

Date: 2026-12-30. Lane: SNAP-SWEEP (CPU only, stored predictions only, no reruns).
Script: `~/projects/ai-stack/evals/snap_sweep.py` (rerun: `python3 ~/projects/ai-stack/evals/snap_sweep.py`).
Inputs: `engines/results/A-eval-fix20261225/` (A-on/A-off/B-on/D-on/E-on, F-on pre-fewshot),
`A-eval-fewshot20261226/` (A-off/F-on/F-off/F-low fewshot), `qwen4-gsalt/quality/` (F-old),
annotations `datasets/screenspot-v2/desktop/items.jsonl`.

## Verdict

**Snap helps F more than A, but does not fix F's strict failures.** F's parsed misses are
genuine near-misses (median distance-to-target-box 50 grid units pre-fewshot), so even the
*risky* oracle variants recover many of them, while A's few parsed misses are mostly far
outliers. But the pre-fewshot F-on deficit is majority parse errors, which snap cannot touch:
with PE=57 excluded, F-on's absolute ceiling (every parsed miss recovered) is 81.4% — still
below A's *unsnapped* 86.9%. Fewshot F-off is PE-bound too (gap to A-off-fewshot is 13 of 14
items parse errors). Snap is a worthwhile localization patch (expected live gain roughly
+2..+7pp for F-on pre-fewshot, +1..+2pp for F-off-fewshot; see bounds below), not a
substitute for the parser/fewshot fixes. Where F fails with PE=0 (F-on/F-low fewshot), oracle
snap gains are large (+15.0/+20.3pp at R=100 clamp) because the failures are pure localization.

## Method and honesty bounds (read before quoting numbers)

- **Point source:** stored `predicted` per item, converted pixel->normalized 0-1000 grid.
  Asserted in-script for all fix/fewshot cells: stored PE count (predicted=None) equals
  strict-parse failures of `raw`, and R=0 hits exactly reproduce stored strict hits
  (anchors: F-on pre 208/306=68.0% PE57; F-off-fewshot 271/306=88.6%). Exception:
  F-old-qwen4 is old-era lenient storage (stored PE=4 while 159 raws fail strict parse);
  its sweep uses stored points as-is and its 69.6% baseline is stored-era, not strict-comparable.
- **Denominator** is always all 306 items. Parse-error items have no point, are excluded
  from snapping, and counted separately — they cap every gain below.
- **Dataset annotation reality:** ScreenSpot-v2 export has ONE target bbox per item; 306 items
  over 203 unique screenshots (128 images have 1 item, max 5). There is no full element
  inventory per screenshot. Therefore:
  - `oracle_center` (snap to TARGET box center within R) and `oracle_clamp` (clamp into TARGET
    box if within R of its edge) are **ORACLE upper bounds** — they use ground-truth target identity.
  - `coimg_*` variants snap/clamp to the nearest annotated box among items sharing the same
    screenshot. This is a **sparse proxy, still optimistic**: the target is always in the
    candidate set by construction, and there are at most 4 distractor boxes vs the dozens of
    real UI elements a live detector would propose. Wrong-snap losses measured here are a
    lower bound on live losses.
- Radius R is in anisotropic 0-1000 grid units (R=50 is 5% of width and 5% of height;
  e.g. ~96x54 px on a 1920x1080 screen). Hit = point inside target bbox, edges inclusive.
- `ceiling` = hits if every parsed miss were snapped home (R=inf oracle); unreachable live.

## Why F vs A differs: gap decomposition

Pre-fewshot (A-on vs F-on), baseline gap 18.9pp = 58 items:

- Parse errors: A-on 34 vs F-on 57 -> 23 items (7.5pp). **Snap-irreducible.**
- Parsed misses: A-on 6 vs F-on 41 -> 35 items (11.4pp). Partly snap-recoverable.

Fewshot-off (A-off-fewshot vs F-off-fewshot), baseline gap 4.5pp = 14 items:

- Parse errors: 11 vs 24 -> 13 items (4.2pp). **Snap-irreducible.**
- Parsed misses: 10 vs 11 -> 1 item. Snap is nearly irrelevant to this gap.

Median miss distance-to-box (grid units): F-on pre 50, A-on 62 (only 6 misses),
A-off-fewshot 388, F-off-fewshot 77, F-on-fewshot 75, F-low-fewshot 63, F-old-qwen4 511.
A's parsed misses are far outliers (wrong-region clicks); F's current-era misses hug the target.

## Focused F-vs-A results (strict acc%)

| pair | variant | R=0 | R=50 | R=100 | R=200 | ceiling |
|---|---|---|---|---|---|---|
| A-on (fix) | oracle clamp | 86.9% | 87.6% (+2) | 88.2% (+4) | 88.2% (+4) | 88.9% |
| F-on pre-fewshot | oracle clamp | 68.0% | 74.8% (+21) | 77.8% (+30) | 79.4% (+35) | 81.4% |
| A-on (fix) | oracle center | 86.9% | 87.3% (+1) | 87.6% (+2) | 88.2% (+4) | 88.9% |
| F-on pre-fewshot | oracle center | 68.0% | 70.3% (+7) | 74.5% (+20) | 77.8% (+30) | 81.4% |
| F-on pre-fewshot | co-img center (proxy) | 68.0% | 70.3% (+7/-0) | 74.5% (+20/-0) | 77.5% (+30/-1) | - |
| A-off-fewshot | oracle clamp | 93.1% | 93.8% (+2) | 94.4% (+4) | 94.4% (+4) | 96.4% |
| F-off-fewshot | oracle clamp | 88.6% | 89.5% (+3) | 90.8% (+7) | 91.5% (+9) | 92.2% |
| A-off-fewshot | oracle center | 93.1% | 93.5% (+1) | 93.5% (+1) | 94.4% (+4) | 96.4% |
| F-off-fewshot | oracle center | 88.6% | 89.5% (+3) | 89.9% (+4) | 90.8% (+7) | 92.2% |

Gap trajectory: pre-fewshot F-A gap 18.9pp -> 10.4pp (oracle clamp R=100) -> 8.8pp (R=200) ->
7.5pp at ceiling (= PE gap, irreducible). Fewshot-off gap 4.5pp -> 3.6pp (R=100, either oracle
variant) -> 4.2pp at ceiling. **Snap narrows the F-A gap because F has more near-misses; it
cannot close it in either regime, and in the fewshot-off regime the gap is PE, not geometry.**

Cells with PE=0 (pure localization failures) show the largest oracle headroom:
F-on-fewshot clamp R=100 88.9% (+46 items, +15.0pp), center R=100 82.7% (+27);
F-low-fewshot clamp R=100 88.9% (+62, +20.3pp), center R=100 82.0% (+41).
Co-img proxy tracks oracle closely at R<=100 (<=1 loss item in F/A cells) but losses appear
at R=200 even with <=5 candidates/image (F-low center -5, F-on-fewshot -3, A-off-fewshot -3):
with a real dense element inventory, large R will snap some correct clicks onto neighbouring
elements. Keep R<=100 grid units, prefer ~50.

## Expected live gain range (judgement, bounded by the sweeps)

- Hard upper bound = oracle clamp at chosen R (target detected, correctly nearest).
- Lower anchor = co-img center gains minus unobserved dense-distractor losses (unknown here).
- Live gain for F-on pre-fewshot at R=50-100: **approx +2..+7pp** (oracle bracket +2.3pp
  center/R50 to +9.8pp clamp/R100, discounted for detector recall <100% and wrong-nearest snaps).
- Live gain for F-off-fewshot: **approx +1..+2pp**. For F-on/F-low fewshot (PE=0):
  **approx +5..+15pp** if a detector finds most targets. For A cells: **+0..+1.5pp**.
These ranges are estimates from stored-point geometry only; this sweep cannot measure
detector recall or dense-UI wrong-snap rates. A live A/B with real boxes is required before shipping.

## What a live implementation would need

1. **Element-box source** (the dataset provides none beyond targets):
   - OS accessibility tree — AT-SPI2 (Linux), UI Automation (Windows), AX (macOS): exact boxes,
     no inference cost; gaps for canvas/custom-drawn/remote-desktop surfaces and transform bookkeeping.
   - Vision UI-element detector (OmniParser-style) run on the same screenshot: works anywhere
     pixels exist; adds per-click latency/compute and detector error modes.
   - Hybrid a11y-first with vision fallback is the robust option.
2. **Harness hook:** post-process the parsed click point in the click path before acting:
   nearest *clickable* candidate center (or minimal clamp into its box) within R (recommend
   R~50 grid units, i.e. 5% of screen dimension, tuned per density); refuse/keep raw point when
   two candidates are near-tied; log snapped distance + candidate for offline gained/lost accounting.
3. **Scope honesty:** snap does nothing for parse errors (the dominant F-on pre-fewshot loss,
   57 items, and the entire fewshot-off F-A gap). Parser strictness/fewshot remains the bigger lever there.

## Appendix: per-cell strict accuracy vs R (all cells, all variants)

Cell baselines and ceilings:

| cell | strict R0 | PE (excluded from snap) | parsed misses | ceiling if ALL parsed misses snapped (R=inf oracle) | median miss dist-to-box (grid units) |
|---|---|---|---|---|---|
| A-on (fix) | 86.9% (266) | 34 | 6 | 88.9% (272) | 61.5 |
| A-off (fix) | 85.3% (261) | 37 | 8 | 87.9% (269) | 325.2 |
| B-on (fix) | 45.4% (139) | 163 | 4 | 46.7% (143) | 138.8 |
| D-on (fix) | 87.3% (267) | 29 | 10 | 90.5% (277) | 74.1 |
| E-on (fix) | 16.7% (51) | 250 | 5 | 18.3% (56) | 72.2 |
| F-on (fix, pre-fewshot) | 68.0% (208) | 57 | 41 | 81.4% (249) | 50.0 |
| A-off-fewshot | 93.1% (285) | 11 | 10 | 96.4% (295) | 388.5 |
| F-on-fewshot | 73.9% (226) | 0 | 80 | 100.0% (306) | 74.8 |
| F-off-fewshot | 88.6% (271) | 24 | 11 | 92.2% (282) | 77.1 |
| F-low-fewshot | 68.6% (210) | 0 | 96 | 100.0% (306) | 62.9 |
| F-old-qwen4 | 69.6% (213) | 4 | 89 | 98.7% (302) | 511.4 |

### ORACLE snap-to-target-CENTER (upper bound)

| cell | R=0 | R=25 | R=50 | R=100 | R=200 |
|---|---|---|---|---|---|
| A-on (fix) | 86.9% (+0/-0) | 87.3% (+1/-0) | 87.3% (+1/-0) | 87.6% (+2/-0) | 88.2% (+4/-0) |
| A-off (fix) | 85.3% (+0/-0) | 85.6% (+1/-0) | 85.6% (+1/-0) | 85.6% (+1/-0) | 86.3% (+3/-0) |
| B-on (fix) | 45.4% (+0/-0) | 45.4% (+0/-0) | 46.1% (+2/-0) | 46.1% (+2/-0) | 46.1% (+2/-0) |
| D-on (fix) | 87.3% (+0/-0) | 87.6% (+1/-0) | 87.6% (+1/-0) | 88.9% (+5/-0) | 89.5% (+7/-0) |
| E-on (fix) | 16.7% (+0/-0) | 16.7% (+0/-0) | 17.0% (+1/-0) | 17.3% (+2/-0) | 17.6% (+3/-0) |
| F-on (fix, pre-fewshot) | 68.0% (+0/-0) | 68.6% (+2/-0) | 70.3% (+7/-0) | 74.5% (+20/-0) | 77.8% (+30/-0) |
| A-off-fewshot | 93.1% (+0/-0) | 93.5% (+1/-0) | 93.5% (+1/-0) | 93.5% (+1/-0) | 94.4% (+4/-0) |
| F-on-fewshot | 73.9% (+0/-0) | 74.2% (+1/-0) | 76.1% (+7/-0) | 82.7% (+27/-0) | 91.5% (+54/-0) |
| F-off-fewshot | 88.6% (+0/-0) | 88.9% (+1/-0) | 89.5% (+3/-0) | 89.9% (+4/-0) | 90.8% (+7/-0) |
| F-low-fewshot | 68.6% (+0/-0) | 69.6% (+3/-0) | 74.2% (+17/-0) | 82.0% (+41/-0) | 93.8% (+77/-0) |
| F-old-qwen4 | 69.6% (+0/-0) | 70.3% (+2/-0) | 70.3% (+2/-0) | 70.6% (+3/-0) | 72.5% (+9/-0) |

### ORACLE clamp-into-target-box (upper bound, minimal-move)

| cell | R=0 | R=25 | R=50 | R=100 | R=200 |
|---|---|---|---|---|---|
| A-on (fix) | 86.9% (+0/-0) | 87.3% (+1/-0) | 87.6% (+2/-0) | 88.2% (+4/-0) | 88.2% (+4/-0) |
| A-off (fix) | 85.3% (+0/-0) | 85.6% (+1/-0) | 85.6% (+1/-0) | 86.3% (+3/-0) | 86.3% (+3/-0) |
| B-on (fix) | 45.4% (+0/-0) | 46.1% (+2/-0) | 46.1% (+2/-0) | 46.1% (+2/-0) | 46.4% (+3/-0) |
| D-on (fix) | 87.3% (+0/-0) | 87.6% (+1/-0) | 88.6% (+4/-0) | 89.5% (+7/-0) | 89.5% (+7/-0) |
| E-on (fix) | 16.7% (+0/-0) | 17.0% (+1/-0) | 17.0% (+1/-0) | 17.6% (+3/-0) | 17.6% (+3/-0) |
| F-on (fix, pre-fewshot) | 68.0% (+0/-0) | 72.2% (+13/-0) | 74.8% (+21/-0) | 77.8% (+30/-0) | 79.4% (+35/-0) |
| A-off-fewshot | 93.1% (+0/-0) | 93.5% (+1/-0) | 93.8% (+2/-0) | 94.4% (+4/-0) | 94.4% (+4/-0) |
| F-on-fewshot | 73.9% (+0/-0) | 78.1% (+13/-0) | 82.0% (+25/-0) | 88.9% (+46/-0) | 94.4% (+63/-0) |
| F-off-fewshot | 88.6% (+0/-0) | 89.5% (+3/-0) | 89.5% (+3/-0) | 90.8% (+7/-0) | 91.5% (+9/-0) |
| F-low-fewshot | 68.6% (+0/-0) | 78.1% (+29/-0) | 81.7% (+40/-0) | 88.9% (+62/-0) | 95.1% (+81/-0) |
| F-old-qwen4 | 69.6% (+0/-0) | 70.3% (+2/-0) | 70.6% (+3/-0) | 72.2% (+8/-0) | 74.5% (+15/-0) |

### CO-IMG nearest annotated CENTER (sparse proxy; target always a candidate)

| cell | R=0 | R=25 | R=50 | R=100 | R=200 |
|---|---|---|---|---|---|
| A-on (fix) | 86.9% (+0/-0) | 87.3% (+1/-0) | 87.3% (+1/-0) | 87.3% (+2/-1) | 86.9% (+4/-4) |
| A-off (fix) | 85.3% (+0/-0) | 85.6% (+1/-0) | 85.6% (+1/-0) | 85.6% (+1/-0) | 85.6% (+3/-2) |
| B-on (fix) | 45.4% (+0/-0) | 45.4% (+0/-0) | 46.1% (+2/-0) | 46.1% (+2/-0) | 45.8% (+2/-1) |
| D-on (fix) | 87.3% (+0/-0) | 87.6% (+1/-0) | 87.6% (+1/-0) | 88.6% (+5/-1) | 88.2% (+7/-4) |
| E-on (fix) | 16.7% (+0/-0) | 16.7% (+0/-0) | 17.0% (+1/-0) | 17.3% (+2/-0) | 16.7% (+3/-3) |
| F-on (fix, pre-fewshot) | 68.0% (+0/-0) | 68.6% (+2/-0) | 70.3% (+7/-0) | 74.5% (+20/-0) | 77.5% (+30/-1) |
| A-off-fewshot | 93.1% (+0/-0) | 93.5% (+1/-0) | 93.5% (+1/-0) | 93.5% (+1/-0) | 93.5% (+4/-3) |
| F-on-fewshot | 73.9% (+0/-0) | 74.2% (+1/-0) | 76.1% (+7/-0) | 82.4% (+27/-1) | 89.2% (+50/-3) |
| F-off-fewshot | 88.6% (+0/-0) | 88.9% (+1/-0) | 89.5% (+3/-0) | 89.5% (+4/-1) | 89.9% (+7/-3) |
| F-low-fewshot | 68.6% (+0/-0) | 69.6% (+3/-0) | 73.5% (+15/-0) | 81.0% (+39/-1) | 90.2% (+71/-5) |
| F-old-qwen4 | 69.6% (+0/-0) | 70.3% (+2/-0) | 70.3% (+2/-0) | 70.3% (+3/-1) | 71.9% (+9/-2) |

### CO-IMG clamp into nearest annotated box (sparse proxy; target wins distance ties)

| cell | R=0 | R=25 | R=50 | R=100 | R=200 |
|---|---|---|---|---|---|
| A-on (fix) | 86.9% (+0/-0) | 87.3% (+1/-0) | 87.6% (+2/-0) | 88.2% (+4/-0) | 88.2% (+4/-0) |
| A-off (fix) | 85.3% (+0/-0) | 85.6% (+1/-0) | 85.6% (+1/-0) | 86.3% (+3/-0) | 86.3% (+3/-0) |
| B-on (fix) | 45.4% (+0/-0) | 46.1% (+2/-0) | 46.1% (+2/-0) | 46.1% (+2/-0) | 46.1% (+2/-0) |
| D-on (fix) | 87.3% (+0/-0) | 87.6% (+1/-0) | 88.6% (+4/-0) | 89.5% (+7/-0) | 89.5% (+7/-0) |
| E-on (fix) | 16.7% (+0/-0) | 17.0% (+1/-0) | 17.0% (+1/-0) | 17.6% (+3/-0) | 17.6% (+3/-0) |
| F-on (fix, pre-fewshot) | 68.0% (+0/-0) | 72.2% (+13/-0) | 74.8% (+21/-0) | 77.8% (+30/-0) | 79.1% (+34/-0) |
| A-off-fewshot | 93.1% (+0/-0) | 93.5% (+1/-0) | 93.8% (+2/-0) | 94.4% (+4/-0) | 94.4% (+4/-0) |
| F-on-fewshot | 73.9% (+0/-0) | 78.1% (+13/-0) | 81.7% (+24/-0) | 87.6% (+42/-0) | 92.5% (+57/-0) |
| F-off-fewshot | 88.6% (+0/-0) | 89.5% (+3/-0) | 89.5% (+3/-0) | 90.8% (+7/-0) | 91.5% (+9/-0) |
| F-low-fewshot | 68.6% (+0/-0) | 78.1% (+29/-0) | 81.0% (+38/-0) | 87.9% (+59/-0) | 93.1% (+75/-0) |
| F-old-qwen4 | 69.6% (+0/-0) | 70.3% (+2/-0) | 70.6% (+3/-0) | 72.2% (+8/-0) | 74.5% (+15/-0) |


Notes: (+gained/-lost) vs R=0 per cell. F-old-qwen4 baseline/sweep are on lenient-era stored
points (see Method). B-on/E-on fix cells are PE-dominated (163/250 PE); their tiny parsed-miss
counts make snap effects negligible there regardless of R.
