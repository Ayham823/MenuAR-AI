"""Forward a host-only browser socket through Docker Compose exec without publishing a port."""

import json
import re
import socket
import socketserver
import subprocess
import sys
from os import name as os_name
from pathlib import Path
from threading import BoundedSemaphore, Thread

ROOT = Path(__file__).resolve().parents[1]
PORT = 8765
CHUNK = 65536
SLOTS = BoundedSemaphore(12)


def peer():
    with socket.create_connection(("127.0.0.1", PORT), timeout=5) as remote:
        remote.settimeout(30)

        def send():
            try:
                while data := sys.stdin.buffer.read1(CHUNK):
                    remote.sendall(data)
                remote.shutdown(socket.SHUT_WR)
            except OSError:
                return

        Thread(target=send, daemon=True).start()
        while data := remote.recv(CHUNK):
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        if not SLOTS.acquire(blocking=False):
            return
        try:
            self.request.settimeout(30)
            with subprocess.Popen(
                [
                    "docker",
                    "compose",
                    "exec",
                    "-T",
                    "workspace",
                    "python",
                    "-m",
                    "scripts.container_bridge",
                    "--peer",
                ],
                cwd=ROOT,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            ) as child:

                def upload():
                    try:
                        while data := self.request.recv(CHUNK):
                            child.stdin.write(data)
                            child.stdin.flush()
                    except (OSError, ValueError):
                        pass
                    finally:
                        child.stdin.close()

                Thread(target=upload, daemon=True).start()
                try:
                    while data := child.stdout.read1(CHUNK):
                        self.request.sendall(data)
                finally:
                    if child.poll() is None:
                        child.terminate()
        except OSError:
            return
        finally:
            SLOTS.release()


class LocalBridge(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = os_name != "nt"


def compose(*args):
    return subprocess.run(
        ["docker", "compose", *args], cwd=ROOT, check=True, text=True, stdout=subprocess.PIPE
    ).stdout.strip()


def image_id(tag):
    value = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", tag],
        cwd=ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    ).stdout.strip()
    if not re.fullmatch("sha256:[0-9a-f]{64}", value):
        raise ValueError("Invalid local image ID")
    return value


def prepare_data(config, build):
    mounts = config["services"]["workspace"]["volumes"]
    delivery = next(item for item in mounts if item["target"] == "/deliveries")
    if delivery["type"] != "bind" or not delivery.get("read_only"):
        raise ValueError("Expected read-only /deliveries bind")
    folder = Path(delivery["source"])
    if not folder.is_absolute() or folder.is_symlink() or folder.is_junction():
        raise ValueError("Use an absolute data directory without links")
    runs = folder / "runs"
    if runs.is_symlink() or runs.is_junction():
        raise ValueError("Use a dedicated runs directory without links")
    if build:
        runs.mkdir(parents=True, exist_ok=True)
    elif not folder.is_dir():
        raise ValueError("Prepared data directory is missing")


def start_workspace(build, *, clean=False):
    config = json.loads(compose("config", "--format", "json"))
    tag = config["services"]["workspace"]["image"]
    receipt = ROOT / ".local" / "docker" / (config["name"] + ".id")
    if not build and not receipt.is_file():
        raise ValueError("Run --start once to prepare this workspace")
    prepare_data(config, build)
    if build:
        options = ["--no-cache"] if clean else []
        subprocess.run(["docker", "compose", "build", *options, "workspace"], cwd=ROOT, check=True)
    else:
        volume = config["volumes"]["workspace-data"]["name"]
        subprocess.run(
            ["docker", "volume", "inspect", "--format", "{{.Name}}", volume],
            cwd=ROOT,
            check=True,
            stdout=subprocess.DEVNULL,
        )
    digest = image_id(tag)
    if not build and digest != receipt.read_text("ascii").strip():
        raise ValueError("Local image changed. Use --start to rebuild and verify")
    compose("up", "--no-build", "--pull", "never", "--detach", "--wait", "workspace")
    container = compose("ps", "-q", "workspace")
    actual = subprocess.run(
        ["docker", "inspect", "--format", "{{.Image}}", container],
        cwd=ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    ).stdout.strip()
    if actual != digest:
        raise ValueError("Running workspace image differs from the selected image")
    if build:
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(digest + "\n", encoding="ascii")
    print(f"Verified local workspace {digest}", flush=True)


def main():
    flags = sys.argv[1:]
    if flags == ["--peer"]:
        peer()
        return
    if flags not in ([], ["--start"], ["--offline"]):
        raise SystemExit("Use --start to build or --offline to reuse the verified workspace")
    with LocalBridge(("127.0.0.1", PORT), Relay) as bridge:
        if flags:
            try:
                start_workspace(build=flags == ["--start"])
            except (OSError, ValueError, subprocess.CalledProcessError) as error:
                raise SystemExit(f"Workspace start failed: {error}") from error
        print(f"Container workspace at http://127.0.0.1:{PORT}/ai/studio", flush=True)
        try:
            bridge.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
