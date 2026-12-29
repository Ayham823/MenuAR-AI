"""Every reconstruction engine version that this computer can run, one JSON file per version.

A version pins a commit, the source files taken from it and the command that runs them. The
Playground, its backups and the read API all use this catalog, so a new version needs one file and
no change in the code. A published version never changes: a new commit or command is a new version.

Examples:
  python -m backend.engine_catalog list
  python -m backend.engine_catalog show colmap-surface-v2
  python -m backend.engine_catalog new colmap-surface-v3 --like colmap-surface-v2 --commit HEAD
  python -m backend.engine_catalog check
"""

import argparse
import ast
import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "configs" / "engines"
FORMAT = "menuar.engine-version.v1"
MAIN = "origin/main"

SPARSE = "sparse-points"
SURFACE = "textured-surface"
# What a finished engine leaves behind -> the trial folder that holds the packaged model.
RESULTS = {SPARSE: "model", SURFACE: "output"}
FOOD_MASK = "food-mask"
REVIEWED_PROFILE = "reviewed-profile"
OUTLINE = "outline-with-box-cut"
PREPARATIONS = {None, FOOD_MASK, REVIEWED_PROFILE, OUTLINE}
PLACEHOLDERS = {"{inputs}", "{first_photo}", "{output}", "{id}", "{version}"}

# A model is named trial-<32 characters>-<version> and model names end at 64 characters.
IDENT = re.compile(r"[a-z0-9][a-z0-9-]{1,24}")
COMMIT = re.compile(r"[0-9a-f]{40}")
MODULE = re.compile(r"[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)+")
SOURCE = re.compile(r"[a-z_][a-z0-9_]*(/[a-z_][a-z0-9_]*)*\.py")
ENGINE = re.compile(r"E0[1-8]")
PACKAGE = re.compile(r"[a-z0-9][a-z0-9-]*")
LOCAL = {"ai", "backend", "frontend", "scripts", "training"}


@dataclass(frozen=True, slots=True)
class EngineVersion:
    id: str
    order: int
    title: str
    summary: str
    limits: str
    engines: tuple[str, ...]
    commit: str
    sources: tuple[str, ...]
    command: tuple[str, ...]
    result: str
    prepare: str | None = None
    selected: bool = True
    timeout_seconds: int = 1200
    packages: tuple[str, ...] = ()
    steps: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        problems = [
            (IDENT.fullmatch(self.id), "id needs 2-25 lowercase letters, digits or hyphens"),
            (type(self.order) is int, "order must be a whole number"),
            (self.title and self.summary and self.limits, "title, summary and limits are required"),
            (
                self.engines and all(ENGINE.fullmatch(item) for item in self.engines),
                "engines must be E01-E08",
            ),
            (COMMIT.fullmatch(self.commit), "commit needs all 40 characters"),
            (
                self.sources
                and len(set(self.sources)) == len(self.sources)
                and all(SOURCE.fullmatch(item) for item in self.sources),
                "sources must be distinct Python files inside the repository",
            ),
            (
                self.command
                and MODULE.fullmatch(self.command[0])
                and self.command[0].replace(".", "/") + ".py" in self.sources,
                "command must start with a module that is listed in sources",
            ),
            (
                {item for item in self.command if "{" in item or "}" in item} <= PLACEHOLDERS,
                f"command placeholders are {', '.join(sorted(PLACEHOLDERS))}",
            ),
            ("{output}" in self.command, "command needs {output}"),
            (self.result in RESULTS, f"result must be one of {', '.join(RESULTS)}"),
            (self.prepare in PREPARATIONS, "unknown preparation"),
            (type(self.selected) is bool, "selected must be true or false"),
            (
                type(self.timeout_seconds) is int and 1 <= self.timeout_seconds <= 7200,
                "timeout_seconds must be 1-7200",
            ),
            (all(PACKAGE.fullmatch(item) for item in self.packages), "invalid package name"),
            (
                all(
                    isinstance(step, tuple)
                    and len(step) == 2
                    and all(isinstance(text, str) and text for text in step)
                    for step in self.steps
                ),
                "each step needs a name and a description",
            ),
        ]
        for valid, message in problems:
            if not valid:
                raise ValueError(f"engine version {self.id}: {message}")

    @property
    def model_dir(self) -> str:
        return RESULTS[self.result]

    def arguments(self, *, inputs: Path, output: Path, ident: str) -> list[str]:
        """The module and its arguments for one run."""
        values = {
            "{inputs}": str(inputs),
            "{first_photo}": str(inputs / "00.jpg"),
            "{output}": str(output),
            "{id}": ident,
            "{version}": self.id,
        }
        return [values.get(item, item) for item in self.command]


def parse(record: object, name: str) -> EngineVersion:
    """One version from its JSON object. The file name must be the version ID."""
    if not isinstance(record, dict) or record.get("format") != FORMAT:
        raise ValueError(f"engine version {name}: format must be {FORMAT}")
    fields = {key: value for key, value in record.items() if key != "format"}
    if fields.get("id") != name:
        raise ValueError(f"engine version {name}: id and file name differ")
    for key in ("engines", "sources", "command", "packages"):
        value = fields.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"engine version {name}: {key} must be a list of texts")
        fields[key] = tuple(value)
    steps = fields.get("steps", [])
    if not isinstance(steps, list):
        raise ValueError(f"engine version {name}: steps must be a list")
    fields["steps"] = tuple(tuple(step) if isinstance(step, list) else step for step in steps)
    for key in ("title", "summary", "limits", "commit", "result"):
        if not isinstance(fields.get(key), str):
            raise ValueError(f"engine version {name}: {key} must be a text")
    try:
        return EngineVersion(**fields)
    except TypeError as error:
        raise ValueError(f"engine version {name}: {error}") from error


