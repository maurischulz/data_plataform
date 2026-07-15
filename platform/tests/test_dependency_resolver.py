import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from installer.catalog import CATALOG
from installer.dependency_resolver import resolve


class TestDependencyResolver(unittest.TestCase):
    def test_superset_pulls_in_postgres(self):
        result = resolve({"superset"}, CATALOG)
        self.assertIn("postgres", result.final_ids)
        self.assertIn("postgres", result.auto_added_ids)
        reasons = result.added_reasons["postgres"]
        self.assertTrue(any(sid == "superset" for sid, _ in reasons))

    def test_superset_does_not_duplicate_postgres_if_already_selected(self):
        result = resolve({"superset", "postgres"}, CATALOG)
        self.assertEqual(result.auto_added_ids, set())

    def test_iceberg_pulls_in_transitive_dependencies(self):
        result = resolve({"iceberg"}, CATALOG)
        self.assertTrue({"spark", "minio", "iceberg_rest"}.issubset(result.final_ids))
        # iceberg_rest itself requires minio -- still only one minio in the set
        self.assertEqual(len([sid for sid in result.final_ids if sid == "minio"]), 1)

    def test_mlflow_pulls_in_postgres_and_minio(self):
        result = resolve({"mlflow"}, CATALOG)
        self.assertTrue({"postgres", "minio"}.issubset(result.final_ids))

    def test_multiple_services_sharing_a_dependency_both_recorded(self):
        result = resolve({"superset", "mlflow"}, CATALOG)
        reasons = result.added_reasons["postgres"]
        triggering = {sid for sid, _ in reasons}
        self.assertEqual(triggering, {"superset", "mlflow"})

    def test_selection_with_no_requirements_is_unchanged(self):
        result = resolve({"kafka"}, CATALOG)
        self.assertEqual(result.final_ids, {"kafka"})
        self.assertEqual(result.auto_added_ids, set())

    def test_order_is_valid_topological_order(self):
        result = resolve({"superset", "mlflow", "iceberg"}, CATALOG)
        position = {sid: i for i, sid in enumerate(result.order)}
        for sid in result.order:
            for dep in CATALOG[sid].depends_on:
                if dep in position:
                    self.assertLess(position[dep], position[sid], msg=f"{dep} should come before {sid}")

    def test_order_excludes_virtual_and_stub_services(self):
        result = resolve({"iceberg", "delta-lake"}, CATALOG)
        for sid in result.order:
            self.assertFalse(CATALOG[sid].virtual)
            self.assertEqual(CATALOG[sid].status, "full")


if __name__ == "__main__":
    unittest.main()
