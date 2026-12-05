"""Local approval, private custody and the durable pilot render-attempt budget."""

import json
import os
import shutil
import sqlite3
import subprocess
from contextlib import closing, contextmanager
from dataclasses import asdict, replace
from pathlib import Path
from uuid import uuid4

from backend.blender_runtime import WORKER, executable_digest, qualify
from training.blender_evidence import AttemptProof
from training.blender_geometry import MAX_VIEWS
from training.records import canonical, require

APPROVED_ARCHIVE = "282b9bfc14065d6341c0d70d83992f80bde09d99e0099bff260c94bbec93803d"
APPROVED_VERSION = "4.5.17"
APPROVED_BYTES = 398351060


def verify_private(root: Path) -> None:
    require(
        root.is_dir() and not root.is_symlink() and not root.is_junction(), "blender_private_root"
    )
    if os.name != "nt":
        require(root.stat().st_mode & 0o077 == 0, "blender_private_permissions")
        return
    script = r"""
$ErrorActionPreference='Stop'
$p=$env:MENUAR_PRIVATE_ROOT
$s=[System.Security.Principal.WindowsIdentity]::GetCurrent().User
$a=Get-Acl -LiteralPath $p
$rules=@($a.GetAccessRules($true,$true,[System.Security.Principal.SecurityIdentifier]))
if ($rules.Count -ne 1 -or $rules[0].IdentityReference.Value -ne $s.Value -or
    $rules[0].AccessControlType -ne 'Allow' -or
    ($rules[0].InheritanceFlags -band 3) -ne 3) { throw 'private ACL verification failed' }
"""
    env = dict(os.environ, MENUAR_PRIVATE_ROOT=str(root))
    # PowerShell 5 cannot load the PowerShell 7 modules listed by its parent.
    env = {key: value for key, value in env.items() if key.casefold() != "psmodulepath"}
    shell = shutil.which("pwsh.exe") or "powershell.exe"
    result = subprocess.run(
        [shell, "-NoProfile", "-NonInteractive", "-Command", script],
        env=env,
        capture_output=True,
        timeout=20,
    )
    require(result.returncode == 0, "blender_private_acl")


class Approval:
    def __init__(self, path: Path, executable: Path):
        self.root = path.resolve(strict=True).parent
        verify_private(self.root)
        receipt = json.loads(path.read_bytes())
        archive = self.root / "blender-4.5.17-windows-x64.zip"
        require(
            archive.is_file()
            and archive.stat().st_size == APPROVED_BYTES
            and executable_digest(archive) == APPROVED_ARCHIVE
            and receipt.get("archive_sha256") == APPROVED_ARCHIVE,
            "blender_official_archive_mismatch",
        )
        require(executable.is_relative_to(self.root), "blender_approved_location")
        profile = qualify(executable)
        require(
            profile.version == APPROVED_VERSION
            and profile.executable_sha256 == receipt.get("executable_sha256"),
            "blender_approved_executable_mismatch",
        )
        self.profile = replace(profile, archive_sha256=APPROVED_ARCHIVE)
        self.executable = executable
        self.ledger = self.root / "pilot-attempts.sqlite3"

    def verify_identity(self):
        require(
            executable_digest(self.executable) == self.profile.executable_sha256
            and executable_digest(WORKER) == self.profile.worker_sha256,
            "blender_renderer_identity_changed",
        )


