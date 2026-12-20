import unittest
from contextlib import contextmanager
from unittest.mock import ANY, Mock, patch

from core.rich_text import ClipboardContent
from platform_support import clipboard, clipboard_paste, clipboard_snapshot, windows
from platform_support.clipboard_paste import ClipboardRestoreError, PendingPaste
from platform_support.clipboard_snapshot import ClipboardSnapshot, _ClipboardFormatCopy


TARGET = windows.WindowIdentity(handle=123, thread_id=7, process_id=9)


class RecordingClipboardSnapshot:
    def __init__(self):
        self.close_calls = 0
        self.restore_calls = 0

    def close(self):
        self.close_calls += 1

    def restore(self, *, is_owner=None):
        if is_owner is not None and not is_owner():
            self.close()
            return
        self.restore_calls += 1


class PendingPasteTestCase(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(clipboard.user32, "CreateWindowExW", return_value=123))
        self.enterContext(patch.object(clipboard.user32, "DestroyWindow", return_value=True))
        self.enterContext(patch.object(clipboard.user32, "GetClipboardSequenceNumber", return_value=100))

    @contextmanager
    def _restore_retry_scenario(self, *, fail_writes=(), read_only=False):
        original_formats = {
            clipboard.CF_UNICODETEXT: "original\0".encode("utf-16-le"),
            clipboard._HTML_FORMAT: b"original HTML\0",
            clipboard._RTF_FORMAT: b"original RTF\0",
        }
        snapshot = ClipboardSnapshot([
            _ClipboardFormatCopy(format_id, "hglobal", data)
            for format_id, data in original_formats.items()
        ])
        pending = PendingPaste(snapshot, b"marker")
        state = {
            "locked": False,
            "formats": {clipboard_paste._MARKER_FORMAT: b"marker"},
            "sequence": 100,
            "sequence_available": True,
            "writes": 0,
            "empties": 0,
            "fail_empty": False,
        }

        def open_clipboard(*, owner=None):
            self.assertEqual(owner, None if read_only else 123)
            self.assertFalse(state["locked"])
            state["locked"] = True

        def close_clipboard():
            self.assertTrue(state["locked"])
            state["locked"] = False

        def format_available(format_id):
            self.assertTrue(state["locked"])
            return format_id in state["formats"]

        def get_data(format_id):
            self.assertTrue(state["locked"])
            return state["formats"].get(format_id)

        def get_sequence():
            self.assertTrue(state["locked"])
            return state["sequence"] if state["sequence_available"] else 0

        def empty_clipboard():
            self.assertTrue(state["locked"])
            if state["fail_empty"]:
                return False
            state["empties"] += 1
            state["sequence"] += 1
            state["formats"].clear()
            return True

        def set_data(format_id, data):
            self.assertTrue(state["locked"])
            state["writes"] += 1
            if state["writes"] in fail_writes:
                raise clipboard.ClipboardError("write failed")
            state["sequence"] += 1
            state["formats"][format_id] = data

        with (
            patch.object(clipboard_snapshot, "_open_clipboard", side_effect=open_clipboard),
            patch.object(clipboard.user32, "IsClipboardFormatAvailable", side_effect=format_available),
            patch.object(clipboard.user32, "GetClipboardData", side_effect=get_data),
            patch.object(clipboard.kernel32, "GlobalSize", side_effect=len),
            patch.object(clipboard.kernel32, "GlobalLock", side_effect=lambda data: data),
            patch.object(clipboard.kernel32, "GlobalUnlock"),
            patch.object(clipboard_snapshot.user32, "GetClipboardSequenceNumber", side_effect=get_sequence),
            patch.object(clipboard_snapshot.user32, "EmptyClipboard", side_effect=empty_clipboard),
            patch.object(clipboard_snapshot, "_set_clipboard_data", side_effect=set_data),
            patch.object(clipboard_snapshot.user32, "CloseClipboard", side_effect=close_clipboard),
        ):
            try:
                yield pending, snapshot, state, original_formats
            finally:
                snapshot.close()

    def test_unreadable_marker_keeps_all_formats_for_retry(self):
        for library, function in (
            (clipboard.user32, "GetClipboardData"),
            (clipboard.kernel32, "GlobalLock"),
            (clipboard.kernel32, "GlobalSize"),
        ):
            with self.subTest(function=function), self._restore_retry_scenario() as scenario:
                pending, snapshot, state, original_formats = scenario
                with patch.object(library, function, return_value=0):
                    with self.assertRaises(clipboard.ClipboardError):
                        pending.restore_clipboard()

                self.assertFalse(snapshot._closed)
                self.assertFalse(state["locked"])
                self.assertEqual(state["empties"], 0)
                self.assertEqual(state["writes"], 0)
                pending.restore_clipboard()
                self.assertTrue(snapshot._closed)
                self.assertEqual(state["formats"], original_formats)

    def test_unreadable_marker_does_not_expose_temporary_snippet_text(self):
        with self._restore_retry_scenario(read_only=True) as scenario:
            pending, snapshot, state, _original_formats = scenario
            with (
                patch.object(clipboard.kernel32, "GlobalLock", return_value=None),
                patch.object(clipboard_snapshot, "_read_open_clipboard_text") as read_live,
                self.assertRaises(clipboard.ClipboardError),
            ):
                pending.read_text()

            read_live.assert_not_called()
            self.assertFalse(state["locked"])
            self.assertFalse(snapshot._closed)
            self.assertEqual(pending.read_text(), "original")

    def test_marker_read_retry_preserves_new_external_copy(self):
        for marker in (None, b"other!"):
            with self.subTest(marker=marker), self._restore_retry_scenario() as scenario:
                pending, snapshot, state, _original_formats = scenario
                with patch.object(clipboard.user32, "GetClipboardData", return_value=0):
                    with self.assertRaises(clipboard.ClipboardError):
                        pending.restore_clipboard()

                external = {clipboard.CF_UNICODETEXT: "new copy\0".encode("utf-16-le")}
                if marker is not None:
                    external[clipboard_paste._MARKER_FORMAT] = marker
                state["formats"] = external.copy()
                state["sequence"] += 1
                pending.restore_clipboard()
                self.assertTrue(snapshot._closed)
                self.assertEqual(state["empties"], 0)
                self.assertEqual(state["formats"], external)

    def test_restore_retries_empty_and_partial_writes_without_losing_formats(self):
        for failed_write in (1, 2, 3):
            with self.subTest(failed_write=failed_write):
                with self._restore_retry_scenario(fail_writes=(failed_write,)) as scenario:
                    pending, snapshot, state, original_formats = scenario
                    with self.assertRaisesRegex(clipboard.ClipboardError, "write failed"):
                        pending.restore_clipboard()

                    self.assertFalse(snapshot._closed)
                    self.assertFalse(state["locked"])
                    self.assertNotIn(clipboard_paste._MARKER_FORMAT, state["formats"])
                    pending.restore_clipboard()

                    self.assertEqual(state["formats"], original_formats)
                    self.assertEqual(state["empties"], 2)
                    self.assertTrue(snapshot._closed)

    def test_restore_retries_repeated_write_failures(self):
        with self._restore_retry_scenario(fail_writes=(2, 4)) as scenario:
            pending, snapshot, state, original_formats = scenario
            for _attempt in range(2):
                with self.assertRaisesRegex(clipboard.ClipboardError, "write failed"):
                    pending.restore_clipboard()
                self.assertFalse(snapshot._closed)
            pending.restore_clipboard()
            self.assertEqual(state["formats"], original_formats)
            self.assertEqual(state["empties"], 3)
            self.assertTrue(snapshot._closed)

    def test_restore_retry_preserves_external_changes_even_with_same_marker(self):
        for external_formats in (
            {},
            {clipboard.CF_UNICODETEXT: b"new copy"},
            {clipboard_paste._MARKER_FORMAT: b"marker"},
        ):
            with self.subTest(external_formats=external_formats):
                with self._restore_retry_scenario(fail_writes=(2,)) as scenario:
                    pending, snapshot, state, _original_formats = scenario
                    with self.assertRaises(clipboard.ClipboardError):
                        pending.restore_clipboard()
                    state["formats"] = external_formats.copy()
                    state["sequence"] += 1
                    pending.restore_clipboard()
                    self.assertEqual(state["formats"], external_formats)
                    self.assertEqual(state["empties"], 1)
                    self.assertTrue(snapshot._closed)

    def test_restore_retry_keeps_snapshot_when_sequence_is_unavailable(self):
        for available_on_failure in (False, True):
            with self.subTest(available_on_failure=available_on_failure):
                with self._restore_retry_scenario(fail_writes=(1,)) as scenario:
                    pending, snapshot, state, _original_formats = scenario
                    state["sequence_available"] = available_on_failure
                    with self.assertRaisesRegex(clipboard.ClipboardError, "write failed"):
                        pending.restore_clipboard()
                    state["sequence_available"] = False
                    with self.assertRaises(clipboard.ClipboardError):
                        pending.restore_clipboard()
                    self.assertFalse(snapshot._closed)
                    self.assertEqual(state["empties"], 1)
                    self.assertFalse(state["locked"])
                    state["sequence_available"] = True
                    if available_on_failure:
                        pending.restore_clipboard()
                        self.assertTrue(snapshot._closed)
                        self.assertEqual(state["formats"], _original_formats)
                    else:
                        with self.assertRaises(clipboard.ClipboardError):
                            pending.restore_clipboard()
                        self.assertFalse(snapshot._closed)
                        self.assertEqual(state["empties"], 1)

    def test_restore_retries_failure_before_emptying_with_original_marker(self):
        with self._restore_retry_scenario() as scenario:
            pending, snapshot, state, original_formats = scenario
            state["fail_empty"] = True
            with self.assertRaises(clipboard.ClipboardError):
                pending.restore_clipboard()
            self.assertFalse(snapshot._closed)
            state["fail_empty"] = False
            pending.restore_clipboard()
            self.assertEqual(state["formats"], original_formats)
            self.assertEqual(state["empties"], 1)
            self.assertTrue(snapshot._closed)

    def test_restore_cannot_overwrite_a_copy_after_marker_validation(self):
        state = {
            "locked": False,
            "marker": b"marker",
            "text": "snippet",
            "external_copy": False,
        }
        events = []
        original = "original\0".encode("utf-16-le")
        snapshot = ClipboardSnapshot([
            _ClipboardFormatCopy(clipboard.CF_UNICODETEXT, "hglobal", original),
        ])
        pending = PendingPaste(snapshot, b"marker")

        def open_clipboard(*, owner):
            self.assertEqual(owner, 123)
            self.assertFalse(state["locked"])
            state["locked"] = True
            events.append("open")

        def read_marker(format_id):
            self.assertTrue(state["locked"])
            self.assertEqual(format_id, clipboard_paste._MARKER_FORMAT)
            events.append("check")
            return state["marker"]

        def empty_clipboard():
            self.assertTrue(state["locked"])
            state.update(marker=None, text="")
            events.append("empty")
            return True

        def set_data(format_id, data):
            self.assertTrue(state["locked"])
            self.assertEqual(format_id, clipboard.CF_UNICODETEXT)
            self.assertEqual(data, original)
            state["text"] = "original"
            events.append("write")

        def close_clipboard():
            self.assertTrue(state["locked"])
            state["locked"] = False
            events.append("close")
            # A waiting external writer can only publish once the lock is
            # released. The former check/close/restore sequence overwrote it.
            if not state["external_copy"]:
                state.update(marker=None, text="new external copy", external_copy=True)
                events.append("external copy")

        with (
            patch.object(clipboard_paste, "_open_clipboard", side_effect=open_clipboard),
            patch.object(clipboard_snapshot, "_open_clipboard", side_effect=open_clipboard),
            patch.object(clipboard_paste, "_read_clipboard_bytes", side_effect=read_marker),
            patch.object(clipboard_snapshot.user32, "EmptyClipboard", side_effect=empty_clipboard),
            patch.object(clipboard_snapshot, "_set_clipboard_data", side_effect=set_data),
            patch.object(clipboard_snapshot.user32, "CloseClipboard", side_effect=close_clipboard),
        ):
            pending.restore_clipboard()

        self.assertEqual(events, ["open", "check", "empty", "write", "close", "external copy"])
        self.assertEqual(state["text"], "new external copy")
        self.assertFalse(state["locked"])
        self.assertTrue(snapshot._closed)

    def test_restore_preserves_changes_during_native_copy_preparation(self):
        for newer_marker in (None, b"another marker"):
            with self.subTest(marker=newer_marker):
                state = {"marker": b"marker", "text": "snippet"}
                snapshot = ClipboardSnapshot([
                    _ClipboardFormatCopy(clipboard_snapshot.CF_BITMAP, "bitmap", 101),
                ])
                pending = PendingPaste(snapshot, b"marker")

                def copy_image(*_arguments):
                    state.update(marker=newer_marker, text="new external copy")
                    return 201

                with (
                    patch.object(clipboard_snapshot, "_open_clipboard"),
                    patch.object(clipboard_snapshot.user32, "CopyImage", side_effect=copy_image),
                    patch.object(
                        clipboard_paste,
                        "_read_clipboard_bytes",
                        side_effect=lambda _format: state["marker"],
                    ),
                    patch.object(clipboard_snapshot.user32, "EmptyClipboard") as empty,
                    patch.object(clipboard_snapshot.user32, "SetClipboardData") as write,
                    patch.object(clipboard_snapshot.user32, "CloseClipboard") as close,
                    patch.object(clipboard_snapshot.gdi32, "DeleteObject") as delete,
                ):
                    pending.restore_clipboard()

                self.assertEqual(state["text"], "new external copy")
                empty.assert_not_called()
                write.assert_not_called()
                close.assert_called_once_with()
                self.assertEqual([call.args for call in delete.call_args_list], [(201,), (101,)])
                self.assertTrue(snapshot._closed)

    def test_prepare_excludes_temporary_text_from_history_and_cloud(self):
        snapshot = RecordingClipboardSnapshot()

        with (
            patch.object(
                clipboard_paste.ClipboardSnapshot,
                "capture",
                return_value=snapshot,
            ),
            patch.object(clipboard_paste, "_open_clipboard"),
            patch.object(
                clipboard_paste.user32,
                "EmptyClipboard",
                return_value=True,
            ),
            patch.object(clipboard_paste.user32, "CloseClipboard"),
            patch.object(clipboard_paste, "_set_clipboard_content"),
            patch.object(clipboard_paste, "_set_clipboard_data"),
            patch.object(
                clipboard_paste,
                "_exclude_current_item_from_history_and_cloud",
            ) as exclude_from_storage,
        ):
            PendingPaste.prepare("private snippet")

        exclude_from_storage.assert_called_once_with()

    def test_temporary_content_stays_private_when_writing_and_recovery_fail(self):
        privacy_formats = (
            clipboard._CLIPBOARD_HISTORY_FORMAT,
            clipboard._CLOUD_CLIPBOARD_FORMAT,
        )
        content_formats = (
            clipboard.CF_UNICODETEXT,
            clipboard._HTML_FORMAT,
            clipboard._RTF_FORMAT,
            clipboard_paste._MARKER_FORMAT,
        )
        content = ClipboardContent("Private", "<p>Private</p>", rtf=b"{\\rtf1 Private}")
        for failed_format in (None, *privacy_formats, *content_formats):
            with self.subTest(failed_format=failed_format):
                published = {}
                snapshot = Mock()
                operation_error = clipboard.ClipboardError("format write failed")
                restore_error = clipboard.ClipboardError("recovery failed")
                snapshot.restore.side_effect = restore_error

                def set_data(format_id, data):
                    if format_id in content_formats:
                        for privacy_format in privacy_formats:
                            self.assertEqual(published.get(privacy_format), b"\0" * 4)
                    if format_id == failed_format:
                        raise operation_error
                    published[format_id] = data

                with (
                    patch.object(clipboard_paste.ClipboardSnapshot, "capture", return_value=snapshot),
                    patch.object(clipboard_paste, "_open_clipboard"),
                    patch.object(clipboard_paste.user32, "EmptyClipboard", return_value=True),
                    patch.object(clipboard, "_set_clipboard_data", side_effect=set_data),
                    patch.object(clipboard_paste, "_set_clipboard_data", side_effect=set_data),
                    patch.object(clipboard_paste.user32, "CloseClipboard") as close_clipboard,
                ):
                    if failed_format is None:
                        self.assertIs(
                            clipboard_paste._replace_clipboard(content, b"marker"),
                            snapshot,
                        )
                    else:
                        with self.assertRaises(ClipboardRestoreError) as raised:
                            clipboard_paste._replace_clipboard(content, b"marker")
                        self.assertIs(raised.exception.operation_error, operation_error)
                        self.assertIs(raised.exception.restore_error, restore_error)

                if failed_format is None:
                    snapshot.restore.assert_not_called()
                    self.assertEqual(set(published), set(privacy_formats + content_formats))
                else:
                    snapshot.restore.assert_called_once_with(is_owner=ANY)
                    if failed_format in privacy_formats:
                        self.assertTrue(set(published).isdisjoint(content_formats))
                    else:
                        for privacy_format in privacy_formats:
                            self.assertEqual(published[privacy_format], b"\0" * 4)
                close_clipboard.assert_called_once_with()

    def test_prepare_replaces_clipboard_with_generated_marker(self):
        snapshot = RecordingClipboardSnapshot()
        marker = b"generated marker"

        with (
            patch.object(
                clipboard_paste.uuid,
                "uuid4",
                return_value=Mock(bytes=marker),
            ),
            patch.object(
                clipboard_paste,
                "_replace_clipboard",
                return_value=snapshot,
            ) as replace_clipboard,
        ):
            pending = PendingPaste.prepare("snippet")

        replace_clipboard.assert_called_once_with("snippet", marker)
        self.assertIs(pending._snapshot, snapshot)
        self.assertEqual(pending._marker, marker)

    def test_discard_snapshot_releases_saved_clipboard_data(self):
        snapshot = RecordingClipboardSnapshot()
        pending = PendingPaste(snapshot, b"marker")

        pending.discard_snapshot()

        self.assertEqual(snapshot.close_calls, 1)

    def test_restore_uses_marker_when_it_is_still_available(self):
        snapshot = RecordingClipboardSnapshot()
        pending = PendingPaste(snapshot, b"marker")

        with (
            patch.object(clipboard_paste, "_open_clipboard"),
            patch.object(
                clipboard_paste,
                "_read_clipboard_bytes",
                return_value=b"marker",
            ),
            patch.object(clipboard_paste.user32, "CloseClipboard"),
        ):
            pending.restore_clipboard()

        self.assertEqual(snapshot.restore_calls, 1)
        self.assertEqual(snapshot.close_calls, 0)

    def test_restore_preserves_a_genuine_new_clipboard_value(self):
        snapshot = RecordingClipboardSnapshot()
        pending = PendingPaste(snapshot, b"marker")

        with (
            patch.object(clipboard_paste, "_open_clipboard"),
            patch.object(
                clipboard_paste,
                "_read_clipboard_bytes",
                return_value=b"different marker",
            ),
            patch.object(clipboard_paste.user32, "CloseClipboard"),
        ):
            pending.restore_clipboard()

        self.assertEqual(snapshot.restore_calls, 0)
        self.assertEqual(snapshot.close_calls, 1)

    def test_restore_preserves_identical_text_after_marker_was_removed(self):
        snapshot = RecordingClipboardSnapshot()
        pending = PendingPaste(snapshot, b"marker")

        with (
            patch.object(clipboard_paste, "_open_clipboard"),
            patch.object(
                clipboard_paste,
                "_read_clipboard_bytes",
                return_value=None,
            ),
            patch.object(clipboard_paste.user32, "CloseClipboard"),
        ):
            pending.restore_clipboard()

        self.assertEqual(snapshot.restore_calls, 0)
        self.assertEqual(snapshot.close_calls, 1)


