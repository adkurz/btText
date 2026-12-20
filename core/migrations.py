"""Sequential SQLite schema migrations for btText databases."""

import sqlite3
import tempfile
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

from core.database_schema import (
    CURRENT_TABLE_COLUMNS,
    SCHEMA_VERSION,
    create_category_indexes,
    create_snippet_indexes,
)
from core.model_errors import DataModelError


Migration = Callable[[sqlite3.Connection], None]


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    """Recognize ordinary columns with the expected types and integer key."""
    columns = set()
    for name, declared_type, pk, hidden in connection.execute(
        "SELECT name, type, pk, hidden FROM pragma_table_xinfo(?)", (table,)
    ):
        name = name.lower()
        expected = "TEXT" if name in {"name", "content", "hotstring"} else "INTEGER"
        if hidden or declared_type.upper() != expected or pk != int(name == "id"):
            return set()
        columns.add(name)
    return columns


def _matches_current_dump(connection: sqlite3.Connection) -> bool:
    """Recognize both new and upgraded databases restored without user_version."""
    required_indexes = {
        "category": {"category_root_name_unique", "category_child_name_unique"},
        "snippet": {"snippet_category_name_unique", "snippet_hotstring_unique"},
    }
    for table, columns in CURRENT_TABLE_COLUMNS.items():
        if _columns(connection, table) != columns:
            return False
        foreign_keys = {
            tuple(row) for row in connection.execute(
                'SELECT "from", "table", "to", on_delete FROM pragma_foreign_key_list(?)',
                (table,),
            )
        }
        source = "parent_id" if table == "category" else "category_id"
        if foreign_keys != {(source, "category", "id", "CASCADE")}:
            return False

        indexes = {
            row[0] for row in connection.execute(
                'SELECT name FROM pragma_index_list(?) WHERE "unique" = 1', (table,)
            )
        }
        if not required_indexes[table] <= indexes:
            return False
    return True


def _check_source_schema(connection: sqlite3.Connection, version: int) -> None:
    """Refuse to rebuild tables that contain data the migration cannot copy."""
    category = {"id", "name"}
    snippet = {"id", "category_id", "name", "content"}
    if version >= 2:
        category.add("parent_id")
    if version >= 4:
        snippet.add("hotstring")
    actual_snippet = _columns(connection, "snippet")
    if version >= 1 or "weight" in actual_snippet:
        snippet.add("weight")
    matches = _columns(connection, "category") == category and actual_snippet == snippet
    if matches and version <= 2:
        # DROP TABLE can cascade into unrelated tables and silently remove
        # custom indexes and triggers. Only rebuild known legacy layouts.
        matches = connection.execute(
            "SELECT 1 FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*' "
            "AND NOT (type = 'table' AND name IN ('category', 'snippet')) "
            "AND NOT (type = 'index' AND tbl_name = 'category' AND name IN "
            "('category_root_name_unique', 'category_child_name_unique')) LIMIT 1"
        ).fetchone() is None
    if not matches:
        raise DataModelError(
            "database_migration_schema_mismatch",
            "The database structure does not match its schema version. "
            "The database was left unchanged.",
        )


def _backup_database(connection: sqlite3.Connection, version: int) -> None:
    """Save the same SQLite snapshot that was checked, including any WAL data."""
    filename = connection.execute(
        "SELECT file FROM pragma_database_list WHERE name = 'main'"
    ).fetchone()[0]
    if not filename:
        return  # In-memory database.
    path = Path(filename)
    backup = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent, prefix=f"{path.name}.v{version}-", suffix=".bak",
            delete=False,
        ) as file:
            backup = Path(file.name)
        with closing(sqlite3.connect(backup, autocommit=True)) as destination:
            connection.backup(destination)
    except (OSError, sqlite3.Error) as error:
        if backup is not None:
            try:
                backup.unlink(missing_ok=True)
            except OSError:
                pass
        raise DataModelError(
            "database_migration_backup_failed",
            "The database could not be backed up before migration: {reason}",
            reason=error,
        ) from error


