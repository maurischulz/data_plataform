import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from installer.catalog import CATALOG
from installer.compose_builder import build_compose
from installer.dependency_resolver import resolve
from installer.paths import NETWORK_NAME


class TestComposeBuilder(unittest.TestCase):
    def test_network_is_present_and_named(self):
        result = resolve({"kafka"}, CATALOG)
        compose = build_compose(result, CATALOG)
        self.assertIn(NETWORK_NAME, compose["networks"])
        self.assertEqual(compose["networks"][NETWORK_NAME]["name"], NETWORK_NAME)

    def test_every_service_joins_the_network(self):
        result = resolve({"superset", "mlflow"}, CATALOG)
        compose = build_compose(result, CATALOG)
        for sid, entry in compose["services"].items():
            self.assertEqual(entry["networks"], [NETWORK_NAME], msg=sid)

    def test_superset_depends_on_postgres_with_healthy_condition(self):
        result = resolve({"superset"}, CATALOG)
        compose = build_compose(result, CATALOG)
        self.assertIn("postgres", compose["services"])
        depends = compose["services"]["superset"]["depends_on"]
        self.assertEqual(depends["postgres"], {"condition": "service_healthy"})

    def test_virtual_services_emit_no_container(self):
        result = resolve({"iceberg"}, CATALOG)
        compose = build_compose(result, CATALOG)
        self.assertNotIn("iceberg", compose["services"])
        self.assertIn("spark", compose["services"])
        self.assertIn("minio", compose["services"])
        self.assertIn("iceberg_rest", compose["services"])

    def test_iceberg_env_contribution_applied_to_spark(self):
        result = resolve({"iceberg"}, CATALOG)
        compose = build_compose(result, CATALOG)
        spark_env = compose["services"]["spark"]["environment"]
        self.assertIn("SPARK_SUBMIT_PACKAGES", spark_env)
        self.assertIn("iceberg-spark-runtime", spark_env["SPARK_SUBMIT_PACKAGES"])

    def test_iceberg_and_delta_lake_merge_spark_submit_packages(self):
        result = resolve({"iceberg", "delta-lake"}, CATALOG)
        compose = build_compose(result, CATALOG)
        packages = compose["services"]["spark"]["environment"]["SPARK_SUBMIT_PACKAGES"]
        self.assertIn("iceberg-spark-runtime", packages)
        self.assertIn("delta-spark", packages)

    def test_named_volumes_collected(self):
        result = resolve({"postgres"}, CATALOG)
        compose = build_compose(result, CATALOG)
        self.assertIn("postgres_data", compose["volumes"])

    def test_pip_packages_wrap_jupyter_command(self):
        result = resolve({"jupyter", "scikit-learn", "polars"}, CATALOG)
        compose = build_compose(result, CATALOG)
        command = compose["services"]["jupyter"]["command"]
        joined = " ".join(command)
        self.assertIn("scikit-learn", joined)
        self.assertIn("polars", joined)
        self.assertIn("pip install", joined)

    def test_no_pip_packages_means_no_command_override(self):
        result = resolve({"jupyter"}, CATALOG)
        compose = build_compose(result, CATALOG)
        self.assertNotIn("command", compose["services"]["jupyter"])

    def test_dbt_has_compose_profile_tools(self):
        result = resolve({"dbt"}, CATALOG)
        compose = build_compose(result, CATALOG)
        self.assertEqual(compose["services"]["dbt"]["profiles"], ["tools"])


if __name__ == "__main__":
    unittest.main()
