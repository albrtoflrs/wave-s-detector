import os
import subprocess
import time

import pytest

from wavevision import proc


def test_output_and_status():
    assert proc.run(["sh", "-c", "echo hola; exit 3"], 5)[:2] == (3, "hola\n")


def test_timeout_kills_grandchildren(tmp_path):
    pidfile = tmp_path / "pid"
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        proc.run(["sh", "-c", f"sleep 30 & echo $! > {pidfile}; wait"], 0.5)
    assert time.monotonic() - start < 5
    pid = int(pidfile.read_text())
    for _ in range(50):
        try:
            state = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0]
        except FileNotFoundError:
            return
        if state == "Z":  # muerto, a la espera de que init lo recoja
            return
        time.sleep(0.05)
    os.kill(pid, 9)
    raise AssertionError("quedó un proceso huérfano")
