"""Computer I/O layer: HostComputer parity, VmComputer lifecycle, --computer flag."""
import argparse
from pathlib import Path

import pytest

from freefall import brain, cli, computer, evalharness, provider
from freefall.commands import parse
from freefall.computer import Computer, HostComputer, VmComputer
from freefall.dryrun import DryRun
from freefall.live import Live
from freefall.portal import PortalError

_FAKE_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d494844520000000100000001080600000"
    "01f15c4890000000a49444154789c6360000000020001e221bc330000"
    "000049454e44ae426082"
)


class _FakeOSWorldController:
    """Duck-typed stand-in for OSWorld's PythonController (no VM)."""

    def __init__(self, size=(1920, 1080), shot=b"fakepng", size_as_dict=False):
        self._size = ({"width": size[0], "height": size[1]} if size_as_dict else size)
        self.actions: list[dict] = []
        self.commands: list[str] = []
        self.shot = shot

    def execute_action(self, action):
        self.actions.append(action)

    def execute_python_command(self, command):
        self.commands.append(command)

    def get_screenshot(self):
        return self.shot

    def get_vm_screen_size(self):
        return self._size


def test_vm_wait_default_dispatches_noop_wait_action(tmp_path):
    # IMPROVE-A baseline: real_wait off keeps the historical dispatch (the
    # upstream controller no-ops WAIT, so no real time passes).
    import time as _time

    ctl = _FakeOSWorldController()
    ex = computer.OSWorldExecutor(ctl, tmp_path / "frames", (1920, 1080))
    cmd = parse("wait 2")[0]
    t0 = _time.monotonic()
    obs = ex.run(cmd)
    assert _time.monotonic() - t0 < 1.0
    assert ctl.actions == [{"action_type": "WAIT", "duration": 2}]
    assert obs == "waited 2s"


def test_vm_real_wait_sleeps_without_dispatching(tmp_path):
    import time as _time

    ctl = _FakeOSWorldController()
    ex = computer.OSWorldExecutor(ctl, tmp_path / "frames", (1920, 1080), real_wait=True)
    cmd = parse("wait 0.3")[0]
    t0 = _time.monotonic()
    obs = ex.run(cmd)
    assert _time.monotonic() - t0 >= 0.25
    assert ctl.actions == []
    assert obs == "waited 0.3s"


class _FakeEnv:
    def __init__(self, controller=None, size=(1920, 1080)):
        self.controller = controller or _FakeOSWorldController(size)
        self.vm_screen_size = size
        self.reset_with = None
        self.closed = 0

    def reset(self, task_config=None):
        self.reset_with = task_config
        return {}

    def close(self):
        self.closed += 1


class _FakeDesktop:
    def __init__(self, fail_open=False):
        self.calls: list[tuple] = []
        self.size = (1920, 1080)
        self.origin = (0, 0)
        self._fail_open = fail_open
        self.opened = False
        self.closed = 0

    def open(self):
        if self._fail_open:
            raise PortalError("consent denied (fake)")
        self.opened = True

    def close(self):
        self.closed += 1

    def click(self, x, y):
        self.calls.append(("click", x, y))

    def type_text(self, text):
        self.calls.append(("type", text))

    def key(self, chord):
        self.calls.append(("key", chord))

    def scroll(self, axis, delta):
        self.calls.append(("scroll", axis, delta))


def _fake_capture(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_FAKE_PNG)
    return path


def _host(tmp_path, desk=None):
    desk = desk or _FakeDesktop()
    comp = HostComputer(
        tmp_path / "frames",
        desktop_factory=lambda: desk,
        capture_fn=_fake_capture,
        display_size_fn=lambda: (1920, 1080),
    )
    return comp, desk


# -- HostComputer parity ----------------------------------------------------

def test_host_computer_open_run_capture_close(tmp_path):
    comp, desk = _host(tmp_path)
    comp.open()
    assert desk.opened
    assert isinstance(comp.executor, Live)  # exactly the old Live wiring
    assert comp.desk is desk and comp.screen_size() == (1920, 1080)
    assert isinstance(comp, Computer) and isinstance(comp, brain.Executor)
    obs = comp.run(parse("click 500 500")[0])
    assert obs == "clicked 960 540 (grid 500 500) [posted]"
    assert desk.calls == [("click", 960, 540)]
    png = comp.capture()  # convention frame name, counter-owned here
    assert png == tmp_path / "frames" / "f0001.png" and png.read_bytes() == _FAKE_PNG
    explicit = comp.capture(tmp_path / "here.png")
    assert explicit == tmp_path / "here.png"
    comp.close()
    assert desk.closed == 1


