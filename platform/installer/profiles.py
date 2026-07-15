"""Predefined installation profiles.

Each profile lists user-selectable, fully-implemented (status="full") service
ids only. Auto-added infrastructure (postgres, minio, iceberg_rest, ...) is
still resolved normally by dependency_resolver.resolve() on top of these.
"""

from dataclasses import dataclass
from typing import Dict, Set

from . import catalog


@dataclass(frozen=True)
class Profile:
    name: str
    description: str
    service_ids: Set[str]


def _full_selectable_ids() -> Set[str]:
    return {
        sid for sid, svc in catalog.get_selectable_catalog().items()
        if svc.status == "full"
    }


PROFILES: Dict[str, Profile] = {
    "minimal": Profile(
        name="Minimal",
        description="Apenas o essencial para explorar dados localmente: Jupyter + stack Python + DuckDB/SQLite.",
        service_ids={"jupyter", "python", "duckdb", "sqlite"},
    ),
    "lakehouse": Profile(
        name="Lakehouse",
        description=(
            "MinIO + Iceberg/Delta Lake + Spark + catálogo REST. "
            "(Hudi ainda não é suportado nesta versão — ver catálogo com status stub.)"
        ),
        service_ids={"spark", "iceberg", "delta-lake", "jupyter"},
    ),
    "streaming": Profile(
        name="Streaming",
        description=(
            "Kafka como backbone de streaming. "
            "(Flink, NiFi e Airbyte ainda não são suportados nesta versão — ver catálogo com status stub.)"
        ),
        service_ids={"kafka"},
    ),
    "bi": Profile(
        name="BI",
        description="Superset + Metabase + Grafana, com PostgreSQL adicionado automaticamente.",
        service_ids={"superset", "metabase", "grafana"},
    ),
    "ml": Profile(
        name="ML",
        description="MLflow + Jupyter + stack Python + TensorFlow/PyTorch/Scikit-Learn.",
        service_ids={"mlflow", "jupyter", "python", "tensorflow", "pytorch", "scikit-learn"},
    ),
    "completo": Profile(
        name="Completo",
        description="Todos os serviços com suporte completo (status 'full') no catálogo atual.",
        service_ids=_full_selectable_ids(),
    ),
}
