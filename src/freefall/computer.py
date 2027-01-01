"""Computer I/O: one protocol, two backends (host desktop / OSWorld VM).

Every desktop-touching path (capture + command execution) goes through a
:class:`Computer`.  ``--computer host`` (default) is the pre-existing portal
path, behaviour-identical: ``Desktop`` (RemoteDesktop portal) opened in
:meth:`HostComputer.open`, ``Live`` as the executor, ``observe.capture`` for
frames.  ``--computer vm`` boots a contained OSWorld VM (Docker provider,
see ``evals/osworld/run_local.sh``) so failures can be reproduced and tested
without touching the user's desktop; it implies live control regardless of
``--live``.

The VM backend's executor (:class:`OSWorldExecutor`) is the former
``evalharness.OSWorldExecutor``, moved here verbatim (plus screen-size
normalisation for the real guest controller, whose ``/screen_size``
endpoint answers ``{"width": w, "height": h}``); ``evalharness`` re-exports
it for back-compat.

Interpreter note: the VM backend needs OSWorld's deps (gymnasium, docker
SDK, ...), which live in ``evals/osworld/.venv`` -- the freefall venv does
not have them.  Run ``--computer vm`` (or import ``VmComputer``) with that
venv's python and ``apps/freefall/src`` on ``PYTHONPATH``, cwd in
``evals/osworld`` (see ``VmComputer``); the CLI reports this honestly if
the deps are missing instead of half-booting.
"""

from __future__ import annotations

import os
import sys
import time as _time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from .commands import Command, suffix_for

# Host-only imports (observe/desktop/live/portal pull in dbus-next) are lazy,
# resolved in HostComputer methods/defaults: the VM backend must import and
# run in the OSWorld venv (evals/osworld/.venv), which has no dbus-next and
# no freefall portal deps -- and genuinely needs none of them.

# OSWorld checkout used by the VM backend (the working local setup:
# evals/osworld/run_local.sh + local_preflight.py).  Overridable per-instance.
OSWORLD_DIR_DEFAULT = Path.home() / "projects" / "ai-stack" / "evals" / "osworld"

# SINGLE reusable guest, pinned on persistent disk (never /tmp, never a
# per-run clone): the one-time setup image and its named setup snapshot
# (``snapshot_name``, default ``init_state``) live here and are KEPT.
# One-time setup (already done on this host; redo only if the base is lost):
# download Ubuntu.qcow2 into this dir (see OSWorld docker manager
# ``get_vm_path`` / ``SETUP_GUIDELINE.md``), boot it once via the docker
# provider, finish guest setup, stop cleanly.  For snapshot-capable
# providers the restore point is created on this file, e.g.
# ``qemu-img snapshot -c init_state Ubuntu.qcow2``; the Docker provider has
# no qcow2-snapshot API (``save_state`` is NotImplemented, revert = stop +
# remove(v=True)), so there the read-only bind-mount of this very file IS
# the restore point: guest writes land in the container's anonymous
# ``/storage`` volume and are discarded with it, the base stays pristine.
VM_DATA_DIR_DEFAULT = OSWORLD_DIR_DEFAULT / "docker_vm_data"
VM_QCOW2_DEFAULT = VM_DATA_DIR_DEFAULT / "Ubuntu.qcow2"


def _is_tmp_path(path: Path) -> bool:
    tmp = Path("/tmp").resolve()
    p = Path(path)
    try:
        p = p.resolve()
    except OSError:
        pass
    return p == tmp or tmp in p.parents


