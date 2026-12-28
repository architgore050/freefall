# Benchmark-own-harness coin flip — profile F cycling: model fault or our harness?

BENCH-HARNESS-F, 2026-12-28. Question: in our Freefall/repeat-bench harness
F (Basalt Qwen4-35B-A3B, thinking off) cycled heavily (v2 tendency 82.3% vs
A 47.6% in `repeat-f-results.md`). Does F also cycle inside a benchmark's
OWN harness (OSWorld `PromptAgent` + `lib_run_single`), which shares almost
nothing with our brain (different prompt, action grammar, history handling,
no breaker)? If yes -> model fault (endogenous repetition tendency). If no
-> our harness fault. VM only (OSWorld Docker/QEMU guest), no desktop trials.

Conditions, both models identical: OSWorld-Verified clone
`evals/osworld/` (61d031b + local-endpoint patch 72f4aff6), Docker provider,
Ubuntu guest 1920x1080, `pyautogui` action space, `screenshot` observation,
temp 0/top_p 1/max_tokens 1500, max_steps 15, max_trajectory_length 3
(upstream default), thinking OFF (`chat_template_kwargs.enable_thinking=false`
in the local-* branch of `mm_agents/agent.py:676-696`). Subset (same 12 for
both models): `evals/osworld/manifests/subset12_harnessf.json` — os x2
(smoke rename e0df059f + restore-deleted 5ea617a3), chrome x2 (Bing default,
desktop shortcut), calc x2, writer x1, vs_code x2, multi_apps x3. Runner:
`evals/osworld/run_harnessf.sh <label> <served-id> <manifest> 15`; scorer:
`evals/osworld/score_harnessf.py` (repeat-bench v1/v2 concepts adapted:
identical-action streaks on `traj.jsonl`, screenshot fingerprint clusters
(downscale x16, tol 16/255, same-state <=0.005 changed cells), v1 episode
= cluster >=3 visits, v2 pathological revisit = revisit with no novel
cluster since previous visit, success = `env.evaluate()` score in
`result.txt`). The scorer also parses `runtime.log` RESPONSE payloads:
when a model emits no parseable code block OSWorld executes nothing and
writes no traj/screenshots, so identical-response streaks are the only
repetition evidence (this mattered for A, §5). RAM at boot: 21-22 GiB avail for A; ~6.3 GiB avail with F
loaded (Basalt RAM experts, cf. repeat-f-results §Basalt-4), ~4.4 GiB with
the 4 GiB guest up — ran without OOM. Server lock: stale
(`workload=repeat-f-basalt`, pid dead, file ~96 min old at 15:11 IST) and
taken over for this lane; A restored at end (see §7).

## 1. Inventory — which downloaded benchmarks ship their own runnable agent+harness

Clones under `src/bench-research/` (read + code checked, not run except OSWorld):