class AttemptLedger:
    def __init__(self, path: Path):
        self.path = path
        with self.write() as db:
            db.execute("CREATE TABLE IF NOT EXISTS active (owner TEXT NOT NULL)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS run_roots (owner TEXT PRIMARY KEY, path TEXT UNIQUE NOT NULL)"
            )
            db.execute("""CREATE TABLE IF NOT EXISTS attempts (
                number INTEGER PRIMARY KEY, nonce TEXT UNIQUE NOT NULL, camera TEXT NOT NULL,
                held INTEGER NOT NULL, job TEXT NOT NULL, owner TEXT NOT NULL,
                rendered INTEGER NOT NULL DEFAULT 0, proof BLOB, failure TEXT
            )""")

    @contextmanager
    def write(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    @contextmanager
    def lease(self):
        owner = uuid4().hex
        with self.write() as db:
            require(
                db.execute("SELECT owner FROM active").fetchone() is None,
                "blender_pilot_already_active",
            )
            db.execute("INSERT INTO active VALUES (?)", (owner,))
        try:
            yield owner
        finally:
            with self.write() as db:
                db.execute("DELETE FROM active WHERE owner=?", (owner,))

    def run_roots(self) -> tuple[Path, ...]:
        with self.write() as db:
            require(
                db.execute("""SELECT 1 FROM attempts LEFT JOIN run_roots USING(owner)
                               WHERE run_roots.owner IS NULL LIMIT 1""").fetchone()
                is None,
                "blender_previous_runs_unaccounted",
            )
            return tuple(
                Path(row[0]) for row in db.execute("SELECT path FROM run_roots ORDER BY path")
            )

    def register_root(self, owner: str, root: Path) -> None:
        with self.write() as db:
            require(
                db.execute("SELECT owner FROM active").fetchone() == (owner,), "blender_pilot_lease"
            )
            db.execute(
                "INSERT INTO run_roots VALUES (?,?)", (owner, str(root.resolve(strict=True)))
            )

    def reserve(self, owner: str, camera: str, held: bool, job: str) -> tuple[int, str]:
        with self.write() as db:
            require(
                db.execute("SELECT owner FROM active").fetchone() == (owner,), "blender_pilot_lease"
            )
            number = db.execute("SELECT coalesce(max(number),0)+1 FROM attempts").fetchone()[0]
            require(number <= MAX_VIEWS, "blender_cumulative_attempt_budget")
            nonce = uuid4().hex
            db.execute(
                "INSERT INTO attempts(number,nonce,camera,held,job,owner) VALUES(?,?,?,?,?,?)",
                (number, nonce, camera, held, job, owner),
            )
            return number, nonce

    def transition(self, nonce: str, *, rendered=False, proof=None, failure=None):
        with self.write() as db:
            row = db.execute(
                "SELECT rendered, proof, failure FROM attempts WHERE nonce=?", (nonce,)
            ).fetchone()
            require(
                row is not None and row[2] is None and row[1] is None, "blender_attempt_transition"
            )
            require(
                proof is None or (row[0] and proof.nonce == nonce), "blender_attempt_transition"
            )
            db.execute(
                "UPDATE attempts SET rendered=?, proof=?, failure=? WHERE nonce=?",
                (
                    bool(row[0] or rendered),
                    canonical(asdict(proof)) if proof else None,
                    failure,
                    nonce,
                ),
            )

    def verify(self, receipts: tuple[AttemptProof, ...], job: str, owner: str) -> None:
        with self.write() as db:
            require(
                db.execute("SELECT owner FROM active").fetchone() == (owner,), "blender_pilot_lease"
            )
            for proof in receipts:
                row = db.execute(
                    """SELECT number,camera,held,job,owner,rendered,proof,failure
                    FROM attempts WHERE nonce=?""",
                    (proof.nonce,),
                ).fetchone()
                require(
                    row
                    == (
                        proof.number,
                        proof.camera_id,
                        proof.held,
                        job,
                        owner,
                        1,
                        canonical(asdict(proof)),
                        None,
                    ),
                    "blender_untrusted_attempt",
                )

    def counts(self) -> dict:
        with self.write() as db:
            stats = db.execute("""SELECT count(*), coalesce(sum(rendered),0), count(proof),
                count(CASE WHEN held=1 THEN proof END), count(failure) FROM attempts""").fetchone()
            return dict(
                zip(("attempted", "rendered", "verified", "held", "failed"), stats, strict=True)
            )