class PasteTextTestCase(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(clipboard.user32, "CreateWindowExW", return_value=123))
        self.enterContext(patch.object(clipboard.user32, "DestroyWindow", return_value=True))
        self.enterContext(patch.object(clipboard.user32, "GetClipboardSequenceNumber", return_value=100))

    def test_invalid_target_is_rejected_before_clipboard_replacement(self):
        with (
            patch.object(
                clipboard_paste.windows,
                "matches_window_identity",
                return_value=False,
            ),
            patch.object(
                clipboard_paste,
                "_replace_clipboard",
            ) as replace_clipboard,
        ):
            with self.assertRaises(clipboard_paste.PasteTargetError) as raised:
                clipboard_paste.paste_text(TARGET, "Text")

        self.assertEqual(raised.exception.code, "paste_target_window_missing")
        replace_clipboard.assert_not_called()

    def test_activation_failure_restores_replaced_clipboard(self):
        snapshot = RecordingClipboardSnapshot()
        with (
            patch.object(
                clipboard_paste.windows,
                "matches_window_identity",
                return_value=True,
            ),
            patch.object(
                clipboard_paste,
                "_replace_clipboard",
                return_value=snapshot,
            ),
            patch.object(
                clipboard_paste.windows,
                "activate_window_identity",
                return_value=False,
            ),
            patch.object(
                PendingPaste,
                "restore_clipboard",
            ) as restore_clipboard,
        ):
            with self.assertRaises(clipboard.ClipboardError):
                clipboard_paste.paste_text(TARGET, "Text")

        restore_clipboard.assert_called_once_with()

    def test_activation_and_restore_failures_are_both_preserved(self):
        restore_error = clipboard.ClipboardError("restore failed")
        with (
            patch.object(
                clipboard_paste.windows,
                "matches_window_identity",
                return_value=True,
            ),
            patch.object(
                clipboard_paste,
                "_replace_clipboard",
                return_value=RecordingClipboardSnapshot(),
            ),
            patch.object(
                clipboard_paste.windows,
                "activate_window_identity",
                return_value=False,
            ),
            patch.object(
                PendingPaste,
                "restore_clipboard",
                side_effect=restore_error,
            ),
        ):
            with self.assertRaises(ClipboardRestoreError) as raised:
                clipboard_paste.paste_text(TARGET, "Text")

        self.assertRegex(str(raised.exception), "could not be activated")
        self.assertRegex(str(raised.exception), "restore failed")
        self.assertIs(
            raised.exception.__cause__,
            raised.exception.operation_error,
        )
        self.assertIs(raised.exception.restore_error, restore_error)
        self.assertIsInstance(raised.exception.pending_paste, PendingPaste)

    def test_replacement_failure_restores_original_snapshot(self):
        snapshot = RecordingClipboardSnapshot()
        with (
            patch.object(
                clipboard_paste.ClipboardSnapshot,
                "capture",
                return_value=snapshot,
            ),
            patch.object(
                clipboard_paste,
                "_open_clipboard",
            ),
            patch.object(
                clipboard_paste.user32,
                "EmptyClipboard",
                return_value=True,
            ),
            patch.object(
                clipboard_paste,
                "_set_clipboard_content",
                side_effect=clipboard.ClipboardError("write failed"),
            ),
            patch.object(clipboard_paste, "_exclude_current_item_from_history_and_cloud"),
            patch.object(
                clipboard_paste.user32,
                "CloseClipboard",
            ),
        ):
            with self.assertRaisesRegex(
                clipboard.ClipboardError,
                "write failed",
            ):
                clipboard_paste._replace_clipboard("snippet", b"marker")

        self.assertEqual(snapshot.restore_calls, 1)

    def test_replacement_and_snapshot_restore_failures_are_both_preserved(self):
        operation_error = clipboard.ClipboardError("write failed")
        restore_error = clipboard.ClipboardError("snapshot restore failed")
        snapshot = Mock()
        snapshot.restore.side_effect = restore_error
        with (
            patch.object(
                clipboard_paste.ClipboardSnapshot,
                "capture",
                return_value=snapshot,
            ),
            patch.object(clipboard_paste, "_open_clipboard"),
            patch.object(
                clipboard_paste.user32,
                "EmptyClipboard",
                return_value=True,
            ),
            patch.object(
                clipboard_paste,
                "_set_clipboard_content",
                side_effect=operation_error,
            ),
            patch.object(clipboard_paste, "_exclude_current_item_from_history_and_cloud"),
            patch.object(clipboard_paste.user32, "CloseClipboard"),
        ):
            with self.assertRaises(ClipboardRestoreError) as raised:
                clipboard_paste._replace_clipboard("snippet", b"marker")

        self.assertIs(raised.exception.operation_error, operation_error)
        self.assertIs(raised.exception.restore_error, restore_error)
        self.assertIs(raised.exception.__cause__, operation_error)
        self.assertIsInstance(raised.exception.pending_paste, PendingPaste)
        self.assertIs(raised.exception.pending_paste._snapshot, snapshot)
        snapshot.close.assert_not_called()


