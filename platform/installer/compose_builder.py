"""Builds the docker-compose.yml dict tree from a resolved service selection.

Produces a plain dict/list structure (no YAML concerns here — see
yaml_writer.py for serialization) so this module stays pure and easy to
unit-test: assert on dict structure, not on rendered text.
"""

from typing import Any, Dict

from .catalog import LIST_MERGE_ENV_KEYS, ServiceDef
from .dependency_resolver import ResolutionResult
from .paths import NETWORK_NAME


def build_compose(resolution: ResolutionResult, catalog: Dict[str, ServiceDef]) -> Dict[str, Any]:
    effective_env = _compute_effective_environment(resolution, catalog)
    jupyter_pip_packages = _collect_jupyter_pip_packages(resolution, catalog)

    services: Dict[str, Any] = {}
    volumes: Dict[str, Any] = {}

    for sid in resolution.order:
        svc = catalog[sid]
        services[sid] = _build_service_entry(
            sid, svc, resolution, catalog,
            environment=effective_env.get(sid, {}),
            jupyter_pip_packages=jupyter_pip_packages if sid == "jupyter" else (),
            volumes_out=volumes,
        )

    return {
        "services": services,
        "volumes": volumes,
        "networks": {NETWORK_NAME: {"name": NETWORK_NAME}},
    }


def _compute_effective_environment(
    resolution: ResolutionResult, catalog: Dict[str, ServiceDef]
) -> Dict[str, Dict[str, str]]:
    """Environment per concrete service, after applying every selected
    service's env_contributions (e.g. Iceberg/Delta Lake contributing Spark
    conf) on top of that service's own base environment."""
    effective: Dict[str, Dict[str, str]] = {
        sid: dict(catalog[sid].environment)
        for sid in resolution.final_ids
        if sid in catalog and not catalog[sid].virtual
    }

    for sid in resolution.final_ids:
        svc = catalog.get(sid)
        if svc is None:
            continue
        for target, extra in svc.env_contributions.items():
            if target not in effective:
                continue
            target_env = effective[target]
            for key, value in extra.items():
                if key in LIST_MERGE_ENV_KEYS and key in target_env:
                    items = [v.strip() for v in target_env[key].split(",") if v.strip()]
                    if value not in items:
                        items.append(value)
                    target_env[key] = ",".join(items)
                else:
                    target_env[key] = value

    return effective


def _collect_jupyter_pip_packages(resolution: ResolutionResult, catalog: Dict[str, ServiceDef]) -> tuple:
    packages = set()
    for sid in resolution.final_ids:
        svc = catalog.get(sid)
        if svc is not None and svc.virtual and svc.pip_packages:
            packages.update(svc.pip_packages)
    return tuple(sorted(packages))


def _build_service_entry(
    sid: str,
    svc: ServiceDef,
    resolution: ResolutionResult,
    catalog: Dict[str, ServiceDef],
    environment: Dict[str, str],
    jupyter_pip_packages: tuple,
    volumes_out: Dict[str, Any],
) -> Dict[str, Any]:
    entry: Dict[str, Any] = {"image": svc.image}
    if svc.container_name:
        entry["container_name"] = svc.container_name
    if svc.restart:
        entry["restart"] = svc.restart

    command = list(svc.command) if svc.command else None
    if jupyter_pip_packages:
        packages = " ".join(jupyter_pip_packages)
        command = [
            "bash", "-c",
            f"pip install --no-cache-dir {packages} && start-notebook.py --IdentityProvider.token=''",
        ]
    if command:
        entry["command"] = command

    if environment:
        entry["environment"] = environment

    if svc.ports:
        entry["ports"] = [f"{p.host}:{p.container}" for p in svc.ports]

    if svc.volumes:
        vol_entries = []
        for v in svc.volumes:
            volumes_out.setdefault(v.name, {})
            vol_entries.append(f"{v.name}:{v.container_path}")
        entry["volumes"] = vol_entries

    entry["networks"] = [NETWORK_NAME]

    if svc.healthcheck:
        hc = svc.healthcheck
        entry["healthcheck"] = {
            "test": list(hc.test),
            "interval": hc.interval,
            "timeout": hc.timeout,
            "retries": hc.retries,
            "start_period": hc.start_period,
        }

    if svc.depends_on:
        depends: Dict[str, Any] = {}
        for dep in svc.depends_on:
            if dep not in resolution.final_ids or dep not in catalog:
                continue
            dep_svc = catalog[dep]
            condition = "service_healthy" if dep_svc.healthcheck else "service_started"
            depends[dep] = {"condition": condition}
        if depends:
            entry["depends_on"] = depends

    if svc.compose_profiles:
        entry["profiles"] = list(svc.compose_profiles)

    return entry