def _sweep_leftover_vm_containers(qcow2_path, client=None) -> list[str]:
    """Remove exited OSWorld containers left behind by crashed/killed runs.

    A run that is killed before ``DesktopEnv.close()`` never reaches the
    docker provider's ``stop_emulator`` (``remove(v=True)``), leaving an
    exited container plus its anonymous ``/storage`` volume (~34 GB
    apparent each on this host) behind — that was the per-run disk growth.
    Only *stopped* containers bind-mounting exactly ``qcow2_path`` are
    removed (``force=True, v=True`` drops their anonymous volumes; the
    bind-mounted base image is never touched).  Running containers are
    never touched.  Returns removed container ids; best-effort per
    container (one failure does not abort the sweep).
    """
    if client is None or not qcow2_path:
        return []
    target = str(Path(qcow2_path).expanduser())
    try:
        target_resolved = str(Path(target).resolve())
    except OSError:
        target_resolved = target
    removed: list[str] = []
    for container in client.containers.list(all=True):
        status = str(getattr(container, "status", "") or "").lower()
        if status not in ("exited", "created", "dead"):
            continue
        mounts = (getattr(container, "attrs", None) or {}).get("Mounts") or []
        sources = {str(m.get("Source", "")) for m in mounts if isinstance(m, dict)}
        if target not in sources and target_resolved not in sources:
            continue
        try:
            container.remove(force=True, v=True)
            removed.append(str(getattr(container, "id", "?")))
        except Exception:
            continue  # best-effort: a stuck leftover must not mask close()
    return removed


class OSWorldCaptureError(RuntimeError):
    """The VM controller returned no screenshot bytes."""


def _norm_screen_size(value) -> tuple[int, int]:
    """(w, h) from a tuple/list or the guest controller's size dict.

    The real ``PythonController.get_vm_screen_size()`` returns the guest
    server's JSON ``{"width": w, "height": h}``; fakes and
    ``env.vm_screen_size`` in tests return a plain ``(w, h)`` pair.
    """
    if isinstance(value, dict):
        w = value.get("width", value.get("w"))
        h = value.get("height", value.get("h"))
    elif value is not None:
        w, h = value
    else:
        raise OSWorldCaptureError("no screen size available")
    if w is None or h is None:
        raise OSWorldCaptureError(f"unparsable screen size {value!r}")
    return int(w), int(h)


