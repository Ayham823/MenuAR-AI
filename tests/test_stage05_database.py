"""Synthetic SQLite migrations, history validation and transaction tests."""

import shutil
import sqlite3
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend.database import MIGRATIONS, SCHEMA_VERSION, migrate, statements, transaction


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.database = self.root / "test.sqlite3"

    def test_migrations_are_ordered_and_repeatable(self):
        self.assertEqual(migrate(self.database), SCHEMA_VERSION)
        self.assertEqual(migrate(self.database), SCHEMA_VERSION)
        with transaction(self.database) as connection:
            self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(
                [
                    row[0]
                    for row in connection.execute(
                        "SELECT version FROM schema_migrations ORDER BY version"
                    )
                ],
                [1, 2, 3],
            )
            self.assertEqual(list(connection.execute("PRAGMA foreign_key_check")), [])

    def test_migration_failure_rolls_back_schema_and_retry_succeeds(self):
        migrations = self.root / "migrations"
        shutil.copytree(MIGRATIONS, migrations, ignore=shutil.ignore_patterns("*.md"))
        second = migrations / "002_history_guards.sql"
        second.write_text("CREATE TABLE fixture(id TEXT);\nINVALID SQL;\n", encoding="utf-8")
        with self.assertRaises(sqlite3.OperationalError):
            migrate(self.database, directory=migrations)
        with transaction(self.database) as connection:
            self.assertEqual(
                list(connection.execute("SELECT name FROM sqlite_master WHERE type='table'")), []
            )
        self.assertEqual(migrate(self.database), SCHEMA_VERSION)

    def test_changed_migration_history_is_rejected(self):
        migrate(self.database)
        with transaction(self.database, write=True) as connection:
            connection.execute("UPDATE schema_migrations SET sha256 = 'fixture' WHERE version = 1")
        with self.assertRaisesRegex(RuntimeError, "known prefix"):
            migrate(self.database)

    def test_migration_two_preserves_existing_version_one_records(self):
        script = (MIGRATIONS / "001_foundation.sql").read_bytes()
        digest = sha256(script.replace(b"\r\n", b"\n")).hexdigest()
        with transaction(self.database, write=True, create=True) as connection:
            connection.execute(
                "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, "
                "sha256 TEXT NOT NULL, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP) STRICT"
            )
            for statement in statements(script.decode("utf-8")):
                connection.execute(statement)
            connection.execute(
                "INSERT INTO schema_migrations(version, sha256) VALUES (1, ?)", (digest,)
            )
            connection.execute("INSERT INTO identities(id) VALUES ('existing')")
        self.assertEqual(migrate(self.database), SCHEMA_VERSION)
        with transaction(self.database) as connection:
            self.assertEqual(
                connection.execute("SELECT id FROM identities").fetchone()[0], "existing"
            )
            self.assertIsNotNone(
                connection.execute(
                    "SELECT name FROM sqlite_master WHERE name = 'revisions_no_update'"
                ).fetchone()
            )

    def test_migration_three_keeps_version_two_evidence_without_granting_completeness(self):
        old = self.root / "v2"
        old.mkdir()
        for name in ("001_foundation.sql", "002_history_guards.sql"):
            shutil.copyfile(MIGRATIONS / name, old / name)
        with patch("backend.database.SCHEMA_VERSION", 2):
            self.assertEqual(migrate(self.database, directory=old), 2)
        with transaction(self.database, write=True) as connection:
            for statement in (
                "INSERT INTO identities(id) VALUES ('actor')",
                "INSERT INTO scopes VALUES ('scope','research','development')",
                "INSERT INTO artifacts(scope_id,id,kind,media_type,sha256,size_bytes,created_by) "
                "VALUES ('scope','blob','image','image/png','" + "a" * 64 + "',1,'actor')",
                "INSERT INTO sessions(scope_id,id,label,created_by) VALUES ('scope','session','fixture','actor')",
                "INSERT INTO images(scope_id,session_id,id,sequence,original_id,event_json,status,assessment_json,assessed_by) "
                "VALUES ('scope','session','image',1,'blob','{}','rejected','{}','actor')",
                "INSERT INTO model_registrations VALUES ('scope','model','fixture','1','blob','{}')",
                "INSERT INTO config_versions VALUES ('scope','config','fixture',1,'blob','{}')",
                "INSERT INTO jobs(scope_id,id,session_id,model_id,config_id,created_by) "
                "VALUES ('scope','job','session','model','config','actor')",
                "INSERT INTO job_attempts(scope_id,job_id,attempt,status,created_by) "
                "VALUES ('scope','job',1,'failed','actor')",
                """INSERT INTO evidence VALUES
                   ('scope','receipt','session','image','job',1,NULL,NULL,'{}','actor')""",
            ):
                connection.execute(statement)
        self.assertEqual(migrate(self.database), SCHEMA_VERSION)
        with transaction(self.database) as connection:
            self.assertEqual(
                tuple(
                    connection.execute(
                        "SELECT id, record_json, completeness FROM evidence"
                    ).fetchone()
                ),
                ("receipt", "{}", "incomplete"),
            )
            self.assertEqual(list(connection.execute("PRAGMA foreign_key_check")), [])

    def test_foreign_key_rejects_cross_scope_parent_and_transaction_rolls_back(self):
        migrate(self.database)
        with self.assertRaises(sqlite3.IntegrityError):
            with transaction(self.database, write=True) as connection:
                connection.execute("INSERT INTO identities(id) VALUES ('fixture')")
                connection.execute(
                    "INSERT INTO scopes VALUES ('a','research','development'), ('b','research','development')"
                )
                connection.execute(
                    "INSERT INTO sessions(scope_id,id,label,created_by) VALUES ('a','session','fixture','fixture')"
                )
                connection.execute(
                    "INSERT INTO revisions(scope_id,session_id,revision,state_json) VALUES ('b','session',0,'{}')"
                )
        with transaction(self.database) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM identities").fetchone()[0], 0)
