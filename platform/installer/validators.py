"""Validation of user selections and of the catalog itself.

Runtime validation (validate_selection) checks what a user picked.
Catalog integrity checks (check_catalog_integrity) check the developer-authored
catalog graph itself — run in tests, independent of any user selection.
"""

from typing import Dict, List, Set

from .catalog import ServiceDef


def validate_selection(selected_ids: Set[str], catalog: Dict[str, ServiceDef]) -> List[str]:
    """Returns a list of human-readable error messages; empty list means OK."""
    errors: List[str] = []

    for sid in sorted(selected_ids):
        service = catalog.get(sid)
        if service is None:
            errors.append(f"'{sid}' não existe no catálogo.")
            continue
        if service.status == "stub":
            errors.append(
                f"'{service.name}' ainda não é suportado nesta versão do instalador "
                f"(status: em breve). {service.notes}".strip()
            )

    return errors


def check_catalog_integrity(catalog: Dict[str, ServiceDef]) -> List[str]:
    """Structural checks over the whole catalog, regardless of any selection.

    Verifies: every id referenced (requires.any_of/default, depends_on,
    env_contributions targets) exists in the catalog, and the `requires`
    graph has no cycles (which would only matter if two 'full' services
    required each other with no way to satisfy either without the other).
    """
    errors: List[str] = []

    for sid, service in catalog.items():
        for req in service.requires:
            for candidate in (*req.any_of, req.default):
                if candidate not in catalog:
                    errors.append(f"{sid}: requires referencia id inexistente '{candidate}'")
            if req.default not in req.any_of:
                errors.append(
                    f"{sid}: requires.default '{req.default}' deveria estar em any_of {req.any_of}"
                )
        for dep in service.depends_on:
            if dep not in catalog:
                errors.append(f"{sid}: depends_on referencia id inexistente '{dep}'")
        for target in service.env_contributions:
            if target not in catalog:
                errors.append(f"{sid}: env_contributions referencia id inexistente '{target}'")

    errors.extend(_find_requirement_cycles(catalog))
    return errors


def _find_requirement_cycles(catalog: Dict[str, ServiceDef]) -> List[str]:
    errors: List[str] = []
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {sid: WHITE for sid in catalog}

    def visit(sid: str, path: List[str]) -> None:
        if sid not in catalog:
            return
        color[sid] = GRAY
        path = path + [sid]
        for req in catalog[sid].requires:
            default = req.default
            if default not in catalog:
                continue
            if color.get(default, WHITE) == GRAY:
                cycle = " -> ".join(path + [default])
                errors.append(f"ciclo de dependências detectado: {cycle}")
            elif color.get(default, WHITE) == WHITE:
                visit(default, path)
        color[sid] = BLACK

    for sid in catalog:
        if color[sid] == WHITE:
            visit(sid, [])

    return errors