def test_host_computer_open_portal_error_closes_and_reraises(tmp_path):
    comp, desk = _host(tmp_path, _FakeDesktop(fail_open=True))
    with pytest.raises(PortalError):
        comp.open()
    assert desk.closed == 1 and comp.executor is None


def test_host_computer_capture_works_unopened_for_observe(tmp_path):
    comp, _desk = _host(tmp_path)  # dry-run --observe path: no portal needed
    assert comp.capture().read_bytes() == _FAKE_PNG
    assert comp.screen_size() == (1920, 1080)  # via display_size_fn
    with pytest.raises(PortalError):
        comp.run(parse("click 1 1")[0])


def test_evalharness_reexports_moved_osworld_executor():
    assert evalharness.OSWorldExecutor is computer.OSWorldExecutor
    assert evalharness.OSWorldCaptureError is computer.OSWorldCaptureError


# -- VmComputer lifecycle ----------------------------------------------------

def test_vm_computer_defaults_copy_local_osworld_config():
    vm = VmComputer()
    # run_local.sh/run.py/DesktopEnv defaults, not invented values.
    assert (vm.provider_name, vm.os_type, vm.headless) == ("docker", "Ubuntu", True)
    assert vm.snapshot_name == "init_state"
    assert vm.action_space == "pyautogui"
    assert vm.env_screen_size == (1920, 1080)


def test_vm_computer_lifecycle_capture_and_run(tmp_path):
    env = _FakeEnv()
    made = []

    def factory():
        made.append(1)
        return env

    vm = VmComputer(tmp_path / "frames", env_factory=factory)
    assert isinstance(vm, Computer)
    with pytest.raises(RuntimeError):
        vm.capture()
    vm.open()
    vm.open()  # idempotent
    assert made == [1] and isinstance(vm.executor, computer.OSWorldExecutor)
    assert isinstance(vm, brain.Executor)
    assert env.reset_with is None  # no task_config -> no reset/navigation
    assert vm.screen_size() == (1920, 1080)  # from env.vm_screen_size
    assert vm.run(parse("click 500 500")[0]) == "clicked 960 540 (grid 500 500) [posted]"
    assert env.controller.actions == [{"action_type": "CLICK", "x": 960, "y": 540}]
    assert vm.run(parse("scroll down 3")[0]).startswith("scrolled down 3")
    assert "pyautogui.scroll(-3)" in env.controller.commands[0]
    png = vm.capture()
    assert png.read_bytes() == b"fakepng" and png.name == "f0001.png"
    vm.close()
    vm.close()  # idempotent
    assert env.closed == 1


def test_vm_computer_task_config_resets_env_on_open(tmp_path):
    env = _FakeEnv()
    cfg = {"id": "t1", "instruction": "x", "config": [{"type": "execute", "parameters": {}}]}
    vm = VmComputer(tmp_path / "frames", env=env, task_config=cfg)
    vm.open()
    assert env.reset_with is cfg


def test_vm_computer_dict_screen_size_from_real_controller(tmp_path):
    # Real guest /screen_size answers {"width": w, "height": h}: env.vm_screen_size
    # (a property over the controller) and the controller both surface that dict.
    ctl = _FakeOSWorldController(size=(800, 600), size_as_dict=True)
    env = _FakeEnv(controller=ctl)
    env.vm_screen_size = {"width": 800, "height": 600}
    vm = VmComputer(tmp_path / "frames", env=env)
    vm.open()
    assert vm.screen_size() == (800, 600)
    assert vm.run(parse("click 500 500")[0]) == "clicked 400 300 (grid 500 500) [posted]"
    # ...and lazily via the controller when the env carries no size at all:
    env2 = _FakeEnv(controller=ctl)
    del env2.vm_screen_size
    vm_lazy = VmComputer(tmp_path / "frames2", env=env2)
    vm_lazy.open()
    assert vm_lazy.screen_size() == (800, 600)


