# Harness eval — measuring OUR harness, not just the raw model

The raw-model matrix (POPE/MMVP/TruthfulQA/NIAH per profile × thinking mode) lives in
`~/projects/ai-stack/evals/` and its tables in `README.md` §Evals. That measures the model
through a bench runner with its own prompts. This harness measures the model **through
Freefall itself**: our system prompt, our command grammar, our parser, our agent loop.
Same score set structure, different subject — the harness is the variable.

## The blocks (and the one new module)

The code already factored into blocks; this workstream added the seams that let the
eval runner share them instead of reimplementing them. No behavior changed (59
pre-existing tests green before and after; 70 total now).

| Block | Module | Seam added in HARNESS-EVAL-1 |
|---|---|---|
| Prompt construction | `prompt.py` | `build_system(live=, variant=)` + `SYSTEM_MINIMAL`; `variant="full"` returns the historical `SYSTEM`/`SYSTEM_LIVE` byte-for-byte |
| Command parsing / toolset | `commands.py` | `parse(reply, allowed=None)` + `TOOLSETS = {"full", "restricted"}` (restricted = full minus `click`); default `None` = historical behavior |
| Agent loop | `brain.py` | `run(..., system_prompt=None, allowed_verbs=None)`; `Executor` protocol (`run(cmd) -> str`) that `DryRun` and `Live` both satisfy; `ChatFn` alias |
| Provider | `provider.py` | unchanged — the eval's `--live` chat is the same `provider.chat` closure `cli._Session` builds (incl. `ModelLog`, AGENTS §2b) |
| Executors | `dryrun.py` / `live.py` | unchanged; both satisfy `brain.Executor` structurally (tested) |
| Observation | `observe.py` / `desktop.py` | unchanged; the eval's live initial-frame capture mirrors `cli._Session.capture` |

One new module, justified: **`evalharness.py`** — task definitions, scripted mock
provider, ablation runner, scoring, JSONL/summary writers. Everything else is a
two-to-five-line seam in an existing block. No plugin system, no config framework,
no new dependencies.

```text
                    ┌────────────────── live runtime ──────────────────┐
 cli.run ──┐        │                                                  │
 voice ────┼──► brain.run ──► prompt.build_system (via system_prompt)  │
 evalharness ──────►    │   └─► commands.parse (via allowed_verbs)     │
                        ├─► chat: provider.chat  (cli._Session)        │
                        │         ScriptedChat / provider.chat (eval)  │
                        └─► execute: Live / DryRun (brain.Executor)    │
                                  DryRun always, in eval               │
```

`voice.voice_loop` calls `brain.run` with the defaults (full prompt, full toolset),
exactly as `cli.run` does without ablations — there is one loop, one parser, one
prompt source. The parity test (`tests/test_evalharness.py::
test_evalharness_and_cli_run_send_identical_messages`) stubs the provider at the
`provider.chat` seam, runs the real `cli.main(["run", ...])`, and asserts the first
messages it sends are identical to the eval harness's first messages for the same
task: same system prompt string, same `Task: ...` user message.

## The eval runner

`freefall evalharness` (`src/freefall/evalharness.py`, wired in `cli.py`):

