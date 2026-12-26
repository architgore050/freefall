# Probe batch — unattended subset results (Audit A wave 0, rows 1–6 split)

Date: 2026-12-26 (~04:35 IST). Lane: PROBE (unattended subset). Read-only/code-inspection
only: no code changed, no portal session opened, no input injected, no GPU, inference
server left OFF, no GNOME consent dialog triggered. Inputs read: `harness-improvement-report.md`
§3 probe plan, `audit-hi-A-engineering.md` (incl. spot-checks), `desktop.py`, `portal.py`,
`live.py`, `observe.py`, run `20261226T013832` trace/frames. Evidence saved in
`probe-batch-evidence/` (`atspi-census-20261226.txt`, `atspi_census.py`,
`portal-introspect-20261226.txt`). Verdict key: **DONE-UNATTENDED** (answered with evidence) ·
**USER-MORNING** (needs the user present; exact supervised steps given) ·
**BLOCKED-NO-API** (no sanctioned mechanism exists on this session type).

## Summary table

| Probe (§3 row) | Verdict | One-line answer for the integrator |
|---|---|---|
| 1. Scroll axis (MD-3 / HI-02) | **DONE-UNATTENDED** (interface+semantics) + **USER-MORNING** (live honouring) | `NotifyPointerAxis{,Discrete}` present, RD v2, axis enum documented upstream; implementable from docs now, but tick→pixels/direction in Brave vs GTK needs one supervised scroll test before teaching a `scroll` verb |
| 2. Raise per app class (MD-5 / HI-03) | **BLOCKED-NO-API** (sanctioned raise/identify) | No Wayland raise/enumeration API for a portal client; relaunch-present is plausible only for GApplication singletons and is unverifiable from code. HI-03 build stays unrankable; honest `could not foreground` reporting only |
| 3. Super/Alt-Tab hold (MD-8 / HI-04) | **USER-MORNING** (documented analysis done) | Zero-dwell keysym chords in code; stuck-key risk real (no finally-release). Do not teach Super/Alt-Tab until the supervised hold test passes **and** the §8 release fix lands |
| 4. Restore-token acceptance (MD-27 / HI-12) | **DONE-UNATTENDED** (spec+code shape) + **USER-MORNING** (GNOME backend dialog-skip?) | Upstream XML (RD v2, present on this host) defines `persist_mode`/`restore_token` precisely; whether GNOME's backend actually skips the "Allow Remote Interaction" dialog on a valid token is a backend behaviour only a supervised cycle can show |
| 5. AT-SPI coverage census | **DONE-UNATTENDED** | Browsers/Electron expose shells only (0 usable elements); gnome-shell rich but irrelevant; calculator/Firefox/gedit/Settings were not running → not censused (optional USER-MORNING top-up) |
| 6. Dependency decision (§3 row 6) | **USER-MORNING** (decision is the user's) | Census ran on **system** python3 (`gi`+`Atspi-2.0` typelib present); `pyatspi` absent everywhere, `gi` absent in the venv (Audit A). No dep added unattended |

---

## 1. AT-SPI census — DONE-UNATTENDED

Method: system `python3` + `gi`/`Atspi-2.0` (typelib at
`/usr/lib/x86_64-linux-gnu/girepository-1.0/Atspi-2.0.typelib`), script
`probe-batch-evidence/atspi_census.py`: `get_desktop(0)` → per-app recursive walk,
**read-only getters only** (`get_name`/`get_role_name`/`get_child_count`/`get_child_at_index`),
no focus/grab/input calls, bounded (≤3000 nodes/app, depth ≤14, 25 s internal deadline,
35 s outer `timeout`). Completed in 0.4 s over 13 registered apps. Element *values* were
never read. Full output: `probe-batch-evidence/atspi-census-20261226.txt`.

| App (as registered) | Nodes | Named | Usable-named* | Reading |
|---|---|---|---|---|
| gnome-shell | 2062 (cap-hit, truncated) | 297 | 245 | Rich tree — but this is shell UI, not app content; irrelevant to app targeting |
| Brave Browser | 8 | 7 | **0** | Application + 7 `frame` shells only. No page/widget tree |
| Google Chrome | 3 | 2 | **0** | Same shell-only pattern |
| code (VS Code) | 3 | 3 | **0** | Electron shell only |
| ptyxis (terminal) | 49 (depth-truncated) | 5 | **0** | GTK4 terminal: panels/groupings; cell content is not widget tree |
| gjs, helpers (ibus, portal backends, update-notifier, calendar, mutter frames) | 1–22 each | — | 0–4 | Background shells, no targetable content |

\* usable-named = named node whose role is not panel/canvas/application/frame/window.

Context: `org.gnome.desktop.interface toolkit-accessibility` = **false**; Brave's running
command line has no `--force-renderer-accessibility`. Chromium registers with the AT-SPI
bus (so the app/frames appear) but does not expose renderer trees — exactly Audit A's
predicted hole #2 for HI-06.

**Suitability verdict:** for the apps that matter (browsers, Electron), SoM/a11y targeting
has **nothing to mark** on this desktop as-is. The census kills HI-06's remaining premise
for browser/Electron classes without needing the user. **Not censused** (not running at
04:35, and launching/foregrounding apps unattended was out of bounds): Calculator, Firefox,
gedit/Text Editor, Settings. Firefox/Gecko historically exposes a richer tree and native
GTK apps may too — unverified here, do not claim either way. Optional USER-MORNING top-up
(10 min, only if the integrator wants the GTK-app column closed): open Calculator, Firefox,
Text Editor, Settings one at a time, re-run `python3 probe-batch-evidence/atspi_census.py`,
record the four rows. This does not change the browser/Electron verdict.

Integrator note: the census needed **system** python3. The freefall venv has no `gi`
(Audit A spot-check 4) and `pyatspi` is absent in both pythons (verified again today).
Any HI-06/HI-14 revival must first pass the §3-row-6 dependency decision — a user call.

## 2. Scroll axis — interface DONE-UNATTENDED; live honouring USER-MORNING

Evidence (all read-only; no session opened):

- `gdbus introspect` of `org.freedesktop.portal.Desktop` on this host
  (`probe-batch-evidence/portal-introspect-20261226.txt`, lines 260–269):
  `NotifyPointerAxis(session, options, dx d, dy d)` and
  `NotifyPointerAxisDiscrete(session, options, axis u, steps i)` both exported;
  `RemoteDesktop version = 2`, `AvailableDeviceTypes = 7`. Backend is
  `xdg-desktop-portal-gnome` (`/usr/share/xdg-desktop-portal/portals/gnome.portal`).
- Upstream interface XML (flatpak/xdg-desktop-portal `org.freedesktop.portal.RemoteDesktop.xml`,
  fetched read-only): `NotifyPointerAxis` = smooth/touchpad-style relative deltas with
  optional `finish` option; `NotifyPointerAxisDiscrete` axes: **0 = vertical, 1 = horizontal**,
  `steps` signed int. Both require POINTER access granted at `Start` — which `desktop.py`
  already requests (`DEVICE_KEYBOARD | DEVICE_POINTER`, `desktop.py:219`).
- Our code path: `desktop.py` has **no** axis method (only motion absolute/button/keysym),
  and `live.py` has no `scroll` verb handler. Implementation shape is small and now
  fully specified: `Desktop.scroll(x, y, axis, steps)` = existing `_motion(x,y)` then
  `call_notify_pointer_axis_discrete(session, {}, axis, steps)` on the dbus-next proxy
  (same generated-call pattern as `_click`, `desktop.py:189-192`).

**Conclusion: completable from docs alone as code; NOT yet teachable as a verb.** What
docs do not settle (and unattended probing must not settle, since it requires injecting
input into the user's live desktop): (a) sign convention — positive `steps` = scroll
down or up in Mutter's forwarding; (b) lines-per-tick in Chromium vs GTK (wildly
app-dependent per Audit A); (c) hover side-effects of the preceding motion (tooltips/
menus, wrong-pane scrolling). A wrong sign or wild amount taught to the model is worse
than `Page_Down` idioms.

USER-MORNING steps (inside the supervised session, ~5 min, after one RD consent):
1. Open a long web page in Brave and a long document/list in a GTK app (Text Editor or
   Settings), side by side in separate turns.
2. With a throwaway supervised harness run (or the integrator's `scroll` slice behind a
   flag): hover page centre, send `NotifyPointerAxisDiscrete(axis=0, steps=+1)`;
   **watch**: direction (up/down), distance (lines), step again `+5`.
3. Repeat axis=1 on a horizontally scrollable pane; repeat in the GTK app.
4. Record pass/kill: sane, repeatable amounts → HI-02 verb is S with harness-fixed
   amount (grammar (a)); ignored/wild → prompt-only `Page_Down`/`Page_Up` idioms,
   HI-02 becomes prompt text. Also note any tooltip/menu triggered by the hover motion.

## 3. Raise per app class — BLOCKED-NO-API (analysis DONE-UNATTENDED)

From code/logs, no live window manipulation attempted:

- **Evidence:** run `20261226T013832` (`runs/20261226T013832.jsonl`): T1 `open brave`
  failed (no such app); T2 `open brave-browser` → observation `opened brave-browser`;
  frame f0002→f0003 changed **97.87%** (Audit A measurement; independently consistent
  with the PNG size jump 0.64 MB → 3.8 MB). The pre-existing Brave/LinkedIn window was
  **not** foregrounded — a *new* window/tab was. T3–T5 `ctrl+tab` then no-opped
  (single tab). `Live._open` (`live.py:52-68`) is `Popen([exe])` or `gtk-launch <app>`
  plus a 1.5 s sleep — it has no window handle, no identity check, and cannot distinguish
  "reused existing window" from "new window created". Process-existence checks therefore
  cannot implement HI-03 reuse detection for singletons.
- **API reality (unchanged from Audit A's header, re-verified against the portal surface):**
  the RemoteDesktop portal has no activation/raise verb (full method list in the
  introspection evidence: CreateSession/SelectDevices/Start/Notify*/ConnectToEIS);
  Mutter exposes no foreign-toplevel protocol to regular clients;
  `_NET_ACTIVE_WINDOW`/wmctrl/xdotool see XWayland clients only. `xdg-activation` tokens
  are issued by the compositor to a client that already has interaction focus — a
  back-end portal client process holds none, so it cannot mint an activation token for
  another app's window.

| App class | Examples here | What IS possible | Verdict |
|---|---|---|---|
| Singleton Chromium | Brave, Chrome (native Wayland) | Relaunch (`Popen`/`gtk-launch`) hands off to the running instance and foregrounds a **new** window (observed). Existing window itself: no API to raise or identify. Side-channel: model clicks the visible window in-frame (needs it visible) | BLOCKED-NO-API for raising the *existing* window; relaunch-new is the only mechanism and must be reported honestly |
| GApplication (unique) | Settings, Text Editor (gnome-text-editor), Calculator | Second `gtk-launch` typically asks the unique instance to activate/present its existing window (`g_application_activate`) — plausible raise-by-relaunch, but **unverifiable from code**: if the app instead opens a new window, nothing in `Live._open` can tell | BLOCKED-NO-API to *identify/confirm*; relaunch-present is a USER-MORNING-measurable behaviour per app (see below), not a mechanism |
| Multi-instance / document apps | VS Code (`code`), terminals, gedit-style editors opening files | Each launch = new instance/window by design; no existing window to "reuse" unless the app itself routes documents | BLOCKED-NO-API; reuse question is ill-posed for this class |
| XWayland clients | (none of the main targets; island Electron runs XWayland) | `_NET_ACTIVE_WINDOW`/`wmctrl -a` *would* work — the one class where the X11-era mechanism exists | Mechanism exists but irrelevant to the native-Wayland targets that failed in run 2 |

Optional USER-MORNING confirmation (only if the integrator wants the GApplication slice):
for Settings and Calculator, note the open window, run `gtk-launch <id>` from a terminal
while another window is focused, observe whether the existing window comes forward or a
new one appears. Even a positive result only licenses "relaunch and hope, reported as
such" — with unique-match-or-refuse (MD-6) still unsatisfiable, because no API can name
the raised window. **Integrator decision stands: HI-03 build unrankable; ship only honest
`could not foreground — a new window may have opened` reporting (MD-7 option (a)).**

## 4. Restore-token acceptance — spec shape DONE-UNATTENDED; GNOME dialog-skip USER-MORNING

From `desktop.py`/`portal.py` + upstream XML + host versions:

- **Our code today:** no persistence at all. `SelectDevices` passes only `types`
  (`desktop.py:215-220`); no `persist_mode`, no `restore_token`. `Start` results are
  consumed only for the first stream (`_first_stream`, `desktop.py:239-241`); a returned
  `restore_token` would be dropped unread. The in-code blocker note (`desktop.py:231-236`,
  F7 deferred) states exactly this and that validation needs a user-present dialog cycle —
  still accurate.
- **Upstream spec (RD v2 — the version this host exports):** `SelectDevices` options gain
  `restore_token (s)` — "If the stored session cannot be restored, this value is ignored
  and the user will be prompted normally… The restore token is invalidated after using it
  once. To restore the same session again, use the new restore token sent in response to
  starting this session" — and `persist_mode (u)`: 0 = do not persist (default),
  1 = persist while app running, 2 = persist until explicitly revoked. `Start` results
  then include a fresh single-use `restore_token`. Persistence for combined
  RemoteDesktop+ScreenCast sessions is managed **exclusively through RemoteDesktop**;
  ScreenCast `SelectSources` persistence must not be used with an RD session (upstream
  "Session persistence" note) — so for `Desktop` (which already starts its monitor stream
  through the RD session) there is **one** token flow, not two, even though HI-12/MD-26
  discuss two files for the harness's separate capture path (`observe.py` Screenshot
  portal takes no token at all; the aistackd-era ScreenCast token at
  `state/portal-restore-token` referenced in AGENTS §6 does not exist on this host now —
  `ls state/portal-restore-token*` → none; that stack is historical post-reset).
- **Expected behaviour on reuse (spec-level):** present token + `persist_mode=2` in
  `SelectDevices` → backend should restore the granted devices (and the monitor stream
  selection) without the picker; on any mismatch (source gone, permission withdrawn) the
  token is **ignored** and the user is prompted normally — i.e. failure degrades to
  today's behaviour, never to a silent wrong grant. Each successful `Start` returns a
  **new** token; the file must be overwritten every run (single-use rotation), mode 0600,
  never logged.
- **What remains genuinely unknown:** whether GNOME's backend, given a valid RD restore
  token, skips the "Allow Remote Interaction" security consent or only the source/device
  selection. The spec's "prompted normally" fallback and the security semantics of drive
  consent suggest consent may still appear; Audit A's expectation (possibly zero benefit
  for RD) stands until measured. Also unprobed: token↔`app_id` binding for a CLI-invoked
  python process with no stable desktop id.

