"""Launch existing MenuAR review surfaces without model inference or training."""

import argparse
import subprocess
import sys
from urllib.parse import urlsplit

import uvicorn
from starlette.responses import JSONResponse

from backend.app import create_app
from backend.settings import Settings


class ReadOnlyHTTP:
    """Deny HTTP mutation methods in the local review process."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] not in ("GET", "HEAD"):
            response = JSONResponse(
                {"error": "review_read_only"},
                status_code=405,
                headers={"Allow": "GET, HEAD"},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def stored() -> None:
    settings = Settings.from_environment()
    origin = urlsplit(settings.workspace_origin or "")
    if (
        not settings.database.is_file()
        or settings.workspace_research is None
        or settings.workspace_control is None
        or settings.workspace_research.scope == settings.workspace_control.scope
        or origin.scheme != "http"
        or origin.hostname != "127.0.0.1"
        or origin.port is None
    ):
        raise SystemExit(
            "Existing local review store, two reader grants and loopback origin required"
        )
    print(settings.workspace_origin, flush=True)
    uvicorn.run(
        ReadOnlyHTTP(create_app(settings)),
        host="127.0.0.1",
        port=origin.port,
        proxy_headers=False,
        access_log=False,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fixture", "study", "stored"))
    args = parser.parse_args()
    if args.mode == "stored":
        stored()
    else:
        command = (
            ["frontend.demo", "--stage09"]
            if args.mode == "fixture"
            else ["backend.spatial_study_demo"]
        )
        raise SystemExit(subprocess.call([sys.executable, "-m", *command]))


if __name__ == "__main__":
    main()
