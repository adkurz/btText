import unittest
from unittest.mock import ANY, Mock, patch

from core import datamodel
from core.app_settings import AppSettings
from core.events import EventEmitter
from core.hotstrings import HotstringExpansionError, HotstringMatcher
from core.variables import (
    RenderedSnippet,
    UnknownVariableError,
    VariableRenderingCancelled,
)
from core.rich_text import ClipboardContent
from platform_support import hotstrings, windows
from ui.hotstring_controller import HotstringController


def render_unchanged(text, target_window=None, markdown_enabled=False, *, on_input_requested=None):
    return RenderedSnippet(text)


TARGET = windows.WindowIdentity(handle=42, thread_id=7, process_id=9)
CHECKPOINT = hotstrings.InputCheckpoint((42, 43, 44))


class HotstringControllerTestCase(unittest.TestCase):
    def setUp(self):
        sound_patcher = patch("ui.hotstring_controller.sounds.play_sound")
        sound_patcher.start()
        self.addCleanup(sound_patcher.stop)

    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_snippet_mutations_refresh_hook_entries(self, keyboard_hook):
        ee = Mock()
        snippet = datamodel.Snippet(
            category_id=1,
            name="Greeting",
            content="Hello",
            hotstring="hello",
        )
        model = Mock()
        model.get_hotstring_snippets.return_value = [snippet]
        controller = HotstringController(
            Mock(),
            ee,
            model,
            lambda: AppSettings(),
            Mock(),
            Mock(),
            render_unchanged,
        )

        controller.refresh()

        keyboard_hook.return_value.update.assert_called_once_with({"hello": snippet})
        self.assertEqual(ee.on.call_count, 6)
        for event in ("snippet.added", "snippet.edited", "snippets.added",
                      "snippets.edited", "snippets.deleted", "category.deleted"):
            ee.on.assert_any_call(event, controller.refresh)

    @patch("ui.hotstring_controller.wx.MessageBox")
    def test_existing_conflicts_warn_once_and_can_be_corrected(self, message_box):
        ee = EventEmitter()
        model = datamodel.DataModel(ee, ":memory:")
        self.addCleanup(model.close)
        model._connection.executescript("""
            INSERT INTO category (name) VALUES ('Source'), ('Destination');
            INSERT INTO snippet (category_id, name, content, hotstring)
            VALUES (1, 'Short', 'Private text', 'abc'), (1, 'Long', 'Body', 'abc.def');
        """)
        controller = HotstringController(
            Mock(), ee, model, AppSettings, Mock(), Mock(), render_unchanged,
        )
        controller.refresh()
        message_box.assert_called_once()
        message = message_box.call_args.args[0]
        self.assertIn("abc.def", message)
        self.assertEqual(message.count("abc"), 2)
        self.assertNotIn("Private text", message)
        self.assertEqual(model.get_snippet(1).hotstring, "abc")
        self.assertEqual(model.get_snippet(2).hotstring, "abc.def")
        model.move_snippets([2], 2)
        snippet = model.get_snippet(1)
        snippet.hotstring = "other"
        model.edit_snippet(snippet)
        message_box.assert_called_once()
        matcher = controller._hook._matcher
        for character in "abc.def":
            self.assertIsNone(matcher.character(character))
        self.assertEqual(matcher.character(" ").id, 2)

    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_category_deletion_removes_subtree_hotstrings(self, keyboard_hook):
        for keep_survivor in (False, True):
            with self.subTest(keep_survivor=keep_survivor):
                ee = EventEmitter()
                model = datamodel.DataModel(ee, ":memory:")
                try:
                    root = model.add_category(datamodel.Category("Removed"))
                    child = model.add_category(
                        datamodel.Category("Child", parent_id=root.id)
                    )
                    removed = [
                        model.add_snippet(
                            datamodel.Snippet(
                                "Removed snippet", "Removed text", category.id,
                                hotstring=trigger,
                            )
                        )
                        for category, trigger in ((root, ";root"), (child, ";child"))
                    ]
                    expected = {}
                    if keep_survivor:
                        other = model.add_category(datamodel.Category("Retained"))
                        survivor = model.add_snippet(
                            datamodel.Snippet(
                                "Retained snippet", "Retained text", other.id,
                                hotstring=";retained",
                            )
                        )
                        expected[survivor.hotstring] = survivor
                    matcher = HotstringMatcher()
                    hook = keyboard_hook.return_value
                    hook.reset_mock()
                    hook.update.side_effect = matcher.update
                    controller = HotstringController(
                        Mock(), ee, model, lambda: AppSettings(), Mock(), Mock(),
                        render_unchanged,
                    )
                    controller.refresh()
                    hook.update.reset_mock()

                    model.delete_category(root.id)

                    hook.update.assert_called_once_with(expected)
                    self.assertEqual(
                        {snippet.hotstring for snippet in model.get_hotstring_snippets()},
                        set(expected),
                    )
                    for snippet in removed:
                        for character in snippet.hotstring:
                            self.assertIsNone(matcher.character(character))
                        self.assertIsNone(matcher.character(" "))
                    if keep_survivor:
                        for character in survivor.hotstring:
                            self.assertIsNone(matcher.character(character))
                        self.assertEqual(matcher.character(" "), survivor)
                finally:
                    model.close()

    @patch("ui.hotstring_controller.wx.MessageBox")
    def test_failed_reload_after_deletion_pauses_matches_until_next_save(self, message_box):
        for delete_category in (False, True):
            with self.subTest(delete_category=delete_category):
                ee = EventEmitter()
                model = datamodel.DataModel(ee, ":memory:")
                self.addCleanup(model.close)
                root = model.add_category(datamodel.Category("Root"))
                child = model.add_category(datamodel.Category("Child", parent_id=root.id))
                other = model.add_category(datamodel.Category("Other"))
                removed = model.add_snippet(
                    datamodel.Snippet("Removed", "Old text", child.id, hotstring="x")
                )
                kept = model.add_snippet(
                    datamodel.Snippet("Kept", "Current text", other.id, hotstring="y")
                )
                controller = HotstringController(
                    Mock(), ee, model, AppSettings, Mock(), Mock(), render_unchanged,
                )
                controller.refresh()
                hook = controller._hook

                def match(trigger):
                    self.assertIsNone(hook._matcher.character(trigger))
                    return hook._matcher.character(" ")

                self.assertEqual(match("x"), removed)
                checkpoint = hotstrings.InputCheckpoint((42, 43, 44))
                hook._pending_checkpoint = checkpoint
                message_box.reset_mock()
                with patch.object(
                    model, "get_hotstring_snippets",
                    side_effect=datamodel.DataModelError(
                        "database_operation_failed", "Read failed", reason="offline",
                    ),
                ):
                    if delete_category:
                        model.delete_category(root.id)
                    else:
                        model.delete_snippets([removed.id])

                self.assertEqual(model.get_hotstring_snippets(), (kept,))
                self.assertIsNone(match("x"))
                self.assertIsNone(match("y"))
                self.assertTrue(checkpoint.cancelled.is_set())
                message_box.assert_called_once()
                self.assertIn("offline", message_box.call_args.args[0])

                kept.content = "Updated text"
                model.edit_snippet(kept)
                self.assertIsNone(match("x"))
                self.assertEqual(match("y"), kept)
                message_box.assert_called_once()

    @patch("ui.hotstring_controller.wx.MessageBox")
    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_start_failure_is_reported(self, keyboard_hook, message_box):
        keyboard_hook.return_value.start.side_effect = OSError("hook unavailable")
        controller = HotstringController(
            Mock(),
            Mock(),
            Mock(),
            lambda: AppSettings(),
            Mock(),
            Mock(),
            render_unchanged,
        )

        self.assertFalse(controller.start())

        message_box.assert_called_once()

    @patch("ui.hotstring_controller.wx.CallAfter")
    @patch("ui.hotstring_controller.windows.is_external_window")
    @patch("ui.hotstring_controller.windows.get_window_identity")
    @patch("ui.hotstring_controller.windows.get_foreground_window")
    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_match_from_external_window_is_queued_on_ui_thread(
        self,
        keyboard_hook,
        get_foreground_window,
        get_window_identity,
        is_external_window,
        call_after,
    ):
        get_foreground_window.return_value = 42
        get_window_identity.return_value = TARGET
        is_external_window.return_value = True
        controller = HotstringController(
            Mock(),
            Mock(),
            Mock(),
            lambda: AppSettings(),
            Mock(),
            Mock(),
            render_unchanged,
        )
        snippet = Mock()

        queued = controller._queue_expansion(snippet, 32, CHECKPOINT)

        self.assertTrue(queued)
        call_after.assert_called_once_with(
            controller._run_queued_expansion,
            TARGET,
            snippet,
            32,
            CHECKPOINT,
        )

    @patch("ui.hotstring_controller.sounds.play_sound")
    @patch("ui.hotstring_controller.hotstring_expansion.expand_hotstring")
    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_expansion_restores_clipboard_and_notifies_when_enabled(
        self,
        keyboard_hook,
        expand_hotstring,
        play_sound,
    ):
        pending = Mock()
        expand_hotstring.return_value = pending
        schedule_restore = Mock()
        notify = Mock()
        settings = AppSettings(
            notify_hotstring_expansion=True,
            play_hotstring_sound=True,
        )
        controller = HotstringController(
            Mock(),
            Mock(),
            Mock(),
            lambda: settings,
            schedule_restore,
            notify,
            render_unchanged,
        )
        snippet = datamodel.Snippet(
            category_id=1,
            name="Greeting",
            content="Hello",
            hotstring="hello",
        )

        controller._expand(TARGET, snippet, 32, CHECKPOINT)

        expand_hotstring.assert_called_once_with(
            TARGET, ClipboardContent("Hello"), 6, hotstrings.VK_SPACE,
            session=controller._clipboard_session, on_prepare_failure=ANY,
            is_current=ANY, is_target_current=ANY, target_focus=None,
        )
        schedule_restore.assert_called_once_with(pending)
        notify.assert_called_once_with(snippet)
        play_sound.assert_called_once_with("hotstring.wav")

    @patch("ui.hotstring_controller.sounds.play_sound")
    @patch("ui.hotstring_controller.hotstring_expansion.expand_hotstring")
    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_disabled_sound_is_not_played(
        self,
        keyboard_hook,
        expand_hotstring,
        play_sound,
    ):
        expand_hotstring.return_value = Mock()
        controller = HotstringController(
            Mock(),
            Mock(),
            Mock(),
            lambda: AppSettings(play_hotstring_sound=False),
            Mock(),
            Mock(),
            render_unchanged,
        )
        snippet = datamodel.Snippet(
            category_id=1,
            name="Greeting",
            content="Hello",
            hotstring="hello",
        )

        controller._expand(TARGET, snippet, 32, CHECKPOINT)

        play_sound.assert_not_called()

    @patch("ui.hotstring_controller.hotstring_expansion.expand_hotstring")
    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_variable_text_is_resolved_before_hotstring_expansion(
        self,
        keyboard_hook,
        expand_hotstring,
    ):
        pending = Mock()
        expand_hotstring.return_value = pending
        render_snippet = Mock(
            return_value=RenderedSnippet("Today is 6. August 2026.")
        )
        controller = HotstringController(
            Mock(),
            Mock(),
            Mock(),
            lambda: AppSettings(),
            Mock(),
            Mock(),
            render_snippet,
        )
        snippet = datamodel.Snippet(
            category_id=1,
            name="Dated greeting",
            content="Today is {{date:long}}.",
            hotstring="dated",
        )

        controller._expand(TARGET, snippet, 32, CHECKPOINT)

        render_snippet.assert_called_once_with(
            "Today is {{date:long}}.",
            42,
            False,
            on_input_requested=ANY,
        )
        expand_hotstring.assert_called_once_with(
            TARGET,
            ClipboardContent("Today is 6. August 2026."),
            6,
            hotstrings.VK_SPACE,
            session=controller._clipboard_session, on_prepare_failure=ANY,
            is_current=ANY, is_target_current=ANY, target_focus=None,
        )

    @patch("ui.hotstring_controller.keyboard_input.move_cursor_left")
    @patch("ui.hotstring_controller.hotstring_expansion.expand_hotstring")
    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_cursor_moves_across_suffix_and_preserved_boundary(
        self,
        keyboard_hook,
        expand_hotstring,
        move_cursor_left,
    ):
        expand_hotstring.return_value = Mock()
        controller = HotstringController(
            Mock(),
            Mock(),
            Mock(),
            lambda: AppSettings(preserve_hotstring_boundary=True),
            Mock(),
            Mock(),
            Mock(return_value=RenderedSnippet("ABC", 2)),
        )
        snippet = datamodel.Snippet(
            category_id=1,
            name="Cursor",
            content="A{{cursor}}BC",
            hotstring="cursor",
        )

        controller._expand(TARGET, snippet, 32, CHECKPOINT)

        move_cursor_left.assert_called_once_with(3)

    @patch("ui.hotstring_controller.show_variable_error")
    @patch("ui.hotstring_controller.hotstring_expansion.replay_suppressed_boundary")
    @patch("ui.hotstring_controller.hotstring_expansion.expand_hotstring")
    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_variable_error_does_not_expand_hotstring(
        self,
        keyboard_hook,
        expand_hotstring,
        replay_boundary,
        show_error,
    ):
        render_snippet = Mock(
            side_effect=UnknownVariableError(
                "variable_unknown",
                "Unknown variable {name}",
                name="missing",
                position=0,
            )
        )
        controller = HotstringController(
            Mock(),
            Mock(),
            Mock(),
            lambda: AppSettings(),
            Mock(),
            Mock(),
            render_snippet,
        )
        snippet = datamodel.Snippet(
            category_id=1,
            name="Broken",
            content="{{missing}}",
            hotstring="broken",
        )

        controller._expand(TARGET, snippet, hotstrings.VK_RETURN, CHECKPOINT)

        expand_hotstring.assert_not_called()
        replay_boundary.assert_called_once_with(TARGET, hotstrings.VK_RETURN, is_current=ANY, is_target_current=ANY, target_focus=None)
        show_error.assert_called_once()

    @patch("ui.hotstring_controller.show_variable_error")
    @patch("ui.hotstring_controller.hotstring_expansion.replay_suppressed_boundary")
    @patch("ui.hotstring_controller.hotstring_expansion.expand_hotstring")
    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_cancelled_input_restores_boundary_without_expanding(
        self,
        keyboard_hook,
        expand_hotstring,
        replay_boundary,
        show_error,
    ):
        controller = HotstringController(
            Mock(),
            Mock(),
            Mock(),
            lambda: AppSettings(),
            Mock(),
            Mock(),
            Mock(side_effect=VariableRenderingCancelled()),
        )
        snippet = datamodel.Snippet(
            category_id=1,
            name="Interactive",
            content="{{input:Customer number}}",
            hotstring="customer",
        )

        controller._expand(TARGET, snippet, hotstrings.VK_RETURN, CHECKPOINT)

        expand_hotstring.assert_not_called()
        replay_boundary.assert_called_once_with(TARGET, hotstrings.VK_RETURN, is_current=ANY, is_target_current=ANY, target_focus=None)
        show_error.assert_not_called()

    @patch("ui.hotstring_controller.wx.MessageBox")
    @patch("ui.hotstring_controller.format_user_error")
    @patch("ui.hotstring_controller.hotstring_expansion.replay_suppressed_boundary")
    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_cancelled_input_reports_boundary_replay_failure(
        self,
        keyboard_hook,
        replay_boundary,
        format_user_error,
        message_box,
    ):
        error = HotstringExpansionError(
            "hotstring_target_window_activation_failed",
            "The active window could not be activated.",
        )
        replay_boundary.side_effect = error
        format_user_error.return_value = (
            "Das aktive Fenster konnte nicht aktiviert werden."
        )
        controller = HotstringController(
            Mock(),
            Mock(),
            Mock(),
            lambda: AppSettings(),
            Mock(),
            Mock(),
            Mock(side_effect=VariableRenderingCancelled()),
        )
        snippet = datamodel.Snippet(
            category_id=1,
            name="Interactive",
            content="{{input:Customer number}}",
            hotstring="customer",
        )

        controller._expand(TARGET, snippet, hotstrings.VK_RETURN, CHECKPOINT)

        replay_boundary.assert_called_once_with(TARGET, hotstrings.VK_RETURN, is_current=ANY, is_target_current=ANY, target_focus=None)
        format_user_error.assert_called_once_with(error)
        message_box.assert_called_once()

    @patch("ui.hotstring_controller.wx.MessageBox")
    @patch("ui.hotstring_controller.format_user_error")
    @patch("ui.hotstring_controller.hotstring_expansion.expand_hotstring")
    @patch("ui.hotstring_controller.hotstrings.KeyboardHook")
    def test_structured_expansion_failure_is_localized_without_scheduling_restore(
        self,
        keyboard_hook,
        expand_hotstring,
        format_user_error,
        message_box,
    ):
        error = HotstringExpansionError(
            "hotstring_target_window_missing",
            "The active window no longer exists.",
        )
        expand_hotstring.side_effect = error
        format_user_error.return_value = (
            "Das aktive Fenster ist nicht mehr vorhanden."
        )
        schedule_restore = Mock()
        controller = HotstringController(
            Mock(),
            Mock(),
            Mock(),
            lambda: AppSettings(),
            schedule_restore,
            Mock(),
            render_unchanged,
        )
        snippet = datamodel.Snippet(
            category_id=1,
            name="Greeting",
            content="Hello",
            hotstring="hello",
        )

        controller._expand(TARGET, snippet, 32, CHECKPOINT)

        schedule_restore.assert_not_called()
        format_user_error.assert_called_once_with(error)
        message_box.assert_called_once()


if __name__ == "__main__":
    unittest.main()