USER-MORNING steps (one supervised cycle, ~10 min, both portals separately per §3 row 4):
1. Run the harness `--live` once with the (integrator-built, flag-gated) `persist_mode=2`
   path; approve the GNOME dialogs; confirm a `restore_token` arrives in `Start` results
   and is written 0600 under `state/` (two-file question per MD-26 if the separate
   capture path is also tokenised).
2. Quit; run again presenting that token. Record precisely: which dialogs appear
   (picker? consent? both? neither?), does the session start, is a **new** token returned?
3. Negative test: corrupt/delete the token file's token, run again — expect normal
   prompting (spec fallback), no crash loop. Also test with the monitor unplugged/
   source changed if cheap.
4. Decide per MD-26/27: if RD consent still dialogs, HI-12's benefit is capture-only and
   drive consent stays per-session — that is the answer; if it skips, the user is
   explicitly accepting standing drive-consent for any future freefall process.

## 5. Super / Alt-Tab hold semantics — analysis DONE-UNATTENDED; live test USER-MORNING

Documentation/code analysis only (no key ever sent):

- **Keysyms exist:** `alt` = 0xFFE9, `super` = 0xFFEB, `meta` = 0xFFE7, `tab` = 0xFF09
  (`desktop.py:38-62`). `press alt+tab` / `press super` are already parseable chords.
