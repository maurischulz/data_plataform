import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from installer.yaml_writer import dump


class TestYamlWriter(unittest.TestCase):
    def test_plain_scalar_unquoted(self):
        out = dump({"key": "value"})
        self.assertEqual(out, "key: value\n")

    def test_colon_forces_quoting(self):
        out = dump({"key": "postgresql://user:pass@host:5432/db"})
        self.assertEqual(out, 'key: "postgresql://user:pass@host:5432/db"\n')

    def test_dollar_brace_forces_quoting(self):
        out = dump({"key": "${POSTGRES_USER:-dp_admin}"})
        self.assertEqual(out, 'key: "${POSTGRES_USER:-dp_admin}"\n')

    def test_numeric_looking_string_is_quoted(self):
        out = dump({"key": "123"})
        self.assertEqual(out, 'key: "123"\n')

    def test_real_int_is_not_quoted(self):
        out = dump({"key": 123})
        self.assertEqual(out, "key: 123\n")

    def test_bool_lookalike_string_is_quoted(self):
        out = dump({"key": "yes"})
        self.assertEqual(out, 'key: "yes"\n')

    def test_empty_dict(self):
        out = dump({"key": {}})
        self.assertEqual(out, "key: {}\n")

    def test_empty_list(self):
        out = dump({"key": []})
        self.assertEqual(out, "key: []\n")

    def test_list_of_scalars(self):
        out = dump({"ports": ["8080:8080", "7077:7077"]})
        self.assertEqual(out, 'ports:\n  - "8080:8080"\n  - "7077:7077"\n')

    def test_nested_mapping(self):
        out = dump({"service": {"image": "postgres:16", "ports": [5432]}})
        self.assertEqual(out, 'service:\n  image: "postgres:16"\n  ports:\n    - 5432\n')

    def test_list_of_dicts(self):
        out = dump({"items": [{"a": 1, "b": 2}, {"a": 3}]})
        self.assertEqual(out, "items:\n  - a: 1\n    b: 2\n  - a: 3\n")

    def test_quote_escapes_embedded_double_quotes(self):
        out = dump({"key": 'say "hi": now'})
        self.assertEqual(out, 'key: "say \\"hi\\": now"\n')

    def test_empty_string_is_quoted(self):
        out = dump({"key": ""})
        self.assertEqual(out, 'key: ""\n')


if __name__ == "__main__":
    unittest.main()
