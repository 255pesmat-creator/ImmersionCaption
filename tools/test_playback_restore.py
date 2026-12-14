"""Run manually on Windows to verify actual playback restoration in a disposable process."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.audio.output_lease import Playback, OutputLease, ROLES


def verify():
    api = Playback()
    before = [api.current(i) for i in range(3)]
    cable = api.cable()
    assert cable not in before
    with tempfile.TemporaryDirectory() as directory:
        env = dict(os.environ, ALC_DATA_DIR=directory)
        for forced in (False, True):
            proc = subprocess.Popen([sys.executable, __file__, "child"], env=env,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            try:
                assert proc.stdout.readline().strip() == b"ready"
                assert [api.current(i) for i in ROLES] == [cable, cable]
                print("Cable active, communications unchanged:", api.current(2) == before[2])
                if forced:
                    proc.kill()
                else:
                    proc.stdin.write(b"x")
                    proc.stdin.flush()
                proc.wait(timeout=10)
                for _ in range(100):
                    if [api.current(i) for i in range(3)] == before and not list(Path(directory).glob("*.json")):
                        break
                    time.sleep(.1)
                assert [api.current(i) for i in range(3)] == before
                assert not list(Path(directory).glob("*.json"))
                print("Forced exit" if forced else "Normal stop", "restored")
            finally:
                if proc.poll() is None:
                    proc.stdin.close()
                    proc.wait(timeout=12)
                for role in ROLES:
                    if api.current(role) == cable:
                        api.select(role, before[role])


if __name__ == "__main__":
    if sys.argv[1:] == ["child"]:
        if os.environ.get("TEST_PACKAGED_HELPER"):
            import multiprocessing
            sys.frozen = True
            sys.executable = os.environ["TEST_PACKAGED_HELPER"]
            sys._base_executable = sys.executable  # Simulate a frozen parent outside a venv.
            multiprocessing.set_executable(sys.executable)
        lease = OutputLease()
        lease.start()
        print("ready", flush=True)
        sys.stdin.buffer.read(1)
        lease.stop()
    elif sys.argv[1:] == ["--test-system-output"]:
        verify()