- **Zero-dwell emission:** `key_events` (`desktop.py:82-93`) emits modifier-down →
  key-down → key-up → modifier-up(s) reversed, back-to-back; `_keys` awaits each D-Bus
  call sequentially with **no sleep/dwell anywhere** (`desktop.py:194-200`). On the wire
  the whole chord is a few sub-ms-spaced events. GNOME/Mutter semantics that make this
  risky: the Alt-Tab switcher commits on Alt **release** (a tap = quick switch to MRU,
  possibly straight back with repeated taps), and unmodified Super toggles the overview
  on release — both are *hold/release* gestures, exactly what zero-dwell delivery may
  coalesce or swallow. Run 2 proves chord **delivery** for `ctrl+tab` (observations
  `[posted]`, frames unchanged on a single tab) but says nothing about hold semantics.
- **Stuck-key risk (HI-04 gate, §8.1):** `_click`, `_keys`, `_type_text` have no
  `try/finally` release (`desktop.py:189-200`). A `PortalError` mid-chord (e.g. between
  Alt-down and Alt-up) leaves the modifier held in Mutter's virtual keyboard; every
  subsequent `type` silently becomes shortcuts. Session close sends no release-all
  (`desktop.py:243-255` only closes the Session object), and neither upstream XML nor
  local docs guarantee Mutter drops virtual-key state on session close — **unverified**.
  Recovery today would be: send explicit key-up for every keysym, or rely on an
  unverified compositor reset. This is the namespace HI-04 gate from Audit A, confirmed
  in current code.
