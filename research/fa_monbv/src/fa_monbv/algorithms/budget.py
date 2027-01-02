"""Choose the highest-utility next photo that still allows every patch to get a pair."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from itertools import combinations
from math import isfinite
from types import MappingProxyType

type Sites = frozenset[str]
type Evidence = Mapping[str, Sites]
type Allowed = Callable[[Sites, Sites], Iterable[str]]
type Pair = Callable[[str, str, str], bool]


@dataclass(frozen=True, slots=True)
class State:
    """One row per required patch, including patches with no sightings yet."""

    attempted: Sites
    registered: Sites
    observed: Evidence
    remaining: int

    def __post_init__(self):
        if type(self.remaining) is not int or self.remaining < 0:
            raise ValueError("Remaining attempts must be a nonnegative integer")
        if not self.registered <= self.attempted:
            raise ValueError("A registered site must have been attempted")
        if any(not sites <= self.registered for sites in self.observed.values()):
            raise ValueError("Only registered sites may provide observations")

        # Copy caller-owned sets so that the prefix stays fixed throughout a search.
        observed = {patch: frozenset(sites) for patch, sites in self.observed.items()}
        object.__setattr__(self, "attempted", frozenset(self.attempted))
        object.__setattr__(self, "registered", frozenset(self.registered))
        object.__setattr__(self, "observed", MappingProxyType(observed))

    def advance(self, site: str, linked: bool, sightings: Iterable[str]) -> "State":
        """Apply actual feedback after a legal shot. A failed registration costs one attempt."""
        if not self.remaining or site in self.attempted or type(linked) is not bool:
            raise ValueError("Invalid shot or exhausted budget")
        observed = dict(self.observed)
        for patch in sightings:
            if not linked or patch not in observed:
                raise ValueError("Invalid observed patch for this registration")
            observed[patch] = observed[patch] | {site}
        return State(
            attempted=self.attempted | {site},
            registered=self.registered | {site} if linked else self.registered,
            observed=observed,
            remaining=self.remaining - 1,
        )


def supported(observed: Evidence, pair: Pair) -> bool:
    """Each patch needs two compatible views of that same patch."""
    for patch, sites in observed.items():
        if not any(pair(patch, a, b) for a, b in combinations(sorted(sites), 2)):
            return False
    return bool(observed)


class _SearchLimit(Exception):
    """The feasible first moves may be incomplete."""


def plan(
    state: State,
    *,
    sites: tuple[str, ...],
    forecast: Evidence | None,
    allowed: Allowed,
    pair: Pair,
    utility: Mapping[str, float],
    limit: int = 20_000,
) -> dict:
    """Return a decision and one completion path per feasible first move.

    allowed(attempted, registered) and pair(patch, a, b) must depend only on
    the given sets and frozen inputs. Site order breaks ties. Replan after each shot.
    """
    universe = frozenset(sites)
    if len(sites) != len(universe) or not state.attempted <= universe:
        raise ValueError("Duplicate or unrecognised photo site")
    if type(limit) is not int or limit < 1:
        raise ValueError("Specify a positive search bound")

    visits = 0
    legal = []
    paths = {}

    def outcome(status, reason, choice=None):
        return dict(
            status=status, reason=reason, choice=choice, paths=paths, allowed=legal, states=visits
        )

    if not state.observed:
        return outcome("inconclusive", "Missing target patch identities")
    if supported(state.observed, pair):
        return outcome("complete", "All tracked patches have a supporting pair")
    if not state.remaining:
        return outcome("infeasible", "Budget exhausted with a missing pair")
    if forecast is None or forecast.keys() != state.observed.keys():
        return outcome("inconclusive", "Missing patch visibility forecast")
    visibility = {patch: frozenset(views) for patch, views in forecast.items()}
    if any(not views <= universe for views in visibility.values()):
        raise ValueError("Unknown forecast site")

    def moves(extra: Sites):
        attempted = state.attempted | extra
        reachable = set(allowed(attempted, state.registered | extra))
        if not reachable <= universe - attempted:
            raise ValueError("Action rule returned a used or unknown site")
        return [site for site in sites if site in reachable]

    legal = moves(frozenset())
    if not legal:
        return outcome("infeasible", "No reachable unused site")
    for site in legal:
        score = utility.get(site)
        if type(score) not in (int, float) or not isfinite(score):
            return outcome("inconclusive", "Missing or non-finite immediate utility")
    if min(state.remaining, len(universe - state.attempted)) > 32:
        return outcome("inconclusive", "Search horizon exceeds the local safety bound")

    @cache
    def finish(extra: Sites) -> tuple[str, ...] | None:
        """Return a feasible suffix, () for success, or None for a dead end."""
        nonlocal visits
        if visits >= limit:
            raise _SearchLimit
        visits += 1

        # Only hypothetical new sites use forecasts. Past occlusions stay occluded.
        predicted = {
            patch: seen | (visibility[patch] & extra) for patch, seen in state.observed.items()
        }
        if supported(predicted, pair):
            return ()
        if len(extra) == state.remaining:
            return None
        for site in moves(extra):
            suffix = finish(extra | {site})
            if suffix is not None:
                return (site, *suffix)
        return None

    try:
        for first in legal:
            suffix = finish(frozenset({first}))
            if suffix is not None:
                paths[first] = [first, *suffix]
    except _SearchLimit:
        return outcome("inconclusive", "State limit reached. Feasible set may be incomplete")
    finally:
        finish.cache_clear()

    if not paths:
        return outcome("infeasible", "No legal continuation meets every target in budget")
    choice = max(paths, key=utility.__getitem__)
    return outcome("ready", "Highest immediate utility with a feasible suffix", choice)
