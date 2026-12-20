"""Definition of the current btText SQLite database schema."""

import sqlite3

from core.model_errors import DataModelError


SCHEMA_VERSION = 6
CURRENT_TABLE_COLUMNS = {
    "category": frozenset(("id", "parent_id", "name")),
    "snippet": frozenset(
        (
            "id", "category_id", "name", "content", "weight", "hotstring",
            "markdown_enabled",
        )
    ),
}


def get_missing_current_columns(connection: sqlite3.Connection) -> tuple[str, ...]:
    """Return missing columns required by current reads and writes.

    Call after schema creation or migration. Inspect metadata without changing
    the database, accepting additional columns and SQLite's case-insensitive
    column names.
    """
    missing = []
    for table, required_columns in CURRENT_TABLE_COLUMNS.items():
        columns = {
            row[0].casefold()
            for row in connection.execute(
                "SELECT name FROM pragma_table_info(?)", (table,)
            )
        }
        missing.extend(
            f"{table}.{column}" for column in required_columns - columns
        )
    return tuple(sorted(missing))


def _validate_primary_key(connection: sqlite3.Connection, table: str) -> None:
    """Require the INTEGER PRIMARY KEY alias used by INSERT and lastrowid."""
    keys = connection.execute(
        "SELECT lower(name), upper(type) FROM pragma_table_info(?) WHERE pk > 0",
        (table,),
    )
    # WITHOUT ROWID and INTEGER PRIMARY KEY DESC use a separate primary index.
    separate_key = connection.execute(
        "SELECT 1 FROM pragma_index_list(?) WHERE origin = 'pk'", (table,)
    ).fetchone()
    if [tuple(row) for row in keys] != [("id", "INTEGER")] or separate_key:
        raise DataModelError(
            "database_primary_key_invalid",
            "The table {table} has no auto-generated integer primary key named id.",
            table=table,
        )


def _validate_category_reference(
    connection: sqlite3.Connection, table: str, column: str,
) -> None:
    """Reject missing cascades and partial matches within composite keys."""
    keys = connection.execute(
        'SELECT count(*), lower("table"), lower("to"), on_delete '
        'FROM pragma_foreign_key_list(?) GROUP BY id HAVING max(lower("from") = ?)',
        (table, column),
    ).fetchall()
    # REFERENCES category without a column list refers to its primary key.
    # A second SET NULL constraint can undo the effect of a valid cascade.
    if not keys or not all(
        count == 1 and target == "category"
        and key in ("id", None) and action == "CASCADE"
        for count, target, key, action in keys
    ):
        raise DataModelError(
            "database_foreign_key_invalid",
            "The cascading foreign key from {column} to category.id is missing or invalid.",
            column=f"{table}.{column}",
        )


def _has_unique_key(
    connection: sqlite3.Connection,
    table: str,
    columns: dict[str, str],
    condition: str,
) -> bool:
    """Match unique key columns and collations regardless of order or index name."""
    found = False
    indexes = connection.execute(
        'SELECT name, partial FROM pragma_index_list(?) WHERE "unique" = 1', (table,)
    )
    for name, partial in indexes:
        keys = connection.execute(
            'SELECT lower(name), upper(coll) FROM pragma_index_xinfo(?) WHERE "key"',
            (name,),
        ).fetchall()
        key_columns = dict(keys)
        # Additional unique constraints can forbid valid names in separate
        # branches or hotstrings differing only in case, even with a valid index.
        if "name" in columns and not partial and key_columns.keys() == {"name"}:
            return False
        if "hotstring" in columns and key_columns.keys() == {"hotstring"}:
            if key_columns["hotstring"] != "BINARY":
                return False
        if len(keys) != len(columns) or key_columns != columns:
            continue
        if not partial:
            found = True
            continue
        # Ask SQLite to prove that the partial index covers every required row.
        # Only the index identifier comes from the file. Quote it as an identifier.
        identifier = name.replace('"', '""')
        try:
            connection.execute(
                f'EXPLAIN QUERY PLAN SELECT 1 FROM {table} INDEXED BY "{identifier}" '
                f"WHERE {condition}"
            )
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode != sqlite3.SQLITE_ERROR:
                raise
            continue
        found = True
    return found