- **What the prompt may teach today:** only tap-semantics chords proven in-run
  (`ctrl+tab`, `ctrl+l`, `Page_Down`, arrows). Super/Alt-Tab must not be taught until
  both conditions below pass.

USER-MORNING steps (supervised, user watching the desktop, ~10 min):
1. Open 3 windows (e.g. Brave, Text Editor, Settings). Via a supervised `--live` run,
   `press alt+tab` repeatedly: does focus move MRU→next→commit sensibly, cycle back, or
   get swallowed? Repeat with the window count at 2.
2. `press super` alone: does the overview open/close? Note any delay sensitivity.
3. Stuck-modifier drill: with the release-fix *not* yet built, deliberately... — do **not**
   do this on the real portal unattended even supervised without a recovery plan: instead
   (a) first land the CPU-side fix (finally-release + release-all on close, fake-portal
   unit test that fails mid-chord — integrator task, no GUI needed), then (b) supervised:
   kill the client mid-`alt+tab`, check whether Alt/Super is stuck (type a letter; if it
   becomes a shortcut, recovery = press-and-release the modifier physically / run the
   release-all path), and record recovery.
4. Pass criterion: hold semantics work repeatably **and** stuck-key recovery is known →
   prompt may teach Super/Alt-Tab (with dwell added to `key_events` if the probe shows
   dwell is needed — measure the minimum). Tap swallowed/cycles back → prompt must not
   claim Super; teach only probe-proven chords.