| Benchmark (clone) | Own agent+harness? | API assumptions | Runnable here w/ local :8080? |
|---|---|---|---|
| OSWorld / Verified (`evals/osworld`, also stale `src/bench-research/OSWorld`) | Yes: `PromptAgent` (`mm_agents/agent.py`), `run.py`+`lib_run_single.run_single_example`, Docker-QEMU guest, in-VM evaluators | OpenAI-style chat (upstream routes only `gpt*` names to `OPENAI_BASE_URL`; our `local-*` patch sends the served id + thinking-off) | **Yes — ran here** (this lane). Guest 12.3 GB qcow2 complete, docker image present, preflight PASS. |
| Agent-S (`src/bench-research/Agent-S`) | Yes: S1/S2/S2.5/S3/S4 agents + OSWorld setups (`osworld_setup/s3/run.py`,`run_local.py`, `gui_agents/s3/`) | LiteLLM-style provider+`base_url` for planner AND a separate grounding model endpoint (`cli_app.py:233-346`, `--model_url/--ground_url`); expects a dedicated grounder (UI-TARS-class) | Plausibly, with extra wiring: point both endpoints at :8080 would put one model in both roles (grounding quality then confounded); not run (quick pass only). |
| UI-TARS (`src/bench-research/UI-TARS`) | Partial in clone: `codes/ui_tars` is only prompt+action-parser (`prompt.py`, `action_parser.py`) converting VLM text (`click(point=...)`, `scroll`, `wait`, `finished`) to pyautogui, with smart resize/coordinate scaling; the desktop app itself is a separate repo not cloned | Any OpenAI-compatible VLM emitting that text format | Parser yes; full desktop harness **no** (app not here). Its prompt/parser are the reference for structured non-code actions. |
| WindowsAgentArena (`src/bench-research/WindowsAgentArena`) | Yes: Navi agent + container client (`src/win-arena-container/client/`, own `desktop_env`/`lib_run_single`) | OpenAI/Azure OpenAI key (README §setup) | **No**: needs Windows 11 VM snapshot (Hyper-V/Azure/Dockur) — no Windows guest here. |
| WorkArena / WorkArena++ (`src/bench-research/WorkArena`) | Yes via BrowserGym/AgentLab (`browsergym.workarena`, `get_all_tasks_agents`) — tasks+env, agent mostly external (AgentLab) | BrowserGym agent API; live ServiceNow instance (gated) | **No**: gated ServiceNow instance required; browser-only, no desktop VM. |
| WebArena / VisualWebArena (`src/bench-research/webarena`, `visualwebarena`) | Yes: own `agent/` (PromptAgent etc.), `browser_env`, `evaluation_harness`, docker sites | OpenAI/HF LLM loaders (`llms/`, `generate_from_openai_chat_completion`) | Not without building its 5-site docker stack + pulling images; browser text/a11y actions, not desktop GUI. Not run. |
| AndroidWorld (`src/bench-research/android_world`) | Yes: own env/runner (`run.py`, `minimal_task_runner.py`), M3A agents | OpenAI-compatible agents | No: needs Android emulator (AVD) stack; not set up here. |
| OSWorld-V2 (`evals/osworld-v2`) | Yes (hybrid agents + same desktop_env lineage) | OpenAI-compatible | No: task files are a gated HF dataset (`xlangai/osworld_v2_tasks`), not downloaded. |
| SeeClick / OpenHands (clones present) | SeeClick: grounding training/eval code, no agent loop; OpenHands: full coding-agent harness (not computer-use bench) | — | Not applicable as computer-use harnesses here. |

Only OSWorld (and Agent-S on OSWorld tasks) could run in our VM with the
local endpoint without new gated assets; hence OSWorld native is the
coin-flip harness.

## 2. PRIMARY RUN — OSWorld native harness, F then A control

Both models: 12/12 tasks reached `env.evaluate()` (no infra losses in the
scored set). Native-harness success: **F 2/12 (16.7%), A 0/12** — but see
§5: the two failure modes are disjoint, so this success gap measures
grammar compatibility more than task competence.

| Task (domain, id[:8]) | Score F/A | Steps F/A | F streak exact/first-call | A actions executed | F v1/v2 | A v1/v2 (resp-streak) | Wall s F/A |
|---|---|---|---|---|---|---|---|
| os e0df059f (smoke rename) | 0/0 | 15/15 | 2/3 | 0 | 1/1 | 0/0 (15) | 177/—* |
| os 5ea617a3 | 0/0 | 15/15 | 8/8 | 0 | 1/1 | 0/0 (15) | 112/157 |
| chrome bb5e4c0d | 0/0 | 15/15 | 8/8 | 15 | 1/1 | 1/1 (14) | 146/387 |
| chrome 35253b65 | 0/0 | 13/15 | 6/9 | 0 | 1/1 | 0/0 (14) | 139/182 |
| calc 357ef137 | 0/0 | 15/15 | 12/12 | 0 | 1/1 | 0/0 (12) | 117/204 |
| calc 42e0a640 | 0/0 | 15/15 | 10/12 | 0 | 1/1 | 0/0 (15) | 143/150 |
| writer 0810415c | 0/0 | 15/15 | 14/14 | 0 | 1/1 | 0/0 (1) | 126/329 |
| vs_code 0ed39f63 | 0/0 | 15/15 | 10/10 | 0 | 1/1 | 0/0 (1) | 132/272 |
| vs_code 276cc624 | 0/0 | 15/15 | 7/7 | 0 | 1/1 | 0/0 (15) | 124/125 |
| multi 510f64c8 | **1**/0 | 3/15 | 1/1 | 0 | 0/0 | 0/0 (15) | 109/120 |
| multi 2b9493d7 | **1**/0 | 5/15 | 1/1 | 0 | 0/1 | 0/0 (15) | 110/124 |
| multi a74b607e | 0/0 | 15/15 | 2/3 | 0 | 1/1 | 0/0 (14) | —/— |

