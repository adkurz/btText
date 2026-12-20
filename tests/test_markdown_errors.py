"""Verify that formatting failures stop each snippet workflow safely."""

import unittest
from unittest.mock import Mock, patch

import wx

from core.app_settings import AppSettings
from core.datamodel import Snippet
from core.events import EventEmitter
from core.variables import RenderedSnippet
from i18n import _
from platform_support import hotstrings, keyboard_input, windows
from ui.hotstring_controller import HotstringController
from ui.paste_controller import PasteController
from ui.snippet_editor import SnippetEditor
from ui.snippet_list import SnippetList


TARGET = windows.WindowIdentity(42, 7, 9)
CONTEXT = (42, 43, 44)


class MarkdownErrorTestCase(unittest.TestCase):
    def setUp(self):
        self.snippet = Snippet("Test", "{{clipboard}}", 1, hotstring="x", markdown_enabled=True)
        self.model = Mock()
        self.model.get_snippet.return_value = self.snippet
        self.render = Mock(return_value=RenderedSnippet("private &amp; value"))
        self.message = self.enterContext(patch.object(wx, "MessageBox"))
        self.enterContext(patch("core.rich_text.unescape", side_effect=ValueError("private")))
        self.enterContext(self.assertLogs("bttext.rich_text", level="ERROR"))

    def assert_markdown_error(self, parent):
        self.message.assert_called_once_with(
            _(
                "btText could not format this snippet as Markdown. "
                "Check the content or disable Markdown formatting."
            ),
            _("Markdown error"),
            wx.OK | wx.ICON_ERROR,
            parent,
        )

    def test_preview_keeps_editor_open(self):
        editor = Mock()
        editor.markdown_input.GetValue.return_value = True
        editor._render_variables = self.render
        with patch("ui.snippet_editor.VariablePreviewDialog") as preview:
            SnippetEditor._on_preview(editor, Mock())
        preview.assert_not_called()
        editor.EndModal.assert_not_called()
        self.assert_markdown_error(editor)

    def test_copy_leaves_clipboard_and_status_unchanged(self):
        listing = Mock(_model=self.model, _render_snippet=self.render)
        listing.get_selected_ids.return_value = [7]
        SnippetList.copy_text_to_clipboard(listing, Mock())
        listing._copy_content.assert_not_called()
        listing._ee.emit.assert_not_called()
        self.assert_markdown_error(listing)

    def test_insert_does_not_hide_or_schedule_paste(self):
        parent = Mock()
        hide = Mock()
        with patch.object(PasteController, "remember_foreground_window"):
            controller = PasteController(parent, self.model, hide, Mock(), self.render)
        controller._target_window = TARGET
        with patch.object(wx, "CallLater") as schedule:
            controller.insert_snippet(7)
        hide.assert_not_called()
        schedule.assert_not_called()
        self.assert_markdown_error(parent)

    def test_hotstring_restores_only_suppressed_enter_at_a_current_target(self):
        parent = Mock()
        session = Mock()
        controller = HotstringController(
            parent, EventEmitter(), self.model, AppSettings, Mock(), Mock(),
            self.render, clipboard_session=session,
        )
        for boundary, changed in (
            (hotstrings.VK_RETURN, False),
            (hotstrings.VK_RETURN, True),
            (hotstrings.VK_SPACE, False),
            ("?", False),
        ):
            with (
                self.subTest(boundary=boundary, changed=changed),
                patch.object(controller._hook, "_get_foreground_window", return_value=42),
                patch.object(controller._hook, "_get_input_context", return_value=CONTEXT),
                patch.object(windows, "matches_window_identity", return_value=True),
                patch.object(windows, "activate_window_identity", return_value=True),
                patch.object(keyboard_input, "send_boundary") as replay,
                patch.object(keyboard_input, "send_hotstring_replacement") as replace,
            ):
                self.message.reset_mock()
                checkpoint = hotstrings.InputCheckpoint(CONTEXT)
                if changed:
                    checkpoint.external_input.set()
                controller._expand(TARGET, self.snippet, boundary, checkpoint)
                self.assert_markdown_error(parent)
                session.prepare.assert_not_called()
                replace.assert_not_called()
                if boundary == hotstrings.VK_RETURN and not changed:
                    replay.assert_called_once_with(hotstrings.VK_RETURN)
                else:
                    replay.assert_not_called()
