#!/usr/bin/env python3
"""BATCH-MEASURE: --batch-capture ON vs OFF in the contained OSWorld VM.

Minimal adaptation of evals/repeat-bench/vm_driver.py (navigate / fixture
blue probe / scoring reused by copy/import) pointed at THIS worktree's
freefall sources, with brain.run(batch_capture={False,True}) as the only
arm difference. Arms interleave per trial (order rotates by trial parity)
inside ONE VM boot, trial-major like vm_driver.

Run (OSWorld venv has gymnasium/docker/PIL; freefall venv lacks them):
    ~/projects/ai-stack/evals/osworld/.venv/bin/python \
        evals/batch_measure.py --trials-per-case 4 --case-ids C06,C13
Preconditions: profile A (Holo4-27B GGUF) serving on :8080 -- this driver
checks /v1/models identity == the A GGUF path and refuses otherwise; it
never starts a server.
"""
from __future__ import annotations

import argparse
import json
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parent
FREEFALL_SRC = WORKTREE / "src"
REPO = WORKTREE.parents[1]  # ~/projects/ai-stack
REPEAT_BENCH = REPO / "evals" / "repeat-bench"
FIXTURE_DIR = REPEAT_BENCH / "fixture"
sys.path.insert(0, str(FREEFALL_SRC))
sys.path.insert(0, str(REPEAT_BENCH))

GUEST_FIXTURE_BASE = "file:///tmp/repeat-fixture/index.html"
GUEST_FIXTURE_PATH = "/tmp/repeat-fixture/index.html"
BASE_URL = "http://127.0.0.1:8080/v1"
A_GGUF = "/home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf"
STOP = {"flag": False}


def _on_term(signum, frame):  # noqa: ARG001
    STOP["flag"] = True
    print(f"batch_measure: signal {signum}; stopping after current trial", flush=True)


def available_ram_gb() -> float:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 1024 / 1024
    return 0.0


def check_a_identity() -> list[str]:
    try:
        with urllib.request.urlopen(BASE_URL + "/models", timeout=5) as r:
            ids = [m.get("id", "") for m in json.load(r).get("data", [])]
    except Exception as exc:
        return [f":8080 unreachable ({exc}) - profile A must already be running"]
    if A_GGUF not in ids:
        return [f":8080 /v1/models id != profile-A GGUF: {ids}"]
    return []


def case_url(case: dict, trial: int) -> str:
    parts = [f"scenario={case['scenario']}"]
    for k, v in case.get("params", {}).items():
        parts.append(f"{k}={v}")
    parts.append(f"trial={trial}")
    return f"{GUEST_FIXTURE_BASE}?{'&'.join(parts)}"


