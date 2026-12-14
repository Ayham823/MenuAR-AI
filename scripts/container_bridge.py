"""Forward a host-only browser socket through Docker Compose exec without publishing a port."""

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


def main():
    flags = sys.argv[1:]
    if flags == ["--peer"]:
        peer()
        return
    if flags not in ([], ["--start"]):
        raise SystemExit("Use --start to build and start the Compose workspace")
    with LocalBridge(("127.0.0.1", PORT), Relay) as bridge:
        if flags:
            subprocess.run(
                ["docker", "compose", "up", "--build", "--detach", "--wait"], cwd=ROOT, check=True
            )
        print(f"Container workspace at http://127.0.0.1:{PORT}/ai/studio", flush=True)
        try:
            bridge.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