@dataclass
class OSWorldExecutor:
    """``brain.Executor`` backed by an OSWorld VM controller.

    The controller is duck-typed after OSWorld's ``PythonController``
    (``desktop_env/controllers/python.py`` in the OSWorld checkout): it must
    offer ``execute_action(action: dict)`` (computer_13 action space) and
    ``get_screenshot() -> bytes | None`` (PNG bytes). Optional:
    ``get_vm_screen_size() -> (w, h)`` (queried once if ``screen_size`` is
    not given) and ``execute_python_command(code)`` (used for ``open``,
    which has no computer_13 action; without it ``open`` is an errored
    observation, never a silent no-op).

    Grammar mapping mirrors ``live.Live``: model coordinates are a 0-1000
    grid mapped to VM pixels via the VM screen size; ``type`` -> TYPING,
    ``press KEY`` -> PRESS, ``press a+b`` -> HOTKEY, ``wait`` -> WAIT, ``say``/``done`` are
    observations only (the VM has nothing to do for them). Success of an
    OSWorld task is *not* judged here: the caller scores with
    ``DesktopEnv.evaluate()`` (or an equivalent predicate) after
    ``brain.run`` returns, exactly so the model's ``done`` claim is never
    the metric.

    ``capture()`` is the ``brain.run`` capture callable: one fresh
    screenshot after the standard settle (``brain.run`` sleeps
    ``SETTLE_S`` before calling it), saved under ``frames_dir``.
    """

    controller: object
    frames_dir: Path
    screen_size: tuple[int, int] | None = None
    # IMPROVE-A (default off until measured): the OSWorld python controller
    # silently no-ops WAIT actions (desktop_env/controllers/python.py early
    # return), so the default ``wait`` path reported "waited Ns" without
    # waiting - unlike host Live.wait, which sleeps for real. With
    # ``real_wait`` the VM executor sleeps host-side for the requested
    # seconds (the guest simply idles) and the observation becomes true.
    real_wait: bool = False
    _n: int = field(default=0, init=False)

    def _size(self) -> tuple[int, int]:
        if self.screen_size is None:
            get_size = getattr(self.controller, "get_vm_screen_size", None)
            if get_size is None:
                raise OSWorldCaptureError(
                    "no screen size: pass screen_size or a controller with get_vm_screen_size()"
                )
            self.screen_size = _norm_screen_size(get_size())
        else:
            self.screen_size = _norm_screen_size(self.screen_size)
        return self.screen_size

    def _pixel(self, x: int, y: int) -> tuple[int, int]:
        w, h = self._size()
        return (
            min(max(round(x / 1000 * w), 0), w - 1),
            min(max(round(y / 1000 * h), 0), h - 1),
        )

    def capture(self, path: Path | None = None) -> Path:
        data = self.controller.get_screenshot()
        if not data:
            raise OSWorldCaptureError("VM controller returned no screenshot")
        if path is None:
            self._n += 1
            path = Path(self.frames_dir) / f"f{self._n:04d}.png"
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def run(self, cmd: Command) -> str:
        if cmd.error:
            return f"{cmd.line!r} -> ERROR: {cmd.error} (not executed){suffix_for(cmd)}"
        try:
            if cmd.verb == "move":
                x, y = self._pixel(cmd.args["x"], cmd.args["y"])
                self.controller.execute_action({"action_type": "MOVE_TO", "x": x, "y": y})
                return f"moved {x} {y} (grid {cmd.args['x']} {cmd.args['y']}){suffix_for(cmd, posted=True)}"
            if cmd.verb == "python":
                from .pyexec import ComputerAPI, execute_python
                api = ComputerAPI(self.run, self._size)
                return execute_python(cmd.args["code"], api)
            if cmd.verb == "click":
                x, y = self._pixel(cmd.args["x"], cmd.args["y"])
                self.controller.execute_action({"action_type": "CLICK", "x": x, "y": y})
                return f"clicked {x} {y} (grid {cmd.args['x']} {cmd.args['y']}){suffix_for(cmd, posted=True)}"
            if cmd.verb == "type":
                self.controller.execute_action(
                    {"action_type": "TYPING", "text": cmd.args["text"]}
                )
                return f"typed {cmd.args['text']!r}{suffix_for(cmd, posted=True)}"
            if cmd.verb == "press":
                keys = [k.strip().lower() for k in cmd.args["text"].split("+") if k.strip()]
                if len(keys) > 1:
                    self.controller.execute_action({"action_type": "HOTKEY", "keys": keys})
                elif keys:
                    self.controller.execute_action({"action_type": "PRESS", "key": keys[0]})
                else:
                    return f"{cmd.line!r} -> ERROR: press needs a key (not executed)"
                return f"pressed {cmd.args['text']}{suffix_for(cmd, posted=True)}"
            if cmd.verb == "scroll":
                launch = getattr(self.controller, "execute_python_command", None)
                if launch is None:
                    return (
                        f"{cmd.line!r} -> ERROR: scroll is not available through this "
                        "controller (no execute_python_command) (not executed)"
                    )
                # pyautogui: scroll positive = up; hscroll positive = right.
                ticks = cmd.args["ticks"]
                code = {
                    "down": f"import pyautogui; pyautogui.scroll({-ticks})",
                    "up": f"import pyautogui; pyautogui.scroll({ticks})",
                    "right": f"import pyautogui; pyautogui.hscroll({ticks})",
                    "left": f"import pyautogui; pyautogui.hscroll({-ticks})",
                }[cmd.args["direction"]]
                launch(code)
                return f"scrolled {cmd.args['direction']} {ticks}{suffix_for(cmd, posted=True)}"
            if cmd.verb == "wait":
                if self.real_wait:
                    _time.sleep(cmd.args["seconds"])
                else:
                    self.controller.execute_action(
                        {"action_type": "WAIT", "duration": cmd.args["seconds"]}
                    )
                return f"waited {cmd.args['seconds']:g}s"
            if cmd.verb == "open":
                launch = getattr(self.controller, "execute_python_command", None)
                if launch is None:
                    return (
                        f"{cmd.line!r} -> ERROR: open is not available through this "
                        "controller (no execute_python_command) (not executed)"
                    )
                import shlex

                argv = shlex.split(cmd.args["text"])
                launch(f"import subprocess; subprocess.Popen({argv!r})")
                return f"open sent to VM: {cmd.args['text']}{suffix_for(cmd, posted=True)}"
            if cmd.verb == "say":
                return f"said: {cmd.args['text']}"
            if cmd.verb == "done":
                return f"done: {cmd.args['text']}"
            return f"{cmd.line!r} -> ERROR: no OSWorld handler for {cmd.verb!r} (not executed)"
        except Exception as exc:
            return f"{cmd.line!r} -> ERROR: {exc} [error: execution]"


