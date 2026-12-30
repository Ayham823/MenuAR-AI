"""Exercise the optional observer over a real loopback connection."""

import json
import os
import subprocess
import sys
import time
from http.client import HTTPConnection
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shadow import PIN, observe


def test():
    original = object()
    os.environ.pop("MENUAR_E06", None)
    assert observe(original)[1]["status"] == "disabled"
    os.environ["MENUAR_E06"] = "1"
    assert observe(original)[1]["status"] == "missing_pose_context"
    case = dict(
        session="test",
        poses=[dict(id=str(i), az=i * 45, el=30) for i in range(8)],
        history=["0", "1"],
        h=0.6,
    )
    with subprocess.Popen(
        [sys.executable, "-I", "-B", str(Path(__file__).with_name("bridge.py"))]
    ) as proc:
        try:
            for _ in range(120):
                if proc.poll() is not None:
                    raise RuntimeError("Bridge stopped")
                conn = HTTPConnection("127.0.0.1", 5196, timeout=0.25)
                try:
                    conn.request("GET", "/health")
                    assert json.loads(conn.getresponse().read())["pin"] == PIN
                    break
                except OSError:
                    time.sleep(0.1)
                finally:
                    conn.close()
            result, event = observe(original, **case)
            assert result is original and event["status"] == "observed", event
            print("loopback shadow OK", event["result"]["options"])
            assert observe(original, **(case | dict(history=["bad"])))[1]["status"] == "rejected"
        finally:
            proc.terminate()
            proc.wait(timeout=10)
    result, event = observe(original, **case)
    assert result is original and event["status"] == "unavailable"
    print("offline fallback OK")


if __name__ == "__main__":
    test()