## Integrator summary

- **Unblocked to build now (no probe answer needed):** HI-02 `scroll` code slice
  (interface+enum fully specified; gate the *verb teaching* on the 5-minute live check);
  HI-12 token-persistence code slice behind a flag (spec shape known, rotation +
  discard-once-on-invalid per spec — gate the *default-on* decision on the dialog test);
  the §8 finally-release fix (CPU-testable with a fake portal) which HI-04 needs anyway.
- **Killed/weakened by this batch:** HI-06 for browser/Electron classes (census: shell-only
  trees, 0 usable elements — no resurrecting evidence); HI-03 as a build (BLOCKED-NO-API
  for identify/raise on every native-Wayland class; only honest reporting + visible-window
  clicks remain).
- **USER-MORNING session now has a tighter checklist** (~30 min total): scroll ticks
  (5 min) → token cycle RD then ScreenCast separately, incl. corrupt-token negative test
  (10 min) → Alt-Tab/Super hold + stuck-key recovery after the release fix (10 min) →
  optional GApplication relaunch-present + unrunning-apps AT-SPI top-up (5 min) →
  dependency decision (row 6: approve `gi` in venv / system-python sidecar, or rule
  AT-SPI/OCR entries out of scope). MD-7/MD-26/MD-27 answers ride on these outcomes.
- Nothing was implemented, launched, clicked, or consented during this batch; the user's
  running Brave session was only enumerated read-only via AT-SPI getters.