- **Tasks** (6): `calc-2plus2`, `night-mode`, `click-target`, `answer-only`
  (the brain's prose-is-the-answer path), `edit-note`, and `shortcut-claim`
  (scripted model says `done` without doing anything — must score fail, so the
  scorer cannot be rigged to pass).
- **Scoring** per run: verb-sequence match and exact-line match against the
  expected command sequence, turns used, `done`/`stopped`, parse-error count,
  whether an image was actually sent, the thinking mode the run was built
  with (`thinking`, see below), and the sha256 prefix of the exact system
  prompt sent (so a row proves which prompt produced it).
- **Output**: JSONL rows + a Markdown summary table (`--out runs/<...>.jsonl`
  writes `<same>.md` beside it). Mock artifacts: `runs/evalharness-mock-20261224.jsonl`
  (+ `.md`); `runs/` is gitignored, the doc tables below are the committed record.

### Ablations (one block at a time, reported separately)

| Ablation | Change vs baseline |
|---|---|
| `baseline` | full prompt (`SYSTEM`), full toolset, no initial frame |
| `minimal-prompt` | prompt variant `minimal`: one-line instruction + verb list, no rules, no dry-run/live note |
| `restricted-tools` | toolset `restricted`: `click` removed from the parser's accepted verbs |
| `initial-frame` | one captured frame attached to the task message (mock: fixed 1×1 PNG; live: real portal capture) |

The executor is `DryRun` in every eval run, mock or `--live`: commands are recorded,
never executed on the desktop. A `--live` eval measures the real model under our
harness without touching the user's desktop.

### Mock results (2026-12-24, scripted provider) — plumbing check, not model scores

n=6 tasks for every ablation below (one task = 17 points; never rank on
these counts, and never quote them as percentages).

| ablation | prompt | toolset | initial frame | verb pass | exact pass | n | mean turns |
|---|---|---|---|---|---|---|---|
| baseline | full | full | False | 5/6 | 5/6 | 6 | 1.7 |
| minimal-prompt | minimal | full | False | 5/6 | 5/6 | 6 | 1.7 |
| restricted-tools | full | restricted | False | 4/6 | 4/6 | 6 | 1.5 |
| initial-frame | full | full | True | 5/6 | 5/6 | 6 | 1.7 |

| task | baseline | minimal-prompt | restricted-tools | initial-frame |
|---|---|---|---|---|
| calc-2plus2 | x | x | x | x |
| night-mode | x | x | x | x |
| click-target | x | x | . | x |
| answer-only | x | x | x | x |
| edit-note | x | x | x | x |
| shortcut-claim | . | . | . | . |

Reading the mock numbers honestly: the scripted model ignores the prompt and the
frame by construction, so `minimal-prompt` and `initial-frame` scoring identical to
baseline is *expected* — the mock validates the plumbing (the minimal prompt string
really is sent, per `prompt_sha256`; an image part really is attached, per
`image_sent`), not a model's response to prompting. The one mechanical difference
the mock does show: under `restricted-tools`, `click-target` fails — the parser
rejects `click`, and a reply whose only command is rejected falls into the brain's
existing "no recognized command → the reply is the answer" path, so the executor
sees a synthesized `say` instead of the click. Prompt/frame effects on scores are a
live-run question (below); claiming them from the mock would be fabrication.

### Live results — not run yet (GPU owned by HALLU-3)

Written 2026-12-24 ~18:35 IST: `nvidia-smi` showed 14,657 MiB used / 95% util with
`llama-server` (profile A) on :8080, and `~/projects/ai-stack/evals/logs/hallu3-A.txt` was
actively progressing ([xhigh] 90/300). Per the one-GPU-workstream rule, no live
harness-eval run was made. To run it once the GPU is clearly free
(`nvidia-smi` ≈ 0 MiB used and no active `hallu3-*.txt` log):

```bash
cd ~/projects/ai-stack/apps/freefall
.venv/bin/freefall evalharness --live \
  --base-url http://127.0.0.1:8080/v1 --model holo4-27b \
  --out runs/evalharness-live-A.jsonl
# single ablation, e.g. just the prompt question:
.venv/bin/freefall evalharness --live --ablation minimal-prompt,baseline \
  --out runs/evalharness-live-A-prompt.jsonl
```

Notes for the live run: `initial-frame` there uses the real Screenshot portal (a
frame per task; GNOME consent may appear). `--live` eval requests go through
`ModelLog` under `~/projects/ai-stack/logs/model-io/<stamp>-evalharness/` like every other
brain run (AGENTS §2b). The model on :8080 must be profile A for the `--model
holo4-27b` default to match what is served; adjust both together for other profiles.

## Thinking modes — explicit, recorded, never compared across regimes (F2)

Thinking mode used to be a hidden hardcoded `enable_thinking: false` in the
live provider, while the bench and profile defaults said other things — the
same word "on"/"off" described different wire formats per surface. Now every
freefall surface takes `--thinking off|on|low|medium|xhigh` (default `off`)
and sends it explicitly per call (`provider.THINKING_MODES` /
`_thinking_kwargs`); the evalharness records it on every row and in its
summary table, and the model-io log carries it verbatim:

| mode | wire format (`chat_template_kwargs`) |
|---|---|
| `off` (freefall default) | `{"enable_thinking": false}` |
| `on` | `{"enable_thinking": true, "reasoning_effort": "xhigh"}` — identical to `xhigh`; `on` is the bench runner's label for this |
| `low` / `medium` / `xhigh` | `{"enable_thinking": true, "reasoning_effort": "<mode>"}` |

Where the defaults still differ from the bench (documented, not hidden —
do not rank numbers across these rows):

| axis | freefall live / evalharness `--live` | bench ScreenSpot / latency protocol | bench hallucination runner (`~/projects/ai-stack/evals/`) |
|---|---|---|---|
| thinking | `off` unless `--thinking` says otherwise | off | per-row `off`/`on`/`low`/`medium`/`xhigh` (in each row's `.meta.json`) |
| max_tokens | 32768 per reply | 40-token action budget | per-run cap (see README/EVAL-RESULTS; HALLU-3 owns those numbers) |
| sampling | temperature 0.2 (provider default) | greedy | greedy (temperature 0, top_k 1, seed 42) |

`off` stays the freefall default because it was *measured* right for
actions: low-effort thinking burned the whole 40-token bench action budget
(0/15 steps emitted an action). A bench number at thinking-off/40-tokens
describes that protocol, not the live product at 32768 tokens — compare only
rows with the same recorded thinking mode.

## Raw model vs harness — how to read the two score sets together

- **Raw-model set** (`evals/`, README §Evals): POPE/MMVP/TruthfulQA/NIAH through the
  bench runner's own prompts. Answers the question "how good is this checkpoint at
  perception/hallucination probes, in isolation?"
- **Harness set** (this doc): scripted desktop tasks through Freefall's prompt,
  grammar, parser and loop. Answers "how much does *our* framing help or hurt when
  the model has to act through our interface?" — e.g. a profile that tops POPE raw
  but emits prose instead of command lines scores 0 here; the `minimal-prompt`
  ablation isolates how much of the harness score the long system prompt is buying.
- Neither set substitutes for the other, and neither is comparable across runners:
  the raw numbers never saw Freefall's prompt, and the harness numbers never saw the
  bench prompts. Cross-set deltas (same profile, both runners) are the interesting
  quantity — they price the harness.

## Tests

`tests/test_evalharness.py` (11 tests): prompt-variant identity, parser toolset
rejection, both executors satisfying `brain.Executor`, baseline/restricted/minimal/
initial-frame runs through `brain.run`, the shortcut-claim scorer check, JSONL +
summary writing, the CLI↔eval parity test, and the `freefall evalharness` CLI
end-to-end (mock). Suite: 59 passed before this workstream, 70 after
(`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p no:cacheprovider`).