def migrate_from_0_to_1(connection: sqlite3.Connection) -> None:
    """Add snippet weights and rebuild legacy tables with constraints."""
    if "weight" not in _columns(connection, "snippet"):
        connection.execute(
            "ALTER TABLE snippet ADD COLUMN weight INTEGER DEFAULT 1"
        )

    invalid_category_names = connection.execute(
        "SELECT COUNT(*) FROM category WHERE name IS NULL"
    ).fetchone()[0]
    if invalid_category_names:
        raise DataModelError(
            "database_category_name_missing",
            "The database contains categories without a name",
        )

    invalid_weights = connection.execute(
        "SELECT COUNT(*) FROM snippet "
        "WHERE weight IS NULL OR weight NOT IN (1, 2, 3)"
    ).fetchone()[0]
    if invalid_weights:
        raise DataModelError(
            "database_snippet_weight_invalid",
            "The database contains snippets with an invalid weight",
        )

    duplicate_snippet_names = connection.execute(
        "SELECT COUNT(*) FROM ("
        "SELECT 1 FROM snippet GROUP BY category_id, name HAVING COUNT(*) > 1"
        ")"
    ).fetchone()[0]
    if duplicate_snippet_names:
        raise DataModelError(
            "database_snippet_names_duplicate",
            "The database contains duplicate snippet names in a category",
        )

    orphaned_snippets = connection.execute(
        "SELECT COUNT(*) FROM snippet s "
        "LEFT JOIN category c ON c.id = s.category_id WHERE c.id IS NULL"
    ).fetchone()[0]
    if orphaned_snippets:
        raise DataModelError(
            "database_snippet_category_missing",
            "The database contains snippets without a category",
        )

    connection.execute(
        "CREATE TABLE category_new (id INTEGER NOT NULL PRIMARY KEY, name TEXT NOT NULL UNIQUE)"
    )
    connection.execute(
        "CREATE TABLE snippet_new (id INTEGER NOT NULL PRIMARY KEY, category_id INTEGER NOT NULL, name TEXT NOT NULL, content TEXT NOT NULL, weight INTEGER NOT NULL DEFAULT 1 CHECK (weight IN (1, 2, 3)), UNIQUE (category_id, name), FOREIGN KEY (category_id) REFERENCES category_new (id) ON DELETE CASCADE)"
    )
    connection.execute(
        "INSERT INTO category_new (id, name) SELECT id, name FROM category"
    )
    connection.execute(
        "INSERT INTO snippet_new (id, category_id, name, content, weight) "
        "SELECT id, category_id, name, content, weight FROM snippet"
    )
    connection.execute("DROP TABLE snippet")
    connection.execute("DROP TABLE category")
    connection.execute("ALTER TABLE category_new RENAME TO category")
    connection.execute("ALTER TABLE snippet_new RENAME TO snippet")
    connection.execute("PRAGMA user_version = 1")


def migrate_from_1_to_2(connection: sqlite3.Connection) -> None:
    """Replace the flat category table with a hierarchical schema."""
    connection.execute(
        "CREATE TABLE category_new (id INTEGER NOT NULL PRIMARY KEY, "
        "parent_id INTEGER, name TEXT NOT NULL, "
        "FOREIGN KEY (parent_id) REFERENCES category_new (id) ON DELETE CASCADE)"
    )
    connection.execute(
        "INSERT INTO category_new (id, parent_id, name) "
        "SELECT id, NULL, name FROM category"
    )
    connection.execute(
        "CREATE TABLE snippet_new (id INTEGER NOT NULL PRIMARY KEY, "
        "category_id INTEGER NOT NULL, name TEXT NOT NULL, "
        "content TEXT NOT NULL, weight INTEGER NOT NULL DEFAULT 1 "
        "CHECK (weight IN (1, 2, 3)), UNIQUE (category_id, name), "
        "FOREIGN KEY (category_id) REFERENCES category_new (id) "
        "ON DELETE CASCADE)"
    )
    connection.execute(
        "INSERT INTO snippet_new (id, category_id, name, content, weight) "
        "SELECT id, category_id, name, content, weight FROM snippet"
    )
    connection.execute("DROP TABLE snippet")
    connection.execute("DROP TABLE category")
    connection.execute("ALTER TABLE category_new RENAME TO category")
    connection.execute("ALTER TABLE snippet_new RENAME TO snippet")
    create_category_indexes(connection)
    connection.execute("PRAGMA user_version = 2")


