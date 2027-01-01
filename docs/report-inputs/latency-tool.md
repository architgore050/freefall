# Latency tool segment measurement (LATENCY-TOOL lane)

Date: 2026-12-28 (~12:40–12:51 +0530). Branch `lat-tool`, worktree
`apps/freefall-lat-tool`, instrumentation commit `967c2fc` (full suite
234 passed, incl. 10 new `tests/test_latency_segments.py`).

**Measured mode: VM (fallback).** Host portal verb timings were NOT obtained:
host session 1 was approved but wasted (Screenshot portal error before any
verb, see §2); host session 2 was cancelled by the user after 3 s and not
retried. All per-verb/capture numbers below are therefore **VM
(OSWorld docker, controller HTTP), not host portal/D-Bus** — different
measurements, never averaged with host (design §6). No model calls were
made (scripted fake chat through `brain.run`); the
`~/.local/share/agent-coordination/resources/gpu.lock` flock was nevertheless
held for every phase and released after each run.

## 1. Instrumentation (this lane's segment)

Per the design (§2 note, §4.3, §5) the canonical `tool_exec_<verb>_ms` is
the brain-boundary duration (other lanes); this lane adds the diagnostic
sub-tier, recorded but never summed with the canonical number:

- `live.Live.run` — one record per command in `Live.timings` (also via
  optional `on_timing` callback): `verb`, `line`, `executed`, `ok`, `ms`
  (executor-boundary), `portal_ms` (sum of the desktop `portal_call` tier
  during the command; `null` for a fake desktop without timings),
  `portal_calls`, and `segments`. Observation strings unchanged.
  `open` segments: `resolve_ms` (desktop-entry load+resolve), `launch_ms`
  (the `gtk-launch` subprocess run, or `Popen` for the PATH fallback),
  `wait_ms` (the `open_wait_s` sleep after launch), `launch_kind`,
  `entry_id`/`exe`. `wait` segments: `sleep_ms`, `requested_s`.
- `desktop.Desktop` — `Desktop.timings`: `total`-tier records per public
  method (`click`/`key`/`type_text`/`scroll`/`move`/`open`) plus
  `portal_call`-tier records per awaited D-Bus round-trip
  (`NotifyPointerMotionAbsolute`, `NotifyPointerButton` ×2 per click,
  `NotifyKeyboardKeysym` per keysym event, `NotifyPointerAxis`, and
  `request:create_session|select_devices|select_sources|start`).
  `request:start` includes the human consent/picker wait; error paths are
  recorded too (record in `finally`).
- `observe` — `capture_records` (one per `_screenshot`: `portal_ms` =
  Screenshot Request round-trip alone, `move_ms`, `total_ms` =
  proxy+request+move; appended on error with `error`), plus
  `capture_totals_ms` / `last_capture_ms` for the full public `capture()`
  wall (connect + screenshot + disconnect), and optional `on_timing`.
