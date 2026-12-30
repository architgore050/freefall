# Portal restore-token persistence — implemented; live verify DEFERRED (F7/HI-12)

Status: **DEFERRED-TO-SUPERVISED-USER-SESSION** — per user STOP instruction
(2026-12-30, after preliminary cycles had already run that morning; no host
portal/Desktop session is to be opened again until the user explicitly
schedules a supervised session; host testing is VM-by-default, and this
feature is host-portal-specific, hence the deferral). Preliminary same-day
timings are recorded honestly at the end of the protocol section below but
are **not** relied on; re-run the protocol cleanly when scheduled.

Date: 2026-12-30. Lane: RESTORE-TOKEN. Spec input:
`probe-batch-results.md` §4 (RD v2 `persist_mode`/`restore_token`, single-use
rotation per upstream XML, invalid token → ignored → normal prompt, RD owns
combined-session persistence).

## Implemented shape

- **Store** (`src/freefall/restore_token.py`, new): `RestoreTokenStore` over
  `~/projects/ai-stack/state/portal-restore-token.json` (env override
  `FREEFALL_RESTORE_TOKEN_PATH`), one JSON object keyed per portal
  (`remotedesktop`, `screenshot`). Atomic write (tempfile+fsync+os.replace),
  file 0600, parent dir enforced 0700. Missing/corrupt/non-object/mistyped
  file reads as empty; next save repairs it. Token values are never printed
  or logged (presence/fingerprint only in diagnostics).
- **RemoteDesktop** (`desktop.py`): `SelectDevices` now sends
  `persist_mode=2` (persist until revoked) plus `restore_token` when one is
  stored. `ScreenCast/SelectSources` deliberately carries **no** token —
  upstream assigns combined-session persistence exclusively to RemoteDesktop.
  On successful `Start`: a returned `restore_token` replaces the stored one
  (rotation); a presented token with no replacement returned is cleared
  (consumed). If a presented token restores a **non-monitor** stream
  (`source_type != 1`), the token is cleared and the session is retried once
  fresh (normal prompt path). `Start` consent wait raised to 600 s
  (`CONSENT_TIMEOUT_S`; PortalConnection default remains 300 s elsewhere).
  An invalid/expired/revoked token needs no client handling: the portal
  ignores it and prompts normally — consent is never bypassed or faked.
- **Screenshot capture** (`observe.py`): the Screenshot portal (v2) defines
  **no** `restore_token`/`persist_mode` in its API — persistence lives on
  ScreenCast/RD sessions — so this is best-effort/forward-compatible only:
  a stored `screenshot`-key token is presented if present (unknown options
  are ignored by current GNOME), a returned token would be rotated in, and
  when none is returned the stored value is left exactly as-is. The separate
  key guarantees a capture can never present (and burn) the single-use
  RemoteDesktop token.
- Root `~/projects/ai-stack/.gitignore` + freefall `.gitignore` now ignore
  the token file (root change left uncommitted for the integrator; it was
  previously **not** ignored).

## Supervised live verify — DEFERRED-TO-SUPERVISED-USER-SESSION

Do not run unattended. Run only in a session the user explicitly schedules
and attends (they must be able to click GNOME dialogs). Script used
previously: `/tmp/opencode/restore-token-verify/verify_session.py <n>
<outdir>` (throwaway, not in repo; recreate from this protocol if gone).
It prints `desktop.CONSENT_LINE`/`PICKER_LINE` before opening, waits up to
600 s at `Start`, closes cleanly on dismissal (`PortalError` → exit 2), and
prints only token presence + sha256[:8] fingerprints, never values.

**Session 1 (fresh grant):**
1. Move aside any existing `~/projects/ai-stack/state/portal-restore-token.json`
   (do not delete until the cycle is recorded); confirm store loads no
   `remotedesktop` token.
2. Print CONSENT/PICKER lines; start a watcher saving a frame every 2 s
   (`observe.capture`, separate thread) for dialog evidence — note the
   Screenshot-portal focus caveat below; timing is the fallback evidence.
3. New process: `Desktop().open()`. User approves the GNOME picker +
   “Allow Remote Interaction” dialog(s). Record elapsed seconds.
4. One `observe.capture` after open (may fail on focus grounds — non-fatal,
   record it). Close Desktop cleanly.
5. Record: token file exists, mode 0600, dir 0700, `remotedesktop` present,
   fingerprint F1. No token value in any log.

**Session 2 (reuse — the actual question):**
1. New process, same store. Print CONSENT/PICKER lines again (they print
   even when the dialog ends up skipped — that is expected).
2. `Desktop().open()`; record precisely: did the picker appear? did the
   consent appear? both/neither? elapsed time (a sub-second return with
   nobody clicking = skipped). Save watcher frames as evidence if the
   Screenshot portal cooperates.
3. Record: session opened?, stream size, fingerprint F2 — F2 != F1 means
   the backend rotated (upstream single-use spec); F2 == F1 means it
   returned the same value (reusable-until-revoked behaviour). Either is
   handled by the code (newest returned value is always stored).
4. Optional negative test: corrupt the token file, run Session 3; expect
   the normal dialog, ~seconds elapsed, and a fresh token stored (file
   repaired). Dismissal at any dialog = abort cleanly, record, stop.

**Preliminary cycles already run 2026-12-30 before the STOP instruction**
(recorded for honesty, superseded by the deferral — re-run above when
scheduled): S1 fresh → dialog approved, 6.6 s, token stored (0600/0700);
S2–S4 reuse → no dialog wait, 0.0 s/0.0 s/0.024 s, fingerprint unchanged
(same token returned each time); S5 corrupted file → normal dialog,
3.177 s, fresh token stored. Screenshot-portal watcher frames could not be
saved: journal showed xdg-desktop-portal-gnome “Only the focused app is
allowed to show a system access dialog” (pre-existing focus restriction;
raw pre-change Screenshot requests fail identically — not caused by this
change), so preliminary evidence is timing + journal, not frames. If those
preliminary timings hold on the scheduled re-run, GNOME's RD backend skips
both picker and consent on a valid token — which also means standing drive
consent for any future freefall process (MD-27 trade-off, user's call).

## Tests

`tests/test_restore_token.py` (fake portal connections): store roundtrip
0600/0700 + separate keys; corrupt/mistyped file ignored → repaired by save,
clear removes; Desktop session 1 persists (persist_mode=2, no token sent),
session 2 presents stored token and rotates to the Start-returned token,
token values absent from stdout; non-monitor restored stream discards token
and retries once fresh; presented token with no replacement is cleared;
Screenshot presents/rotates a returned token, leaves stored value as-is when
none returned, sends none when nothing stored. Full suite: 253 passed
(see commit message; one pre-existing latency test's fake `_screenshot`
signature was accommodated by only passing `token_store` when set).

## Follow-ups (not done here)

- Revoke path: deleting/truncating the token file is today's revoke;
  consider documenting it in AGENTS §6 (it currently describes the aistackd-era
  bare token file).
- Content note: `Desktop` now skips consent on later runs by design once a
  token exists — any future drive-mode gating must account for standing
  consent (MD-27 decision).
- Restart note (AGENTS rule 1): no long-lived freefall service was restarted
  for this verify (throwaway processes only); restart `freefall serve` before
  next live use if it is running.
