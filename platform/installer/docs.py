"""Generates README.md for the output directory.

Everything selection-dependent (URLs, credentials, auto-added deps, pip
packages) is rendered fresh from `resolution` + `catalog` on every run so it
can never drift from the actual generated docker-compose.yml.
"""

from pathlib import Path
from typing import Dict, List

from .catalog import ServiceDef
from .dependency_resolver import ResolutionResult
from .paths import README_TEMPLATES_DIR


def generate(resolution: ResolutionResult, catalog: Dict[str, ServiceDef], output_dir: Path) -> Path:
    intro = (README_TEMPLATES_DIR / "intro.md.tmpl").read_text(encoding="utf-8")

    sections = [
        intro,
        _services_section(resolution, catalog),
        _auto_added_section(resolution, catalog),
        _pip_packages_section(resolution, catalog),
        _how_to_connect_section(resolution, catalog),
        _commands_section(),
        _env_notes_section(),
    ]

    out_path = output_dir / "README.md"
    out_path.write_text("\n".join(s for s in sections if s) + "\n", encoding="utf-8", newline="\n")
    return out_path


def _services_section(resolution: ResolutionResult, catalog: Dict[str, ServiceDef]) -> str:
    lines = ["## Serviços e acessos", "", "| Serviço | URL | Usuário | Senha | Notas |", "|---|---|---|---|---|"]
    for sid in resolution.order:
        svc = catalog[sid]
        creds = svc.default_credentials or {}
        url = svc.access_url or "—"
        user = creds.get("user", "—")
        password = creds.get("password", "—")
        notes = svc.notes.replace("\n", " ") or "—"
        lines.append(f"| {svc.name} | {url} | {user} | {password} | {notes} |")
    return "\n".join(lines)


def _auto_added_section(resolution: ResolutionResult, catalog: Dict[str, ServiceDef]) -> str:
    auto_added = resolution.auto_added_ids
    if not auto_added:
        return ""
    lines = ["## Dependências adicionadas automaticamente", ""]
    for sid in sorted(auto_added):
        svc = catalog.get(sid)
        name = svc.name if svc else sid
        reasons = resolution.added_reasons.get(sid, [])
        lines.append(f"- **{name}** (`{sid}`)")
        for triggering_id, reason in reasons:
            triggering_name = catalog[triggering_id].name if triggering_id in catalog else triggering_id
            lines.append(f"  - requerido por {triggering_name}: {reason}")
    return "\n".join(lines)


def _pip_packages_section(resolution: ResolutionResult, catalog: Dict[str, ServiceDef]) -> str:
    virtual_libs: List[ServiceDef] = [
        catalog[sid] for sid in sorted(resolution.final_ids)
        if sid in catalog and catalog[sid].virtual and catalog[sid].pip_packages
    ]
    if not virtual_libs:
        return ""
    lines = ["## Bibliotecas Python instaladas no Jupyter", ""]
    for svc in virtual_libs:
        packages = ", ".join(f"`{p}`" for p in svc.pip_packages)
        lines.append(f"- **{svc.name}**: {packages}")
    return "\n".join(lines)


def _how_to_connect_section(resolution: ResolutionResult, catalog: Dict[str, ServiceDef]) -> str:
    # Concrete services first, in the same infra-first order as docker-compose.yml,
    # then virtual/library entries (no container of their own) sorted by name.
    concrete = [catalog[sid] for sid in resolution.order if catalog[sid].how_to_connect]
    virtual = sorted(
        (catalog[sid] for sid in resolution.final_ids
         if sid in catalog and catalog[sid].virtual and catalog[sid].how_to_connect),
        key=lambda s: s.name,
    )
    services = concrete + virtual
    if not services:
        return ""

    lines = ["## Como executar e conectar em cada serviço", ""]
    for svc in services:
        lines.append(f"### {svc.name}")
        lines.append("")
        lines.append(svc.how_to_connect)
        lines.append("")
    return "\n".join(lines).rstrip()


def _commands_section() -> str:
    return "\n".join([
        "## Comandos úteis",
        "",
        "```bash",
        "docker compose ps                     # status dos containers",
        "docker compose logs -f <serviço>       # logs em tempo real de um serviço",
        "docker compose exec <serviço> bash     # terminal dentro de um container",
        "docker compose down                   # para o ambiente (mantém volumes)",
        "docker compose down -v                # para o ambiente e apaga os volumes",
        "docker compose config                 # valida o docker-compose.yml gerado",
        "```",
    ])


def _env_notes_section() -> str:
    return "\n".join([
        "## Sobre o arquivo .env",
        "",
        "O `.env` gerado contém senhas padrão de desenvolvimento (ex.: `dp_password`, `minioadmin123`, "
        "`admin`/`admin`). **Troque essas senhas antes de expor qualquer serviço fora da sua máquina.** "
        "Nenhum serviço aqui está configurado para uso em produção.",
    ])