- VM executor (`computer.OSWorldExecutor`) deliberately untouched (another
  lane's file): VM numbers below are external monotonic timings around
  `vm.run()` / `vm.capture()` in the measurement script — executor-boundary
  only, no portal sub-tier exists there.

## 2. Host attempts (real portal, what was actually obtained)

Consent lines printed before each attempt (`desktop.CONSENT_LINE` /
`PICKER_LINE`). Session 1 (12:40:17–12:43:24): user approved after
~187.5 s; stream 2560×1600 established. The first post-open action was a
standalone `observe.capture`, which failed instantly
(`PortalError: screenshot failed: response 2`), aborting the script before
any verb ran. Root cause (journal, same minute): xdg-desktop-portal-gnome
"Failed to associate portal window with parent window" and
xdg-desktop-portal "Failed to show access dialog: … Only the focused app
is allowed to show a system access dialog" — the Screenshot portal wants to
show an access dialog and refuses unfocused (agent-shell) callers. Standalone
probe after closing the session: 3/3 captures failed the same way, external
wall 7.8 / 6.3 / 6.1 ms (error-return latency, not a screenshot). Session
closed cleanly.

Session 2 (12:43:45, verbs-first reorder, captures fault-tolerant): user
cancelled the consent dialog after 3.0 s (`start failed: response 1`).
Not retried — the cancellation is the answer.

Usable host numbers (RemoteDesktop/ScreenCast session-setup requests only;
human wait inside `start`):

| Request | Session 1 (approved) | Session 2 (cancelled) |
|---|---|---|
| `request:create_session` | 6.01 ms | 9.31 ms |
| `request:select_devices` | 1.05 ms | 3.05 ms |
| `request:select_sources` | 1.73 ms | 3.08 ms |
| `request:start` (incl. consent wait) | 187548.5 ms | 3047.9 ms |
| `open` total | 187562.8 ms | 3067.2 ms |

Host Screenshot portal: **no successful capture from this context** —
every attempt errors in ~6–8 ms with response 2 (focused-app dialog rule).
Host per-verb Notify* timings: **unmeasured** (blocked by the above two
facts, not by instrumentation). Re-measuring verbs on host needs the user
present to approve once more and a verbs-first script (session-2 design);
captures additionally need a focused-app caller.

## 3. VM measurement (fallback, labelled VM throughout)

`VmComputer` (docker/OSWorld, snapshot `init_state`, 1920×1080), VM open
20.30 s. Scripted batch: direct executor calls ×10 per verb (clicks vary
±grid, scrolls alternate down/up, types are single digits, presses cycle
Tab/Return/Escape/arrows), `open gnome-calculator` ×3, captures ×10
standalone; then one `brain.run` phase (fake chat, settle 0.5, capture on)
which stopped `no_progress` after 4 turns (3 unchanged frames,
change=0.0000 — the calculator evidently never appeared in the VM, so
click/type/press/scroll hit an idle desktop; brain-phase n=1/verb only).

Direct executor-boundary durations (controller HTTP round-trips):

| Verb | n | p50 ms | p95 ms | max ms | mean ms | stdev ms |
|---|---|---|---|---|---|---|
| click | 10 | 179.6 | 185.6 | 185.6 | 179.6 | 4.6 |
| scroll | 10 | 171.8 | 180.8 | 180.8 | 173.4 | 3.4 |
| type (1 char) | 10 | 178.0 | 180.9 | 180.9 | 177.2 | 3.4 |
| press | 10 | 172.3 | 192.7 | 192.7 | 176.3 | 7.3 |
| open | 3 | 120063.3 | 120222.9 | 120222.9 | 120110.7 | 79.6 |

Brain-phase single samples: click 242.0, type 204.1, press 233.2,
scroll 183.0 ms (n=1 each; warmer controller paths, same order as direct).

Captures (`vm.capture` = controller `get_screenshot` + PNG write):

| Series | n | p50 ms | p95 ms | max ms | mean ms |
|---|---|---|---|---|---|
| standalone | 10 | 522.9 | 710.3 | 710.3 | 536.5 |
| brain polls | 5 | 473.8 | 1578.7 | 1578.7 | 717.0 |
| all | 15 | 522.9 | 710.3 | 1578.7 | 596.6 |

Findings / variance / outliers:

- VM verb cost is dominated by a ~170 ms controller floor (all four verbs
  within 172–180 ms median, tiny stdev 3–7 ms): the HTTP action endpoint,
  not the key/motion work. No meaningful per-verb differences at n=10.
- **VM `open` is a 120 s constant** (120045.9 / 120063.3 / 120222.9 ms,
  n=3): `execute_python_command` waits out its ~120 s ceiling for the
  `Popen` launch (child holds the controller's pipe). This is a VM-executor
  artifact, not an app-launch wait — and likely why the calculator never
  appeared for the brain phase. Host `open` has no such ceiling by
  construction (gtk-launch subprocess + explicit 1.5 s `open_wait_s`
  sleep, split in `segments` when measured).
- Capture variance is modest except one brain poll at 1578.7 ms (~3× p50,
  the p95/max outlier; next-highest standalone 710.3 ms). PNG sizes were
  recorded per standalone capture in the raw appendix.
- Small-n caveat (design §6): n=10/verb direct, n=3 open, brain n=1/verb.

## 4. What remains unmeasured

Host portal per-verb ms (click/scroll/type/press Notify* round-trips),
host `open` segment split (resolve/gtk-launch/wait), and host Screenshot
portal ms — all blocked as described in §2, not by instrumentation (the
host session-1 setup-request timings above prove the sub-tier records).
Next attempt needs: user present for one consent (~3 min last time) +
verbs-first script + captures run from a focused terminal or accepted as
error-latency only.

## Appendix — raw records

Machine-generated from the raw run JSONs (host session timings; VM summary
+ external series). Full raw JSON was written to
`/tmp/opencode/latency-host-raw.json`, `latency-host2-raw.json`,
`latency-vm-raw.json` at measure time.

```json
{
 "host_session1": {
  "started": "2026-12-28T12:40:17+0530",
  "finished": "2026-12-28T12:43:24+0530",
  "desktop_open_ms": 187562.832,
  "error": "PortalError: screenshot failed: response 2 (1 = cancelled, 2 = error)",
  "desktop_timings": [
   {
    "method": "request:create_session",
    "tier": "portal_call",
    "ms": 6.006
   },
   {
    "method": "request:select_devices",
    "tier": "portal_call",
    "ms": 1.05
   },
   {
    "method": "request:select_sources",
    "tier": "portal_call",
    "ms": 1.732
   },
   {
    "method": "request:start",
    "tier": "portal_call",
    "ms": 187548.54,
    "note": "includes GNOME consent/picker wait"
   },
   {
    "method": "open",
    "tier": "total",
    "ms": 187562.828,
    "note": "includes consent-wait in request:start"
   }
  ]
 },
 "host_session2": {
  "started": "2026-12-28T12:43:45+0530",
  "finished": "2026-12-28T12:43:48+0530",
  "error": "PortalError: start failed: response 1 (1 = cancelled, 2 = error)",
  "desktop_timings": [
   {
    "method": "request:create_session",
    "tier": "portal_call",
    "ms": 9.314
   },
   {
    "method": "request:select_devices",
    "tier": "portal_call",
    "ms": 3.049
   },
   {
    "method": "request:select_sources",
    "tier": "portal_call",
    "ms": 3.079
   },
   {
    "method": "request:start",
    "tier": "portal_call",
    "ms": 3047.894,
    "note": "includes GNOME consent/picker wait"
   },
   {
    "method": "open",
    "tier": "total",
    "ms": 3067.22,
    "note": "includes consent-wait in request:start"
   }
  ]
 },
 "vm": {
  "started": "2026-12-28T12:44:01+0530",
  "finished": "2026-12-28T12:50:44+0530",
  "vm_open_ms": 20302.948,
  "screen_size": [
   1920,
   1080
  ],
  "error": null,
  "summary": {
   "direct_ms_by_verb": {
    "click": {
     "n": 10,
     "p50_ms": 179.562,
     "p95_ms": 185.58,
     "max_ms": 185.58,
     "min_ms": 171.636,
     "mean_ms": 179.631,
     "stdev_ms": 4.571
    },
    "open": {
     "n": 3,
     "p50_ms": 120063.332,
     "p95_ms": 120222.864,
     "max_ms": 120222.864,
     "min_ms": 120045.948,
     "mean_ms": 120110.715,
     "stdev_ms": 79.618
    },
    "press": {
     "n": 10,
     "p50_ms": 172.317,
     "p95_ms": 192.651,
     "max_ms": 192.651,
     "min_ms": 168.446,
     "mean_ms": 176.274,
     "stdev_ms": 7.251
    },
    "scroll": {
     "n": 10,
     "p50_ms": 171.845,
     "p95_ms": 180.812,
     "max_ms": 180.812,
     "min_ms": 170.032,
     "mean_ms": 173.416,
     "stdev_ms": 3.387
    },
    "type": {
     "n": 10,
     "p50_ms": 178.025,
     "p95_ms": 180.863,
     "max_ms": 180.863,
     "min_ms": 168.54,
     "mean_ms": 177.224,
     "stdev_ms": 3.379
    }
   },
   "brain_exec_ms_by_verb": {
    "click": {
     "n": 1,
     "p50_ms": 241.951,
     "p95_ms": 241.951,
     "max_ms": 241.951,
     "min_ms": 241.951,
     "mean_ms": 241.951,
     "stdev_ms": 0.0
    },
    "press": {
     "n": 1,
     "p50_ms": 233.22,
     "p95_ms": 233.22,
     "max_ms": 233.22,
     "min_ms": 233.22,
     "mean_ms": 233.22,
     "stdev_ms": 0.0
    },
    "scroll": {
     "n": 1,
     "p50_ms": 182.953,
     "p95_ms": 182.953,
     "max_ms": 182.953,
     "min_ms": 182.953,
     "mean_ms": 182.953,
     "stdev_ms": 0.0
    },
    "type": {
     "n": 1,
     "p50_ms": 204.138,
     "p95_ms": 204.138,
     "max_ms": 204.138,
     "min_ms": 204.138,
     "mean_ms": 204.138,
     "stdev_ms": 0.0
    }
   },
   "capture_direct_ms": {
    "n": 10,
    "p50_ms": 522.882,
    "p95_ms": 710.328,
    "max_ms": 710.328,
    "min_ms": 480.31,
    "mean_ms": 536.474,
    "stdev_ms": 61.405
   },
   "capture_brain_ms": {
    "n": 5,
    "p50_ms": 473.829,
    "p95_ms": 1578.66,
    "max_ms": 1578.66,
    "min_ms": 472.931,
    "mean_ms": 716.988,
    "stdev_ms": 431.646
   },
   "capture_all_ms": {
    "n": 15,
    "p50_ms": 522.882,
    "p95_ms": 710.328,
    "max_ms": 1578.66,
    "min_ms": 472.931,
    "mean_ms": 596.646,
    "stdev_ms": 268.069
   },
   "open_direct": [
    {
     "line": "open gnome-calculator",
     "verb": "open",
     "external_ms": 120045.948,
     "obs": "open sent to VM: gnome-calculator [posted]"
    },
    {
     "line": "open gnome-calculator",
     "verb": "open",
     "external_ms": 120063.332,
     "obs": "open sent to VM: gnome-calculator [posted]"
    },
    {
     "line": "open gnome-calculator",
     "verb": "open",
     "external_ms": 120222.864,
     "obs": "open sent to VM: gnome-calculator [posted]"
    }
   ]
  },
  "direct_external_ms_by_verb": {
   "click": [
    178.253,
    174.035,
    179.562,
    184.224,
    174.814,
    185.58,
    183.571,
    171.636,
    183.351,
    181.286
   ],
   "open": [
    120045.948,
    120063.332,
    120222.864
   ],
   "press": [
    168.446,
    174.631,
    178.517,
    170.974,
    184.124,
    169.149,
    172.317,
    171.953,
    179.978,
    192.651
   ],
   "scroll": [
    173.623,
    170.5,
    177.566,
    175.701,
    170.3,
    171.269,
    171.845,
    170.032,
    172.51,
    180.812
   ],
   "type": [
    175.78,
    175.38,
    178.025,
    179.448,
    168.54,
    178.431,
    180.863,
    179.644,
    179.754,
    176.377
   ]
  },
  "capture_direct": [
   {
    "external_ms": 530.15,
    "bytes": 1366916
   },
   {
    "external_ms": 542.191,
    "bytes": 1366916
   },
   {
    "external_ms": 492.468,
    "bytes": 1366916
   },
   {
    "external_ms": 514.179,
    "bytes": 1366916
   },
   {
    "external_ms": 522.882,
    "bytes": 1366916
   },
   {
    "external_ms": 543.063,
    "bytes": 1366916
   },
   {
    "external_ms": 710.328,
    "bytes": 1366916
   },
   {
    "external_ms": 496.785,
    "bytes": 1366916
   },
   {
    "external_ms": 480.31,
    "bytes": 1366916
   },
   {
    "external_ms": 532.387,
    "bytes": 1366916
   }
  ],
  "brain": {
   "stopped": "no_progress",
   "turns": 4,
   "summary": "no progress: 3 consecutive turns with an unchanged screen (change=0.0000 <= 0.005)",
   "external_exec": [
    {
     "verb": "click",
     "line": "click 500 470",
     "external_ms": 241.951,
     "obs": "clicked 960 508 (grid 500 470) [posted]"
    },
    {
     "verb": "type",
     "line": "type \"7\"",
     "external_ms": 204.138,
     "obs": "typed '7' [posted]"
    },
    {
     "verb": "press",
     "line": "press Tab",
     "external_ms": 233.22,
     "obs": "pressed Tab [posted]"
    },
    {
     "verb": "scroll",
     "line": "scroll down 1",
     "external_ms": 182.953,
     "obs": "scrolled down 1 [posted]"
    }
   ],
   "external_capture": [
    {
     "n": 1,
     "external_ms": 473.829
    },
    {
     "n": 2,
     "external_ms": 542.295
    },
    {
     "n": 3,
     "external_ms": 1578.66
    },
    {
     "n": 4,
     "external_ms": 472.931
    },
    {
     "n": 5,
     "external_ms": 517.225
    }
   ]
  }
 }
}
```