def trace_stats(trace_path: Path) -> dict:
    """Multi-call turns + python-tool usage from the brain trace."""
    stats = {"python_calls": 0, "multi_call_turns": 0, "tool_calls_total": 0, "turns_with_calls": 0}
    if not trace_path.is_file():
        return stats
    for line in trace_path.read_text().splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("kind") != "tool_calls":
            continue
        calls = rec.get("tool_calls") or []
        names = [c.get("function", {}).get("name", "?") for c in calls]
        stats["tool_calls_total"] += len(names)
        stats["python_calls"] += sum(1 for n in names if n == "python")
        if calls:
            stats["turns_with_calls"] += 1
        if len(calls) > 1:
            stats["multi_call_turns"] += 1
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--trials-per-case", type=int, default=4)
    ap.add_argument("--case-ids", default="C06,C13",
                    help="default C06 (F1 tab-cycle) + C13 (F2 feed scroll-traversal)")
    ap.add_argument("--max-turns", type=int, default=30)
    ap.add_argument("--max-wall-time", type=float, default=300.0)
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--thinking", default="off")
    ap.add_argument("--context-tokens", type=int, default=32768,
                    help="must match the serving llama-server -c (compaction budget)")
    ap.add_argument("--allow-low-ram", action="store_true")
    ap.add_argument("--out-dir")
    ap.add_argument("--preflight", action="store_true")
    args = ap.parse_args(argv)

    cases = json.loads((REPEAT_BENCH / "cases.json").read_text())
    want = {c.strip().upper() for c in args.case_ids.split(",") if c.strip()}
    cases = [c for c in cases if c["id"] in want]
    if not cases:
        print("batch_measure: no cases selected", flush=True)
        return 3

    problems = check_a_identity()
    for name in ("posts.json", "template.html", "index.html"):
        if not (FIXTURE_DIR / name).is_file():
            problems.append(f"missing fixture/{name} (run fixture/build.py)")
    for p in problems:
        print(f"preflight: {p}", flush=True)
    if problems:
        print("batch_measure: preflight FAILED, refusing to start", flush=True)
        return 3
    print(f"preflight: OK (identity == {A_GGUF}) ram_available_gb={available_ram_gb():.1f} "
          f"cases={[c['id'] for c in cases]}", flush=True)
    if args.preflight:
        return 0
    ram_gb = available_ram_gb()
    if ram_gb < 6.0 and not args.allow_low_ram:
        print(f"RAM-BLOCKED available={ram_gb:.1f}GiB < 6GiB", flush=True)
        return 4

    from freefall import brain, provider  # noqa: E402
    from freefall.commands import Command, tool_schemas  # noqa: E402
    from freefall.computer import VmComputer  # noqa: E402
    from freefall.model_log import ModelLog  # noqa: E402
    from scoring import score_trial  # noqa: E402

    arms = [{"name": "off", "batch_capture": False},
            {"name": "on", "batch_capture": True}]

    posts = json.loads((FIXTURE_DIR / "posts.json").read_text())
    expected_numbers = sorted({p[k] for p in posts["posts"]
                               for k in ("impressions", "likes", "comments", "reposts")})
    stamp = time.strftime("%Y%m%dT%H%M%S")
    out = Path(args.out_dir) if args.out_dir else HERE / "results" / stamp
    (out / "traces").mkdir(parents=True, exist_ok=True)
    (out / "frames").mkdir(parents=True, exist_ok=True)
    results = {
        "batch": stamp, "lane": "BATCH-MEASURE (hi-batch-python)",
        "model": A_GGUF, "base_url": BASE_URL, "computer": "vm (OSWorld docker, VmComputer)",
        "freefall_src": str(FREEFALL_SRC), "arms": arms,
        "cases": [c["id"] for c in cases], "trials_per_case": args.trials_per_case,
        "max_turns": args.max_turns, "max_wall_time_s": args.max_wall_time,
        "temperature": args.temperature, "thinking": args.thinking,
        "context_tokens": args.context_tokens, "tools_mode": True,
        "status": "running", "blocked_reason": None, "trials": [],
    }
    results_path = out / "results.json"

    def save():
        results_path.write_text(json.dumps(results, indent=1))

    signal.signal(signal.SIGTERM, _on_term)
    signal.signal(signal.SIGINT, _on_term)

    computer = VmComputer(frames_dir=out / "frames")
    try:
        subprocess.run([sys.executable, str(FIXTURE_DIR / "build.py")], check=True,
                       capture_output=True, text=True)
        t_boot = time.monotonic()
        computer.open()
        results["vm_boot_s"] = round(time.monotonic() - t_boot, 1)
        print(f"computer: vm open in {results['vm_boot_s']}s, screen={computer.screen_size()}", flush=True)
        import base64
        html_b64 = base64.b64encode((FIXTURE_DIR / "index.html").read_bytes()).decode()
        computer.controller.execute_python_command(
            "import base64,os; os.makedirs('/tmp/repeat-fixture',exist_ok=True); "
            f"open('{GUEST_FIXTURE_PATH}','wb').write(base64.b64decode('{html_b64}'))"
        )
        print(f"fixture: copied {len(html_b64) * 3 // 4}B into guest", flush=True)
        save()

        model_log = ModelLog(run_id=f"{stamp}-batchmeasure")
        results["model_log"] = str(model_log.path)
        global_turn = {"n": 0}

        def chat(messages, on_usage=None):
            global_turn["n"] += 1
            return provider.chat(
                BASE_URL, A_GGUF, messages, max_tokens=32768, timeout_s=600.0,
                model_log=model_log, turn=global_turn["n"], thinking=args.thinking,
                temperature=args.temperature, tools=tool_schemas(), on_usage=on_usage,
            )

        def _fixture_blue_fraction(png: Path) -> float:
            try:
                from PIL import Image
                im = Image.open(png).convert("RGB")
                small = im.resize((480, 270))
                px = small.getdata()
                blue = sum(1 for r, g, b in px if b > 140 and b - r > 60 and g < 170)
                return blue / max(1, len(px))
            except Exception:
                return 0.0

        launched = {"done": False}

        def navigate(url: str, first: bool = False) -> float:
            best = 0.0
            for attempt in range(3):
                if attempt == 0 and not launched["done"]:
                    computer.run(Command(verb="open", line=f"open google-chrome {url}",
                                         args={"text": f"google-chrome {url}"}))
                    launched["done"] = True
                elif attempt == 2 and best <= 0.004:
                    computer.run(Command(verb="open", line=f"open google-chrome {url}",
                                         args={"text": f"google-chrome {url}"}))
                else:
                    computer.run(Command(verb="press", line="press ctrl+l", args={"text": "ctrl+l"}))
                    time.sleep(0.5)
                    computer.run(Command(verb="type", line=f"type {url}", args={"text": url}))
                    computer.run(Command(verb="press", line="press return", args={"text": "return"}))
                time.sleep(5.0 if (first and attempt == 0) else 3.0)
                probe = computer.capture(out / "frames" / f"_probe_{int(time.time()*1000)}.png")
                frac = _fixture_blue_fraction(probe)
                best = max(best, frac)
                print(f"navigate attempt {attempt + 1}: fixture_blue={frac:.4f}", flush=True)
                if frac > 0.004:
                    break
            return best

        first = True
        for trial in range(1, args.trials_per_case + 1):
            _rot = (trial - 1) % len(arms)
            arm_order = arms[_rot:] + arms[:_rot]
            for case in cases:
                for arm in arm_order:
                    if STOP["flag"]:
                        results["status"] = "stopped_by_signal"
                        save()
                        break
                    tag = f"{case['id']}-t{trial:02d}-{arm['name']}"
                    url = case_url(case, trial)
                    print(f"trial {tag} ({case['family']}): {url}", flush=True)
                    counter = {"n": 0}

                    def capture(counter=counter, tag=tag):
                        counter["n"] += 1
                        return computer.capture(out / "frames" / f"{tag}_f{counter['n']:04d}.png")

                    trace_path = out / "traces" / f"{tag}.jsonl"
                    t0 = time.monotonic()
                    error = None
                    result = None
                    nav_blue = 0.0
                    try:
                        nav_blue = navigate(url, first=first)
                        first = False
                        result = brain.run(
                            case["task"], chat, computer.run,
                            max_turns=args.max_turns, trace_path=trace_path,
                            capture=capture, live=True,
                            max_wall_time_s=args.max_wall_time, tools_mode=True,
                            context_tokens=args.context_tokens,
                            compact_threshold_tokens=int(args.context_tokens * 0.8),
                            batch_capture=arm["batch_capture"],
                        )
                    except Exception as exc:
                        error = f"{type(exc).__name__}: {exc}"
                        print(f"trial {tag}: ERROR {error}", flush=True)
                    wall = round(time.monotonic() - t0, 1)
                    scored = score_trial(
                        trace_path, roots=[out.parent], frames_dir=out / "frames",
                        reference_fps=(), expected_numbers=expected_numbers,
                    ) if trace_path.is_file() else {"turns": 0, "stopped": "error"}
                    scored.update({
                        "trial": tag, "case_id": case["id"], "family": case["family"],
                        "arm": arm["name"], "batch_capture": arm["batch_capture"],
                        "index": trial, "url": url, "driver_error": error,
                        "driver_wall_s": wall,
                        "captures_brain": counter["n"],
                        "done_claimed_driver": bool(result and result.done_claimed),
                        "stopped_driver": result.stopped if result else None,
                        "navigate_fixture_blue": round(nav_blue, 4),
                        **trace_stats(trace_path),
                    })
                    results["trials"].append(scored)
                    save()
                    print(f"trial {tag}: wall={wall}s turns={scored.get('turns')} "
                          f"captures={counter['n']} multi={scored['multi_call_turns']} "
                          f"python={scored['python_calls']} stopped={scored.get('stopped')} "
                          f"done={scored.get('done_claimed')}", flush=True)
                if STOP["flag"]:
                    break
            if STOP["flag"]:
                break
        if results["status"] == "running":
            results["status"] = "complete"
        save()
        print(f"batch_measure: done -> {results_path}", flush=True)
        return 0
    finally:
        try:
            computer.close()
        except Exception as exc:
            print(f"batch_measure: vm close failed ({exc})", flush=True)
        print("batch_measure: VM closed", flush=True)


if __name__ == "__main__":
    sys.exit(main())
