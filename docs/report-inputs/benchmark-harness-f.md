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
`result.txt`). RAM at boot: 21-22 GiB avail for A; ~6.3 GiB avail with F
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

## 2. PRIMARY RUN — results (filled after both models)

TBD: per-model tables (task, score, steps, max streak, v1, v2, wall),
aggregate tendency, exemplar trajectories.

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

## 5. Verdict (filled after results)

TBD

## 6. Artifacts

TBD

## 7. GPU handover

TBD (A restore command + verification).