@runtime_checkable
class Computer(Protocol):
    """All desktop I/O for one session: lifecycle, frames, commands.

    ``run`` makes every Computer a ``brain.Executor``. ``capture()`` with no
    path follows the backend's frame convention (``frames_dir/fNNNN.png``,
    1-based, as ``cli._Session`` and ``OSWorldExecutor`` have always done);
    an explicit path overrides it. ``open()`` is idempotent-safe to skip
    for the host capture-only path (``observe.capture`` is stateless).
    """

    def open(self) -> None: ...

    def close(self) -> None: ...

    def capture(self, path: Path | None = None) -> Path: ...

    def screen_size(self) -> tuple[int, int]: ...

    def run(self, cmd: Command) -> str: ...


class HostComputer:
    """This desktop, exactly as before: Desktop portal + Live + observe.

    ``open()`` mirrors the old ``cli._Session`` live branch byte-for-byte:
    ``Desktop().open()`` (closing the desk and re-raising on PortalError),
    then ``observe.display_size()``, the ``screen: WxH`` line, then
    ``Live(desk, size)``. ``capture()`` is ``observe.capture`` to
    ``frames_dir/fNNNN.png``. Without ``open()`` (dry-run ``--observe``)
    capture/screen_size still work; ``run()`` then refuses honestly.
    """

    def __init__(
        self,
        frames_dir: Path | None = None,
        *,
        desktop_factory=None,
        capture_fn=None,
        display_size_fn=None,
    ):
        self.frames_dir = Path(frames_dir) if frames_dir is not None else Path("runs") / "frames"
        # Defaults stay None (unresolved) until first use: desktop/observe
        # pull in dbus-next (the [portal] extra), and constructing a
        # HostComputer for a text-only dry run must not require it.
        self._desktop_factory = desktop_factory
        self._capture_fn = capture_fn
        self._display_size_fn = display_size_fn
        self.desktop = None
        self.executor = None  # Live, created in open()
        self._size: tuple[int, int] | None = None
        self._n = 0

    # Back-compat alias: _Session historically exposed .desk.
    @property
    def desk(self):
        return self.desktop

    def _resolve_desktop_factory(self):
        if self._desktop_factory is None:
            from .desktop import Desktop

            self._desktop_factory = Desktop
        return self._desktop_factory

    def _resolve_capture_fn(self):
        if self._capture_fn is None:
            from . import observe

            self._capture_fn = observe.capture
        return self._capture_fn

    def _resolve_display_size_fn(self):
        if self._display_size_fn is None:
            from . import observe

            self._display_size_fn = observe.display_size
        return self._display_size_fn

    def open(self) -> None:
        from .live import Live
        from .portal import PortalError

        desk = self._resolve_desktop_factory()()
        try:
            desk.open()
        except PortalError:
            desk.close()
            raise
        self.desktop = desk
        size = self._resolve_display_size_fn()()
        print(f"screen: {size[0]}x{size[1]}")
        self._size = (int(size[0]), int(size[1]))
        self.executor = Live(desk, self._size)

    def close(self) -> None:
        if self.desktop is not None:
            self.desktop.close()

    def capture(self, path: Path | None = None) -> Path:
        if path is None:
            self._n += 1
            path = self.frames_dir / f"f{self._n:04d}.png"
        return self._resolve_capture_fn()(Path(path))

    def screen_size(self) -> tuple[int, int]:
        if self._size is not None:
            return self._size
        if self.executor is not None and self.executor.size:
            return (int(self.executor.size[0]), int(self.executor.size[1]))
        stream = getattr(self.desktop, "size", None)
        if stream and int(stream[0]) > 0 and int(stream[1]) > 0:
            return (int(stream[0]), int(stream[1]))
        size = self._resolve_display_size_fn()()
        return (int(size[0]), int(size[1]))

    def run(self, cmd: Command) -> str:
        if self.executor is None:
            from .portal import PortalError

            raise PortalError("host computer is not open (run --live or --computer vm)")
        return self.executor.run(cmd)