def test_vm_computer_capture_error_and_unopened_run(tmp_path):
    env = _FakeEnv(controller=_FakeOSWorldController(shot=None))
    vm = VmComputer(tmp_path / "frames", env=env, screen_size=(800, 600))
    vm.open()
    with pytest.raises(computer.OSWorldCaptureError):
        vm.capture()


# -- VmComputer single-VM reuse (pinned guest, snapshot reset, sweep) --------

_PINNED_QCOW2 = "/home/user/projects/ai-stack/evals/osworld/docker_vm_data/Ubuntu.qcow2"


def test_vm_computer_pins_single_guest_on_persistent_disk():
    vm = VmComputer()
    assert Path(vm.path_to_vm) == computer.VM_QCOW2_DEFAULT
    assert Path(vm.vm_data_dir) == computer.VM_DATA_DIR_DEFAULT
    assert not computer._is_tmp_path(Path(vm.path_to_vm))
    with pytest.raises(ValueError, match="/tmp"):
        VmComputer(path_to_vm="/tmp/Ubuntu.qcow2")
    with pytest.raises(ValueError, match="/tmp"):
        VmComputer(vm_data_dir="/tmp/vm-data")


class _ResettableFakeEnv(_FakeEnv):
    """reset() swaps the controller, like a docker snapshot-restore reboot."""

    def __init__(self):
        super().__init__()
        self.reset_calls: list = []

    def reset(self, task_config=None):
        self.reset_calls.append(task_config)
        self.controller = _FakeOSWorldController()
        return {}


def test_vm_computer_reset_to_setup_snapshot_rebinds_controller(tmp_path):
    env = _ResettableFakeEnv()
    cfg = {"id": "t1", "instruction": "x"}
    vm = VmComputer(tmp_path / "frames", env=env, task_config=cfg, sweep_on_close=False)
    with pytest.raises(RuntimeError, match="not open"):
        vm.reset_to_setup_snapshot()
    vm.open()  # task_config reset #1
    first_controller = vm.controller
    vm.reset_to_setup_snapshot()  # restore between trials: reset #2
    assert env.reset_calls == [cfg, cfg]
    assert vm.controller is env.controller and vm.controller is not first_controller
    assert vm.executor.controller is env.controller
    assert vm.run(parse("click 500 500")[0]).startswith("clicked")
    assert env.controller.actions == [{"action_type": "CLICK", "x": 960, "y": 540}]


class _FakeContainer:
    def __init__(self, cid, status, sources):
        self.id = cid
        self.status = status
        self.attrs = {"Mounts": [{"Source": s, "Destination": "/System.qcow2"} for s in sources]}
        self.removed_with = None

    def remove(self, force=False, v=False):
        self.removed_with = (force, v)


class _FakeDockerClient:
    def __init__(self, containers):
        self._containers = containers
        self.list_calls = 0
        self.containers = self

    def list(self, all=False):  # noqa: A002 - docker-py signature
        self.list_calls += 1
        return list(self._containers)


def test_vm_computer_close_sweeps_only_exited_containers_for_pinned_image(tmp_path):
    leftovers = [
        _FakeContainer("exited-pinned", "exited", [_PINNED_QCOW2]),
        _FakeContainer("running-pinned", "running", [_PINNED_QCOW2]),
        _FakeContainer("exited-other", "exited", ["/somewhere/else.qcow2"]),
        _FakeContainer("created-pinned", "created", [_PINNED_QCOW2]),
    ]
    client = _FakeDockerClient(leftovers)
    env = _FakeEnv()
    vm = VmComputer(
        tmp_path / "frames", env=env, path_to_vm=_PINNED_QCOW2, docker_client=client
    )
    vm.open()
    vm.close()
    vm.close()  # idempotent: no second sweep, env closed once
    assert env.closed == 1 and client.list_calls == 1
    removed = [c.id for c in leftovers if c.removed_with is not None]
    assert removed == ["exited-pinned", "created-pinned"]
    assert all(c.removed_with == (True, True) for c in leftovers if c.removed_with)


# -- CLI flag / _Session selection (parity) ----------------------------------

