"""Deterministic family components and conservative perceptual leakage screening."""

from dataclasses import dataclass
from hashlib import sha256

from ai.contracts.evidence import DatasetPartition
from training.records import require

NEAR_DISTANCE = 4
NEAR_PROFILE = "luma-difference-64-v1-hamming-4"


@dataclass(frozen=True, slots=True)
class GroupedSample:
    sample_id: str
    family: str
    image_digest: str
    perceptual_hash: str
    partition: DatasetPartition | None = None
    ancestors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Split:
    partitions: tuple[DatasetPartition, ...]
    components: int
    exact_pairs: int
    near_pairs: int
    component_keys: tuple[str, ...] = ()


def assign_groups(
    current: tuple[GroupedSample, ...],
    history: tuple[GroupedSample, ...],
    seed: int,
    validation_percent: int,
    *,
    count_history_matches: bool = False,
) -> Split:
    rows = current + history
    parents = list(range(len(rows)))

    def root(index):
        while index != parents[index]:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    exact, near = 0, 0
    hashes = [int(row.perceptual_hash, 16) for row in rows]
    ancestors = [frozenset(row.ancestors) for row in rows]
    for i, row in enumerate(rows):
        for j in range(i):
            other = rows[j]
            same = row.image_digest == other.image_digest
            similar = (hashes[i] ^ hashes[j]).bit_count() <= NEAR_DISTANCE
            if (
                same
                or similar
                or row.family == other.family
                or row.sample_id == other.sample_id
                or ancestors[i].intersection(ancestors[j])
            ):
                parents[root(i)] = root(j)
            if i < len(current) or (count_history_matches and j < len(current)):
                exact += same
                near += similar and not same
    components = {}
    for i, row in enumerate(rows):
        components.setdefault(root(i), []).append(row)

    active = {root(i) for i in range(len(current))}
    assigned = {}
    for group, members in components.items():
        pinned = {row.partition for row in members if row.partition is not None}
        require(len(pinned) <= 1, "fixture_partition_leakage")
        if pinned:
            assigned[group] = pinned.pop()

    def order(group):
        first = min(row.sample_id for row in components[group])
        return sha256(f"{seed}:{first}".encode("ascii")).hexdigest(), first

    new_groups = sorted(active - assigned.keys(), key=order)
    desired = len(active) * validation_percent // 100
    if len(active) > 1:
        desired = min(len(active) - 1, max(1, desired))
    already = sum(assigned.get(group) == DatasetPartition.VALIDATION for group in active)
    for index, group in enumerate(new_groups):
        assigned[group] = (
            DatasetPartition.VALIDATION if index < desired - already else DatasetPartition.TRAIN
        )
    keys = {group: min(row.sample_id for row in components[group]) for group in active}
    return Split(
        tuple(assigned[root(i)] for i in range(len(current))),
        len(active),
        exact,
        near,
        tuple(keys[root(i)] for i in range(len(current))),
    )