class ClipboardReplacementCaptureTestCase(unittest.TestCase):
    @contextmanager
    def _clipboard(self, *, copy_on_unlock=False, unavailable_attempts=0,
                   capture_error=None):
        original = {
            clipboard.CF_UNICODETEXT: "original\0".encode("utf-16-le"),
            clipboard._HTML_FORMAT: b"original HTML\0",
        }
        external = {
            clipboard.CF_UNICODETEXT: "new external copy\0".encode("utf-16-le"),
        }
        state = {"locked": False, "formats": dict(original), "opens": 0,
                 "closes": 0, "empties": 0, "unavailable_attempts": unavailable_attempts}

        def open_clipboard(*, owner=None):
            self.assertFalse(state["locked"])
            state["locked"] = True
            state["opens"] += 1

        def close_clipboard():
            self.assertTrue(state["locked"])
            state["locked"] = False
            state["closes"] += 1
            if copy_on_unlock and state["closes"] == 1:
                state["formats"] = dict(external)

        def enumerate_formats(previous):
            self.assertTrue(state["locked"])
            formats = list(state["formats"])
            index = formats.index(previous) + 1 if previous else 0
            return formats[index] if index < len(formats) else 0

        def copy_format(format_id):
            self.assertTrue(state["locked"])
            if capture_error is not None:
                raise capture_error
            if format_id == clipboard._HTML_FORMAT and state["unavailable_attempts"]:
                state["unavailable_attempts"] -= 1
                raise clipboard_snapshot._ClipboardFormatError(format_id, "unavailable")
            return _ClipboardFormatCopy(format_id, "hglobal", state["formats"][format_id])

        def empty_clipboard():
            self.assertTrue(state["locked"])
            state["formats"].clear()
            state["empties"] += 1
            return True

        def set_data(format_id, data):
            self.assertTrue(state["locked"])
            state["formats"][format_id] = data

        def read_marker(format_id):
            self.assertTrue(state["locked"])
            return state["formats"].get(format_id)

        with (
            patch.object(clipboard.user32, "CreateWindowExW", return_value=123),
            patch.object(clipboard.user32, "DestroyWindow", return_value=True),
            patch.object(clipboard_paste, "_open_clipboard", side_effect=open_clipboard),
            patch.object(clipboard_snapshot, "_open_clipboard", side_effect=open_clipboard),
            patch.object(clipboard.user32, "CloseClipboard", side_effect=close_clipboard),
            patch.object(clipboard.user32, "EnumClipboardFormats", side_effect=enumerate_formats),
            patch.object(clipboard_snapshot, "_copy_clipboard_format", side_effect=copy_format),
            patch.object(clipboard_snapshot.time, "sleep"),
            patch.object(clipboard.user32, "EmptyClipboard", side_effect=empty_clipboard),
            patch.object(clipboard, "_set_clipboard_data", side_effect=set_data),
            patch.object(clipboard_paste, "_set_clipboard_data", side_effect=set_data),
            patch.object(clipboard_snapshot, "_set_clipboard_data", side_effect=set_data),
            patch.object(clipboard_paste, "_read_clipboard_bytes", side_effect=read_marker),
        ):
            yield state, original, external

    def test_external_copy_at_first_unlock_is_preserved(self):
        # An external writer can copy as soon as btText releases its first lock.
        # Capturing and then reopening used to overwrite this copy and restore
        # the stale snapshot instead.
        with self._clipboard(copy_on_unlock=True) as (state, _original, external):
            pending = PendingPaste.prepare("snippet")
            try:
                pending.restore_clipboard()
                self.assertEqual(state["formats"], external)
                self.assertFalse(state["locked"])
                self.assertEqual(state["empties"], 1)
            finally:
                pending.discard_snapshot()

    def test_capture_retries_keep_same_lock_until_replacement_is_complete(self):
        for unavailable_attempts in (0, 1, clipboard_snapshot.CAPTURE_ATTEMPTS):
            with self.subTest(unavailable_attempts=unavailable_attempts):
                with self._clipboard(unavailable_attempts=unavailable_attempts) as (state, original, _external):
                    pending = PendingPaste.prepare("snippet")
                    try:
                        self.assertEqual(state["opens"], 1)
                        self.assertEqual(state["closes"], 1)
                        self.assertEqual(state["unavailable_attempts"], 0)
                        pending.restore_clipboard()
                        self.assertEqual(state["formats"], original)
                    finally:
                        pending.discard_snapshot()

    def test_copy_available_before_capture_is_restored(self):
        with self._clipboard() as (state, _original, external):
            state["formats"] = dict(external)
            pending = PendingPaste.prepare("snippet")
            try:
                pending.restore_clipboard()
                self.assertEqual(state["formats"], external)
                self.assertFalse(state["locked"])
            finally:
                pending.discard_snapshot()

    def test_capture_failure_does_not_clear_clipboard_and_releases_lock(self):
        with self._clipboard(capture_error=clipboard.ClipboardError("capture failed")) as (state, original, _external):
            with self.assertRaisesRegex(clipboard.ClipboardError, "capture failed"):
                PendingPaste.prepare("snippet")
            self.assertEqual(state["formats"], original)
            self.assertEqual(state["empties"], 0)
            self.assertEqual(state["closes"], 1)
            self.assertFalse(state["locked"])


