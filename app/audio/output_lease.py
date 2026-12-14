"""Temporary Windows playback preferences. No microphone or browser access."""
from __future__ import annotations

import json
import multiprocessing as mp
import os
from pathlib import Path
import time
import uuid

import psutil

from .com import com_apartment

CABLE = "CABLE Input (VB-Audio Virtual Cable)"
ROLES = (0, 1)  # Console and multimedia only. Never set the communications role.


class Playback:
    def __init__(self):
        from pycaw.utils import AudioUtilities
        from pycaw.constants import ERole, DEVICE_STATE
        self.api = AudioUtilities
        self.role = ERole
        self.active = AudioUtilities.GetAllDevices(0, DEVICE_STATE.ACTIVE.value)

    def cable(self):
        matches = [d.id for d in self.active if d.FriendlyName == CABLE]
        if len(matches) != 1:
            raise RuntimeError("Could not identify the standard VB-CABLE Input.")
        return matches[0]

    def current(self, role):
        return self.api.GetDeviceEnumerator().GetDefaultAudioEndpoint(0, role).GetId()

    def select(self, role, device):
        self.api.SetDefaultDevice(device, [self.role(role)])
        for _ in range(20):
            if self.current(role) == device:
                return
            time.sleep(.025)
        raise RuntimeError("Windows did not confirm the output change.")


def _apply(api, state):
    for role in ROLES:
        current = api.current(role)
        if current == state["cable"]:
            continue
        if current != state["before"][role]:
            raise RuntimeError("Playback changed during startup. Please retry.")
        api.select(role, state["cable"])


def _restore(api, state):
    # Preserve an explicit device selection the user made while listening.
    for role, previous in enumerate(state["before"]):
        if role in ROLES and previous != state["cable"] and api.current(role) == state["cable"]:
            api.select(role, previous)


def _journal():
    # Shared across portable builds for this Windows account.
    root = Path(os.environ.get("ALC_DATA_DIR") or Path(os.environ["LOCALAPPDATA"]) / "ImmersionCaption")
    return root / "playback-restore.json"


def _finish(path, token):
    if not path.exists():
        return
    state = json.loads(path.read_text(encoding="utf-8"))
    if state["token"] != token:
        return
    with com_apartment():
        api = Playback()
        if any(api.current(r) == state["cable"] and state["before"][r] != state["cable"] for r in ROLES):
            if api.cable() != state["cable"]:
                raise RuntimeError("VB-CABLE changed. Check your Windows output.")
            _restore(api, state)
    path.unlink(missing_ok=True)


def recover():
    """Repair a previous interrupted session only if both owning processes are gone."""
    path = _journal()
    if not path.exists():
        return
    state = json.loads(path.read_text(encoding="utf-8"))
    for pid, created in state["owners"]:
        try:
            if psutil.Process(pid).create_time() == created:
                return
        except psutil.NoSuchProcess:
            pass
    _finish(path, state["token"])


def _guard(pipe, path, token):
    # A broken pipe also signals termination via Task Manager or a crash.
    try:
        pipe.send("ready")
        try:
            pipe.recv()
        except (EOFError, OSError):
            pass
        _finish(path, token)
    finally:
        pipe.close()


class OutputLease:
    def __init__(self):
        self.pipe = self.process = None
        self.path = _journal()
        self.token = uuid.uuid4().hex

    def start(self):
        recover()
        if self.path.exists():
            raise RuntimeError("Another session is managing Windows playback.")
        with com_apartment():
            api = Playback()
            cable = api.cable()
            before = [api.current(r) for r in ROLES]
            if all(device == cable for device in before):
                return  # Already routed manually.
            self.path.parent.mkdir(parents=True, exist_ok=True)
            ctx = mp.get_context("spawn")
            self.pipe, child = ctx.Pipe()
            self.process = ctx.Process(target=_guard, args=(child, self.path, self.token))
            self.process.start()
            child.close()
            try:
                if not self.pipe.poll(8) or self.pipe.recv() != "ready":
                    raise RuntimeError("Could not start the playback recovery helper.")
                owners = [[pid, psutil.Process(pid).create_time()] for pid in (os.getpid(), self.process.pid)]
                state = dict(token=self.token, cable=cable, before=before, owners=owners)
                # Windows rename is exclusive. Never expose a partial recovery record.
                temp = self.path.with_suffix("." + self.token)
                try:
                    with temp.open("x", encoding="utf-8") as f:
                        json.dump(state, f)
                        f.flush()
                        os.fsync(f.fileno())
                    temp.rename(self.path)
                finally:
                    temp.unlink(missing_ok=True)
                _apply(api, state)
            except Exception:
                self.stop()
                raise

    def check(self):
        if self.process and not self.process.is_alive():
            raise RuntimeError("The playback recovery helper exited.")

    def stop(self):
        if self.process is None:
            return
        try:
            _finish(self.path, self.token)
        finally:
            self.pipe.close()
            self.process.join(2)
            self.process = self.pipe = None
