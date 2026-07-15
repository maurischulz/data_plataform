"""Pre-confirmation summary: what will be generated, before any file is written."""

from pathlib import Path
from typing import Dict

from .catalog import ServiceDef
from .dependency_resolver import ResolutionResult


def build_summary(resolution: ResolutionResult, catalog: Dict[str, ServiceDef], output_dir: Path) -> str:
    lines = ["", "=" * 60, "RESUMO DA INSTALAÇÃO", "=" * 60, ""]

    lines.append(f"Diretório de saída: {output_dir}")
    lines.append("")

    lines.append(f"Serviços escolhidos ({len(resolution.selected_ids)}):")
    for sid in sorted(resolution.selected_ids):
        svc = catalog.get(sid)
        lines.append(f"  - {svc.name if svc else sid}")
    lines.append("")

    auto_added = resolution.auto_added_ids
    lines.append(f"Dependências adicionadas automaticamente ({len(auto_added)}):")
    if not auto_added:
        lines.append("  (nenhuma)")
    for sid in sorted(auto_added):
        svc = catalog.get(sid)
        name = svc.name if svc else sid
        reasons = resolution.added_reasons.get(sid, [])
        reason_text = "; ".join(reason for _, reason in reasons)
        lines.append(f"  + {name} ({sid}): {reason_text}")
    lines.append("")

    concrete_ids = [sid for sid in resolution.order if sid in catalog]
    ports = []
    for sid in concrete_ids:
        for p in catalog[sid].ports:
            ports.append((p.host, catalog[sid].name))
    ports.sort()
    lines.append(f"Containers a criar: {len(concrete_ids)}")
    lines.append(f"Portas utilizadas ({len(ports)}):")
    for host_port, name in ports:
        lines.append(f"  - {host_port} -> {name}")
    lines.append("")

    volumes = sorted({v.name for sid in concrete_ids for v in catalog[sid].volumes})
    lines.append(f"Volumes persistentes ({len(volumes)}):")
    for vol in volumes:
        lines.append(f"  - {vol}")
    lines.append("")
    lines.append("=" * 60)

    return "\n".join(lines)


def print_summary(resolution: ResolutionResult, catalog: Dict[str, ServiceDef], output_dir: Path) -> None:
    print(build_summary(resolution, catalog, output_dir))