def migrate_from_2_to_3(connection: sqlite3.Connection) -> None:
    """Add case-insensitive uniqueness and domain checks to the schema."""
    invalid_category_names = connection.execute(
        "SELECT COUNT(*) FROM category "
        "WHERE length(trim(name, char(9) || char(10) || char(11) || "
        "char(12) || char(13) || ' ')) = 0"
    ).fetchone()[0]
    if invalid_category_names:
        raise DataModelError(
            "database_category_name_empty",
            "The database contains categories with an empty name",
        )

    invalid_category_parents = connection.execute(
        "SELECT COUNT(*) FROM category WHERE parent_id = id"
    ).fetchone()[0]
    if invalid_category_parents:
        raise DataModelError(
            "database_category_own_parent",
            "The database contains a category that is its own parent",
        )

    invalid_snippet_names = connection.execute(
        "SELECT COUNT(*) FROM snippet "
        "WHERE length(trim(name, char(9) || char(10) || char(11) || "
        "char(12) || char(13) || ' ')) = 0"
    ).fetchone()[0]
    if invalid_snippet_names:
        raise DataModelError(
            "database_snippet_name_empty",
            "The database contains snippets with an empty name",
        )

    invalid_snippet_contents = connection.execute(
        "SELECT COUNT(*) FROM snippet WHERE length(content) = 0"
    ).fetchone()[0]
    if invalid_snippet_contents:
        raise DataModelError(
            "database_snippet_content_empty",
            "The database contains snippets with empty content",
        )

    duplicate_snippet_names = connection.execute(
        "SELECT COUNT(*) FROM ("
        "SELECT 1 FROM snippet "
        "GROUP BY category_id, name COLLATE NOCASE HAVING COUNT(*) > 1"
        ")"
    ).fetchone()[0]
    if duplicate_snippet_names:
        raise DataModelError(
            "database_snippet_names_duplicate_case_insensitive",
            "The database contains snippet names that differ only in "
            "letter case within the same category",
        )

    connection.execute(
        "CREATE TABLE category_new ("
        "id INTEGER NOT NULL PRIMARY KEY, parent_id INTEGER, "
        "name TEXT NOT NULL CHECK (length(trim(name, "
        "char(9) || char(10) || char(11) || char(12) || "
        "char(13) || ' ')) > 0), "
        "CHECK (parent_id IS NULL OR parent_id <> id), "
        "FOREIGN KEY (parent_id) REFERENCES category_new (id) "
        "ON DELETE CASCADE)"
    )
    connection.execute(
        "INSERT INTO category_new (id, parent_id, name) "
        "SELECT id, parent_id, name FROM category"
    )
    connection.execute(
        "CREATE TABLE snippet_new ("
        "id INTEGER NOT NULL PRIMARY KEY, category_id INTEGER NOT NULL, "
        "name TEXT NOT NULL CHECK (length(trim(name, "
        "char(9) || char(10) || char(11) || char(12) || "
        "char(13) || ' ')) > 0), "
        "content TEXT NOT NULL CHECK (length(content) > 0), "
        "weight INTEGER NOT NULL DEFAULT 1 "
        "CHECK (weight IN (1, 2, 3)), "
        "UNIQUE (category_id, name), "
        "FOREIGN KEY (category_id) REFERENCES category_new (id) "
        "ON DELETE CASCADE)"
    )
    connection.execute(
        "INSERT INTO snippet_new "
        "(id, category_id, name, content, weight) "
        "SELECT id, category_id, name, content, weight FROM snippet"
    )
    connection.execute("DROP TABLE snippet")
    connection.execute("DROP TABLE category")
    connection.execute("ALTER TABLE category_new RENAME TO category")
    connection.execute("ALTER TABLE snippet_new RENAME TO snippet")
    create_category_indexes(connection)
    create_snippet_indexes(connection)
    connection.execute("PRAGMA user_version = 3")


