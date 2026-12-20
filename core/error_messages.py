"""Localize structured application errors for presentation in the UI."""

from collections.abc import Callable
from typing import Any

from i18n import _
from core.user_errors import UserFacingError


ErrorFormatter = Callable[[dict[str, Any]], str]


def _format_reason(reason: object) -> str:
    """Localize a nested structured reason or preserve a system diagnostic."""
    if isinstance(reason, BaseException):
        return format_user_error(reason)
    return str(reason)


def _format_database_open_failed(parameters: dict[str, Any]) -> str:
    # Translators: Startup error when the snippet database cannot be opened.
    # {reason} is a technical SQLite or operating-system message.
    return _("The database could not be opened: {reason}").format(
        reason=_format_reason(parameters["reason"])
    )


def _format_database_operation_failed(parameters: dict[str, Any]) -> str:
    # Translators: Runtime error when an already-open snippet database can no
    # longer complete a read or write. {reason} is a technical SQLite message.
    return _("The database operation failed: {reason}").format(
        reason=_format_reason(parameters["reason"])
    )


def _format_database_schema_incomplete(parameters: dict[str, Any]) -> str:
    # Translators: Startup error for a damaged or incomplete snippet database.
    # {missing_tables} is a comma-separated list of technical table names.
    return _(
        "The database schema is incomplete. Missing table(s): "
        "{missing_tables}."
    ).format(**parameters)


def _format_database_version_too_new(parameters: dict[str, Any]) -> str:
    # Translators: Startup error when the database comes from a newer btText and
    # cannot be safely read. Both placeholders are integer schema versions.
    return _(
        "The database was created by a newer version of btText and cannot be "
        "opened. Database schema version: {database_version}; supported "
        "version: {supported_version}."
    ).format(**parameters)


def _format_database_columns_missing(parameters: dict[str, Any]) -> str:
    # Translators: Startup error for an incomplete snippet database.
    # {missing_columns} lists technical table.column names, separated by commas.
    return _(
        "The database schema is incomplete. Missing column(s): "
        "{missing_columns}."
    ).format(**parameters)


def _format_database_migration_unavailable(parameters: dict[str, Any]) -> str:
    # Translators: Startup error when btText cannot upgrade an older database.
    # {database_version} is its integer schema version.
    return _(
        "No database migration is available from schema version "
        "{database_version}."
    ).format(**parameters)


def _format_database_migration_failed(parameters: dict[str, Any]) -> str:
    # Translators: Startup error when a database upgrade did not reach its target
    # version. The migration name is technical; both versions are integers.
    return _(
        "Database migration {migration_name} did not advance the schema from "
        "version {old_version} to version {new_version}."
    ).format(**parameters)


def _format_category_not_found(parameters: dict[str, Any]) -> str:
    # Translators: Error after a category disappeared before an operation could
    # finish. {id} is its internal integer database ID.
    return _("The category with ID {id} no longer exists.").format(**parameters)


def _format_snippet_not_found(parameters: dict[str, Any]) -> str:
    # Translators: Error after a snippet disappeared before an operation could
    # finish. {id} is its internal integer database ID.
    return _("The snippet with ID {id} no longer exists.").format(**parameters)


def _format_settings_read_failed(parameters: dict[str, Any]) -> str:
    # Translators: Startup error when btText cannot load its settings file.
    # {reason} is a localized validation or operating-system error.
    return _("The settings file could not be read: {reason}").format(
        reason=_format_reason(parameters["reason"])
    )


def _format_settings_save_failed(parameters: dict[str, Any]) -> str:
    # Translators: Error when btText cannot persist changed settings.
    # {reason} is a localized validation or operating-system error.
    return _("The settings file could not be saved: {reason}").format(
        reason=_format_reason(parameters["reason"])
    )


