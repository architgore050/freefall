#!/usr/bin/env python3
"""Read-only AT-SPI census. No input injection, no focus calls, bounded walk."""
import gi, sys, time
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi

MAX_DEPTH = 14
MAX_NODES_PER_APP = 3000
start = time.time()
deadline = start + 25

def safe(fn, default=None):
    try:
        r = fn()
        return default if r is None else r
    except Exception as e:
        return default

def walk(obj, depth, state):
    if state["nodes"] >= MAX_NODES_PER_APP or time.time() > deadline:
        state["truncated"] = True
        return
    state["nodes"] += 1
    role = safe(lambda: obj.get_role_name(), "?")
    name = safe(lambda: obj.get_name(), "") or ""
    state["roles"][role] = state["roles"].get(role, 0) + 1
    if name.strip():
        state["named"] += 1
    # "usable" proxy: named, not a generic container, deeper than app root handled by caller
    if name.strip() and role not in ("panel", "canvas", "application", "frame", "window", "desktop frame"):
        state["usable_named"] += 1
    if depth >= MAX_DEPTH:
        state["truncated"] = True
        return
    n = safe(lambda: obj.get_child_count(), 0) or 0
    for i in range(n):
        if state["nodes"] >= MAX_NODES_PER_APP or time.time() > deadline:
            state["truncated"] = True
            return
        child = safe(lambda i=i: obj.get_child_at_index(i))
        if child is not None:
            walk(child, depth + 1, state)

desktop = Atspi.get_desktop(0)
print(f"desktop={safe(lambda: desktop.get_name())} child_count={safe(lambda: desktop.get_child_count())}", flush=True)
n_apps = safe(lambda: desktop.get_child_count(), 0) or 0
for i in range(n_apps):
    if time.time() > deadline:
        print("GLOBAL_DEADLINE_HIT", flush=True)
        break
    app = safe(lambda i=i: desktop.get_child_at_index(i))
    if app is None:
        print(f"[{i}] <null>", flush=True)
        continue
    appname = safe(lambda: app.get_name(), "?")
    state = {"nodes": 0, "named": 0, "usable_named": 0, "roles": {}, "truncated": False}
    walk(app, 0, state)
    top_roles = sorted(state["roles"].items(), key=lambda kv: -kv[1])[:12]
    print(f"[{i}] app={appname!r} nodes={state['nodes']} named={state['named']} usable_named={state['usable_named']} truncated={state['truncated']} roles={top_roles}", flush=True)
print(f"elapsed_s={time.time()-start:.1f}", flush=True)