def validate_current_schema(connection: sqlite3.Connection) -> None:
    """Check the storage guarantees required by btText without writing test rows."""
    missing_columns = get_missing_current_columns(connection)
    if missing_columns:
        raise DataModelError(
            "database_columns_missing",
            "The database schema is incomplete. Missing column(s): {missing_columns}.",
            missing_columns=", ".join(missing_columns),
        )
    for table in CURRENT_TABLE_COLUMNS:
        _validate_primary_key(connection, table)
    _validate_category_reference(connection, "category", "parent_id")
    _validate_category_reference(connection, "snippet", "category_id")

    if not _has_unique_key(
        connection, "category", {"name": "NOCASE"}, "parent_id IS NULL"
    ) or not _has_unique_key(
        connection, "category", {"parent_id": "BINARY", "name": "NOCASE"},
        "parent_id IS NOT NULL",
    ):
        raise DataModelError(
            "database_category_names_not_unique",
            "The database does not enforce unique category names at each level.",
        )
    if not _has_unique_key(
        connection, "snippet", {"category_id": "BINARY", "name": "NOCASE"},
        "category_id IS NOT NULL",
    ):
        raise DataModelError(
            "database_snippet_names_not_unique",
            "The database does not enforce unique snippet names in each category.",
        )
    if not _has_unique_key(
        connection, "snippet", {"hotstring": "BINARY"}, "hotstring IS NOT NULL"
    ):
        raise DataModelError(
            "database_hotstring_index_invalid",
            "The database does not enforce case-sensitive hotstring uniqueness.",
        )


def create_category_indexes(connection: sqlite3.Connection) -> None:
    """Create indexes that enforce unique category names per tree level."""
    # Separate partial indexes make names case-insensitively unique among
    # siblings while still permitting the same name in different branches.
    connection.execute(
        "CREATE UNIQUE INDEX category_root_name_unique "
        "ON category(name COLLATE NOCASE) WHERE parent_id IS NULL"
    )
    connection.execute(
        "CREATE UNIQUE INDEX category_child_name_unique "
        "ON category(parent_id, name COLLATE NOCASE) "
        "WHERE parent_id IS NOT NULL"
    )


def create_snippet_indexes(connection: sqlite3.Connection) -> None:
    """Create indexes that enforce case-insensitive snippet uniqueness."""
    connection.execute(
        "CREATE UNIQUE INDEX snippet_category_name_unique "
        "ON snippet(category_id, name COLLATE NOCASE)"
    )


def create_current_schema(connection: sqlite3.Connection) -> None:
    """Create the current schema in a new or empty database."""
    with connection as c:
        c.execute(
            "CREATE TABLE category ("
            "id INTEGER NOT NULL PRIMARY KEY, parent_id INTEGER, "
            "name TEXT NOT NULL CHECK (length(trim(name, "
            "char(9) || char(10) || char(11) || char(12) || "
            "char(13) || ' ')) > 0), "
            "CHECK (parent_id IS NULL OR parent_id <> id), "
            "FOREIGN KEY (parent_id) REFERENCES category (id) "
            "ON DELETE CASCADE)"
        )
        c.execute(
            "CREATE TABLE snippet ("
            "id INTEGER NOT NULL PRIMARY KEY, category_id INTEGER NOT NULL, "
            "name TEXT NOT NULL CHECK (length(trim(name, "
            "char(9) || char(10) || char(11) || char(12) || "
            "char(13) || ' ')) > 0), "
            "content TEXT NOT NULL CHECK (length(content) > 0), "
            "hotstring TEXT CHECK (hotstring IS NULL OR length(hotstring) > 0), "
            "markdown_enabled INTEGER NOT NULL DEFAULT 0 "
            "CHECK (markdown_enabled IN (0, 1)), "
            "weight INTEGER NOT NULL DEFAULT 1 "
            "CHECK (weight IN (1, 2, 3)), "
            "UNIQUE (category_id, name), "
            "FOREIGN KEY (category_id) REFERENCES category (id) "
            "ON DELETE CASCADE)"
        )
        create_category_indexes(c)
        create_snippet_indexes(c)
        c.execute(
            "CREATE UNIQUE INDEX snippet_hotstring_unique "
            "ON snippet(hotstring) "
            "WHERE hotstring IS NOT NULL"
        )
        c.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