_FORMATTERS: dict[str, ErrorFormatter] = {
    # Translators: Hotstring expansion failed because its target application
    # window was closed before btText could replace the typed abbreviation.
    "hotstring_target_window_missing": lambda parameters: _(
        "The active window no longer exists."
    ),
    # Translators: Hotstring expansion failed because Windows did not allow
    # btText to return focus to the target application window.
    "hotstring_target_window_activation_failed": lambda parameters: _(
        "The active window could not be activated."
    ),
    # Translators: Manual snippet insertion failed because the previously active
    # target window was closed before btText could paste into it.
    "paste_target_window_missing": lambda parameters: _(
        "The previously active window no longer exists."
    ),
    # Translators: Manual snippet insertion failed because Windows did not allow
    # btText to return focus to the previously active target window.
    "paste_target_window_activation_failed": lambda parameters: _(
        "The previously active window could not be activated."
    ),
    # Translators: Another clipboard item replaced the prepared snippet before
    # manual insertion or hotstring expansion. No keystrokes were sent.
    "paste_clipboard_changed": lambda parameters: _(
        "The clipboard contents changed. The snippet was not pasted."
    ),
    # Translators: Clipboard access failed before a manual paste or hotstring
    # expansion, so btText could not verify the prepared snippet.
    "paste_clipboard_unavailable": lambda parameters: _(
        "btText could not check the clipboard. The snippet was not pasted."
    ),
    "database_open_failed": _format_database_open_failed,
    "database_operation_failed": _format_database_operation_failed,
    # Translators: Database-opening error shown when a configured or selected
    # file was removed or is no longer reachable.
    "database_file_missing": lambda parameters: _(
        "The selected database file does not exist."
    ),
    # Translators: Fatal startup error when SQLite cannot enforce relationships
    # between categories and snippets.
    "database_foreign_keys_unavailable": lambda parameters: _(
        "SQLite foreign-key support could not be enabled."
    ),
    # Translators: Fatal startup error when stored records refer to missing
    # categories or otherwise violate a database foreign-key relationship.
    "database_foreign_key_violation": lambda parameters: _(
        "The database contains records with invalid relationships."
    ),
    # Translators: {table} is the technical name of a database table.
    "database_primary_key_invalid": lambda parameters: _(
        "The database could not be opened. The table {table} requires an "
        "automatically generated integer primary key named id."
    ).format(**parameters),
    # Translators: {column} is a table.column name. Keep category.id unchanged.
    "database_foreign_key_invalid": lambda parameters: _(
        "The database could not be opened. The foreign key from {column} to "
        "category.id is missing or does not enforce cascading deletion."
    ).format(**parameters),
    # Translators: A required uniqueness rule for category names is missing.
    "database_category_names_not_unique": lambda parameters: _(
        "The database does not enforce unique category names at each level "
        "regardless of letter case."
    ),
    # Translators: A required uniqueness rule for snippet names is missing.
    "database_snippet_names_not_unique": lambda parameters: _(
        "The database does not enforce unique snippet names in each category "
        "regardless of letter case."
    ),
    # Translators: The database must distinguish uppercase and lowercase hotstrings.
    "database_hotstring_index_invalid": lambda parameters: _(
        "The database does not enforce case-sensitive uniqueness for hotstrings."
    ),
    # Translators: A stored Markdown flag has a value other than zero or one.
    "database_snippet_markdown_invalid": lambda parameters: _(
        "The database contains a snippet with an invalid Markdown setting."
    ),
    # Translators: {maximum} is the maximum permitted number of characters.
    "database_hotstring_invalid": lambda parameters: _(
        "The database contains an invalid hotstring. Hotstrings must contain "
        "1 to {maximum} characters and cannot contain whitespace or null characters."
    ).format(**parameters),
    # Translators: Fatal startup error when category parent relationships form
    # a loop instead of a valid tree.
    "database_category_cycle": lambda parameters: _(
        "The database contains a cycle in the category hierarchy."
    ),
    "database_schema_incomplete": _format_database_schema_incomplete,
    "database_columns_missing": _format_database_columns_missing,
    "database_version_too_new": _format_database_version_too_new,
    "database_migration_unavailable": _format_database_migration_unavailable,
    "database_migration_failed": _format_database_migration_failed,
    # Translators: The database layout cannot safely be migrated.
    "database_migration_schema_mismatch": lambda parameters: _(
        "The database structure does not match its schema version. "
        "The database was left unchanged."
    ),
    # Translators: A backup is required before upgrading a database.
    # {reason} is the operating system or SQLite error.
    "database_migration_backup_failed": lambda parameters: _(
        "The database could not be backed up before migration. "
        "The database was left unchanged.\n\n{reason}"
    ).format(**parameters),
    # Translators: Fatal startup error describing category records without names.
    "database_category_name_missing": lambda parameters: _(
        "The database contains categories without a name."
    ),
    # Translators: Fatal migration error for category names that are empty or
    # consist only of spaces.
    "database_category_name_empty": lambda parameters: _(
        "The database contains categories with an empty name."
    ),
    # Translators: Fatal migration error when a category refers to itself as
    # its parent.
    "database_category_own_parent": lambda parameters: _(
        "The database contains a category that is its own parent."
    ),
    # Translators: Fatal migration error for snippet names that are empty or
    # consist only of spaces.
    "database_snippet_name_empty": lambda parameters: _(
        "The database contains snippets with an empty name."
    ),
    # Translators: Fatal migration error for snippets whose reusable text is
    # empty.
    "database_snippet_content_empty": lambda parameters: _(
        "The database contains snippets with empty content."
    ),
    # Translators: Fatal startup error for snippet records whose numeric
    # search-ranking weight is outside the supported range.
    "database_snippet_weight_invalid": lambda parameters: _(
        "The database contains snippets with an invalid weight."
    ),
    # Translators: Fatal startup error for duplicate snippet names in one category.
    "database_snippet_names_duplicate": lambda parameters: _(
        "The database contains duplicate snippet names in a category."
    ),
    # Translators: Fatal migration error when two snippets in one category have
    # names that differ only in uppercase or lowercase letters.
    "database_snippet_names_duplicate_case_insensitive": lambda parameters: _(
        "The database contains snippet names that differ only in letter case "
        "within the same category."
    ),
    # Translators: Fatal startup error for snippets without an existing category.
    "database_snippet_category_missing": lambda parameters: _(
        "The database contains snippets without a category."
    ),
    "category_not_found": _format_category_not_found,
    "snippet_not_found": _format_snippet_not_found,
    # Translators: Validation error when a sibling category already uses this name.
    "category_name_duplicate": lambda parameters: _(
        "A category with this name already exists at this level."
    ),
    # Translators: Internal error for an unsaved category without a database ID.
    "category_id_missing": lambda parameters: _(
        "The category has no ID."
    ),
    # Translators: Error when the intended parent category was deleted meanwhile.
    "category_parent_missing": lambda parameters: _(
        "The parent category no longer exists."
    ),
    # Translators: Validation error preventing a category being its own parent.
    "category_own_parent": lambda parameters: _(
        "A category cannot be its own parent."
    ),
    # Translators: Validation error preventing a move into the category's subtree.
    "category_move_into_descendant": lambda parameters: _(
        "A category cannot be moved below one of its descendants."
    ),
    # Translators: Validation error preventing recursive copying into the same
    # category subtree.
    "category_copy_into_descendant": lambda parameters: _(
        "A category cannot be copied into itself or one of its descendants."
    ),
    # Translators: Validation error for an empty category or snippet name.
    "entity_name_empty": lambda parameters: _(
        "The name must not be empty."
    ),
    # Translators: Validation error when a snippet has no insertion text.
    "snippet_content_empty": lambda parameters: _(
        "The content must not be empty."
    ),
    # Translators: Error when the snippet's selected category was deleted meanwhile.
    "snippet_category_missing": lambda parameters: _(
        "The selected category no longer exists."
    ),
    # Translators: Validation error when a snippet name is already used in the
    # same category.
    "snippet_name_duplicate": lambda parameters: _(
        "A snippet with this name already exists in this category."
    ),
    # Translators: Validation error for a snippet search-ranking weight outside
    # the allowed choices.
    "snippet_weight_invalid": lambda parameters: _(
        "The selected weight is not allowed."
    ),
    # Translators: Validation error when a hotstring contains a space, tab, or
    # another whitespace character.
    "snippet_hotstring_whitespace": lambda parameters: _(
        "The hotstring must not contain whitespace."
    ),
    # Translators: {other} is the existing hotstring of snippet {name}.
    # Typing {character} would expand {shorter} before completing {longer}.
    "snippet_hotstring_conflict": lambda parameters: _(
        "The snippet “{name}” already uses “{other}”. When you type “{longer}”, "
        "the character “{character}” would trigger “{shorter}”. "
        "Choose a different hotstring."
    ).format(**parameters),
    # Translators: A null character cannot be used in a hotstring.
    "snippet_hotstring_null": lambda parameters: _(
        "The hotstring must not contain a null character."
    ),
    # Translators: Validation error for a hotstring exceeding the supported
    # length. {maximum} is the maximum number of characters.
    "snippet_hotstring_too_long": lambda parameters: _(
        "The hotstring must not exceed {maximum} characters."
    ).format(**parameters),
    # Translators: Validation error when another snippet already uses the same
    # global hotstring.
    "snippet_hotstring_duplicate": lambda parameters: _(
        "This hotstring is already assigned to another snippet."
    ),
    # Translators: Internal error for an unsaved snippet without a database ID.
    "snippet_id_missing": lambda parameters: _(
        "The snippet has no ID."
    ),
    # Translators: Error when braces or another part of a snippet variable are
    # malformed. {position} is a zero-based character position in the snippet.
    "variable_syntax_invalid": lambda parameters: _(
        "The snippet contains invalid variable syntax at position {position}."
    ).format(**parameters),
    # Translators: Error when a snippet variable has an invalid technical name.
    # {position} is a zero-based character position in the snippet.
    "variable_name_invalid": lambda parameters: _(
        "The snippet contains an invalid variable name at position {position}."
    ).format(**parameters),
    # Translators: Error when a snippet refers to a variable that btText does not
    # provide. {name} is the language-independent technical variable name.
    "variable_unknown": lambda parameters: _(
        "The variable '{name}' is not available."
    ).format(**parameters),
    # Translators: Error when a known snippet variable fails while resolving.
    # {name} is the language-independent technical variable name.
    "variable_resolution_failed": lambda parameters: _(
        "The variable '{name}' could not be resolved."
    ).format(**parameters),
    # Translators: Error when a variable receives more format arguments than it
    # supports. {name} is the language-independent technical variable name.
    "variable_argument_count_invalid": lambda parameters: _(
        "The variable '{name}' accepts at most one format."
    ).format(**parameters),
    # Translators: Error when a context variable receives an argument although
    # it supports only its parameterless form. {name} is its technical name.
    "variable_arguments_unsupported": lambda parameters: _(
        "The variable '{name}' does not accept arguments."
    ).format(**parameters),
    # Translators: Error for an unsupported date or time variable format.
    # {format} and {name} are language-independent technical identifiers.
    "variable_format_invalid": lambda parameters: _(
        "The format '{format}' is not supported for the variable '{name}'."
    ).format(**parameters),
    # Translators: Error when a contextual variable is previewed or resolved
    # where its source is unavailable. {name} is its technical name.
    "variable_context_unavailable": lambda parameters: _(
        "The context required by the variable '{name}' is not available."
    ).format(**parameters),
    # Translators: Error when {{app}} cannot identify the target executable.
    "variable_target_application_unavailable": lambda parameters: _(
        "The target application could not be identified."
    ),
    # Translators: Validation error for {{input:Label}}. The technical variable
    # name remains English in every user-interface language.
    "variable_input_label_required": lambda parameters: _(
        "The variable 'input' requires exactly one non-empty label."
    ),
    # Translators: Validation error when a snippet contains {{cursor}} more
    # than once. The technical variable name remains English.
    "variable_occurrence_limit": lambda parameters: _(
        "The variable '{name}' may occur only once in a snippet."
    ).format(**parameters),
    # Translators: Validation error when {{cursor}} is combined with Markdown.
    # The technical variable name remains English in every interface language.
    "variable_cursor_markdown_unsupported": lambda parameters: _(
        "The variable 'cursor' cannot be used when Markdown formatting is "
        "enabled. Disable Markdown formatting or remove the variable."
    ),
    # Translators: Formatting failed after resolving the snippet's variables.
    "markdown_rendering_failed": lambda parameters: _(
        "btText could not format this snippet as Markdown. "
        "Check the content or disable Markdown formatting."
    ),
    # Translators: Validation error when a global shortcut contains an
    # unsupported keyboard key.
    "hotkey_key_unsupported": lambda parameters: _(
        "The shortcut contains an unsupported key."
    ),
    # Translators: Validation error when a global shortcut has no Ctrl, Shift,
    # Alt, or Windows modifier.
    "hotkey_modifier_required": lambda parameters: _(
        "The shortcut requires at least one modifier."
    ),
    # Translators: Validation error when a shortcut from settings cannot be parsed.
    "hotkey_format_invalid": lambda parameters: _(
        "The shortcut has an invalid format."
    ),
    # Translators: Validation error when a shortcut repeats the same modifier.
    "hotkey_modifier_duplicate": lambda parameters: _(
        "The shortcut contains a duplicate modifier."
    ),
    # Translators: Validation error when a shortcut has zero or multiple main keys.
    "hotkey_key_count_invalid": lambda parameters: _(
        "The shortcut must contain exactly one key."
    ),
    # Translators: Validation error when a key cannot be used for a global shortcut.
    "hotkey_key_unusable": lambda parameters: _(
        "This key cannot be used as a shortcut."
    ),
    # Translators: Settings error when the selected UI language has no installed
    # gettext catalog.
    "language_catalog_unavailable": lambda parameters: _(
        "No translation catalog is available for the selected language."
    ),
    # Translators: Startup warning after a damaged translation catalog forced
    # btText to continue in English. {language} is a locale code such as de;
    # {reason} is a technical catalog-loading error.
    "language_catalog_load_failed": lambda parameters: _(
        "The translation catalog for {language} could not be loaded. btText "
        "will continue in English.\n\n{reason}"
    ).format(
        language=parameters["language"],
        reason=_format_reason(parameters["reason"]),
    ),
    # Translators: Settings error when the saved UI language code is malformed.
    "language_format_invalid": lambda parameters: _(
        "The language setting has an invalid format."
    ),
    "settings_read_failed": _format_settings_read_failed,
    "settings_save_failed": _format_settings_save_failed,
}


def format_user_error(error: BaseException) -> str:
    """Return a localized user-facing representation of ``error``."""
    if not isinstance(error, UserFacingError):
        return str(error)
    formatter = _FORMATTERS.get(error.code)
    if formatter is None:
        # Translators: Safe fallback when no specific localized application-error
        # message is available.
        return _("An unexpected application error occurred.")
    return formatter(error.parameters)