def _session_args(tmp_path, **over):
    base = dict(
        base_url=None, trace=str(tmp_path / "trace.jsonl"), model="m",
        max_tokens=8, timeout=1.0, thinking="off", live=False,
    )
    base.update(over)
    return argparse.Namespace(**base)


def test_session_defaults_to_host_computer_and_dryrun(tmp_path, monkeypatch):
    monkeypatch.setenv("FREEFALL_MODEL_LOG_DIR", str(tmp_path / "model-io"))
    session = cli._Session(_session_args(tmp_path))  # no `computer` attr at all
    assert isinstance(session.computer, HostComputer)
    assert session.computer_kind == "host" and not session.is_vm
    assert session.live_effective is False
    assert isinstance(session.executor, DryRun)  # dry-run path unchanged
    assert session.desk is None
    session.close()  # unopened host computer: no-op, must not raise


def test_session_vm_implies_live_control_without_live_flag(tmp_path, monkeypatch):
    monkeypatch.setenv("FREEFALL_MODEL_LOG_DIR", str(tmp_path / "model-io"))
    made = {}

    class FakeVm:
        def __init__(self, frames_dir):
            self.frames_dir = frames_dir
            self.opens = 0
            self.closed = 0
            self.desktop = None
            made["vm"] = self

        def open(self):
            self.opens += 1

        def close(self):
            self.closed += 1

        def capture(self, path=None):
            p = Path(path) if path else Path(self.frames_dir) / "f0001.png"
            return _fake_capture(p)

        def screen_size(self):
            return (1, 1)

        def run(self, cmd):
            return f"vm:{cmd.line}"

    monkeypatch.setattr(cli, "VmComputer", FakeVm)
    session = cli._Session(_session_args(tmp_path, computer="vm", live=False))
    assert session.is_vm and session.live_effective is True
    assert made["vm"].opens == 1  # VM control opened despite no --live
    assert session.executor is made["vm"]
    assert session.capture().read_bytes() == _FAKE_PNG
    session.close()
    assert made["vm"].closed == 1


def test_run_parser_computer_default_host_and_vm_choice(monkeypatch):
    captured = {}

    def fake_run(args):
        captured["computer"] = args.computer
        captured["live"] = args.live
        return 0

    monkeypatch.setattr(cli, "_run", fake_run)
    assert cli.main(["run", "--text", "x"]) == 0
    assert captured == {"computer": "host", "live": False}
    assert cli.main(["run", "--text", "x", "--computer", "vm"]) == 0
    assert captured["computer"] == "vm"
    with pytest.raises(SystemExit):
        cli.main(["run", "--text", "x", "--computer", "bogus"])

    captured_voice = {}

    def fake_voice(args):
        captured_voice["computer"] = args.computer
        return 0

    monkeypatch.setattr(cli, "_voice", fake_voice)
    assert cli.main(["voice"]) == 0
    assert captured_voice["computer"] == "host"


def test_run_wiring_vm_captures_and_executes_through_computer(tmp_path, monkeypatch):
    """End-to-end run path with a fake VM: capture + executor both come from
    the Computer, live mode on, session closed afterwards."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREEFALL_MODEL_LOG_DIR", str(tmp_path / "model-io"))
    events = []

    class FakeVm:
        def __init__(self, frames_dir):
            self.frames_dir = Path(frames_dir)
            self.desktop = None

        def open(self):
            events.append("open")

        def close(self):
            events.append("close")

        def capture(self, path=None):
            events.append("capture")
            p = Path(path) if path else self.frames_dir / "f0001.png"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(_FAKE_PNG)
            return p

        def screen_size(self):
            return (1, 1)

        def run(self, cmd):
            events.append(f"run:{cmd.line}")
            return f"done: {cmd.args.get('text', '')}" if cmd.verb == "done" else "ok"

    monkeypatch.setattr(cli, "VmComputer", FakeVm)
    monkeypatch.setattr(provider, "chat", lambda *a, **k: 'done "ok"')
    # No --live, no --observe: vm alone must still capture+execute live.
    assert cli.main(["run", "--text", "x", "--computer", "vm", "--no-speak"]) == 1  # done_unverified
    assert events[0] == "open" and events[-1] == "close"
    assert "capture" in events and any(e.startswith("run:done") for e in events)