def load(folder: Path = FOLDER) -> dict[str, EngineVersion]:
    """All versions in display order."""
    versions = []
    for path in folder.glob("*.json"):
        try:
            versions.append(parse(json.loads(path.read_text("utf-8")), path.stem))
        except json.JSONDecodeError as error:
            raise ValueError(f"engine version {path.stem}: invalid JSON, {error}") from error
    versions.sort(key=lambda version: (version.order, version.id))
    return {version.id: version for version in versions}


def record(version: EngineVersion) -> dict:
    """The JSON object of a version."""
    return {"format": FORMAT, **json.loads(json.dumps(asdict(version)))}


def _git(*args: str) -> bytes | None:
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True)
    return None if result.returncode else result.stdout


def _imports(source: bytes) -> set[str]:
    """Project files that a source needs as soon as it is imported."""
    needed = set()
    for node in ast.parse(source).body:
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names = [node.module]
            if "." not in node.module:
                names = [f"{node.module}.{alias.name}" for alias in node.names]
        else:
            continue
        needed |= {
            name.replace(".", "/") + ".py"
            for name in names
            if name.partition(".")[0] in LOCAL and "." in name
        }
    return needed


def check(version: EngineVersion, published: str | None = MAIN) -> list[str]:
    """Problems that would stop a run or change a published version. Empty means ready."""
    problems = []
    if _git("cat-file", "-e", version.commit + "^{commit}") is None:
        return [f"commit {version.commit} is not in this repository; push or fetch it"]
    for name in version.sources:
        source = _git("show", f"{version.commit}:{name}")
        if source is None:
            problems.append(f"{name} does not exist at the pinned commit")
            continue
        try:
            missing = sorted(_imports(source) - set(version.sources))
        except SyntaxError:
            problems.append(f"{name} is not valid Python at the pinned commit")
            continue
        problems += [f"{name} imports {item}, which is not in sources" for item in missing]
    if published:
        saved = _git("show", f"{published}:configs/engines/{version.id}.json")
        if saved is not None:
            before, now = json.loads(saved), record(version)
            fixed = ("commit", "sources", "command", "result", "prepare")
            problems += [
                f"{key} differs from {published}; add a new version instead"
                for key in fixed
                if before.get(key) != now[key]
            ]
    return problems


def create(ident: str, like: str, commit: str, folder: Path = FOLDER, **changes) -> Path:
    """Write a new version that starts from an existing one. Existing files are never replaced."""
    versions = load(folder)
    if like not in versions:
        raise ValueError(f"unknown version: {like}")
    if ident in versions:
        raise ValueError(f"version {ident} exists; choose a new name")
    if commit.startswith("-"):
        raise ValueError("invalid commit")
    resolved = _git("rev-parse", "--verify", "--quiet", commit + "^{commit}")
    if resolved is None:
        raise ValueError(f"commit is not in this repository: {commit}")
    fields = record(versions[like]) | {
        "id": ident,
        "order": max(version.order for version in versions.values()) + 10,
        "commit": resolved.decode("ascii").strip(),
        "steps": [],
        **changes,
    }
    parse(fields, ident)
    path = folder / f"{ident}.json"
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(fields, indent=2, ensure_ascii=False) + "\n")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list", help="every version")
    commands.add_parser("show", help="one version in full").add_argument("id")
    commands.add_parser("check", help="commits, sources and imports").add_argument(
        "id", nargs="?", help="default: all versions"
    )
    new = commands.add_parser("new", help="add a version that starts from an existing one")
    new.add_argument("id")
    new.add_argument("--like", required=True, help="existing version to start from")
    new.add_argument("--commit", required=True, help="commit that holds the new code")
    new.add_argument("--title", required=True)
    new.add_argument("--summary", required=True, help="what it does")
    new.add_argument("--limits", required=True, help="what it cannot do or has not shown")
    new.add_argument("--add-source", action="append", default=[], metavar="FILE")
    args = parser.parse_args()
    try:
        versions = load()
        if args.action == "list":
            for version in versions.values():
                print(
                    f"{version.id:<26}{version.commit[:9]:<11}{version.result:<18}{version.title}"
                )
            return
        if args.action == "new":
            path = create(
                args.id,
                args.like,
                args.commit,
                title=args.title,
                summary=args.summary,
                limits=args.limits,
                sources=[*versions[args.like].sources, *args.add_source]
                if args.like in versions
                else [],
            )
            problems = check(load()[args.id])
            print(f"Wrote {path.relative_to(ROOT).as_posix()}")
            for problem in problems:
                print(f"  fix: {problem}")
            raise SystemExit(int(bool(problems)))
        if args.id is not None and args.id not in versions:
            raise ValueError(f"unknown version: {args.id}")
        if args.action == "show":
            print(json.dumps(record(versions[args.id]), indent=2, ensure_ascii=False))
            return
        failed = False
        for version in [versions[args.id]] if args.id else versions.values():
            problems = check(version)
            failed |= bool(problems)
            print(f"{'BAD' if problems else 'OK '} {version.id}")
            for problem in problems:
                print(f"    {problem}")
        raise SystemExit(int(failed))
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
