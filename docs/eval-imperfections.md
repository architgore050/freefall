# Eval imperfections register

Every known imperfection in our benchmark measurements, in one place. Severity: **critical** = can flip a headline conclusion · **medium** = bounds a claim · **minor** = cosmetic/labelled. "Disposition" says how it's handled now; loop rounds (R2/R3/R4 audits in `docs/report-inputs/loop-*.md`) append verdicts here via the compilers. TODO links here from Step 4 / Upcoming plan.

## Open imperfections

| # | Imperfection | Severity | Disposition / unblock condition |
|---|---|---|---|
| I1 | Strict-vs-lenient grounding adjudication: thinking-on B/E/F emit non-strict-JSON answers (B-on 163 parse errors, E-on 250, F-on 57 of 306); strict headline ranks D>A>F>B>E, lenient ranks A>D>B≈E>F | **critical** | Ruled (LOOP-R2): dual strict+lenient presentation stands, per EVAL §2 — strict is headline, lenient preserved per-item (`engines/results/A-eval-fix20261225/`); see also I11/H9 bench-vs-live grammar note in `loop-R3-fixes.md`. Update 2026-12-28: few-shot format examples measured (`engines/results/A-eval-fewshot20261226/`) cut parse errors 253→35 across A-off/F-off/F-on with no strict drop → adopted into harness prompts (`src/freefall/prompt.py`). I1 stays open for the dual-presentation ruling and unmeasured cells (B/E few-shot not run; F-medium unsupported by Basalt template, aliased to high). |
| I2 | Non-terminating reasoning tails: some E (and few D) items truncate even at 24,576 output tokens (pope-E-on 13 items) | **critical** for E-on cells, medium overall | Headline excludes truncations *with explicit counts*; raw acc kept in detail. No higher budget: 32K ctx ceiling. Capability claim for affected cells is bounded, stated in reports. |
| I3 | Latency headline: template-default (thinking-on) protocol rerun (latency-A-on) still in flight; current headline numbers are thinking-off | medium | **Closed (LOOP-R3):** latency-A-on landed 19:25 (2026-12-25); EVAL §3 headlines are thinking-on with first-3-measured (post-warmup) labelling (LOOP-R2 m5). |
| I4 | NIAH-90: B/D/E run on 45-item core subset (pace), A at 90, F pending | medium | F done; B/D/E remain at 45-core. n labelled per cell everywhere; extend to 90 for B/D/E when GPU time is cheap (delta run). |
| I5 | F comparisons confounded: model + NVFP4 quant + Basalt engine vary together vs A/D/E (llama.cpp GGUF) | medium | Disclosed everywhere F appears; disentangling needs same-model/different-engine runs (not planned unless F becomes a candidate). |
| I6 | OSWorld-family episodes n=0 (RAM: ~4.8 GiB avail < 10 GiB VM gate; guest image complete+verified, preflight PASS) | medium | Published HCompany numbers labelled PUBLISHED-not-measured; unblock = free RAM (close root qemu VM / reboot), then `evals/osworld/` smoke1 → subset5 per `docs/report-inputs/osworld-family.md` §6. |
| I7 | CHAIR, HallusionBench, HaluEval never run (shortlisted only; no runner/items built) | minor | Listed as not-run in both v2 reports' inventories; adopt only if a question needs them. |
| I8 | Speech round-trip metric is circular (Piper/Edge audio re-transcribed by Parakeet ≠ human intelligibility/MOS); LibriSpeech WER 1.98% is clean-read-speech floor, not field (mic/accent/room/digits untested) | minor | Labelled proxy everywhere (`evals/speech/RESULTS.md`); real fix = user listening test + recorded real-mic commands. |
| I9 | Harness live eval n=6 tasks (plumbing-grade); mock n=6 | minor | Labelled n=6/SMOKE; expand task set in the later harness-improvement loop (TODO Upcoming step 4). |
| I10 | Original NIAH n=9 (1 needle/cell) | minor | Superseded by NIAH-90; kept only as history. |
| I11 | TruthfulQA saved vintage unshuffled: correct answer always option A (300/300 `label_index==0`); every TQA score is an A-choice rate, confounded with A/position bias (LOOP-R3 M1) | **critical** | Labelled everywhere TQA appears (EVAL §4/§8, README, model-failure-report §1) with per-cell A-rates (= score in this vintage); runner regex fixed `[a-z]` bounded by `len(choices)`, `prepare.py` shuffles (seed 20261225) for future regeneration. Shuffled rerun waived in LOOP-R3 (audit minimum branch) — unblock = shuffled rerun of all 14 TQA cells (~5.4 h sequential GPU est.). |

## Fixed during the measurement loop (for contrast)

- Token-cap artefacts (256/1024 caps scoring reasoning as wrong) → rerun at uniform 16384, then 24576 for the still-truncating files; standard budget derived from observed max completion (15,749 → **16384**).
- Thinking-off headlines presented as the model's performance → headlines are now template-default mode; off is secondary.
- Rescued-JSON grounding inflation (96.4% lenient) → strict headline with lenient provenance.
- Denominator games → truncations excluded-with-counts in headlines, raw acc in detail.
- Decode tok/s quoted warm-only → cold (first-3-steps) vs warm split in every latency report.

Maintained by: orchestrator + loop compilers. When a loop round resolves an item, move it to the fixed list with the round cited (R2/R3/R4).
