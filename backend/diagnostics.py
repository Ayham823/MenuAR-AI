"""Plain causes and next steps for error codes. Unknown codes stay unknown."""

import re
from pathlib import Path

LOG_TAIL = 32 * 1024

# code: (cause, next step)
CATALOG: dict[str, tuple[str, str]] = {
    # HTTP and workspace
    "internal_error": (
        "The server hit an unexpected exception.",
        "Run `python -m backend.diagnose --errors` to see the exception type and code location.",
    ),
    "not_ready": (
        "The database or an artifact folder could not be opened.",
        "Check that the workspace folder exists, is writable and is not open in another program.",
    ),
    "http_error": (
        "The address or method does not exist in this version.",
        "Open the page from the menu. If a link inside the app caused this, report the route.",
    ),
    "invalid_request": (
        "A field was missing or had the wrong type.",
        "Compare the request with /openapi.json.",
    ),
    "invalid_json": ("The request body was not valid JSON.", "Send one well-formed JSON object."),
    "json_required": (
        "The request body was not sent as JSON.",
        "Set the Content-Type header to application/json.",
    ),
    "request_too_large": (
        "The request was larger than the configured limit.",
        "Send fewer or smaller files.",
    ),
    "request_timeout": (
        "The request body did not arrive before the deadline.",
        "Retry. Raise MENUAR_REQUEST_BODY_TIMEOUT_S if uploads are slow.",
    ),
    "request_target_too_long": (
        "The address was longer than 8 KiB.",
        "Shorten the query string.",
    ),
    "database_busy": (
        "Another program or request held the database for more than ten seconds.",
        "Retry. If it repeats, close other programs that use this workspace folder.",
    ),
    "constraint_conflict": (
        "The record conflicts with one that is already saved.",
        "Reload the current record before retrying.",
    ),
    "storage_budget_exceeded": (
        "Saved artifacts reached the committed storage budget.",
        "Raise MENUAR_MAX_COMMITTED_BYTES after checking free disk space.",
    ),
    "authentication_required": (
        "The API token was missing, unknown or revoked.",
        "Use the token of a current grant. Tokens change on every workspace start.",
    ),
    "forbidden": (
        "The token's role does not allow this operation.",
        "Use a grant with the required role for this scope.",
    ),
    "not_found": (
        "The record does not exist in the caller's scope.",
        "Check the record ID and the scope.",
    ),
    "host_not_allowed": (
        "The Host header named another site, as in a DNS rebinding attempt.",
        "Open the workspace at the 127.0.0.1 address printed at startup.",
    ),
    "workspace_origin_rejected": (
        "The request came from another site or address.",
        "Open the workspace at the exact address printed at startup.",
    ),
    "workspace_loopback_required": (
        "The request did not come directly from this computer.",
        "Use a browser on this computer without a proxy.",
    ),
    "workspace_context_stale": (
        "The page was opened before the workspace restarted or its access changed.",
        "Reload the page.",
    ),
    "workspace_access_unavailable": (
        "The Research or Control read grant is missing or was revoked.",
        "Restart the workspace. It creates new grants on every start.",
    ),
    "capture_pair_busy": (
        "Another photo pair is being checked.",
        "Wait for the current check to finish.",
    ),
    "capture_pair_worker_timeout": (
        "The photo check reached its time limit.",
        "Close heavy programs, then retry with smaller photos.",
    ),
    "capture_pair_worker_unavailable": (
        "The photo check process could not run.",
        "Run `python -m backend.diagnose --deep` to test the engine packages.",
    ),
    "generation_disabled": (
        "Reconstruction was not enabled at startup.",
        "Start the workspace with --enable-generation.",
    ),
    "generation_photo_digest_mismatch": (
        "A saved photo no longer matches its recorded SHA-256.",
        "Keep the run for inspection and create a new run from the original photos.",
    ),
    # Reconstruction outcomes and causes
    "insufficient_linked_views": (
        "The outline hull needs at least four linked views.",
        "Retake the dish from more overlapping angles.",
    ),
    "input_changed": (
        "The input photos no longer match the recorded batch.",
        "Start a new comparison from the original photos.",
    ),
    "no_food_points": (
        "No 3D points were linked on the food.",
        "Try diffuse light, closer overlapping views or the plate orbit engine.",
    ),
    "insufficient_table_points": (
        "Too few nearby background points define the table plane.",
        "Include more textured table surface around the food.",
    ),
    "outlines_do_not_agree": (
        "The linked food masks did not enclose a surface.",
        "Check the masks and retake inconsistent views.",
    ),
    "no_registered_model": (
        "The photos did not share enough matching detail to place the cameras.",
        "Take 8 or more photos with small steps between them and a textured background.",
    ),
    "insufficient_geometry": (
        "Fewer than 3 photos or 4 points were placed.",
        "Add overlapping photos between the views that failed.",
    ),
    "engine_timeout": (
        "The engine reached its time limit and was stopped.",
        "Close heavy programs or use fewer photos.",
    ),
    "timeout": (
        "The Playground engine reached its time limit and was stopped.",
        "Close heavy programs or use fewer photos.",
    ),
    "engine_error": (
        "The Playground engine stopped before it wrote a summary.",
        "Read log.txt in the engine folder of the trial.",
    ),
    "mask_error": (
        "The food mask step failed before the engine started.",
        "Read log.txt in the engine folder of the trial.",
    ),
    "no_surface": (
        "The engine finished without a surface that could be packaged.",
        "Add overlapping photos from more sides.",
    ),
    "revision_unavailable": (
        "The commit of this engine version is not in the local repository.",
        "Run `git fetch origin`, then `python -m backend.engine_catalog check`.",
    ),
    "processing_failed": (
        "The engine or the result packaging stopped with an error.",
        "Read engine.log in the run folder.",
    ),
    "engine_package_missing": (
        "A Python package needed by the engine is not installed.",
        "Run `uv sync --locked --group engines`.",
    ),
    "engine_out_of_memory": (
        "The engine ran out of memory.",
        "Close other programs or use fewer photos.",
    ),
    "engine_disk_full": (
        "The disk filled up while the engine was writing.",
        "Free disk space, then run again.",
    ),
    "engine_access_denied": (
        "The engine could not open a file or folder.",
        "Check folder permissions and that no other program holds the file.",
    ),
    "interrupted": (
        "The workspace stopped while the run was active.",
        "Start a new run. The earlier photos are kept.",
    ),
    # Health checks
    "schema_mismatch": (
        "The database schema differs from this version of the code.",
        "Start the workspace once with the current code so migrations can run.",
    ),
    "database_corrupt": (
        "SQLite reported damage in the database file.",
        "Stop the workspace and keep the file. Restore from a verified copy.",
    ),
    "log_unavailable": (
        "The log file cannot be written, so new events are only kept in memory.",
        "Check permissions of the logs folder and free disk space.",
    ),
    "low_disk": (
        "Free disk space is low.",
        "Free space before starting a reconstruction.",
    ),
    "low_memory": (
        "Most of this computer's memory is in use.",
        "Close other programs before starting a reconstruction.",
    ),
    "artifact_budget_near": (
        "Saved artifacts use more than 80% of the committed storage budget.",
        "Raise MENUAR_MAX_COMMITTED_BYTES after checking free disk space.",
    ),
    "package_missing": (
        "A package used by this engine is not installed.",
        "Run `uv sync --locked --group engines`.",
    ),
    "package_version": (
        "An installed package differs from the version pinned by the project.",
        "Run `uv sync --locked --group engines`.",
    ),
    "package_broken": (
        "An installed package failed to load.",
        "Run `uv sync --locked --group engines --reinstall`.",
    ),
    "check_failed": (
        "The health check itself failed.",
        "Run `python -m backend.diagnose --errors` for the exception type.",
    ),
}
LOG_CAUSES = (
    (re.compile(r"ModuleNotFoundError|No module named|ImportError"), "engine_package_missing"),
    (
        re.compile(r"MemoryError|bad_alloc|out of memory|Cannot allocate", re.I),
        "engine_out_of_memory",
    ),
    (re.compile(r"No space left|ENOSPC|not enough space|WinError 112", re.I), "engine_disk_full"),
    (re.compile(r"PermissionError|Access is denied|WinError 5\b", re.I), "engine_access_denied"),
)


def explain(code: str) -> dict:
    known = CATALOG.get(code)
    return {
        "code": code,
        "cause": known[0] if known else "No recorded explanation for this code.",
        "action": known[1] if known else "Search the code name in the repository.",
        "known": known is not None,
    }


def log_cause(path: Path) -> str | None:
    """A cause code recognised in the last part of an engine log, or None."""
    try:
        with path.open("rb") as stream:
            stream.seek(0, 2)
            stream.seek(max(0, stream.tell() - LOG_TAIL))
            text = stream.read().decode("utf-8", "replace")
    except OSError:
        return None
    return next((code for pattern, code in LOG_CAUSES if pattern.search(text)), None)
