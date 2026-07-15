"""Service catalog for the data platform installer.

Adding a new service is meant to be a small, localized diff: define one
``ServiceDef`` entry in ``CATALOG`` below. Nothing else needs to change for
a service with no cross-service dependencies; services that other services
can depend on just need to be referenced by id in a ``Requirement``.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Optional, Tuple


class Category(str, Enum):
    INGESTION = "Ingestão e Streaming"
    PROCESSING = "Processamento e Transformação"
    LAKEHOUSE = "Lakehouse / Formatos de Tabela"
    ORCHESTRATION = "Orquestração"
    QUALITY = "Qualidade e Observabilidade"
    BI = "BI e Visualização"
    SQL = "Exploração e SQL"
    STATS = "Análise Estatística e Modelagem"
    ML = "Machine Learning"
    INFRA = "Infraestrutura de Suporte"


# Category display order for the interactive wizard. INFRA is deliberately
# excluded: those services (object storage, catalogs, databases used purely
# as plumbing) are only ever pulled in automatically, never offered directly.
CATEGORY_ORDER: Tuple[Category, ...] = (
    Category.INGESTION,
    Category.PROCESSING,
    Category.LAKEHOUSE,
    Category.ORCHESTRATION,
    Category.QUALITY,
    Category.BI,
    Category.SQL,
    Category.STATS,
    Category.ML,
)


@dataclass(frozen=True)
class PortMapping:
    host: int
    container: int


@dataclass(frozen=True)
class VolumeMount:
    name: str
    container_path: str


@dataclass(frozen=True)
class HealthCheck:
    test: Tuple[str, ...]
    interval: str = "10s"
    timeout: str = "5s"
    retries: int = 5
    start_period: str = "10s"


@dataclass(frozen=True)
class Requirement:
    """A semantic dependency resolved by dependency_resolver.resolve().

    `any_of` are ids that satisfy the requirement if any is already in the
    user's final selection. If none are present, `default` is auto-added.
    """

    any_of: Tuple[str, ...]
    default: str
    reason: str


# Env var keys where multiple contributions should be merged (comma-joined,
# de-duplicated) instead of the last contribution silently overwriting the
# others. Used by compose_builder when applying env_contributions.
LIST_MERGE_ENV_KEYS: Tuple[str, ...] = ("SPARK_SUBMIT_PACKAGES",)


@dataclass(frozen=True)
class ServiceDef:
    id: str
    name: str
    category: Category
    description: str = ""
    status: str = "full"  # "full" (implemented) or "stub" (catalogued, not yet generated)
    user_selectable: bool = True  # False = plumbing-only, never shown in the wizard menu
    virtual: bool = False  # True = no own container (library or config-only entry)

    # Concrete container fields (ignored when virtual=True)
    image: str = ""
    container_name: str = ""
    ports: Tuple[PortMapping, ...] = ()
    environment: Dict[str, str] = field(default_factory=dict)
    volumes: Tuple[VolumeMount, ...] = ()
    healthcheck: Optional[HealthCheck] = None
    depends_on: Tuple[str, ...] = ()
    command: Optional[Tuple[str, ...]] = None
    compose_profiles: Tuple[str, ...] = ()  # docker-compose `profiles:` key
    # "unless-stopped" so services whose first boot fails (e.g. a DB-backed
    # app starting before postinstall.sh creates its database) keep retrying
    # instead of sitting Exited until someone notices. Set to "" to opt out
    # (e.g. dbt, which is meant to exit after `docker compose run`).
    restart: str = "unless-stopped"

    # Virtual/library fields
    pip_packages: Tuple[str, ...] = ()  # injected into the Jupyter service, if selected

    # Cross-service wiring: target_service_id -> {env_key: value}, merged
    # onto the target's environment at compose-build time.
    env_contributions: Dict[str, Dict[str, str]] = field(default_factory=dict)

    requires: Tuple[Requirement, ...] = ()

    default_credentials: Optional[Dict[str, str]] = None
    access_url: Optional[str] = None
    notes: str = ""
    how_to_connect: str = ""  # markdown snippet: concrete first steps to use/connect to this service


CATALOG: Dict[str, ServiceDef] = {}


def _add(service: ServiceDef) -> None:
    CATALOG[service.id] = service


# ---------------------------------------------------------------------------
# Infraestrutura de suporte (plumbing, never chosen directly — only auto-added)
# ---------------------------------------------------------------------------

_add(ServiceDef(
    id="postgres", name="PostgreSQL", category=Category.SQL,
    description="Banco relacional usado como metastore/backend para outros serviços e para exploração SQL.",
    user_selectable=True,
    image="postgres:16-alpine", container_name="dp-postgres",
    ports=(PortMapping(5432, 5432),),
    environment={
        "POSTGRES_USER": "${POSTGRES_USER:-dp_admin}",
        "POSTGRES_PASSWORD": "${POSTGRES_PASSWORD:-dp_password}",
        "POSTGRES_DB": "${POSTGRES_DB:-data_platform}",
    },
    volumes=(VolumeMount("postgres_data", "/var/lib/postgresql/data"),),
    healthcheck=HealthCheck(test=("CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-dp_admin}")),
    default_credentials={"user": "dp_admin", "password": "dp_password", "db": "data_platform"},
    notes="Bancos adicionais (superset, mlflow, airflow, metabase) são criados pelo script pos-instalação create_dbs.sh.",
    how_to_connect=(
        "De fora do Docker (seu host): `psql -h localhost -p 5432 -U dp_admin -d data_platform` "
        "(senha em .env, POSTGRES_PASSWORD).\n"
        "De dentro de outro container na rede `data_platform`: host `postgres`, porta `5432`.\n"
        "Terminal direto no container: `docker exec -it dp-postgres psql -U dp_admin -d data_platform`."
    ),
))

_add(ServiceDef(
    id="mysql", name="MySQL / MariaDB", category=Category.SQL,
    description="Alternativa relacional ao PostgreSQL para metastore/backend e exploração SQL.",
    image="mariadb:11", container_name="dp-mysql",
    ports=(PortMapping(3306, 3306),),
    environment={
        "MARIADB_ROOT_PASSWORD": "${MYSQL_ROOT_PASSWORD:-dp_root_password}",
        "MARIADB_USER": "${MYSQL_USER:-dp_admin}",
        "MARIADB_PASSWORD": "${MYSQL_PASSWORD:-dp_password}",
        "MARIADB_DATABASE": "${MYSQL_DATABASE:-data_platform}",
    },
    volumes=(VolumeMount("mysql_data", "/var/lib/mysql"),),
    healthcheck=HealthCheck(test=("CMD", "healthcheck.sh", "--connect", "--innodb_initialized")),
    default_credentials={"user": "dp_admin", "password": "dp_password", "db": "data_platform"},
    how_to_connect=(
        "De fora do Docker: `mysql -h 127.0.0.1 -P 3306 -u dp_admin -p data_platform` "
        "(senha em .env, MYSQL_PASSWORD).\n"
        "De dentro da rede `data_platform`: host `mysql`, porta `3306`.\n"
        "Terminal direto no container: `docker exec -it dp-mysql mysql -u dp_admin -p data_platform`."
    ),
))

_add(ServiceDef(
    id="minio", name="MinIO", category=Category.INFRA, user_selectable=False,
    description="Armazenamento de objetos S3-compatível usado por Lakehouse e MLflow.",
    image="minio/minio:RELEASE.2024-07-16T23-46-41Z", container_name="dp-minio",
    ports=(PortMapping(9000, 9000), PortMapping(9001, 9001)),
    environment={
        "MINIO_ROOT_USER": "${MINIO_ROOT_USER:-minioadmin}",
        "MINIO_ROOT_PASSWORD": "${MINIO_ROOT_PASSWORD:-minioadmin123}",
    },
    volumes=(VolumeMount("minio_data", "/data"),),
    command=("server", "/data", "--console-address", ":9001"),
    healthcheck=HealthCheck(test=("CMD", "curl", "-f", "http://localhost:9000/minio/health/live")),
    default_credentials={"user": "minioadmin", "password": "minioadmin123"},
    access_url="http://localhost:9001",
    notes="Buckets sao criados pelo script pos-instalação minio_buckets.sh.",
    how_to_connect=(
        "Console web: http://localhost:9001 (usuário/senha em .env, MINIO_ROOT_USER/MINIO_ROOT_PASSWORD).\n"
        "API S3 (para clientes boto3/s3fs/spark): endpoint `http://localhost:9000` fora do Docker, "
        "ou `http://minio:9000` de dentro da rede `data_platform`.\n"
        "CLI `mc`: `docker run --rm -it --network data_platform "
        "-e MC_HOST_dp=http://minioadmin:minioadmin123@minio:9000 minio/mc sh` e depois `mc ls dp/`."
    ),
))

_add(ServiceDef(
    id="iceberg_rest", name="Iceberg REST Catalog", category=Category.INFRA, user_selectable=False,
    description="Catálogo REST leve para metadados de tabelas Iceberg (alternativa ao Hive Metastore).",
    image="tabulario/iceberg-rest:0.10.0", container_name="dp-iceberg-rest",
    ports=(PortMapping(8181, 8181),),
    environment={
        "CATALOG_WAREHOUSE": "s3://iceberg-warehouse/",
        "CATALOG_IO__IMPL": "org.apache.iceberg.aws.s3.S3FileIO",
        "CATALOG_S3_ENDPOINT": "http://minio:9000",
        "AWS_ACCESS_KEY_ID": "${MINIO_ROOT_USER:-minioadmin}",
        "AWS_SECRET_ACCESS_KEY": "${MINIO_ROOT_PASSWORD:-minioadmin123}",
        "AWS_REGION": "us-east-1",
    },
    depends_on=("minio",),
    requires=(Requirement(any_of=("minio",), default="minio",
                           reason="o catálogo REST do Iceberg grava dados no bucket iceberg-warehouse via S3"),),
    healthcheck=HealthCheck(test=("CMD", "curl", "-f", "http://localhost:8181/v1/config")),
    how_to_connect=(
        "Usado internamente pelo Spark ao ler/escrever tabelas Iceberg (veja o serviço Iceberg). "
        "Endpoint REST cru, se precisar depurar: `curl http://localhost:8181/v1/config`."
    ),
))

# ---------------------------------------------------------------------------
# Ingestão e Streaming
# ---------------------------------------------------------------------------

_add(ServiceDef(
    id="kafka", name="Apache Kafka", category=Category.INGESTION,
    description="Plataforma de streaming distribuída (modo KRaft, sem necessidade de ZooKeeper).",
    image="apache/kafka:3.7.0", container_name="dp-kafka",
    ports=(PortMapping(9092, 9092),),
    environment={
        "KAFKA_NODE_ID": "1",
        "KAFKA_PROCESS_ROLES": "broker,controller",
        # Two listeners are required for Kafka-in-Docker: containers on the
        # data_platform network must be told to reconnect to "kafka:29092",
        # while clients on the host (e.g. localhost:9092) must be told to
        # reconnect to "localhost:9092" — a single shared advertised address
        # cannot satisfy both audiences.
        "KAFKA_LISTENERS": "INTERNAL://:29092,EXTERNAL://:9092,CONTROLLER://:9093",
        "KAFKA_ADVERTISED_LISTENERS": "INTERNAL://kafka:29092,EXTERNAL://localhost:9092",
        "KAFKA_LISTENER_SECURITY_PROTOCOL_MAP": "CONTROLLER:PLAINTEXT,INTERNAL:PLAINTEXT,EXTERNAL:PLAINTEXT",
        "KAFKA_INTER_BROKER_LISTENER_NAME": "INTERNAL",
        "KAFKA_CONTROLLER_LISTENER_NAMES": "CONTROLLER",
        "KAFKA_CONTROLLER_QUORUM_VOTERS": "1@kafka:9093",
        "KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR": "1",
    },
    volumes=(VolumeMount("kafka_data", "/var/lib/kafka/data"),),
    healthcheck=HealthCheck(
        test=("CMD-SHELL", "/opt/kafka/bin/kafka-broker-api-versions.sh --bootstrap-server localhost:9092"),
        start_period="30s",
    ),
    notes="Tópicos padrão são criados pelo script pos-instalação kafka_topics.sh.",
    how_to_connect=(
        "De fora do Docker (seu host): bootstrap server `localhost:9092`.\n"
        "De dentro de outro container na rede `data_platform` (ex.: Spark, Jupyter): bootstrap server `kafka:29092`.\n"
        "Listar tópicos: `docker exec dp-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --list`.\n"
        "Produzir uma mensagem de teste: "
        "`docker exec -it dp-kafka /opt/kafka/bin/kafka-console-producer.sh --bootstrap-server localhost:9092 --topic data-platform-demo`.\n"
        "Consumir: "
        "`docker exec -it dp-kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic data-platform-demo --from-beginning`."
    ),
))

for _stub_id, _stub_name, _stub_notes in (
    ("flink", "Apache Flink", "Engine de streaming/batch. Suporte planejado."),
    ("nifi", "Apache NiFi", "Ferramenta visual de ingestão. Suporte planejado."),
    ("airbyte", "Airbyte (Community Edition)", "Conectores de ingestão gerenciados. Suporte planejado."),
):
    _add(ServiceDef(id=_stub_id, name=_stub_name, category=Category.INGESTION,
                     status="stub", notes=_stub_notes))

# ---------------------------------------------------------------------------
# Processamento e Transformação
# ---------------------------------------------------------------------------

_add(ServiceDef(
    id="spark", name="Apache Spark", category=Category.PROCESSING,
    description="Motor de processamento distribuído (standalone master, modo dev/local).",
    image="bitnami/spark:3.5", container_name="dp-spark",
    ports=(PortMapping(8080, 8080), PortMapping(7077, 7077)),
    environment={
        "SPARK_MODE": "master",
        "SPARK_RPC_AUTHENTICATION_ENABLED": "no",
        "SPARK_RPC_ENCRYPTION_ENABLED": "no",
        "SPARK_SSL_ENABLED": "no",
    },
    healthcheck=HealthCheck(test=("CMD", "curl", "-f", "http://localhost:8080")),
    access_url="http://localhost:8080",
    notes="Master standalone; use spark://spark:7077 como master URL a partir do Jupyter ou de jobs enviados.",
    how_to_connect=(
        "Web UI do master: http://localhost:8080 (mostra workers e jobs em execução).\n"
        "A partir de um notebook no Jupyter (mesma rede `data_platform`):\n"
        "```python\n"
        "from pyspark.sql import SparkSession\n"
        "spark = SparkSession.builder.master(\"spark://spark:7077\").appName(\"demo\").getOrCreate()\n"
        "```\n"
        "Este serviço sobe apenas o master; não há worker por padrão, então jobs rodam com paralelismo mínimo."
    ),
))

_add(ServiceDef(
    id="dbt", name="dbt Core", category=Category.PROCESSING,
    description="Ferramenta de transformação SQL (executada sob demanda, não como daemon).",
    image="ghcr.io/dbt-labs/dbt-postgres:1.8.latest", container_name="dp-dbt",
    command=("sleep", "infinity"),
    compose_profiles=("tools",),
    depends_on=("postgres",),
    requires=(Requirement(any_of=("postgres",), default="postgres",
                           reason="dbt precisa de um banco relacional como warehouse de destino"),),
    notes=("Não sobe com 'docker compose up -d' (profile 'tools'). Use: "
           "docker compose run --rm dbt bash, ou docker compose --profile tools up -d dbt "
           "e depois docker compose exec dbt dbt run."),
    how_to_connect=(
        "1. Coloque seu projeto dbt em uma pasta e monte-a no serviço (edite o volume em docker-compose.yml), "
        "ou copie os arquivos para dentro do container.\n"
        "2. Suba o container sob demanda: `docker compose run --rm dbt bash`.\n"
        "3. Dentro do container, configure `~/.dbt/profiles.yml` apontando para "
        "host `postgres`, porta `5432`, usuário/senha do .env, banco `data_platform`.\n"
        "4. Rode `dbt debug`, depois `dbt run`."
    ),
))

_add(ServiceDef(
    id="python", name="Python (stack de dados)", category=Category.PROCESSING,
    description="Pandas, NumPy, SciPy, Matplotlib — instalados no ambiente Jupyter.",
    virtual=True,
    pip_packages=("pandas", "numpy", "scipy", "matplotlib"),
    requires=(Requirement(any_of=("jupyter",), default="jupyter",
                           reason="pacotes Python precisam de um ambiente Jupyter para serem usados"),),
    how_to_connect=(
        "Dentro de um notebook do Jupyter: `import pandas as pd`, `import numpy as np`, etc. — já instalados."
    ),
))

_add(ServiceDef(id="asterisk", name="Asterisk", category=Category.PROCESSING, status="stub",
                 notes=("PBX de telefonia, fora do escopo típico de engenharia de dados. "
                        "Mantido apenas como item catalogado por ter sido listado nos requisitos; "
                        "sem suporte planejado por ora.")))

_add(ServiceDef(id="beam", name="Apache Beam", category=Category.PROCESSING, status="stub",
                 notes="Modelo unificado batch/streaming. Suporte planejado."))

# ---------------------------------------------------------------------------
# Lakehouse / Formatos de Tabela
# ---------------------------------------------------------------------------

_add(ServiceDef(
    id="iceberg", name="Apache Iceberg", category=Category.LAKEHOUSE,
    description="Formato de tabela para lakehouse. Configura Spark para usar o catálogo REST + MinIO.",
    virtual=True,
    requires=(
        Requirement(any_of=("spark", "flink"), default="spark",
                    reason="Iceberg precisa de um motor de computação (Spark ou Flink)"),
        Requirement(any_of=("minio",), default="minio",
                    reason="Iceberg precisa de armazenamento de objetos S3-compatível"),
        Requirement(any_of=("iceberg_rest",), default="iceberg_rest",
                    reason="Iceberg precisa de um catálogo para metadados de tabelas"),
    ),
    env_contributions={
        "spark": {
            "SPARK_SUBMIT_PACKAGES": "org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.5.2",
            "SPARK_SQL_EXTENSIONS": "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions",
            "SPARK_CATALOG_URI": "http://iceberg-rest:8181",
        },
    },
    notes="Tabelas de exemplo são registradas pelo script pos-instalação iceberg_register.sh.",
    how_to_connect=(
        "O `postinstall.sh` já registra uma tabela de exemplo (`dp.demo.sample_table`) via "
        "`postinstall/iceberg_register.sh` — rode-o depois do `docker compose up -d`.\n"
        "Para consultar via Spark SQL (dentro do container): "
        "`docker exec -it dp-spark spark-sql --packages org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.5.2 "
        "--conf spark.sql.catalog.dp=org.apache.iceberg.spark.SparkCatalog "
        "--conf spark.sql.catalog.dp.catalog-impl=org.apache.iceberg.rest.RESTCatalog "
        "--conf spark.sql.catalog.dp.uri=http://iceberg-rest:8181 "
        "-e \"SELECT * FROM dp.demo.sample_table\"` "
        "(veja o script gerado para a lista completa de flags)."
    ),
))

_add(ServiceDef(
    id="delta-lake", name="Delta Lake (OSS)", category=Category.LAKEHOUSE,
    description="Formato de tabela ACID sobre Parquet. Configura Spark com o pacote delta-spark.",
    virtual=True,
    requires=(Requirement(any_of=("spark",), default="spark",
                           reason="Delta Lake precisa do Spark para ler/escrever tabelas Delta"),),
    env_contributions={
        "spark": {"SPARK_SUBMIT_PACKAGES": "io.delta:delta-spark_2.12:3.2.0"},
    },
    how_to_connect=(
        "Via PySpark (Jupyter ou spark-submit), usando o pacote já configurado no Spark: "
        "`docker exec -it dp-spark pyspark --packages io.delta:delta-spark_2.12:3.2.0` e então "
        "`df.write.format(\"delta\").save(\"/caminho/tabela\")`."
    ),
))

_add(ServiceDef(id="hudi", name="Apache Hudi", category=Category.LAKEHOUSE, status="stub",
                 notes="Formato de tabela com upserts incrementais. Suporte planejado (empacotamento de jars)."))

# ---------------------------------------------------------------------------
# Orquestração
# ---------------------------------------------------------------------------

_add(ServiceDef(
    id="airflow", name="Apache Airflow", category=Category.ORCHESTRATION,
    description="Orquestrador de pipelines (modo standalone: webserver + scheduler + triggerer em um processo).",
    image="apache/airflow:2.9.3", container_name="dp-airflow",
    ports=(PortMapping(8081, 8080),),
    environment={
        "AIRFLOW__DATABASE__SQL_ALCHEMY_CONN": (
            "postgresql+psycopg2://${POSTGRES_USER:-dp_admin}:${POSTGRES_PASSWORD:-dp_password}"
            "@postgres:5432/airflow"
        ),
        "AIRFLOW__CORE__EXECUTOR": "LocalExecutor",
        "_AIRFLOW_WWW_USER_USERNAME": "${AIRFLOW_ADMIN_USER:-admin}",
        "_AIRFLOW_WWW_USER_PASSWORD": "${AIRFLOW_ADMIN_PASSWORD:-admin}",
    },
    volumes=(VolumeMount("airflow_dags", "/opt/airflow/dags"), VolumeMount("airflow_logs", "/opt/airflow/logs")),
    command=("standalone",),
    depends_on=("postgres",),
    requires=(Requirement(any_of=("postgres",), default="postgres",
                           reason="Airflow precisa de um banco relacional para o metastore de DAGs/runs"),),
    healthcheck=HealthCheck(test=("CMD", "curl", "-f", "http://localhost:8080/health"), start_period="60s"),
    default_credentials={"user": "admin", "password": "admin"},
    access_url="http://localhost:8081",
    how_to_connect=(
        "Acesse http://localhost:8081 e logue com admin/admin (ou o que você definiu em .env).\n"
        "Suas DAGs ficam no volume `airflow_dags`; copie seus arquivos `.py` para dentro dele com "
        "`docker cp minha_dag.py dp-airflow:/opt/airflow/dags/` (elas aparecem na UI em alguns segundos).\n"
        "Ele demora ~30-60s para ficar healthy na primeira subida (inicializa o metastore no Postgres)."
    ),
))

for _stub_id, _stub_name in (
    ("prefect", "Prefect"), ("dagster", "Dagster"), ("apache-hop", "Apache Hop"),
):
    _add(ServiceDef(id=_stub_id, name=_stub_name, category=Category.ORCHESTRATION,
                     status="stub", notes="Suporte planejado."))

# ---------------------------------------------------------------------------
# Qualidade e Observabilidade
# ---------------------------------------------------------------------------

_add(ServiceDef(
    id="great-expectations", name="Great Expectations", category=Category.QUALITY,
    description="Validação declarativa de qualidade de dados, instalada no ambiente Jupyter.",
    virtual=True, pip_packages=("great_expectations",),
    requires=(Requirement(any_of=("jupyter",), default="jupyter",
                           reason="Great Expectations é usado interativamente a partir do Jupyter"),),
    how_to_connect=(
        "Dentro de um notebook do Jupyter: `import great_expectations as gx` e siga o "
        "quickstart (`gx.get_context()`)."
    ),
))

_add(ServiceDef(
    id="soda-core", name="Soda Core", category=Category.QUALITY,
    description="Testes de qualidade de dados via YAML, instalado no ambiente Jupyter.",
    virtual=True, pip_packages=("soda-core-postgres",),
    requires=(Requirement(any_of=("jupyter",), default="jupyter",
                           reason="Soda Core é usado interativamente a partir do Jupyter"),),
    how_to_connect=(
        "Dentro de um notebook do Jupyter, crie um `configuration.yml` apontando para "
        "host `postgres`, porta `5432`, e rode os checks com a CLI `soda scan` ou a API Python."
    ),
))

# ---------------------------------------------------------------------------
# BI e Visualização
# ---------------------------------------------------------------------------

_add(ServiceDef(
    id="superset", name="Apache Superset", category=Category.BI,
    description="Plataforma de BI e dashboards.",
    image="apache/superset:3.1.0", container_name="dp-superset",
    ports=(PortMapping(8088, 8088),),
    environment={
        "SUPERSET_SECRET_KEY": "${SUPERSET_SECRET_KEY:-change_this_superset_secret_key}",
        "DATABASE_DIALECT": "postgresql",
        "DATABASE_HOST": "postgres",
        "DATABASE_DB": "superset",
        "DATABASE_USER": "${POSTGRES_USER:-dp_admin}",
        "DATABASE_PASSWORD": "${POSTGRES_PASSWORD:-dp_password}",
    },
    volumes=(VolumeMount("superset_home", "/app/superset_home"),),
    healthcheck=HealthCheck(test=("CMD-SHELL", "curl -f http://localhost:8088/health || exit 1")),
    depends_on=("postgres",),
    requires=(Requirement(any_of=("postgres",), default="postgres",
                           reason="Superset guarda dashboards e metadados em um banco relacional"),),
    default_credentials={"user": "admin", "password": "admin"},
    access_url="http://localhost:8088",
    notes="Banco 'superset' é criado pelo script pos-instalação create_dbs.sh.",
    how_to_connect=(
        "Acesse http://localhost:8088 e logue com admin/admin.\n"
        "Para conectar um banco (ex.: o próprio Postgres da plataforma) em "
        "Settings → Database Connections → + Database, use a SQLAlchemy URI: "
        "`postgresql://dp_admin:dp_password@postgres:5432/data_platform` "
        "(troque usuário/senha se você mudou o .env)."
    ),
))

_add(ServiceDef(
    id="metabase", name="Metabase", category=Category.BI,
    description="Plataforma de BI self-service.",
    image="metabase/metabase:v0.50.8", container_name="dp-metabase",
    ports=(PortMapping(3001, 3000),),
    environment={
        "MB_DB_TYPE": "postgres",
        "MB_DB_DBNAME": "metabase",
        "MB_DB_HOST": "postgres",
        "MB_DB_PORT": "5432",
        "MB_DB_USER": "${POSTGRES_USER:-dp_admin}",
        "MB_DB_PASS": "${POSTGRES_PASSWORD:-dp_password}",
    },
    healthcheck=HealthCheck(test=("CMD", "curl", "-f", "http://localhost:3000/api/health"), start_period="60s"),
    depends_on=("postgres",),
    requires=(Requirement(any_of=("postgres",), default="postgres",
                           reason="Metabase guarda dashboards e metadados em um banco relacional"),),
    access_url="http://localhost:3001",
    notes="Banco 'metabase' é criado pelo script pos-instalação create_dbs.sh.",
    how_to_connect=(
        "Acesse http://localhost:3001 — na primeira vez ele abre um assistente de configuração "
        "(criar usuário admin, idioma, etc.), não usa admin/admin como as outras ferramentas.\n"
        "Para conectar um banco de dados como fonte de dashboards, use host `postgres`, porta `5432`, "
        "usuário/senha do .env."
    ),
))

_add(ServiceDef(
    id="grafana", name="Grafana", category=Category.BI,
    description="Dashboards e observabilidade de métricas/logs.",
    image="grafana/grafana:11.1.0", container_name="dp-grafana",
    ports=(PortMapping(3000, 3000),),
    environment={
        "GF_SECURITY_ADMIN_USER": "${GRAFANA_ADMIN_USER:-admin}",
        "GF_SECURITY_ADMIN_PASSWORD": "${GRAFANA_ADMIN_PASSWORD:-admin}",
    },
    volumes=(VolumeMount("grafana_data", "/var/lib/grafana"),),
    healthcheck=HealthCheck(test=("CMD-SHELL", "curl -f http://localhost:3000/api/health || exit 1")),
    default_credentials={"user": "admin", "password": "admin"},
    access_url="http://localhost:3000",
    how_to_connect=(
        "Acesse http://localhost:3000 e logue com admin/admin (ele pede pra trocar a senha no primeiro login).\n"
        "Para adicionar uma fonte de dados: Connections → Data sources → escolha o tipo "
        "(ex.: PostgreSQL) e use host `postgres:5432`."
    ),
))

_add(ServiceDef(id="lightdash", name="Lightdash", category=Category.BI, status="stub",
                 notes="BI como código sobre dbt. Suporte planejado."))

# ---------------------------------------------------------------------------
# Exploração e SQL
# ---------------------------------------------------------------------------

_add(ServiceDef(
    id="duckdb", name="DuckDB", category=Category.SQL,
    description="Banco analítico embarcado (in-process), instalado no ambiente Jupyter.",
    virtual=True, pip_packages=("duckdb",),
    requires=(Requirement(any_of=("jupyter",), default="jupyter",
                           reason="DuckDB é usado como biblioteca dentro do Jupyter"),),
    how_to_connect=(
        "Dentro de um notebook do Jupyter: `import duckdb; duckdb.sql(\"SELECT 1\")`. "
        "Não precisa de servidor — roda no próprio processo do notebook."
    ),
))

_add(ServiceDef(
    id="sqlite", name="SQLite", category=Category.SQL,
    description="Banco embarcado baseado em arquivo (já incluído na biblioteca padrão do Python).",
    virtual=True,
    notes="Nenhuma instalação necessária: módulo sqlite3 já vem com o Python usado no Jupyter.",
    how_to_connect=(
        "Dentro de um notebook do Jupyter: `import sqlite3; conn = sqlite3.connect(\"arquivo.db\")`."
    ),
))

_add(ServiceDef(
    id="polars", name="Polars", category=Category.SQL,
    description="DataFrames de alta performance (Rust), instalado no ambiente Jupyter.",
    virtual=True, pip_packages=("polars",),
    requires=(Requirement(any_of=("jupyter",), default="jupyter",
                           reason="Polars é usado como biblioteca dentro do Jupyter"),),
    how_to_connect=(
        "Dentro de um notebook do Jupyter: `import polars as pl; pl.read_csv(\"arquivo.csv\")`."
    ),
))

# ---------------------------------------------------------------------------
# Análise Estatística e Modelagem
# ---------------------------------------------------------------------------

_add(ServiceDef(
    id="jupyter", name="Jupyter Notebook / JupyterLab", category=Category.STATS,
    description="Ambiente interativo de notebooks com PySpark.",
    image="jupyter/pyspark-notebook:latest", container_name="dp-jupyter",
    ports=(PortMapping(8889, 8888),),
    environment={"JUPYTER_ENABLE_LAB": "yes"},
    volumes=(VolumeMount("jupyter_work", "/home/jovyan/work"),),
    healthcheck=HealthCheck(test=("CMD-SHELL", "curl -f http://localhost:8888 || exit 1"), start_period="30s"),
    access_url="http://localhost:8889",
    notes=("Sem autenticação (token vazio) — ambiente de desenvolvimento local apenas. "
           "Pacotes Python extras selecionados (Polars, DuckDB, Scikit-Learn, ...) são instalados "
           "automaticamente na subida do container."),
    how_to_connect=(
        "Abra http://localhost:8889 no navegador — sem senha/token.\n"
        "Seus arquivos ficam em `~/work` dentro do container, que é o volume persistente `jupyter_work`.\n"
        "Se você selecionou pacotes extras (Polars, DuckDB, Scikit-Learn, TensorFlow, PyTorch, "
        "Great Expectations, Soda Core), eles já estão instalados — é só dar `import`.\n"
        "Para falar com outros serviços da stack, use o hostname do serviço (não `localhost`): "
        "`postgres`, `spark`, `minio`, `kafka`, etc."
    ),
))

_add(ServiceDef(id="r", name="R", category=Category.STATS, status="stub",
                 notes="Suporte planejado (imagem jupyter/r-notebook ou kernel R adicional)."))

# ---------------------------------------------------------------------------
# Machine Learning
# ---------------------------------------------------------------------------

_add(ServiceDef(
    id="scikit-learn", name="Scikit-Learn", category=Category.ML,
    description="Algoritmos clássicos de ML, instalado no ambiente Jupyter.",
    virtual=True, pip_packages=("scikit-learn",),
    requires=(Requirement(any_of=("jupyter",), default="jupyter",
                           reason="Scikit-Learn é usado como biblioteca dentro do Jupyter"),),
    how_to_connect=("Dentro de um notebook do Jupyter: `from sklearn... import ...`."),
))

_add(ServiceDef(
    id="tensorflow", name="TensorFlow", category=Category.ML,
    description="Framework de deep learning, instalado no ambiente Jupyter.",
    virtual=True, pip_packages=("tensorflow",),
    requires=(Requirement(any_of=("jupyter",), default="jupyter",
                           reason="TensorFlow é usado como biblioteca dentro do Jupyter"),),
    how_to_connect=(
        "Dentro de um notebook do Jupyter: `import tensorflow as tf`. "
        "Sem GPU configurada por padrão — roda em CPU."
    ),
))

_add(ServiceDef(
    id="pytorch", name="PyTorch", category=Category.ML,
    description="Framework de deep learning, instalado no ambiente Jupyter.",
    virtual=True, pip_packages=("torch",),
    requires=(Requirement(any_of=("jupyter",), default="jupyter",
                           reason="PyTorch é usado como biblioteca dentro do Jupyter"),),
    how_to_connect=(
        "Dentro de um notebook do Jupyter: `import torch`. Sem GPU configurada por padrão — roda em CPU."
    ),
))

_add(ServiceDef(
    id="mlflow", name="MLflow", category=Category.ML,
    description="Tracking de experimentos, registro de modelos e artifacts de ML.",
    image="ghcr.io/mlflow/mlflow:v2.14.1", container_name="dp-mlflow",
    ports=(PortMapping(5000, 5000),),
    environment={
        "MLFLOW_S3_ENDPOINT_URL": "http://minio:9000",
        "AWS_ACCESS_KEY_ID": "${MINIO_ROOT_USER:-minioadmin}",
        "AWS_SECRET_ACCESS_KEY": "${MINIO_ROOT_PASSWORD:-minioadmin123}",
    },
    command=(
        "mlflow", "server", "--host", "0.0.0.0", "--port", "5000",
        "--backend-store-uri",
        "postgresql://${POSTGRES_USER:-dp_admin}:${POSTGRES_PASSWORD:-dp_password}@postgres:5432/mlflow",
        "--default-artifact-root", "s3://mlflow/",
    ),
    depends_on=("postgres", "minio"),
    requires=(
        Requirement(any_of=("postgres",), default="postgres",
                    reason="MLflow precisa de um banco para metadados de runs/experiments"),
        Requirement(any_of=("minio",), default="minio",
                    reason="MLflow precisa de armazenamento S3-compatível para artifacts"),
    ),
    healthcheck=HealthCheck(test=("CMD", "curl", "-f", "http://localhost:5000"), start_period="30s"),
    access_url="http://localhost:5000",
    notes=("Banco 'mlflow' criado pelo create_dbs.sh; bucket 'mlflow' criado pelo minio_buckets.sh."),
    how_to_connect=(
        "UI web: http://localhost:5000.\n"
        "Do Jupyter (mesma rede `data_platform`), aponte o tracking URI e rode um experimento:\n"
        "```python\n"
        "import mlflow\n"
        "mlflow.set_tracking_uri(\"http://mlflow:5000\")\n"
        "with mlflow.start_run():\n"
        "    mlflow.log_param(\"alpha\", 0.5)\n"
        "```\n"
        "De fora do Docker, use `http://localhost:5000` como tracking URI."
    ),
))


def get_selectable_catalog() -> Dict[str, ServiceDef]:
    """Services shown in the interactive wizard menu (excludes plumbing-only entries)."""
    return {sid: svc for sid, svc in CATALOG.items() if svc.user_selectable}


# Every ${VAR:-default} placeholder referenced anywhere above, with its
# default value. Always written in full to the generated .env regardless of
# selection (harmless if unused) so `docker compose config` never fails on a
# missing variable and the user has one place to change every credential.
ENV_DEFAULTS: Dict[str, str] = {
    "POSTGRES_USER": "dp_admin",
    "POSTGRES_PASSWORD": "dp_password",
    "POSTGRES_DB": "data_platform",
    "MYSQL_ROOT_PASSWORD": "dp_root_password",
    "MYSQL_USER": "dp_admin",
    "MYSQL_PASSWORD": "dp_password",
    "MYSQL_DATABASE": "data_platform",
    "MINIO_ROOT_USER": "minioadmin",
    "MINIO_ROOT_PASSWORD": "minioadmin123",
    "SUPERSET_SECRET_KEY": "change_this_superset_secret_key",
    "AIRFLOW_ADMIN_USER": "admin",
    "AIRFLOW_ADMIN_PASSWORD": "admin",
    "GRAFANA_ADMIN_USER": "admin",
    "GRAFANA_ADMIN_PASSWORD": "admin",
}