class ClipboardReplacementFailureTestCase(unittest.TestCase):
    @contextmanager
    def _replacement_scenario(
        self,
        failure,
        *,
        external_copy=False,
        change_on_recovery=False,
        sequence_available=True,
    ):
        original_formats = {
            clipboard.CF_UNICODETEXT: "original\0".encode("utf-16-le"),
            clipboard._HTML_FORMAT: b"original HTML\0",
            clipboard._RTF_FORMAT: b"original RTF\0",
        }
        external_formats = {
            clipboard.CF_UNICODETEXT: "new user copy\0".encode("utf-16-le"),
            clipboard._HTML_FORMAT: b"new user HTML\0",
        }
        snapshot = ClipboardSnapshot([
            _ClipboardFormatCopy(format_id, "hglobal", data)
            for format_id, data in original_formats.items()
        ])
        state = {
            "locked": False,
            "formats": dict(original_formats),
            "sequence": 100,
            "opens": 0,
            "empties": 0,
            "failed_write": False,
        }

        def publish_external_copy():
            state["formats"] = dict(external_formats)
            state["sequence"] += 1

        def open_clipboard(*, owner):
            self.assertEqual(owner, 123)
            self.assertFalse(state["locked"])
            state["opens"] += 1
            if state["opens"] == 1 and failure == "open":
                publish_external_copy()
                raise clipboard.ClipboardError("open failed")
            if state["opens"] == 2 and change_on_recovery:
                publish_external_copy()
            state["locked"] = True

        def close_clipboard():
            self.assertTrue(state["locked"])
            state["locked"] = False
            if state["opens"] == 1 and external_copy:
                publish_external_copy()

        def get_sequence():
            self.assertTrue(state["locked"])
            return state["sequence"] if sequence_available else 0

        def empty_clipboard():
            self.assertTrue(state["locked"])
            if failure == "empty":
                return False
            state["empties"] += 1
            state["formats"].clear()
            state["sequence"] += 1
            return True

        def set_data(format_id, data):
            self.assertTrue(state["locked"])
            if format_id == failure and not state["failed_write"]:
                state["failed_write"] = True
                raise clipboard.ClipboardError("write failed")
            state["formats"][format_id] = data
            state["sequence"] += 1

        with (
            patch.object(clipboard.user32, "CreateWindowExW", return_value=123),
            patch.object(clipboard.user32, "DestroyWindow", return_value=True),
            patch.object(ClipboardSnapshot, "capture", return_value=snapshot),
            patch.object(clipboard_paste, "_open_clipboard", side_effect=open_clipboard),
            patch.object(clipboard_snapshot, "_open_clipboard", side_effect=open_clipboard),
            patch.object(clipboard.user32, "CloseClipboard", side_effect=close_clipboard),
            patch.object(clipboard.user32, "EmptyClipboard", side_effect=empty_clipboard),
            patch.object(clipboard.user32, "GetClipboardSequenceNumber", side_effect=get_sequence),
            patch.object(clipboard, "_set_clipboard_data", side_effect=set_data),
            patch.object(clipboard_paste, "_set_clipboard_data", side_effect=set_data),
            patch.object(clipboard_snapshot, "_set_clipboard_data", side_effect=set_data),
        ):
            try:
                yield snapshot, state, original_formats, external_formats
            finally:
                snapshot.close()

    def _replace(self):
        content = ClipboardContent("snippet", "<p>snippet</p>", rtf=b"{\\rtf1 snippet}")
        clipboard_paste._replace_clipboard(content, b"marker")

    def test_failed_open_preserves_new_copy_without_attempting_restore(self):
        with self._replacement_scenario("open") as scenario:
            _snapshot, state, _original, external = scenario
            with patch.object(ClipboardSnapshot, "capture") as capture:
                with self.assertRaisesRegex(clipboard.ClipboardError, "open failed"):
                    self._replace()
                capture.assert_not_called()

            self.assertEqual(state["formats"], external)
            self.assertEqual(state["opens"], 1)
            self.assertEqual(state["empties"], 0)
            self.assertFalse(state["locked"])

    def test_failed_empty_preserves_new_copy_without_attempting_restore(self):
        with self._replacement_scenario("empty", external_copy=True) as scenario:
            snapshot, state, _original, external = scenario
            with self.assertRaisesRegex(clipboard.ClipboardError, "could not be cleared"):
                self._replace()

            self.assertEqual(state["formats"], external)
            self.assertEqual(state["opens"], 1)
            self.assertEqual(state["empties"], 0)
            self.assertTrue(snapshot._closed)

    def test_failed_write_restores_all_original_formats_when_version_is_unchanged(self):
        for format_id in (
            clipboard._CLIPBOARD_HISTORY_FORMAT,
            clipboard._CLOUD_CLIPBOARD_FORMAT,
            clipboard.CF_UNICODETEXT,
            clipboard._HTML_FORMAT,
            clipboard._RTF_FORMAT,
            clipboard_paste._MARKER_FORMAT,
        ):
            with self.subTest(format_id=format_id):
                with self._replacement_scenario(format_id) as scenario:
                    snapshot, state, original, _external = scenario
                    with self.assertRaisesRegex(clipboard.ClipboardError, "write failed"):
                        self._replace()

                    self.assertEqual(state["formats"], original)
                    self.assertEqual(state["empties"], 2)
                    self.assertTrue(snapshot._closed)

    def test_failed_write_preserves_copy_published_after_unlock(self):
        with self._replacement_scenario(clipboard._HTML_FORMAT, external_copy=True) as scenario:
            snapshot, state, _original, external = scenario
            with self.assertRaisesRegex(clipboard.ClipboardError, "write failed"):
                self._replace()

            self.assertEqual(state["formats"], external)
            self.assertEqual(state["empties"], 1)
            self.assertTrue(snapshot._closed)

    def test_failed_write_keeps_all_formats_for_retry_after_recovery_access_failure(self):
        for format_id in (
            clipboard._CLIPBOARD_HISTORY_FORMAT,
            clipboard._CLOUD_CLIPBOARD_FORMAT,
            clipboard.CF_UNICODETEXT,
            clipboard._HTML_FORMAT,
            clipboard._RTF_FORMAT,
            clipboard_paste._MARKER_FORMAT,
        ):
            with self.subTest(format_id=format_id):
                with self._replacement_scenario(format_id) as scenario:
                    snapshot, state, original, _external = scenario
                    with patch.object(snapshot, "restore", side_effect=clipboard.ClipboardError("clipboard busy")):
                        with self.assertRaises(ClipboardRestoreError) as raised:
                            self._replace()
                    pending = raised.exception.pending_paste
                    self.assertIsInstance(pending, PendingPaste)
                    self.assertFalse(snapshot._closed)
                    self.assertEqual(state["empties"], 1)
                    pending.restore_clipboard()
                    self.assertEqual(state["formats"], original)
                    self.assertTrue(snapshot._closed)
                    self.assertFalse(state["locked"])

    def test_failed_write_checks_version_after_reopening_for_restore(self):
        with self._replacement_scenario(clipboard._HTML_FORMAT, change_on_recovery=True) as scenario:
            snapshot, state, _original, external = scenario
            with self.assertRaisesRegex(clipboard.ClipboardError, "write failed"):
                self._replace()

            self.assertEqual(state["formats"], external)
            self.assertEqual(state["empties"], 1)
            self.assertTrue(snapshot._closed)

    def test_missing_sequence_reports_recovery_failure_without_another_write(self):
        with self._replacement_scenario(clipboard._HTML_FORMAT, sequence_available=False) as scenario:
            snapshot, state, _original, _external = scenario
            with self.assertRaises(ClipboardRestoreError) as raised:
                self._replace()

            self.assertEqual(str(raised.exception.operation_error), "write failed")
            self.assertEqual(str(raised.exception.restore_error), "The clipboard could not be restored.")
            self.assertEqual(state["empties"], 1)
            self.assertIn(clipboard.CF_UNICODETEXT, state["formats"])
            self.assertFalse(snapshot._closed)
            pending = raised.exception.pending_paste
            self.assertIsInstance(pending, PendingPaste)
            with self.assertRaisesRegex(clipboard.ClipboardError, "could not be restored"):
                pending.restore_clipboard()
            self.assertEqual(state["empties"], 1)
            self.assertFalse(snapshot._closed)


if __name__ == "__main__":
    unittest.main()
