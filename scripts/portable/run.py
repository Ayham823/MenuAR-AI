"""Build a disposable, path-local research runtime from the public evidence bundle."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "evaluation/product/evidence/pizza-01"
SRC = ROOT / "research/fa_monbv"
LAB = ROOT / ".local/portable/lab"
EXP = LAB / "experiments"
OUT = LAB / "results"
ENGINE = ROOT / ".venv/Scripts/python.exe"
ANCHOR = "B12-9062026adda17ab7"


def require(ok, reason):
    if not ok:
        raise RuntimeError(str(reason))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(obj, sort_keys=True).encode())


def verify():
    entries = (DATA / "SHA256SUMS").read_text().splitlines()
    require(len(entries) == 870, "Incomplete pizza inventory")
    for line in entries:
        h, name = line.split("  ", 1)
        path = DATA / name
        require(path.resolve().is_relative_to(DATA) and sha(path) == h, path)
    print("Verified 870 evidence files")
    for file, h in [
        ("pancakes05.npz", "3241e9a5428f6fdbba4926888cc76d59fc82b289f26601b47c2d3a95472976ad")
    ]:
        p = Path(__file__).with_name(file)
        require(sha(p) == h, p)


def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def relocate(k):
    if k.startswith(".local/phone-live-5198/runs/715"):
        tail = k.split("/", 4)[4].replace("outline-hull-v2/output/work/", "")
        return DATA / "walk90" / tail
    if k.startswith(".local/pizza-replay-7153/"):
        return DATA / "replay" / k.split("/", 2)[2]
    return ROOT / k


def jobs(src, dst, new, original):
    count = 0
    for record in src.glob("*/ok.json"):
        job = read(record)
        require(
            job["fingerprint"] == original and job["sha"] == sha(record.parent / "mesh.glb"), record
        )
        folder = dst / record.parent.name
        for f in ("mesh.glb", "preview.jpg"):
            copy(record.parent / f, folder / f)
        job["archive_fingerprint"] = original
        job["fingerprint"] = new
        save(folder / "ok.json", job)
        count += 1
    return count


def prepare():
    verify()
    for folder in ("src", "experiments", "tests", "workspace/assets"):
        shutil.copytree(
            SRC / folder,
            LAB / folder,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    copy(Path(__file__).with_name("pancakes05.npz"), LAB / "workspace/assets/pancakes05.npz")
    copy(SRC / "pyproject.toml", LAB / "pyproject.toml")
    for ref in (SRC / "results/nbv03").glob("*/reference.npz"):
        for f in (ref, ref.with_name("scene.json")):
            copy(f, OUT / f.relative_to(SRC / "results"))
    csv = Path("nbv06/20270102T125526_377091Z/policies.csv")
    copy(DATA / "results" / csv, OUT / csv)
    aliases = {}
    count = 0
    for plan in sorted((DATA / "results/nbv052/pizza").glob("B*/plan.json")):
        m = read(plan)
        for k, h in m["hashes"].items():
            if k.startswith((".local/", "ai/")):
                require(sha(relocate(k)) == h, k)
        original = read(next(plan.parent.glob("*/ok.json")))["fingerprint"]
        require(plan.parent.name == f"B{m['budget']}-{original[:16]}", plan)
        fp = digest(m)
        folder = f"B{m['budget']}-{fp[:16]}"
        aliases[plan.parent.name] = folder
        dest = OUT / "nbv052/pizza" / folder
        save(dest / "plan.json", m)
        count += jobs(plan.parent, dest, fp, original)
        if plan.parent.name == ANCHOR:
            base = fp
    require(len(aliases) == 7 and count == 83, "Incomplete NBV-05.2 archive")
    # Only the archive locator changes in the disposable runtime.
    for name in ("nbv053", "nbv06_compare", "poc02_replay"):
        p = EXP / (name + ".py")
        data = p.read_bytes()
        require(data.count(ANCHOR.encode()) == 1, p)
        p.write_bytes(data.replace(ANCHOR.encode(), aliases[ANCHOR].encode()))
    old = next((DATA / "results/poc02/jobs").iterdir())
    key = digest([base, sha(EXP / "poc02_replay.py")])
    require(jobs(old, OUT / "poc02/jobs" / key, key, old.name) == 8, "Incomplete PoC-02 cache")
    save(
        LAB / "relocation.json",
        dict(aliases=aliases, source=old.name, replay=key, mode="archived meshes, not new builds"),
    )
    print("Verified and mapped 83 + 8 cached reconstructions")


def run(*args, python=sys.executable):
    env = dict(
        os.environ,
        PYTHONPATH=os.pathsep.join(map(str, [LAB / "src", LAB, ROOT])),
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    print("Running", args, flush=True)
    subprocess.run([python, "-B", *args], cwd=LAB, env=env, check=True)


def main(mode):
    prepare()
    if mode == "verify":
        run("-m", "pytest", "-q", "-p", "no:cacheprovider")
    if mode == "all":
        for name in [
            "nbv00_d0",
            "nbv00_benchmark",
            "nbv01_scene",
            "nbv02_viewer",
            "nbv03_viewer",
            "nbv04_viewer",
            "poc01_viewer",
            "nbv05_viewer",
            "nbv051",
            "nbv052_audit",
            "nbv052_bridge",
            "nbv053",
            "nbv06_compare",
        ]:
            args = []
            if name in ("nbv02_viewer", "poc01_viewer"):
                args = ["--snapshot"]
            elif name in ("nbv03_viewer", "nbv05_viewer"):
                args = ["--no-browser"]
            elif name == "nbv04_viewer":
                args = [
                    "--no-browser",
                    "--reference",
                    sorted((OUT / "nbv03").glob("*/reference.npz"))[-1],
                ]
            elif name == "nbv052_audit":
                args = [DATA / "replay"]
            elif name == "nbv052_bridge":
                args = ["--source", DATA / "replay", "--report"]
            run(EXP / (name + ".py"), *args)
        require(
            read(sorted((OUT / "nbv06").glob("*/pizza.json"))[-1])["status"]
            == "offline_shared_geometry",
            "NBV06 pizza failed",
        )
    if mode == "lab":
        run(EXP / "poc01_viewer.py")
        return
    if mode in ("plan", "rebuild"):
        d = LAB / "walk"
        for src, target in [("input", "input"), ("sparse", "outline-hull-v2/output/work/sparse")]:
            shutil.copytree(DATA / "walk90" / src, d / target, dirs_exist_ok=True)
        options = ["--source", DATA / "replay", "--engine-python", ENGINE, "--ai-parent", ROOT]
        if mode == "plan":
            run(EXP / "nbv052_bridge.py", *options, "--run", d)
            return
        # A new, separate runtime for recomputation. No cached meshes are imported here.
        from tempfile import mkdtemp

        fresh = Path(mkdtemp(prefix="fresh-", dir=LAB.parent))
        for name in ("experiments", "src"):
            shutil.copytree(SRC / name, fresh / name)
        for n in (12, 4, 6, 8, 10, 16, 20):
            run(
                fresh / "experiments/nbv052_bridge.py",
                *options,
                "--run",
                d,
                "--budget",
                str(n),
                "--build",
            )
        new = next((fresh / "results/nbv052/pizza").glob("B12-*")).name
        for name in ("nbv06_compare", "poc02_replay"):
            p = fresh / "experiments" / (name + ".py")
            p.write_bytes(p.read_bytes().replace(ANCHOR.encode(), new.encode()))
        shutil.copytree(LAB / "workspace", fresh / "workspace")
        run(fresh / "experiments/nbv06_compare.py")
        policies = next((fresh / "results/nbv06").glob("*/policies.csv"))
        copy(policies, fresh / "results/nbv06/20270102T125526_377091Z/policies.csv")
        run(fresh / "experiments/poc02_replay.py", *options, "--matched", "--build")
        return
    run(EXP / "poc02_replay.py", "--matched")
    status = sorted((OUT / "poc02/runs").glob("*/status.json"))[-1]
    require(read(status)["unique_missing"] == 0, status)
    reference = DATA / "results/poc02/runs/20270102T131453_929049Z"
    for name in ("paired.csv", "per_view.csv"):
        require(
            sha(status.with_name(name)) == sha(reference / name),
            f"Replay differs from reference: {name}",
        )
    print("Complete:", status.with_name("scene.html"))


if __name__ == "__main__":
    main(sys.argv[1])
