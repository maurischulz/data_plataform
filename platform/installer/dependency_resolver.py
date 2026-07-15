"""Resolves the transitive closure of auto-added dependencies for a user selection."""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

from .catalog import ServiceDef


@dataclass
class ResolutionResult:
    selected_ids: Set[str]  # what the user explicitly chose
    final_ids: Set[str]  # selected_ids plus every auto-added dependency
    added_reasons: Dict[str, List[Tuple[str, str]]] = field(default_factory=lambda: defaultdict(list))
    order: List[str] = field(default_factory=list)  # topo-sorted concrete (non-virtual) ids

    @property
    def auto_added_ids(self) -> Set[str]:
        return self.final_ids - self.selected_ids


def resolve(selected_ids: Set[str], catalog: Dict[str, ServiceDef]) -> ResolutionResult:
    final: Set[str] = set(selected_ids)
    reasons: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
    queue: deque = deque(selected_ids)
    processed: Set[str] = set()

    while queue:
        sid = queue.popleft()
        if sid in processed:
            continue
        processed.add(sid)

        service = catalog.get(sid)
        if service is None:
            continue

        for req in service.requires:
            # Checked against the user's original selection, not the
            # mutating `final` set: two services that both require e.g.
            # postgres must BOTH be recorded as reasons, regardless of which
            # one the worklist happens to process first. Checking against
            # `final` would let the first service "claim" the auto-add and
            # silently hide the fact that the second service needs it too.
            if any(candidate in selected_ids for candidate in req.any_of):
                continue
            reasons[req.default].append((sid, req.reason))
            final.add(req.default)
            if req.default not in processed:
                queue.append(req.default)

    order = _topological_order(final, catalog)
    return ResolutionResult(selected_ids=set(selected_ids), final_ids=final, added_reasons=reasons, order=order)


def _topological_order(ids: Set[str], catalog: Dict[str, ServiceDef]) -> List[str]:
    """Kahn's algorithm over depends_on edges, restricted to concrete (non-virtual) services.

    Purely cosmetic — docker compose does not require declaration order — but
    keeps generated files readable (infra first, then everything depending on it).
    """
    concrete_ids = [sid for sid in ids if sid in catalog and not catalog[sid].virtual and catalog[sid].status == "full"]
    concrete_set = set(concrete_ids)

    in_degree: Dict[str, int] = {sid: 0 for sid in concrete_ids}
    dependents: Dict[str, List[str]] = defaultdict(list)

    for sid in concrete_ids:
        for dep in catalog[sid].depends_on:
            if dep in concrete_set:
                in_degree[sid] += 1
                dependents[dep].append(sid)

    queue = deque(sorted(sid for sid in concrete_ids if in_degree[sid] == 0))
    order: List[str] = []

    while queue:
        sid = queue.popleft()
        order.append(sid)
        for dependent in sorted(dependents[sid]):
            in_degree[dependent] -= 1
            if in_degree[dependent] == 0:
                queue.append(dependent)

    if len(order) != len(concrete_ids):
        # Cycle in depends_on — shouldn't happen with a well-formed catalog
        # (see tests/test_catalog_integrity.py). Fall back to a stable order
        # rather than dropping services silently.
        remaining = sorted(set(concrete_ids) - set(order))
        order.extend(remaining)

    return order