def migrate_from_3_to_4(connection: sqlite3.Connection) -> None:
    """Add optional globally unique hotstrings to snippets."""
    connection.execute("ALTER TABLE snippet ADD COLUMN hotstring TEXT")
    connection.execute(
        "CREATE UNIQUE INDEX snippet_hotstring_unique "
        "ON snippet(hotstring COLLATE NOCASE) "
        "WHERE hotstring IS NOT NULL"
    )
    connection.execute("PRAGMA user_version = 4")


def migrate_from_4_to_5(connection: sqlite3.Connection) -> None:
    """Make hotstring uniqueness case-sensitive."""
    connection.execute("DROP INDEX snippet_hotstring_unique")
    connection.execute(
        "CREATE UNIQUE INDEX snippet_hotstring_unique "
        "ON snippet(hotstring) WHERE hotstring IS NOT NULL"
    )
    connection.execute("PRAGMA user_version = 5")


def migrate_from_5_to_6(connection: sqlite3.Connection) -> None:
    """Add per-snippet Markdown rendering without changing existing snippets."""
    connection.execute(
        "ALTER TABLE snippet ADD COLUMN markdown_enabled INTEGER "
        "NOT NULL DEFAULT 0 CHECK (markdown_enabled IN (0, 1))"
    )
    connection.execute("PRAGMA user_version = 6")


MIGRATIONS: dict[int, Migration] = {
    0: migrate_from_0_to_1,
    1: migrate_from_1_to_2,
    2: migrate_from_2_to_3,
    3: migrate_from_3_to_4,
    4: migrate_from_4_to_5,
    5: migrate_from_5_to_6,
}


def get_database_version(connection: sqlite3.Connection) -> int:
    """Return SQLite's application-defined schema version."""
    return connection.execute("PRAGMA user_version").fetchone()[0]


def migrate_database(connection: sqlite3.Connection) -> None:
    """Run in the caller's transaction so final integrity checks can roll back."""
    database_version = get_database_version(connection)
    if database_version > SCHEMA_VERSION:
        raise DataModelError(
            "database_version_too_new",
            "The database was created by a newer version of the application "
            "and cannot be opened (database schema version: "
            "{database_version}; supported version: {supported_version}).",
            database_version=database_version,
            supported_version=SCHEMA_VERSION,
        )

    if database_version == 0 and _matches_current_dump(connection):
        # SQLite SQL dumps omit user_version. Never rebuild a current schema
        # through the flat legacy tables, which cannot retain its extra data.
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        return

    original_version = database_version
    while database_version < SCHEMA_VERSION:
        try:
            migration = MIGRATIONS[database_version]
        except KeyError as error:
            raise DataModelError(
                "database_migration_unavailable",
                "No database migration is available from schema version "
                "{database_version}.",
                database_version=database_version,
            ) from error

        _check_source_schema(connection, database_version)
        if database_version == original_version:
            _backup_database(connection, original_version)
        migration(connection)
        migrated_version = get_database_version(connection)
        if migrated_version != database_version + 1:
            raise DataModelError(
                "database_migration_failed",
                "Database migration {migration_name} did not advance the "
                "schema from version {old_version} to version {new_version}.",
                migration_name=migration.__name__,
                old_version=database_version,
                new_version=database_version + 1,
            )
        database_version = migrated_version
