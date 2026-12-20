"""Regression coverage for overlapping manual and hotstring paste operations."""

import unittest
from types import MethodType
from unittest.mock import Mock, patch

import wx

from core.app_settings import AppSettings
from core.builtin_variables import create_builtin_variable_engine
from core.datamodel import Snippet
from core.rich_text import ClipboardContent
from core.variables import RenderedSnippet
from platform_support import clipboard, clipboard_paste, clipboard_snapshot
from platform_support import hotstring_expansion, hotstrings
from platform_support.clipboard_paste import ClipboardPasteSession
from platform_support.clipboard_snapshot import ClipboardSnapshot, _ClipboardFormatCopy
from platform_support.windows import WindowIdentity
from ui.hotstring_controller import HotstringController
from ui.main_frame import MainFrame
from ui.paste_controller import PasteController
from ui.variable_resolver import SnippetVariableResolver


TARGET = WindowIdentity(handle=123, thread_id=7, process_id=9)


class ClipboardPasteSessionTestCase(unittest.TestCase):
    def setUp(self):
        self.original = {
            clipboard.CF_UNICODETEXT: "original\0".encode("utf-16-le"),
            clipboard._HTML_FORMAT: b"original HTML\0",
            clipboard._RTF_FORMAT: b"original RTF\0",
        }
        self.formats = dict(self.original)
        self.locked = False
        self.sequence = 100
        self.fail_next_write = False
        self.fail_next_open = False
        self.fail_open = False
        self.session = ClipboardPasteSession()
        self.enterContext(patch.object(clipboard, "_open_clipboard", side_effect=self._open))
        self.enterContext(patch.object(clipboard, "_read_open_clipboard_text", side_effect=self._read_live_text))
        self.enterContext(patch.object(clipboard_snapshot, "_read_open_clipboard_text", side_effect=self._read_live_text))
        self.enterContext(patch.object(clipboard.user32, "CreateWindowExW", return_value=123))
        self.enterContext(patch.object(clipboard.user32, "DestroyWindow", return_value=True))
        self.enterContext(patch.object(clipboard.user32, "CloseClipboard", side_effect=self._close))
        self.enterContext(patch.object(clipboard.user32, "EmptyClipboard", side_effect=self._empty))
        self.enterContext(patch.object(clipboard.user32, "GetClipboardSequenceNumber", side_effect=self._sequence))
        self.enterContext(patch.object(clipboard_paste, "_open_clipboard", side_effect=self._open))
        self.enterContext(patch.object(clipboard_snapshot, "_open_clipboard", side_effect=self._open))
        self.enterContext(patch.object(clipboard_snapshot, "_copy_open_clipboard_formats", side_effect=self._capture))
        self.enterContext(patch.object(clipboard, "_set_clipboard_data", side_effect=self._write))
        self.enterContext(patch.object(clipboard_paste, "_set_clipboard_data", side_effect=self._write))
        self.enterContext(patch.object(clipboard_snapshot, "_set_clipboard_data", side_effect=self._write))
        self.enterContext(patch.object(clipboard_paste, "_read_clipboard_bytes", side_effect=self._read))
        self.enterContext(patch.object(clipboard_paste.windows, "matches_window_identity", return_value=True))
        self.enterContext(patch.object(clipboard_paste.windows, "activate_window_identity", return_value=True))
        self.enterContext(patch.object(clipboard_paste.windows, "get_foreground_window", return_value=TARGET.handle))
        self.enterContext(patch.object(clipboard_paste.keyboard_input, "send_ctrl_v"))
        self.enterContext(patch.object(hotstring_expansion.keyboard_input, "send_hotstring_replacement"))

    def _open(self, *, owner=None):
        self.assertFalse(self.locked)
        if self.fail_open or self.fail_next_open:
            self.fail_next_open = False
            raise clipboard.ClipboardError("clipboard busy")
        self.locked = True

    def _close(self):
        self.assertTrue(self.locked)
        self.locked = False

    def _sequence(self):
        self.assertTrue(self.locked)
        return self.sequence

    def _empty(self):
        self.assertTrue(self.locked)
        self.formats.clear()
        self.sequence += 1
        return True

    def _write(self, format_id, data):
        self.assertTrue(self.locked)
        if self.fail_next_write:
            self.fail_next_write = False
            raise clipboard.ClipboardError("write failed")
        self.formats[format_id] = data
        self.sequence += 1

    def _read(self, format_id):
        self.assertTrue(self.locked)
        return self.formats.get(format_id)

    def _capture(self):
        self.assertTrue(self.locked)
        return [
            _ClipboardFormatCopy(format_id, "hglobal", data)
            for format_id, data in self.formats.items()
        ]

    def _read_live_text(self):
        self.assertTrue(self.locked)
        data = self.formats.get(clipboard.CF_UNICODETEXT)
        return None if data is None else data.decode("utf-16-le").split("\0", 1)[0]

    def test_clipboard_variable_uses_original_for_overlapping_controller_pastes(self):
        for first_kind in ("manual", "hotstring"):
            for second_kind in ("manual", "hotstring"):
                with self.subTest(first=first_kind, second=second_kind):
                    first = self._paste(first_kind, "snippet A")
                    temporary_formats = dict(self.formats)
                    resolver = SnippetVariableResolver(
                        create_builtin_variable_engine(),
                        get_locale=lambda: "en",
                        get_clipboard_text=self.session.read_text,
                    )
                    model = Mock()
                    snippet = Snippet("Second", "{{clipboard}} / {{clipboard}}", 1, hotstring="x")
                    model.get_snippet.return_value = snippet
                    pending_restores = []

                    def render(*args, **kwargs):
                        result = resolver.render(*args, **kwargs)
                        # Reading the baseline must not end the first paste's
                        # grace period or change any native clipboard formats.
                        self.assertEqual(self.formats, temporary_formats)
                        self.assertFalse(first._snapshot._closed)
                        return result

                    def schedule(delay, callback, *args):
                        if delay == 50:
                            callback(*args)
                        return Mock()

                    with (
                        patch.object(PasteController, "remember_foreground_window"),
                        patch("ui.paste_controller.wx.CallLater", side_effect=schedule),
                        patch("ui.hotstring_controller.hotstrings.KeyboardHook"),
                    ):
                        if second_kind == "manual":
                            controller = PasteController(
                                Mock(), model, Mock(), Mock(), render,
                                clipboard_session=self.session,
                            )
                            controller._target_window = TARGET
                            controller.schedule_restore = pending_restores.append
                            controller.insert_snippet(2)
                            controller._reveal_after_error.assert_not_called()
                        else:
                            controller = HotstringController(
                                Mock(), Mock(), model, lambda: AppSettings(),
                                pending_restores.append, Mock(), render,
                                clipboard_session=self.session,
                            )
                            controller._expand(
                                TARGET, snippet, 32,
                                hotstrings.InputCheckpoint((123, 124, 125)),
                            )
                    self.assertEqual(len(pending_restores), 1)
                    self.assertEqual(self._current_text(), "original / original")
                    first.restore_clipboard()
                    self.assertEqual(self._current_text(), "original / original")
                    pending_restores[0].restore_clipboard()
                    self.assertEqual(self.formats, self.original)

    def _current_text(self):
        return self.formats[clipboard.CF_UNICODETEXT].decode("utf-16-le").split("\0", 1)[0]

    def test_session_reads_live_clipboard_without_a_pending_paste(self):
        self.assertEqual(self.session.read_text(), "original")
        self.assertEqual(self.formats, self.original)
        self.assertFalse(self.locked)

    def test_session_prefers_a_new_external_copy_without_restoring(self):
        pending = self._paste("manual", "snippet A")
        external = {clipboard.CF_UNICODETEXT: "new copy\0".encode("utf-16-le")}
        self.formats = dict(external)
        self.sequence += 1
        sequence = self.sequence

        self.assertEqual(self.session.read_text(), "new copy")
        self.assertEqual(self.formats, external)
        self.assertEqual(self.sequence, sequence)
        pending.restore_clipboard()
        self.assertEqual(self.formats, external)

    def test_session_reads_live_clipboard_after_snapshot_was_closed(self):
        pending = self._paste("hotstring", "snippet A")
        pending.restore_clipboard()
        self.formats = {clipboard.CF_UNICODETEXT: "later copy\0".encode("utf-16-le")}

        self.assertEqual(self.session.read_text(), "later copy")

    def test_session_reads_no_text_from_an_original_non_text_clipboard(self):
        self.formats = {clipboard._HTML_FORMAT: b"original HTML\0"}
        pending = self._paste("hotstring", "snippet A")
        temporary_formats = dict(self.formats)

        self.assertIsNone(self.session.read_text())
        self.assertEqual(self.formats, temporary_formats)
        self.assertFalse(pending._snapshot._closed)

    def test_session_read_failure_keeps_original_snapshot_retryable(self):
        pending = self._paste("manual", "snippet A")
        self.fail_next_open = True
        with self.assertRaisesRegex(clipboard.ClipboardError, "clipboard busy"):
            self.session.read_text()
        self.assertFalse(pending._snapshot._closed)
        self.assertFalse(self.locked)
        self.assertEqual(self.session.read_text(), "original")
        pending.restore_clipboard()
        self.assertEqual(self.formats, self.original)

    def test_session_reads_original_during_failed_paste_recovery(self):
        for operation in ("preparation", "activation"):
            for recovery in ("open", "write"):
                with self.subTest(operation=operation, recovery=recovery):
                    timers, _errors = self._failed_controller_paste(
                        "manual", operation=operation, recovery=recovery,
                    )
                    temporary_formats = dict(self.formats)
                    sequence = self.sequence
                    self.assertEqual(self.session.read_text(), "original")
                    self.assertEqual(self.formats, temporary_formats)
                    self.assertEqual(self.sequence, sequence)
                    _delay, callback, arguments = timers.pop()
                    callback(*arguments)
                    self.assertEqual(self.formats, self.original)

    def test_session_reads_new_external_copy_during_failed_restore_recovery(self):
        timers, _errors = self._failed_controller_paste(
            "hotstring", operation="activation", recovery="write",
        )
        external = {clipboard.CF_UNICODETEXT: "new user copy\0".encode("utf-16-le")}
        self.formats = dict(external)
        self.sequence += 1

        self.assertEqual(self.session.read_text(), "new user copy")
        self.assertEqual(self.formats, external)
        _delay, callback, arguments = timers.pop()
        callback(*arguments)
        self.assertEqual(self.formats, external)

    def test_invalid_saved_unicode_reports_an_error_without_changing_clipboard(self):
        self.formats[clipboard.CF_UNICODETEXT] = b"\x00\xd8"
        pending = self._paste("manual", "snippet")
        temporary_formats = dict(self.formats)

        with self.assertRaisesRegex(clipboard.ClipboardError, "not valid Unicode"):
            self.session.read_text()

        self.assertEqual(self.formats, temporary_formats)
        self.assertFalse(pending._snapshot._closed)
        self.assertFalse(self.locked)

    def _paste(self, kind, text):
        content = ClipboardContent(text, f"<p>{text}</p>", rtf=b"{\\rtf1 snippet}")
        if kind == "manual":
            pending = clipboard_paste.paste_text(TARGET, content, session=self.session)
        else:
            pending = hotstring_expansion.expand_hotstring(
                TARGET, content, 3, 32, session=self.session
            )
        self.addCleanup(pending.discard_snapshot)
        return pending

    def _controller(self):
        with patch.object(PasteController, "remember_foreground_window"):
            return PasteController(
                Mock(), Mock(), Mock(), Mock(), Mock(), clipboard_session=self.session,
            )

    def test_external_copy_during_activation_prevents_paste_and_hotstring_deletion(self):
        for kind in ("manual", "hotstring"):
            for marker in (None, b"another paste"):
                with self.subTest(kind=kind, marker=marker):
                    external = {clipboard.CF_UNICODETEXT: "new copy\0".encode("utf-16-le")}
                    if marker is not None:
                        external[clipboard_paste._MARKER_FORMAT] = marker

                    def activate(target):
                        self.assertFalse(self.locked)
                        self.assertEqual(self._current_text(), "snippet")
                        self.formats = dict(external)
                        self.sequence += 1
                        return True

                    with (
                        patch.object(clipboard_paste.windows, "activate_window_identity", side_effect=activate),
                        self.assertRaises(clipboard_paste.PasteTargetError) as raised,
                    ):
                        self._paste(kind, "snippet")

                    self.assertEqual(raised.exception.code, "paste_clipboard_changed")
                    clipboard_paste.keyboard_input.send_ctrl_v.assert_not_called()
                    hotstring_expansion.keyboard_input.send_hotstring_replacement.assert_not_called()
                    self.assertFalse(self.locked)
                    self.assertEqual(self.formats, external)
                    self.assertEqual(self.session.read_text(), "new copy")

    def test_unreadable_marker_before_input_aborts_and_keeps_recovery_retryable(self):
        for kind in ("manual", "hotstring"):
            with self.subTest(kind=kind):
                with (
                    patch.object(clipboard_paste, "_read_clipboard_bytes",
                                 side_effect=clipboard.ClipboardError("read failed")),
                    self.assertRaises(clipboard_paste.ClipboardRestoreError) as raised,
                ):
                    self._paste(kind, "snippet")

                clipboard_paste.keyboard_input.send_ctrl_v.assert_not_called()
                hotstring_expansion.keyboard_input.send_hotstring_replacement.assert_not_called()
                self.assertFalse(self.locked)
                raised.exception.pending_paste.restore_clipboard()
                self.assertEqual(self.formats, self.original)

    def test_busy_clipboard_after_activation_aborts_and_restores_all_formats(self):
        def activate(target):
            self.fail_next_open = True
            return True

        for kind in ("manual", "hotstring"):
            with (
                self.subTest(kind=kind),
                patch.object(clipboard_paste.windows, "activate_window_identity", side_effect=activate),
                self.assertRaises(clipboard_paste.PasteTargetError) as raised,
            ):
                self._paste(kind, "snippet")
            self.assertEqual(raised.exception.code, "paste_clipboard_unavailable")
            clipboard_paste.keyboard_input.send_ctrl_v.assert_not_called()
            hotstring_expansion.keyboard_input.send_hotstring_replacement.assert_not_called()
            self.assertEqual(self.formats, self.original)
            self.assertFalse(self.locked)

    def test_manual_paste_rechecks_foreground_after_clipboard_access(self):
        def read_marker(format_id):
            clipboard_paste.windows.get_foreground_window.return_value = TARGET.handle + 1
            return self._read(format_id)

        with (
            patch.object(clipboard_paste, "_read_clipboard_bytes", side_effect=read_marker),
            self.assertRaises(clipboard_paste.PasteTargetError) as raised,
        ):
            self._paste("manual", "snippet")
        self.assertEqual(raised.exception.code, "paste_target_window_activation_failed")
        clipboard_paste.keyboard_input.send_ctrl_v.assert_not_called()
        self.assertEqual(self.formats, self.original)

    def test_shutdown_restores_all_formats_for_overlapping_manual_and_hotstring_pastes(self):
        for first_kind, second_kind in (("manual", "hotstring"), ("hotstring", "manual")):
            with self.subTest(kinds=(first_kind, second_kind)):
                controller = self._controller()
                with (
                    patch("ui.paste_controller.wx.CallLater", side_effect=lambda *args: Mock()),
                    patch("ui.paste_controller.time.sleep"),
                ):
                    first = self._paste(first_kind, "snippet A")
                    controller.schedule_restore(first)
                    second = self._paste(second_kind, "snippet B")
                    controller.schedule_restore(second)
                    controller.shutdown()

                self.assertEqual(self.formats, self.original)
                self.assertTrue(first._snapshot._closed)
                self.assertTrue(second._snapshot._closed)
                controller._reveal_after_error.assert_not_called()

    def test_shutdown_preserves_a_new_external_copy(self):
        for kind in ("manual", "hotstring"):
            with self.subTest(kind=kind):
                controller = self._controller()
                with (
                    patch("ui.paste_controller.wx.CallLater", return_value=Mock()),
                    patch("ui.paste_controller.time.sleep"),
                ):
                    pending = self._paste(kind, "snippet")
                    controller.schedule_restore(pending)
                    external = {clipboard.CF_UNICODETEXT: "new copy\0".encode("utf-16-le")}
                    self.formats = dict(external)
                    self.sequence += 1
                    controller.shutdown()

                self.assertEqual(self.formats, external)
                self.assertTrue(pending._snapshot._closed)
                self.formats = dict(self.original)

    def test_shutdown_retries_partial_format_restoration(self):
        controller = self._controller()
        with (
            patch("ui.paste_controller.wx.CallLater", return_value=Mock()),
            patch("ui.paste_controller.time.sleep"),
        ):
            pending = self._paste("manual", "snippet")
            controller.schedule_restore(pending)
            self.fail_next_write = True
            controller.shutdown()

        self.assertEqual(self.formats, self.original)
        self.assertTrue(pending._snapshot._closed)

    def test_shutdown_finishes_recovery_of_a_failed_preparation(self):
        def fail_preparation(content):
            self._write(clipboard.CF_UNICODETEXT, b"partial snippet")
            self.fail_next_open = True
            raise clipboard.ClipboardError("write failed")

        controller = self._controller()
        with patch.object(clipboard_paste, "_set_clipboard_content", side_effect=fail_preparation):
            with self.assertRaises(clipboard_paste.ClipboardRestoreError) as raised:
                self.session.prepare("snippet")
        pending = raised.exception.pending_paste
        self.assertIsNotNone(pending)
        self.addCleanup(pending.discard_snapshot)
        with (
            patch("ui.paste_controller.wx.CallLater", return_value=Mock()),
            patch("ui.paste_controller.time.sleep"),
        ):
            controller.schedule_restore(pending)
            controller.shutdown()

        self.assertEqual(self.formats, self.original)
        self.assertTrue(pending._snapshot._closed)

    def test_real_frame_close_restores_before_the_paste_timer_fires(self):
        app = wx.GetApp() or wx.App(False)
        for kind in ("manual", "hotstring"):
            with self.subTest(kind=kind):
                frame = wx.Frame(None, title="Clipboard shutdown regression")
                controller = self._controller()
                frame._paste_controller = controller
                frame.allow_close = True
                frame._stop_process_integrations = MethodType(MainFrame._stop_process_integrations, frame)
                frame.Bind(wx.EVT_CLOSE, lambda event: MainFrame.on_close(frame, event))
                pending = self._paste(kind, "snippet")
                controller.schedule_restore(pending)
                restore_timer = controller._pending_restores[pending].timer
                errors = []

                def close_frame():
                    try:
                        frame.Close()
                        self.assertEqual(self.formats, self.original)
                        self.assertTrue(pending._snapshot._closed)
                        self.assertFalse(restore_timer.IsRunning())
                    except BaseException as error:
                        errors.append(error)
                        frame.Destroy()

                frame.ShowWithoutActivating()
                close_timer = wx.CallLater(25, close_frame)
                timeout = wx.CallLater(3000, frame.Destroy)
                try:
                    app.MainLoop()
                    if errors:
                        raise errors[0]
                    self.assertTrue(controller._closed)
                finally:
                    close_timer.Stop()
                    timeout.Stop()
                    if frame:
                        frame.Destroy()

    def test_overlapping_pastes_restore_all_original_formats_in_either_timer_order(self):
        for first_kind, second_kind in (
            ("manual", "manual"),
            ("hotstring", "hotstring"),
            ("manual", "hotstring"),
            ("hotstring", "manual"),
        ):
            for newest_timer_first in (False, True):
                with self.subTest(kinds=(first_kind, second_kind), newest_first=newest_timer_first):
                    first = self._paste(first_kind, "snippet A")
                    second = self._paste(second_kind, "snippet B")
                    latest = dict(self.formats)
                    if newest_timer_first:
                        second.restore_clipboard()
                        first.restore_clipboard()
                    else:
                        first.restore_clipboard()
                        self.assertEqual(self.formats, latest)
                        second.restore_clipboard()
                    self.assertEqual(self.formats, self.original)
                    self.assertTrue(first._snapshot._closed)
                    self.assertTrue(second._snapshot._closed)

    def test_three_overlapping_pastes_leave_only_latest_restore_active(self):
        first = self._paste("manual", "snippet A")
        second = self._paste("hotstring", "snippet B")
        third = self._paste("manual", "snippet C")
        latest = dict(self.formats)

        second.restore_clipboard()
        first.restore_clipboard()
        self.assertEqual(self.formats, latest)
        third.restore_clipboard()

        self.assertEqual(self.formats, self.original)

    def test_external_copy_between_pastes_becomes_the_new_restore_baseline(self):
        first = self._paste("manual", "snippet A")
        # Identical text with a missing marker is still a new user-owned copy.
        external = {
            clipboard.CF_UNICODETEXT: "snippet A\0".encode("utf-16-le"),
            clipboard._HTML_FORMAT: b"new user HTML\0",
        }
        self.formats = dict(external)
        self.sequence += 1
        second = self._paste("hotstring", "snippet B")

        first.restore_clipboard()
        second.restore_clipboard()

        self.assertEqual(self.formats, external)

    def test_new_external_copy_after_latest_paste_survives_all_old_timers(self):
        first = self._paste("hotstring", "snippet A")
        second = self._paste("manual", "snippet B")
        external = {clipboard.CF_UNICODETEXT: "user copy\0".encode("utf-16-le")}
        self.formats = dict(external)
        self.sequence += 1

        second.restore_clipboard()
        first.restore_clipboard()

        self.assertEqual(self.formats, external)

    def test_failed_prior_restore_rejects_next_paste_and_remains_retryable(self):
        first = self._paste("manual", "snippet A")
        self.fail_next_write = True
        with patch.object(ClipboardSnapshot, "capture", wraps=ClipboardSnapshot.capture) as capture:
            with self.assertRaisesRegex(clipboard.ClipboardError, "write failed"):
                self._paste("hotstring", "snippet B")
            capture.assert_not_called()
        self.assertFalse(first._snapshot._closed)

        first.restore_clipboard()
        self.assertEqual(self.formats, self.original)
        second = self._paste("hotstring", "snippet B")
        first.restore_clipboard()
        second.restore_clipboard()
        self.assertEqual(self.formats, self.original)

    def test_failed_second_activation_restores_original_instead_of_first_snippet(self):
        first = self._paste("manual", "snippet A")
        with patch.object(clipboard_paste.windows, "activate_window_identity", return_value=False):
            with self.assertRaises(clipboard_paste.PasteTargetError):
                self._paste("manual", "snippet B")

        first.restore_clipboard()

        self.assertEqual(self.formats, self.original)

    def _failed_controller_paste(self, kind, *, operation="activation", recovery="open"):
        """Inject paste/recovery failures and retain actual scheduled callbacks."""
        timers = []
        errors = Mock()
        with patch.object(PasteController, "remember_foreground_window"):
            paste_controller = PasteController(
                Mock(), Mock(), Mock(), errors, Mock(), clipboard_session=self.session,
            )

        def fail_operation(*_arguments):
            self.fail_next_open = recovery == "open"
            self.fail_open = recovery == "permanent_open"
            self.fail_next_write = recovery == "write"
            if operation == "activation":
                return False
            if operation == "preparation":
                raise clipboard.ClipboardError("clipboard write failed")
            raise clipboard.ClipboardError("keyboard input failed")

        def fail_preparation(content):
            # Leave actual partial content without the private ownership marker.
            clipboard_paste._set_clipboard_data(
                clipboard.CF_UNICODETEXT,
                (content.plain_text + "\0").encode("utf-16-le"),
            )
            fail_operation()

        with (
            patch("ui.paste_controller.wx.CallLater", side_effect=lambda delay, callback, *args:
                  timers.append((delay, callback, args))),
            patch.object(clipboard_paste, "_set_clipboard_content",
                         side_effect=fail_preparation if operation == "preparation"
                         else clipboard_paste._set_clipboard_content),
            patch.object(clipboard_paste.windows, "activate_window_identity",
                         side_effect=fail_operation if operation == "activation" else None,
                         return_value=True),
            patch.object(clipboard_paste.keyboard_input, "send_ctrl_v",
                         side_effect=fail_operation if operation == "input" else None),
            patch.object(hotstring_expansion.keyboard_input, "send_hotstring_replacement",
                         side_effect=fail_operation if operation == "input" else None),
            patch("ui.hotstring_controller.hotstrings.KeyboardHook"),
        ):
            if kind == "manual":
                paste_controller._paste_after_hide(TARGET, ClipboardContent("snippet"))
            else:
                controller = HotstringController(
                    Mock(), Mock(), Mock(), lambda: AppSettings(),
                    paste_controller.schedule_restore, Mock(),
                    lambda *args, **kwargs: RenderedSnippet("snippet"),
                    clipboard_session=self.session,
                )
                controller._show_hotstring_error = errors
                controller._expand(
                    TARGET, Snippet("Test", "snippet", 1, hotstring="test"),
                    32, hotstrings.InputCheckpoint((123, 124, 125)),
                )
        errors.assert_called_once()
        return timers, errors

    def test_failed_recovery_automatically_restores_original_formats(self):
        for kind in ("manual", "hotstring"):
            for operation in ("preparation", "activation", "input"):
                for recovery in ("open", "write"):
                    with self.subTest(kind=kind, operation=operation, recovery=recovery):
                        timers, _errors = self._failed_controller_paste(
                            kind, operation=operation, recovery=recovery,
                        )
                        self.assertEqual(len(timers), 1)
                        delay, callback, arguments = timers.pop()
                        self.assertEqual(delay, 500)
                        pending, attempts = arguments
                        self.assertEqual(attempts, 3)
                        self.assertFalse(pending._snapshot._closed)
                        callback(*arguments)
                        self.assertEqual(self.formats, self.original)
                        self.assertTrue(pending._snapshot._closed)

    def test_failed_recovery_preserves_new_external_copy_on_retry(self):
        for kind in ("manual", "hotstring"):
            for operation in ("preparation", "activation"):
                for recovery in ("open", "write"):
                    with self.subTest(kind=kind, operation=operation, recovery=recovery):
                        timers, _errors = self._failed_controller_paste(
                            kind, operation=operation, recovery=recovery,
                        )
                        self.assertEqual(len(timers), 1)
                        external = {
                            clipboard.CF_UNICODETEXT: "snippet\0".encode("utf-16-le"),
                            clipboard._HTML_FORMAT: b"new user HTML\0",
                        }
                        self.formats = dict(external)
                        self.sequence += 1
                        _delay, callback, arguments = timers.pop()
                        callback(*arguments)
                        self.assertEqual(self.formats, external)
                        self.assertTrue(arguments[0]._snapshot._closed)
                        self.formats = dict(self.original)

    def test_failed_preparation_is_restored_before_capturing_the_next_paste(self):
        for kind in ("manual", "hotstring"):
            with self.subTest(kind=kind):
                timers, _errors = self._failed_controller_paste(
                    kind, operation="preparation",
                )
                self.assertEqual(len(timers), 1)
                first = timers[0][2][0]
                self.addCleanup(first.discard_snapshot)
                self.fail_next_open = True
                with patch.object(ClipboardSnapshot, "capture", wraps=ClipboardSnapshot.capture) as capture:
                    with self.assertRaisesRegex(clipboard.ClipboardError, "clipboard busy"):
                        self._paste("manual", "next snippet")
                    capture.assert_not_called()
                self.assertFalse(first._snapshot._closed)

                latest = self._paste("manual", "next snippet")
                expected = dict(self.formats)
                _delay, callback, arguments = timers.pop()
                callback(*arguments)
                self.assertEqual(self.formats, expected)
                latest.restore_clipboard()
                self.assertEqual(self.formats, self.original)

    def test_failed_recovery_stops_after_bounded_retries(self):
        for kind in ("manual", "hotstring"):
            for operation in ("preparation", "activation"):
                with self.subTest(kind=kind, operation=operation):
                    timers, errors = self._failed_controller_paste(
                        kind, operation=operation, recovery="permanent_open",
                    )
                    self.assertEqual(len(timers), 1)
                    pending = timers[0][2][0]
                    attempts = []
                    delays = []
                    with patch("ui.paste_controller.wx.CallLater", side_effect=lambda delay, callback, *args:
                               timers.append((delay, callback, args))):
                        while timers:
                            delay, callback, arguments = timers.pop(0)
                            attempts.append(arguments[1])
                            delays.append(delay)
                            callback(*arguments)
                    self.assertEqual(attempts, [3, 2, 1])
                    self.assertEqual(delays, [500, 100, 100])
                    self.assertTrue(pending._snapshot._closed)
                    self.assertEqual(errors.call_count, 2)
                    self.fail_open = False
                    self.formats = dict(self.original)

    def test_failed_recovery_timer_cannot_overwrite_a_new_paste(self):
        for kind in ("manual", "hotstring"):
            with self.subTest(kind=kind):
                timers, _errors = self._failed_controller_paste(kind)
                self.assertEqual(len(timers), 1)
                latest = self._paste("hotstring" if kind == "manual" else "manual", "next snippet")
                expected = dict(self.formats)
                _delay, callback, arguments = timers.pop()
                callback(*arguments)
                self.assertEqual(self.formats, expected)
                latest.restore_clipboard()
                self.assertEqual(self.formats, self.original)

    def test_successful_immediate_recovery_does_not_schedule_retry(self):
        for kind in ("manual", "hotstring"):
            for operation in ("preparation", "activation"):
                with self.subTest(kind=kind, operation=operation):
                    timers, _errors = self._failed_controller_paste(
                        kind, operation=operation, recovery=None,
                    )
                    self.assertEqual(timers, [])
                    self.assertEqual(self.formats, self.original)


if __name__ == "__main__":
    unittest.main()
