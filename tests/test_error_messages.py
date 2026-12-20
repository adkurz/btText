import ast
import gettext
import tempfile
import unittest
from pathlib import Path

import i18n
from core.app_settings import SettingsError, SettingsStore
from core.datamodel import (
    CategoryValidationError, DataModelError, EntityNotFoundError,
    SnippetValidationError,
)
from core.error_messages import _FORMATTERS, format_user_error
from core.hotstrings import HotstringExpansionError
from core.user_errors import UserFacingError
from platform_support.clipboard_paste import PasteTargetError


class MappingTranslations(gettext.NullTranslations):
    def __init__(self, messages):
        super().__init__()
        self.messages = messages

    def gettext(self, message):
        return self.messages.get(message, message)


class ErrorMessagesTestCase(unittest.TestCase):
    def tearDown(self):
        i18n.initialize("en", "missing-locale-directory")

    def test_model_error_is_formatted_from_code_and_parameters(self):
        error = EntityNotFoundError(
            "category_not_found",
            "Category with ID {id} does not exist",
            id=42,
        )

        self.assertEqual(
            format_user_error(error),
            "The category with ID 42 no longer exists.",
        )

    def test_model_error_is_translated_only_at_ui_boundary(self):
        source = "A category with this name already exists at this level."
        i18n._translation = MappingTranslations(
            {source: "Eine Kategorie mit diesem Namen ist hier bereits vorhanden."}
        )
        error = CategoryValidationError(
            "category_name_duplicate",
            "A category with this name already exists at this level",
        )

        self.assertEqual(
            str(error),
            "A category with this name already exists at this level",
        )
        self.assertEqual(
            format_user_error(error),
            "Eine Kategorie mit diesem Namen ist hier bereits vorhanden.",
        )

    def test_settings_error_localizes_a_structured_nested_reason(self):
        outer_source = "The settings file could not be read: {reason}"
        reason_source = "The shortcut requires at least one modifier."
        i18n._translation = MappingTranslations(
            {
                outer_source: "Die Einstellungsdatei konnte nicht gelesen werden: {reason}",
                reason_source: "Das Tastenkürzel benötigt eine Modifikatortaste.",
            }
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            settings_file = Path(temporary_directory) / "settings.ini"
            settings_file.write_text(
                "[hotkeys]\ntoggle_window = T\n",
                encoding="utf-8",
            )

            with self.assertRaises(SettingsError) as context:
                SettingsStore(settings_file).load()

        self.assertEqual(context.exception.code, "settings_read_failed")
        self.assertEqual(
            format_user_error(context.exception),
            "Die Einstellungsdatei konnte nicht gelesen werden: "
            "Das Tastenkürzel benötigt eine Modifikatortaste.",
        )

    def test_missing_database_columns_are_localized_with_technical_names(self):
        source = (
            "The database schema is incomplete. Missing column(s): {missing_columns}."
        )
        i18n._translation = MappingTranslations(
            {source: "Das Datenbankschema ist unvollständig. Fehlende Spalte(n): {missing_columns}."}
        )
        error = DataModelError(
            "database_columns_missing", source,
            missing_columns="category.parent_id, snippet.content",
        )

        self.assertEqual(
            format_user_error(error),
            "Das Datenbankschema ist unvollständig. Fehlende Spalte(n): "
            "category.parent_id, snippet.content.",
        )

    def test_hotstring_length_error_is_localized_with_its_limit(self):
        source = "The hotstring must not exceed {maximum} characters."
        i18n._translation = MappingTranslations(
            {source: "Der Hotstring darf höchstens {maximum} Zeichen lang sein."}
        )
        error = SnippetValidationError(
            "snippet_hotstring_too_long", source, maximum=256,
        )

        self.assertEqual(
            format_user_error(error),
            "Der Hotstring darf höchstens 256 Zeichen lang sein.",
        )

    def test_unknown_structured_error_uses_safe_fallback(self):
        error = UserFacingError(
            "future_error",
            "Internal diagnostic that must not be shown",
        )

        self.assertEqual(
            format_user_error(error),
            "An unexpected application error occurred.",
        )

    def test_hotstring_target_error_is_translated_at_ui_boundary(self):
        source = "The active window no longer exists."
        i18n._translation = MappingTranslations(
            {source: "Das aktive Fenster ist nicht mehr vorhanden."}
        )
        error = HotstringExpansionError(
            "hotstring_target_window_missing",
            source,
        )

        self.assertEqual(str(error), source)
        self.assertEqual(
            format_user_error(error),
            "Das aktive Fenster ist nicht mehr vorhanden.",
        )

    def test_paste_target_error_is_translated_at_ui_boundary(self):
        source = "The previously active window no longer exists."
        i18n._translation = MappingTranslations(
            {source: "Das zuvor aktive Fenster ist nicht mehr vorhanden."}
        )
        error = PasteTargetError(
            "paste_target_window_missing",
            source,
        )

        self.assertEqual(str(error), source)
        self.assertEqual(
            format_user_error(error),
            "Das zuvor aktive Fenster ist nicht mehr vorhanden.",
        )

    def test_catalog_load_error_explains_english_fallback(self):
        error = i18n.LanguageError(
            "language_catalog_load_failed",
            "The translation catalog for {language} could not be loaded: " "{reason}",
            language="de",
            reason=OSError("damaged catalog"),
        )

        self.assertEqual(
            format_user_error(error),
            "The translation catalog for de could not be loaded. btText will "
            "continue in English.\n\ndamaged catalog",
        )

    def test_every_declared_application_error_has_a_ui_formatter(self):
        error_constructors = {
            "CategoryValidationError",
            "DataModelError",
            "EntityNotFoundError",
            "HotkeyError",
            "HotstringExpansionError",
            "LanguageError",
            "MarkdownRenderingError",
            "SettingsError",
            "SnippetValidationError",
            "UnknownVariableError",
            "VariableResolutionError",
            "VariableSyntaxError",
        }
        declared_codes = set()
        project_root = Path(__file__).resolve().parents[1]
        for relative_file in (
            "core/app_settings.py",
            "core/database_schema.py",
            "core/datamodel.py",
            "core/migrations.py",
            "core/hotstrings.py",
            "core/rich_text.py",
            "core/shortcuts.py",
            "core/variables.py",
            "core/builtin_variables.py",
            "i18n.py",
        ):
            tree = ast.parse((project_root / relative_file).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in error_constructors
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                ):
                    continue
                declared_codes.add(node.args[0].value)

        self.assertLessEqual(declared_codes, set(_FORMATTERS))


if __name__ == "__main__":
    unittest.main()
