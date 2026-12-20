"""Verify that opening a database enforces btText's storage contracts."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from core.database_schema import SCHEMA_VERSION, create_current_schema
from core.datamodel import Category, DataModel, DataModelError, Snippet, SnippetValidationError
from core.events import EventEmitter
from core.hotstrings import MAX_HOTSTRING_LENGTH


class DatabaseIntegrityTestCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.directory = Path(directory)
        self.database_number = 0
        with closing(sqlite3.connect(":memory:")) as connection:
            create_current_schema(connection)
            self.schema = "\n".join(connection.iterdump())

    def create_database(self, schema=None, *, version=SCHEMA_VERSION):
        self.database_number += 1
        path = self.directory / f"case-{self.database_number}.db"
        with closing(sqlite3.connect(path)) as connection:
            connection.executescript(schema or self.schema)
            connection.execute(f"PRAGMA user_version = {version}")
        return path

    def assert_rejected(self, path, code):
        original = path.read_bytes()
        with self.assertRaises(DataModelError) as raised:
            with closing(DataModel(EventEmitter(), path, allow_create=False)):
                self.fail("Invalid database was accepted")
        self.assertEqual(raised.exception.code, code)
        self.assertEqual(path.read_bytes(), original)
        return raised.exception

    def test_primary_key_must_generate_the_id_on_insert(self):
        for table in ("category", "snippet"):
            for replacement in (
                "id INTEGER", "id TEXT PRIMARY KEY", "id INTEGER PRIMARY KEY DESC",
            ):
                with self.subTest(table=table, replacement=replacement):
                    prefix = f"CREATE TABLE {table} ("
                    schema = self.schema.replace(
                        prefix + "id INTEGER NOT NULL PRIMARY KEY", prefix + replacement
                    )
                    path = self.create_database(schema)
                    error = self.assert_rejected(path, "database_primary_key_invalid")
                    self.assertEqual(error.parameters["table"], table)

    def test_both_relationships_require_a_single_cascading_foreign_key(self):
        for column in ("parent_id", "category_id"):
            key = f"FOREIGN KEY ({column}) REFERENCES category (id) ON DELETE CASCADE"
            for replacement in (
                "", ", " + key.replace("CASCADE", "SET NULL"),
                ", " + key + ", " + key.replace("CASCADE", "SET NULL"),
                ", " + key.replace("category (id)", "snippet (id)"),
                ", " + key.replace("(id)", "(name)"),
                f", FOREIGN KEY ({column}, name) REFERENCES category (id, name) "
                "ON DELETE CASCADE",
            ):
                with self.subTest(column=column, replacement=replacement):
                    path = self.create_database(self.schema.replace(", " + key, replacement))
                    error = self.assert_rejected(path, "database_foreign_key_invalid")
                    self.assertIn(column, error.parameters["column"])

    def test_unique_indexes_must_cover_the_correct_rows_and_collations(self):
        for index, replacement, code in (
            ("category_root_name_unique", "category(name COLLATE NOCASE) "
             "WHERE parent_id IS NOT NULL", "database_category_names_not_unique"),
            ("category_child_name_unique", "category(parent_id, name) "
             "WHERE parent_id IS NOT NULL", "database_category_names_not_unique"),
            ("snippet_category_name_unique", "snippet(category_id, name COLLATE NOCASE) "
             "WHERE weight = 1", "database_snippet_names_not_unique"),
            ("snippet_category_name_unique", "snippet(category_id, name COLLATE NOCASE, "
             "weight)", "database_snippet_names_not_unique"),
            ("snippet_hotstring_unique", "snippet(hotstring COLLATE NOCASE)",
             "database_hotstring_index_invalid"),
            ("snippet_hotstring_unique", "snippet(hotstring) WHERE hotstring IS NULL",
             "database_hotstring_index_invalid"),
        ):
            for definition in ("", "CREATE UNIQUE INDEX " + index + " ON " + replacement):
                with self.subTest(index=index, definition=definition):
                    path = self.create_database()
                    with closing(sqlite3.connect(path)) as connection:
                        connection.execute(f"DROP INDEX {index}")
                        if definition:
                            connection.execute(definition)
                    self.assert_rejected(path, code)

    def test_conflicting_additional_unique_constraints_are_rejected(self):
        for definition, code in (
            ("category(name)", "database_category_names_not_unique"),
            ("snippet(name)", "database_snippet_names_not_unique"),
            ("snippet(hotstring COLLATE NOCASE)", "database_hotstring_index_invalid"),
        ):
            with self.subTest(definition=definition):
                path = self.create_database()
                with closing(sqlite3.connect(path)) as connection:
                    connection.execute(f"CREATE UNIQUE INDEX extra ON {definition}")
                self.assert_rejected(path, code)

    def test_equivalent_indexes_and_unrelated_extensions_are_accepted(self):
        for version in (SCHEMA_VERSION, 0):
            with self.subTest(version=version):
                path = self.create_database(version=version)
                with closing(sqlite3.connect(path)) as connection:
                    connection.executescript("""
                        DROP INDEX category_root_name_unique;
                        DROP INDEX category_child_name_unique;
                        DROP INDEX snippet_category_name_unique;
                        DROP INDEX snippet_hotstring_unique;
                        CREATE UNIQUE INDEX "root""names" ON category(NAME COLLATE NOCASE)
                            WHERE (PARENT_ID IS NULL);
                        CREATE UNIQUE INDEX children ON category(name COLLATE NOCASE, parent_id);
                        CREATE UNIQUE INDEX names ON snippet(name COLLATE NOCASE, category_id);
                        CREATE UNIQUE INDEX triggers ON snippet(hotstring);
                        CREATE INDEX extra_index ON snippet(weight);
                        CREATE UNIQUE INDEX expression ON snippet(lower(name), id);
                        ALTER TABLE category ADD COLUMN extra TEXT;
                        ALTER TABLE snippet ADD COLUMN problem TEXT DEFAULT 'unrelated';
                        CREATE TABLE extension (value TEXT);
                        INSERT INTO extension VALUES ('retained');
                    """)
                with closing(DataModel(EventEmitter(), path, allow_create=False)) as model:
                    root = model.add_category(Category("Root"))
                    child = model.add_category(Category("Root", parent_id=root.id))
                    for name, trigger in (("First", "Ab"), ("Second", "ab")):
                        model.add_snippet(Snippet(name, "Text", child.id, hotstring=trigger))
                    model.delete_category(root.id)
                    self.assertEqual(model.get_hotstring_snippets(), ())
                    self.assertEqual(tuple(model.get_categories()), ())
                    self.assertEqual(model._connection.execute(
                        "SELECT value FROM extension"
                    ).fetchone()[0], "retained")

    def test_rejects_invalid_stored_values_without_writes(self):
        for table, field, value, code in (
            ("category", "parent_id", 99, "database_foreign_key_violation"),
            ("snippet", "category_id", 99, "database_foreign_key_violation"),
            ("category", "name", "\t\u00a0", "database_category_name_empty"),
            ("snippet", "name", " ", "database_snippet_name_empty"),
            ("snippet", "content", "", "database_snippet_content_empty"),
            ("snippet", "weight", 4, "database_snippet_weight_invalid"),
            ("snippet", "markdown_enabled", -1, "database_snippet_markdown_invalid"),
            ("snippet", "hotstring", "", "database_hotstring_invalid"),
            ("snippet", "hotstring", "a\u2003b", "database_hotstring_invalid"),
            ("snippet", "hotstring", "a\0b", "database_hotstring_invalid"),
            ("snippet", "hotstring", b"bytes", "database_hotstring_invalid"),
            ("snippet", "hotstring", "x" * MAX_HOTSTRING_LENGTH + " y",
             "database_hotstring_invalid"),
        ):
            with self.subTest(table=table, field=field, value=value):
                path = self.create_database()
                with closing(sqlite3.connect(path)) as connection:
                    connection.executescript("""
                        PRAGMA foreign_keys = OFF;
                        PRAGMA ignore_check_constraints = ON;
                        INSERT INTO category (name) VALUES ('Root');
                        INSERT INTO snippet (category_id, name, content) VALUES (1, 'A', 'B');
                    """)
                    connection.execute(f"UPDATE {table} SET {field} = ?", (value,))
                    connection.commit()
                self.assert_rejected(path, code)

    def test_overlong_stored_hotstring_is_skipped_without_losing_the_snippet(self):
        path = self.create_database()
        overlong = "ü" * (MAX_HOTSTRING_LENGTH + 1)
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("INSERT INTO category (name) VALUES ('Root')")
            connection.executemany(
                "INSERT INTO snippet (category_id, name, content, hotstring) "
                "VALUES (1, ?, ?, ?)",
                [
                    ("Private name", "Private body", overlong),
                    ("Valid", "Body", "a" * MAX_HOTSTRING_LENGTH),
                ],
            )
            connection.commit()

        original = path.read_bytes()
        with self.assertLogs("bttext.datamodel", level="WARNING") as logs:
            with closing(DataModel(EventEmitter(), path, allow_create=False)) as model:
                self.assertEqual(model.get_hotstring_snippets(), (model.get_snippet(2),))
                self.assertEqual(model.get_snippet(1).content, "Private body")
                self.assertEqual(model.get_snippet(1).hotstring, overlong)
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(len(logs.records), 1)
        message = logs.records[0].getMessage()
        self.assertIn(str(MAX_HOTSTRING_LENGTH), message)
        self.assertNotIn("Private", message)
        self.assertNotIn("ü", message)

        with self.assertLogs("bttext.datamodel", level="WARNING"):
            with closing(DataModel(EventEmitter(), path, allow_create=False)) as model:
                snippet = model.get_snippet(1)
                snippet.hotstring = ";fixed"
                model.edit_snippet(snippet)
        with self.assertNoLogs("bttext.datamodel", level="WARNING"):
            with closing(DataModel(EventEmitter(), path, allow_create=False)) as model:
                self.assertIn(snippet, model.get_hotstring_snippets())

    def test_hotstrings_accepted_by_the_model_can_be_reopened(self):
        path = self.create_database()
        with closing(DataModel(EventEmitter(), path)) as model:
            category = model.add_category(Category("Root"))
            snippet = model.add_snippet(Snippet(
                "Maximum", "Body", category.id, hotstring="ü" * MAX_HOTSTRING_LENGTH,
            ))
            with self.assertRaises(SnippetValidationError) as raised:
                model.add_snippet(Snippet("Invalid", "Body", category.id, hotstring="a\0b"))
            self.assertEqual(raised.exception.code, "snippet_hotstring_null")
        with closing(DataModel(EventEmitter(), path, allow_create=False)) as model:
            self.assertEqual(model.get_hotstring_snippets(), (snippet,))

    def test_null_snippet_category_does_not_pass_foreign_key_check_alone(self):
        path = self.create_database(self.schema.replace(
            "category_id INTEGER NOT NULL", "category_id INTEGER"
        ))
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("INSERT INTO snippet (name, content) VALUES ('A', 'B')")
            connection.commit()
        self.assert_rejected(path, "database_snippet_category_missing")

    def test_final_checks_roll_back_schema_and_data_migrations(self):
        for change, code in (
            ("DROP INDEX category_child_name_unique", "database_category_names_not_unique"),
            ("UPDATE snippet SET hotstring = 'two words'", "database_hotstring_invalid"),
        ):
            with self.subTest(change=change):
                path = self.create_database(version=5)
                with closing(sqlite3.connect(path)) as connection:
                    connection.executescript("""
                        ALTER TABLE snippet DROP COLUMN markdown_enabled;
                        INSERT INTO category (name) VALUES ('Root');
                        INSERT INTO snippet (category_id, name, content) VALUES (1, 'A', 'B');
                    """)
                    connection.execute(change)
                    connection.commit()
                self.assert_rejected(path, code)
                with closing(sqlite3.connect(path)) as connection:
                    self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 5)
                    self.assertNotIn("markdown_enabled", "\n".join(connection.iterdump()))