class VmComputer:
    """A contained OSWorld VM (Docker provider), driven via its controller.

    Defaults copy the working local config in ``evals/osworld``
    (``run_local.sh`` / ``run.py`` / ``DesktopEnv`` defaults): provider
    ``docker``, Ubuntu, headless, ``snapshot_name="init_state"``,
    1920x1080 screen, screenshot observation (``require_a11y_tree=False``),
    ``action_space="pyautogui"`` (``run_local.sh``; actions here go straight
    to ``env.controller.execute_action`` in computer_13 dict form, as
    ``evalharness.run_osworld_env_task`` has always done).  The Docker
    provider's guest RAM is its own ``RAM_SIZE=4G`` env default.  If a
    ``task_config`` is given, ``env.reset(task_config)`` runs it in
    ``open()`` so its setup (e.g. opening the initial page/app) happens
    through OSWorld's own setup machinery.

    Reuse contract (one VM, kept on disk): ONE ``DesktopEnv`` boot serves a
    whole batch; between trials call :meth:`reset_to_setup_snapshot`
    (restores the named setup snapshot / docker setup base without cloning
    or copying the guest image).  The base image is pinned at
    ``vm_data_dir/Ubuntu.qcow2`` (default ``VM_QCOW2_DEFAULT`` under
    ``evals/osworld/docker_vm_data`` — persistent disk, never ``/tmp``);
    ``close()`` removes the per-run container + anonymous volumes and
    sweeps exited leftovers from killed runs, but NEVER deletes the base
    qcow2 or its setup snapshot.

    ``env``/``controller``/``env_factory`` are injection seams for tests
    (duck-typed fakes, like the existing OSWorld controller tests); with
    none given, ``DesktopEnv`` is imported lazily from the OSWorld checkout
    (``osworld_dir``, default ``OSWORLD_DIR_DEFAULT``) and constructed in
    that directory, mirroring ``run_local.sh``'s ``cd`` (the Docker manager
    resolves ``./docker_vm_data`` relative to the cwd).
    """

    def __init__(
        self,
        frames_dir: Path | None = None,
        *,
        env=None,
        controller=None,
        real_wait: bool = False,
        screen_size: tuple[int, int] | None = None,
        env_factory=None,
        task_config: dict | None = None,
        provider_name: str = "docker",
        os_type: str = "Ubuntu",
        headless: bool = True,
        action_space: str = "pyautogui",
        snapshot_name: str = "init_state",
        env_screen_size: tuple[int, int] = (1920, 1080),
        path_to_vm: str | None = None,
        osworld_dir: Path | str | None = None,
        vm_data_dir: Path | str | None = None,
        docker_client=None,
        sweep_on_close: bool = True,
    ):
        self.frames_dir = (
            Path(frames_dir).expanduser().resolve()
            if frames_dir is not None
            else (Path("runs") / "frames").resolve()
        )
        self.env = env
        self.controller = controller
        self.real_wait = real_wait
        self._screen_size = screen_size
        self._env_factory = env_factory
        self.task_config = task_config
        self.provider_name = provider_name
        self.os_type = os_type
        self.headless = headless
        self.action_space = action_space
        self.snapshot_name = snapshot_name
        self.env_screen_size = (int(env_screen_size[0]), int(env_screen_size[1]))
        self.osworld_dir = Path(osworld_dir).expanduser() if osworld_dir else OSWORLD_DIR_DEFAULT
        # Pinned single-guest config: docker runs default to the ONE setup
        # image on persistent disk; a /tmp guest path is refused outright
        # (per-run /tmp clones are exactly the disk-growth bug this fixes).
        self.vm_data_dir = (
            Path(vm_data_dir).expanduser()
            if vm_data_dir is not None
            else (self.osworld_dir / "docker_vm_data" if osworld_dir else VM_DATA_DIR_DEFAULT)
        )
        if _is_tmp_path(self.vm_data_dir):
            raise ValueError(f"vm_data_dir must be on persistent disk, not /tmp: {self.vm_data_dir}")
        if path_to_vm is None and provider_name == "docker":
            path_to_vm = str(self.vm_data_dir / "Ubuntu.qcow2")
        if path_to_vm is not None and _is_tmp_path(Path(path_to_vm)):
            raise ValueError(f"VM image path must be on persistent disk, not /tmp: {path_to_vm}")
        self.path_to_vm = path_to_vm
        self._docker_client = docker_client  # injection seam (tests); None = lazy real client
        self.sweep_on_close = sweep_on_close
        self._controller_injected = controller is not None
        self.executor: OSWorldExecutor | None = None
        self._closed = False

    def _default_env(self):
        osworld_dir = self.osworld_dir.resolve()
        if str(osworld_dir) not in sys.path:
            sys.path.insert(0, str(osworld_dir))
        from desktop_env.desktop_env import DesktopEnv

        prev = os.getcwd()
        try:
            if osworld_dir.is_dir():
                os.chdir(osworld_dir)  # run_local.sh's cd: ./docker_vm_data, ./cache
            return DesktopEnv(
                provider_name=self.provider_name,
                path_to_vm=self.path_to_vm,
                snapshot_name=self.snapshot_name,
                action_space=self.action_space,
                screen_size=self.env_screen_size,
                headless=self.headless,
                os_type=self.os_type,
                require_a11y_tree=False,  # observation_type=screenshot (run_local.sh)
            )
        finally:
            os.chdir(prev)

    def _attach_env(self) -> None:
        """(Re)bind the executor to the env's current controller.

        A snapshot restore may reboot the guest and replace
        ``env.controller``; an explicitly injected controller wins only
        until the first restore (after that the env's controller is the
        live one).
        """
        if self._controller_injected and self.controller is not None:
            controller = self.controller
        else:
            controller = self.env.controller
        self.controller = controller
        self._controller_injected = False
        size = self._screen_size
        if size is None:
            try:
                size = _norm_screen_size(self.env.vm_screen_size)
            except Exception:
                size = None  # executor queries the controller lazily (existing behaviour)
        self.executor = OSWorldExecutor(controller, self.frames_dir, size, real_wait=self.real_wait)
        self._closed = False

    def open(self) -> None:
        if self.executor is not None:
            return
        if self.env is None:
            self.env = self._env_factory() if self._env_factory else self._default_env()
        if self.task_config is not None:
            self.env.reset(self.task_config)
        self._attach_env()
        print(f"computer: vm ({self.provider_name}/{self.os_type}, snapshot={self.snapshot_name})")

    def reset_to_setup_snapshot(self) -> None:
        """Restore the guest to the named setup snapshot between trials.

        ``DesktopEnv.reset`` reverts to ``snapshot_name`` when the env has
        been used (docker provider: stop + ``remove(v=True)``, then one
        fresh container booted from the same pinned read-only base image —
        no image clone/copy, no new snapshot dirs; the base qcow2 and its
        setup snapshot stay on disk untouched).  The executor is rebound
        to the (possibly replaced) controller afterwards.
        """
        if self.executor is None or self.env is None:
            raise RuntimeError("VM computer is not open")
        reset = getattr(self.env, "reset", None)
        if reset is None:
            raise RuntimeError("VM env has no reset(); cannot restore the setup snapshot")
        reset(self.task_config)
        self._attach_env()

    def _resolve_docker_client(self):
        if self._docker_client is not None:
            return self._docker_client
        try:
            import docker
        except Exception:
            return None  # OSWorld venv provides it; freefall venv does not
        try:
            return docker.from_env()
        except Exception:
            return None

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.env is not None:
            close = getattr(self.env, "close", None)
            if close is not None:
                close()
        # Remove per-run leftovers from killed runs (exited containers +
        # their anonymous /storage volumes).  The pinned base qcow2 is a
        # bind mount and is never deleted by the sweep.
        if self.sweep_on_close and self.provider_name == "docker" and self.path_to_vm:
            removed = _sweep_leftover_vm_containers(self.path_to_vm, self._resolve_docker_client())
            if removed:
                print(f"computer: vm sweep removed {len(removed)} leftover container(s)")

    def capture(self, path: Path | None = None) -> Path:
        if self.executor is None:
            raise RuntimeError("VM computer is not open")
        return self.executor.capture(path)

    def screen_size(self) -> tuple[int, int]:
        if self.executor is not None:
            return self.executor._size()
        if self._screen_size is not None:
            return _norm_screen_size(self._screen_size)
        return self.env_screen_size

    def run(self, cmd: Command) -> str:
        if self.executor is None:
            raise RuntimeError("VM computer is not open")
        return self.executor.run(cmd)
