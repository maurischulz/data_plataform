"""Generates post-install shell scripts for the resolved service selection.

Only scripts relevant to what's actually in the final selection are emitted
(e.g. no kafka_topics.sh if Kafka wasn't chosen). Placeholders in the .tmpl
files use a plain __TOKEN__ convention rather than string.Template, since the
scripts themselves contain bash `${VAR:-default}` syntax that would collide
with Python's Template placeholder syntax.
"""

from pathlib import Path
from typing import Dict, List

from .catalog import ServiceDef
from .dependency_resolver import ResolutionResult
from .paths import POSTINSTALL_TEMPLATES_DIR

DEFAULT_KAFKA_TOPICS: tuple = ("data-platform-demo",)
DB_BACKED_SERVICES: tuple = ("superset", "mlflow", "airflow", "metabase")


def generate(resolution: ResolutionResult, catalog: Dict[str, ServiceDef], output_dir: Path) -> List[str]:
    """Writes scripts to <output_dir>/postinstall/ plus an orchestrator
    <output_dir>/postinstall.sh. Returns paths (relative to output_dir) of
    every file generated, in run order, for use in the summary/docs."""
    final = resolution.final_ids
    scripts_dir = output_dir / "postinstall"
    scripts_dir.mkdir(parents=True, exist_ok=True)

    per_service: List[str] = []

    if "minio" in final:
        buckets = set()
        if "iceberg" in final:
            buckets.add("iceberg-warehouse")
        if "mlflow" in final:
            buckets.add("mlflow")
        if buckets:
            _render(scripts_dir, "minio_buckets.sh", {"__BUCKETS__": " ".join(sorted(buckets))})
            per_service.append("postinstall/minio_buckets.sh")

    if "kafka" in final:
        _render(scripts_dir, "kafka_topics.sh", {"__TOPICS__": " ".join(DEFAULT_KAFKA_TOPICS)})
        per_service.append("postinstall/kafka_topics.sh")

    if "postgres" in final:
        db_names = sorted(sid for sid in DB_BACKED_SERVICES if sid in final)
        if db_names:
            _render(scripts_dir, "create_dbs.sh", {"__DB_NAMES__": " ".join(db_names)})
            per_service.append("postinstall/create_dbs.sh")

    if "iceberg" in final:
        _render(scripts_dir, "iceberg_register.sh", {})
        per_service.append("postinstall/iceberg_register.sh")

    _render_orchestrator(output_dir, per_service)
    return per_service + ["postinstall.sh"]


def _render(scripts_dir: Path, script_name: str, replacements: Dict[str, str]) -> None:
    template_path = POSTINSTALL_TEMPLATES_DIR / f"{script_name}.tmpl"
    content = template_path.read_text(encoding="utf-8")
    for placeholder, value in replacements.items():
        content = content.replace(placeholder, value)
    out_path = scripts_dir / script_name
    out_path.write_text(content, encoding="utf-8", newline="\n")
    _make_executable(out_path)


def _render_orchestrator(output_dir: Path, per_service_scripts: List[str]) -> None:
    lines = [
        "#!/usr/bin/env bash",
        "# Gerado automaticamente pelo instalador da plataforma de dados.",
        "set -euo pipefail",
        'cd "$(dirname "$0")"',
        "",
        "echo 'Aguardando os containers ficarem saudaveis (docker compose up -d deve ter sido executado antes)...'",
        "sleep 5",
        "",
    ]
    for rel in per_service_scripts:
        lines.append(f'echo "--- Executando {rel} ---"')
        lines.append(f'bash "{rel}"')
        lines.append("")
    lines.append("echo 'Pos-instalacao concluida.'")

    out_path = output_dir / "postinstall.sh"
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    _make_executable(out_path)


def _make_executable(path: Path) -> None:
    try:
        mode = path.stat().st_mode
        path.chmod(mode | 0o111)
    except OSError:
        pass