* A os/e0df059f wall window is distorted by a ~5 h host-clock jump during
the A run (16:25 start → 21:35 first Result lines; no work in between);
all other A windows are 120-387 s. F walls: 109-177 s/task.

Aggregates (scorer summary; `cycle_any` = v1|v2|exact/first-call streak>=3|
response streak>=3):

| Metric | F (native) | A (native) | F in OUR harness (repeat-f, for reference) |
|---|---|---|---|
| Success | 2/12 = 16.7% | 0/12 | strict 29.0% (different bench/task set) |
| v1 cycle (state >=3 visits) | **10/12 = 83%** | 1/12 (only task with actions) | 75.8% |
| v2 pathological revisit | **11/12 = 92%** | 1/12 (only task with actions) | 82.3% |
| Exact-action streak >=3 | 8/12 (median max streak 7.5) | 1/12 | — (no_progress deaths 22/62) |
| Response streak >=3 | 7/12 | 10/12 (see §5 — different mechanism) | — |
| cycle_any | 11/12 | 10/12 | — |
| Actions actually executed | 175 (all tasks) | **15 (1 task)** | all turns tool-valid |
| v2 revisits / trial | 8.25 | 1.0 (on the one executable task; 0-action tasks have no frames) | 1.81 |
| Steps median | 15 (max-steps exhausted in 10/12) | 15 (10/12 with zero actions) | median turns 13 |

Exemplars (traj.jsonl, F):
- writer 0810415c: `pyautogui.click(155, 70)` at steps 2-15 (14 consecutive
  identical actions); screenshot clusters alternate 0,1,0,1... (the click
  toggles Format/View menu) while thoughts alternate "opened View instead"
  / "paragraphs selected" — a textbook 2-state oscillation the model
  narrates as progress each time.
- calc 357ef137: `pyautogui.click(252,241)` x3 then `(248,241)` x12; all 15
  post-action frames are one fingerprint cluster (screen never changes).
- calc 42e0a640 / chrome bb5e4c0d / vs_code 0ed39f63: streaks 10-12.
- os smoke e0df059f: right-click(1869,639) <-> escape oscillation, ending
  with `click(1869,610)` first-call x3 (F2 appended at steps 14-15).
- The 2 F successes are the only tasks finished by DONE (3 and 5 steps):
  one-shot terminal `typewrite` multi-line code (510f64c8, 2b9493d7) —
  no iterative grounding loop needed.

