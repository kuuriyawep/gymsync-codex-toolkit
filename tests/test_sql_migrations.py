from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from validate_sql_migrations import validate  # noqa: E402


class SqlMigrationValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.sql = b"CREATE TABLE sample (id integer PRIMARY KEY);\n"
        (self.root / "0001_sample.sql").write_bytes(self.sql)
        self.write_manifest(hashlib.sha256(self.sql).hexdigest())

    def tearDown(self):
        self.temp.cleanup()

    def write_manifest(self, checksum: str):
        (self.root / "manifest.json").write_text(
            json.dumps({
                "schema_version": 1,
                "migrations": [{
                    "version": "0001",
                    "file": "0001_sample.sql",
                    "sha256": checksum,
                }],
            }),
            encoding="utf-8",
        )

    def test_valid_manifest_and_checksum_pass(self):
        self.assertEqual(validate(self.root), [])

    def test_checksum_mismatch_fails(self):
        (self.root / "0001_sample.sql").write_text("CREATE TABLE changed (id integer);\n", encoding="utf-8")
        self.assertTrue(any("SHA-256" in issue for issue in validate(self.root)))

    def test_unregistered_sql_file_fails(self):
        (self.root / "0002_extra.sql").write_text("SELECT 1;\n", encoding="utf-8")
        self.assertTrue(any("not registered" in issue for issue in validate(self.root)))

    def test_unbalanced_sql_parentheses_fail(self):
        malformed = b"CREATE TABLE sample (id integer;\n"
        (self.root / "0001_sample.sql").write_bytes(malformed)
        self.write_manifest(hashlib.sha256(malformed).hexdigest())
        self.assertTrue(any("unbalanced parentheses" in issue for issue in validate(self.root)))

    def test_unterminated_sql_string_fails(self):
        malformed = b"CREATE TABLE sample (name text DEFAULT 'broken);\n"
        (self.root / "0001_sample.sql").write_bytes(malformed)
        self.write_manifest(hashlib.sha256(malformed).hexdigest())
        self.assertTrue(any("unterminated quoted" in issue for issue in validate(self.root)))

    def test_non_create_statement_fails(self):
        destructive = b"DROP TABLE sample;\n"
        (self.root / "0001_sample.sql").write_bytes(destructive)
        self.write_manifest(hashlib.sha256(destructive).hexdigest())
        self.assertTrue(any("not an allowed CREATE TABLE/INDEX" in issue for issue in validate(self.root)))

    def test_destructive_words_in_comments_do_not_fail(self):
        safe = b"-- do not DROP TABLE or DELETE FROM here\nCREATE TABLE sample (id integer);\n"
        (self.root / "0001_sample.sql").write_bytes(safe)
        self.write_manifest(hashlib.sha256(safe).hexdigest())
        self.assertEqual(validate(self.root), [])

    def test_unterminated_block_comment_fails(self):
        malformed = b"CREATE TABLE sample (id integer); /* comment\n"
        (self.root / "0001_sample.sql").write_bytes(malformed)
        self.write_manifest(hashlib.sha256(malformed).hexdigest())
        self.assertTrue(any("unterminated block comment" in issue for issue in validate(self.root)))

    def test_missing_final_semicolon_fails(self):
        malformed = b"CREATE TABLE sample (id integer)"
        (self.root / "0001_sample.sql").write_bytes(malformed)
        self.write_manifest(hashlib.sha256(malformed).hexdigest())
        self.assertTrue(any("missing a semicolon" in issue for issue in validate(self.root)))

    def test_unmatched_closing_parenthesis_fails(self):
        malformed = b"CREATE TABLE sample (id integer));\n"
        (self.root / "0001_sample.sql").write_bytes(malformed)
        self.write_manifest(hashlib.sha256(malformed).hexdigest())
        self.assertTrue(any("closing parenthesis has no matching" in issue for issue in validate(self.root)))


if __name__ == "__main__":
    unittest.main()
