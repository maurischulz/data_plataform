import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from installer.catalog import CATALOG
from installer.validators import check_catalog_integrity


class TestCatalogIntegrity(unittest.TestCase):
    def test_no_structural_errors(self):
        errors = check_catalog_integrity(CATALOG)
        self.assertEqual(errors, [], msg="\n".join(errors))

    def test_keys_match_service_ids(self):
        mismatched = [sid for sid, svc in CATALOG.items() if svc.id != sid]
        self.assertEqual(mismatched, [])

    def test_stub_services_have_no_container_fields(self):
        for sid, svc in CATALOG.items():
            if svc.status == "stub":
                self.assertEqual(svc.image, "", msg=f"{sid} is a stub but declares an image")

    def test_requirement_default_is_always_in_any_of(self):
        for sid, svc in CATALOG.items():
            for req in svc.requires:
                self.assertIn(req.default, req.any_of, msg=f"{sid}: {req}")


if __name__ == "__main__":
    unittest.main()