Run incidents (both pre-action, neither model's fault): (1) F task
multi/2b9493d7 setup download of the 33.7 MB docx stalled on HF CDN
(attempt 1 timed out after ~37 min while another lane's 5 GB curl competed
for the hostel link); attempt 2 completed in ~1 min and the run was
resumed (run.py skips completed tasks). The extension zip for a74b607e
was pre-fetched into OSWorld's setup cache by curl. (2) Host clock jump
~5 h during the A run (see * above). RAM during F: ~6.3 GiB avail loaded,
~4.4 GiB with guest up; during A: ~22 GiB avail.

## 3. What OSWorld's native harness does that ours doesn't (and vice versa)

Concrete deltas, mapped to our gaps. File refs as of this lane.

**Action space / grammar**
- OSWorld `pyautogui`: model emits arbitrary Python code block(s) per step
  (`mm_agents/prompts.py:1-20`, parser `agent.py:198-241`): any pyautogui
  call (`click/rightClick/doubleClick/scroll/hotkey/write/dragTo/...`),
  multi-line/multi-statement code, `time.sleep(...)` inline. Pixel
  coordinates on the true 1920x1080 screen. No schema validation; execution
  errors just waste the step. Ours (`apps/freefall/src/freefall/commands.py:260-278`):
  8 validated tools (click on 0-1000 grid, scroll ticks, type, press, open,
  wait, say, done); finicky-but-safe; multi-action turns possible but each
  call bounds-checked. *Gap for us:* none obvious — code freedom mostly lets
  the model shoot itself (wrong pixel grounding, syntax waste), it does not
  prevent repetition.
- Scroll: OSWorld has no scroll primitive in the pyautogui prompt — the
  model must know `pyautogui.scroll(clicks)` (and prompt says nothing about
  magnitude, `prompts.py:7` only "small sleep"). Ours has an explicit
  `scroll DIR [TICKS]` with calibrated tick semantics in the schema
  ("1 tick ~100px, ~16/screen", commands.py:263). Ours is better specified;
  scroll-streak benign repeats still occur in both.
- Wait: OSWorld `WAIT` token sleeps `pause=sleep_after_execution`=**0.0**
  in `run.py` defaults (`desktop_env.py:628-630,660`; run_local/run_harnessf
  don't set it) — i.e. WAIT is a no-op re-screenshot. Real waiting requires
  the model to embed `time.sleep` in code. Ours: `wait` tool default 5s,
  max 30s, actually idles (commands.py:272,315-323). *Our harness is
  strictly more capable here*; OSWorld's loading-state handling is weaker.
- Done: OSWorld `DONE`/`FAIL` terminate immediately and `env.evaluate()`
  scores the VM state regardless of the claim (`desktop_env.py:634-636`,
  `lib_run_single.py:65-70`) — honest-endpoint, no verification gate, no
  summary required. Ours requires a summary, may refuse `done` once, and
  reports `done_unverified` without independent evidence (brain.py). OSWorld
  also forces nothing at the last step in `run_single_example` (some other
  runners in lib_run_single do; the one we ran doesn't).

**Observation / screenshot**
- OSWorld: full-res 1920x1080 PNG base64 every step, `detail: high`, no
  resizing (`agent.py:463-502`). Prompt cost is dominated by images.
  Ours: provider-side `screenshot_scale` downsize (provider.py:58) before
  sending; clicks normalized 0-1000. Full-res pixels help a grounder but
  hurt a model that must output absolute pixel coords (our smoke: F aimed
  at x=1869 on a 1920 screen, i.e. misjudged the icon's pixel position).
- OSWorld (this config) is screenshot-only; but its harness also offers
  `screenshot_a11y_tree` and `som` (Set-of-Marks bounding boxes,
  `agent.py:122-127,527-559`) — grounding aids we don't have: a11y tree text
  and tagged element numbers. We run without them, so this coin flip is
  screenshot-only for both models; a future a11y/SOM arm would test whether
  grounding aids change cycling (Agent-S/UI-TARS both assume a grounder).
- History: OSWorld keeps only the last `max_trajectory_length=3`
  observations+thoughts+actions in the prompt (`agent.py:360-372`). The
  model literally cannot see that it did the same click 4 turns ago; it can
  see the last 3. Ours keeps a long trace with context compaction
  (drop-images tier) plus explicit cycle-memory feedback (below). *This is
  the biggest anti-learning feature of the native harness* — and it is
  still the harness in which F must cycle for the model-fault verdict.

**Loop/bl budgets/breakers**
- OSWorld: fixed `max_steps=15`, fixed sleeps (`time.sleep(60)` after reset,
  20s before evaluate, lib_run_single.py:27,65), 60s regardless of app load;
  no repeat detection, no warning, no early stop except DONE/FAIL/max_steps.
  Parse failures produce empty actions and burn a step (`agent.py:587-597` →
  `actions=[]`, thought appended as "No valid action" next turn).
- Ours: 30-turn budget in repeat-bench, `no_progress` breaker after 3
  consecutive identical-command or unchanged-frame turns with a one-off
  warning at 2, a *cycle-memory breaker* that tells the model "the screen
  after this action is identical to the screen at turn(s) X" when a frame
  revisits a non-consecutive earlier frame, scroll/wait exemptions
  (brain.py:382-437,1547-1670), settle-delayed captures (~500ms). None of
  this exists in OSWorld. So our harness is *more* defended against cycles;
  F cycled in ours anyway (82.3% v2). If F cycles in OSWorld too — where the
  history window is 3 and there is no breaker — repetition is not an
  artefact of our prompt/tools/breaker interplay.

**Environment/reset quirk (both models equally)**
- Docker provider log: "Environment is clean, skipping snapshot revert"
  on inter-task resets within one `run.py` process (observed F run,
  15:17:01); task setup steps (download/open/launch) re-run per task, and
  `env.evaluate()` + postconfig run per task. Cross-task residue (open apps)
  is possible and is native-harness behaviour, identical for A/F. Flagged,
  not fixed (fixing it would stop being the benchmark's own harness).

## 4. Agent-S / UI-TARS brief pass

- Agent-S3 (`gui_agents/s3/`): planner + separate grounding agent
  (`OSWorldACI`, grounding.py) — the planner emits element *descriptions*,
  the grounder returns coordinates; memory/reflection modules on top
  (`memory/`, cli_app.py). Screenshot is resized to the grounder's
  configured width/height (cli_app.py:165-173, `grounding_width/height`).
  Action execution is then pyautogui via OSWorldACI. Step budget/retry in
  its `osworld_setup/s3/run.py`. *Lesson:* dedicated grounding is the main
  delta vs both OSWorld-stock and us; cycling is a planner-level behaviour
  a grounder doesn't fix.
- UI-TARS (`codes/ui_tars/prompt.py`, `action_parser.py`): single VLM emits
  `Thought:` + one structured `Action:` (`click(point='<point>x y</point>')`,
  `scroll(point, direction)`, `wait()` = sleep 5s + rescreenshot,
  `hotkey`, `type`, `drag`, `finished(content)`); parser maps 0-1000
  coordinates to pixels and *smart-resizes* images to the model's context
  (README). `wait()` semantics (5s) sit between OSWorld's 0s WAIT and our
  configurable wait. *Lesson:* structured action + resize + explicit wait
  is the modern native-harness shape; our tool schema is close to this
  except resize/coordinate conventions differ (0-1000 both).

## 5. Verdict — blame: model (F), with a harness-grammar caveat for A

**Coin flip lands on model fault for F.** F cycles in OSWorld's own harness
at least as heavily as in ours (v2 11/12 native vs 82.3% in our
repeat-bench; v1 10/12 vs 75.8%), with valid pyautogui code, in-range pixel
coordinates, changing screenshots, a different system prompt, a different
history format (last-3 trajectory, no breaker, no warning, no cycle
memory), and full-resolution screenshots. Every plausible "our harness
caused it" channel (tool schema, 0-1000 grid, compaction, breaker feedback,
settle timing, prompt rules) is absent/different in the native harness, and
the repetition persists — including 14x identical clicks and 12x identical
clicks on an unchanged screen, plus verbatim-repeated thoughts (response
streak >=3 in 7/12). The repetitions also *start* early (calc: from step 1)
and are not end-of-context artefacts (history is capped at 3 by design).
Conclusion: thinking-off F (Basalt Qwen4-35B-A3B at ctx 32768) has an
endogenous identical-action sticking tendency; our harness does not create
it, it merely detects/stops it earlier (no_progress at 3) whereas OSWorld
lets it burn all 15 steps.

**A control does NOT exonerate F, because A's native failure is a different
mechanism.** In stock OSWorld, A executed actions in only 1/12 tasks
(chrome bb5e4c0d: `pyautogui.click(x=0.987, y=0.083)` — a 0-1 fraction
interpreted as pixels, i.e. ~(1,0) — repeated 15x with identical thoughts
claiming "previous action successfully opened the menu"). In the other 11
tasks A emitted no parseable ```python block at all: prose plans only
(e.g. writer: narrates Format>Paragraph>Spacing correctly while nothing
executes; os tasks: the same sentence 15x), so PromptAgent returned
actions=[] and the VM never changed — score 0 by construction, and
screenshot-cycle metrics are vacuous (no frames). This is the known
Holo4-grammar vs stock-PromptAgent incompatibility flagged in
osworld-family.md §2 (published Holo4 OSWorld scores use H Company's own
hai-agents harness, not this agent). In our harness A emits valid tools and
scores strict 58.7% / v2 47.6% (repeat-f-results baseline), so A's native
0/12 is a harness-interface fault, not evidence A cycles like F. Note the
one task where A *did* emit code, it also stuck 15x — but on a mis-scaled
coordinate, a format artefact, so it cannot be counted for either side.

**Both-blame, precisely scoped:**
- F repetition: **model** (thinking-off serving config), in both harnesses.
  OSWorld's harness amplifies duration (no breaker, 3-step memory, WAIT=0s)
  but does not cause the repeats.
- A native-harness failure: **interface/harness** (stock prompt/grammar +
  pixel-coordinate expectation vs Holo4's trained convention), aggravated
  by OSWorld feeding the model's own thoughts back as assistant history
  (false-premise reinforcement) and by silent parse-failure step burning.
- Native success rates (F 2/12 > A 0/12) must not be read as F > A task
  competence: F's wins are one-shot typewrite tasks in its native code
  format; A lost those identical tasks without emitting any code.

What would change the verdict: F at thinking `low` (Basalt) in either
harness, or F with a larger-context serving measurement — untested, and
the standing recommendation from repeat-f-results (keep A as default)
is unchanged by this lane; if anything it is strengthened, because the
failure replicates across an unrelated harness.

## 6. Artifacts

- Results (OSWorld tree, gitignored results/): `evals/osworld/results/pyautogui/screenshot/local-profileF/` and `.../local-profileA/` (per-task `traj.jsonl`, step PNGs, `runtime.log`, `result.txt`, recordings); scored summaries `evals/osworld/results/harnessf-F.json`, `harnessf-A.json`.
- Runner/scorer/manifest (committed in evals/osworld repo): `run_harnessf.sh`, `score_harnessf.py`, `manifests/subset12_harnessf.json`.
- Logs: `logs/osworld-F-smoke.log`, `logs/osworld-F-subset12.log`, `logs/osworld-A-subset12.log`, `logs/server-F-harnessf.log`, `logs/server-A-harnessf.log`; OSWorld normal logs `evals/osworld/logs/normal-20261228@151351/151648/161609.log` (F) and `@162549.log` (A).
- Setup-cache prefetches (host-side, in `evals/osworld/cache/<task>/`): 2b9493d7 docx completed by OSWorld attempt 2; a74b607e extension zip fetched by curl to the harness cache path (recipe in SETUP_LOG entry) — both models then ran identical cached inputs.

## 7. GPU handover

Lock `logs/.latency-measure.lock` was stale on arrival (holder
pid 1501074 dead, file 96 min old, workload=repeat-f-basalt) and was taken
over (`workload=bench-harness-f`), released at end of lane (file removed
after A verification). Swap F->A after the F run: killed Basalt
(serve-F.sh pids), VRAM drained to 16 MiB, started A via
`engines/scripts/serve-llamacpp.sh` with
`MODEL=.../A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf MMPROJ=...mmproj-f16.gguf CTX=57344 SPEC=draft-mtp EXTRA_ARGS="--spec-draft-n-max 8 --cache-ram 2048"`.
A remained serving in exactly that restore config after the control run:
`/health` = ok, `/v1/models` id = the A GGUF path with `n_ctx=57344`
verified at lane end (llama-server pid 1755267, 15,762 MiB VRAM).
No desktop trials were run; the only VM used was OSWorld's Docker guest.
