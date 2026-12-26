"""Load and validate the committed stage, gate and engine roadmap."""

import json
import re
from pathlib import Path

ROADMAP = Path(__file__).resolve().parent.parent / "configs" / "roadmap.json"
STAGE_STATES = {"provisional", "registered", "open", "accepted", "not_started"}
GATE_STATES = {"not_reached", "in_review", "passed"}
ENGINE_STATES = {"unavailable", "held", "foundation", "prototype", "qualified"}
TASK = re.compile(r"Q[1-9]\d*")


def load(path: Path = ROADMAP) -> dict:
    data = json.loads(path.read_text("utf-8"))
    stages, gates, engines = data["stages"], data["gates"], data["engines"]
    if [s["id"] for s in stages] != [f"S{i:02d}" for i in range(1, 36)]:
        raise ValueError("roadmap must list S01 to S35 in order")
    if [g["id"] for g in gates] != [f"G{i:02d}" for i in range(1, 8)]:
        raise ValueError("roadmap must list G01 to G07 in order")
    if [e["id"] for e in engines] != [f"E{i:02d}" for i in range(1, 9)]:
        raise ValueError("roadmap must list E01 to E08 in order")
    if [t["number"] for t in data["tracks"]] != list(range(1, 9)):
        raise ValueError("roadmap must list tracks 1 to 8 in order")
    known = {s["id"] for s in stages} | {g["id"] for g in gates}
    for stage in stages:
        if stage["status"] not in STAGE_STATES or not set(stage["predecessors"]) <= known:
            raise ValueError(f"invalid stage: {stage['id']}")
        if stage["track"] not in range(1, 9) or not all(map(TASK.fullmatch, stage["tasks"])):
            raise ValueError(f"invalid track or tasks: {stage['id']}")
    for gate in gates:
        if gate["status"] not in GATE_STATES or gate["after"] not in known:
            raise ValueError(f"invalid gate: {gate['id']}")
        if not (gate["condition"] and gate["evidence"] and gate["fallback"] and gate["tasks"]):
            raise ValueError(f"incomplete gate: {gate['id']}")
    for engine in engines:
        if engine["status"] not in ENGINE_STATES:
            raise ValueError(f"invalid engine: {engine['id']}")
    return data
