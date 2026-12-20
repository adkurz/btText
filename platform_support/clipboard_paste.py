"""Paste snippet content into another Windows application via the clipboard."""

from __future__ import annotations

from collections.abc import Callable
import ctypes
import uuid

from core.user_errors import UserFacingError
from core.rich_text import ClipboardContent
from platform_support import clipboard, keyboard_input, windows
from platform_support.clipboard import (
    ClipboardError,
    _clipboard_owner_window,
    _exclude_current_item_from_history_and_cloud,
    _open_clipboard,
    _set_clipboard_data,
    _set_clipboard_content,
    kernel32,
    user32,
)
from platform_support.clipboard_snapshot import ClipboardSnapshot


class PasteTargetError(UserFacingError, ClipboardError):
    """Describe a changed or unavailable paste target for UI localization."""


class ClipboardRestoreError(ClipboardError):
    """Report an operation failure followed by failed clipboard recovery."""

    def __init__(
        self,
        operation_error: Exception,
        restore_error: Exception,
        *,
        pending_paste: PendingPaste | None = None,
    ):
        """Retain both failures and an optional paste for delayed recovery."""
        self.operation_error = operation_error
        self.restore_error = restore_error
        self.pending_paste = pending_paste
        super().__init__(
            "{operation_error} The previous clipboard contents could not be "
            "restored: {restore_error}".format(
                operation_error=operation_error,
                restore_error=restore_error,
            )
        )


def restore_after_failure(
    restore: Callable[[], None],
    operation_error: Exception,
    *,
    pending_paste: PendingPaste | None = None,
) -> None:
    """Attempt recovery and preserve both errors when recovery also fails."""
    try:
        restore()
    except Exception as restore_error:
        raise ClipboardRestoreError(
            operation_error,
            restore_error,
            pending_paste=pending_paste,
        ) from operation_error


_MARKER_FORMAT = user32.RegisterClipboardFormatW("BTText.PasteMarker")
if not _MARKER_FORMAT:
    raise ctypes.WinError(ctypes.get_last_error())


def _read_clipboard_bytes(format_id: int) -> bytes | None:
    """Read an open clipboard format, returning None only when it is absent."""
    if not user32.IsClipboardFormatAvailable(format_id):
        return None
    # An unreadable marker leaves ownership unknown. Raise so the caller
    # retains the snapshot and checks ownership again on the next attempt.
    handle = user32.GetClipboardData(format_id)
    if not handle:
        raise ClipboardError("A clipboard format could not be read.")
    size = kernel32.GlobalSize(handle)
    if not size:
        raise ClipboardError("A clipboard memory block could not be measured.")
    pointer = kernel32.GlobalLock(handle)
    if not pointer:
        raise ClipboardError("A clipboard memory block could not be accessed.")
    try:
        return ctypes.string_at(pointer, size)
    finally:
        kernel32.GlobalUnlock(handle)


def _replace_clipboard(
    content: ClipboardContent | str,
    marker: bytes,
) -> ClipboardSnapshot:
    """Save the clipboard and replace it with marked snippet content."""
    if isinstance(content, str):
        content = ClipboardContent(content)
    with _clipboard_owner_window() as owner:
        snapshot = None
        clipboard_emptied = False
        failed_sequence = None
        try:
            _open_clipboard(owner=owner)
            try:
                # Hold one lock from capture through the last write. Reopening
                # after capture could discard a newer copy from another app
                # and later restore a stale snapshot over it.
                snapshot = ClipboardSnapshot.capture(clipboard_open=True)
                if not user32.EmptyClipboard():
                    raise ClipboardError("The clipboard could not be cleared.")
                clipboard_emptied = True
                # Even partial content must stay private if writing or recovery fails.
                _exclude_current_item_from_history_and_cloud()
                _set_clipboard_content(content)
                _set_clipboard_data(_MARKER_FORMAT, marker)
            except Exception:
                if clipboard_emptied:
                    # Record our failed write while the clipboard is still locked.
                    # The marker may not have been published yet.
                    failed_sequence = user32.GetClipboardSequenceNumber()
                raise
            finally:
                user32.CloseClipboard()
            return snapshot
        except Exception as operation_error:
            if snapshot is None:
                # Opening or capture failed before any replacement was made.
                raise
            if not clipboard_emptied:
                # Failed access or clearing did not change the clipboard.
                snapshot.close()
                raise

            def owns_failed_replacement() -> bool:
                # Snapshot restoration checks this under its own clipboard lock.
                current_sequence = user32.GetClipboardSequenceNumber()
                if not failed_sequence or not current_sequence:
                    raise ClipboardError("The clipboard could not be restored.")
                return current_sequence == failed_sequence

            # The marker may not have been written. Retain the failed write's
            # sequence check for delayed retries as well as immediate recovery.
            pending = PendingPaste(snapshot, marker, is_owner=owns_failed_replacement)
            restore_after_failure(
                pending.restore_clipboard, operation_error, pending_paste=pending,
            )
            raise


class PendingPaste:
    """A paste whose complete previous clipboard can be restored later."""

    def __init__(
        self,
        snapshot: ClipboardSnapshot,
        marker: bytes,
        *,
        is_owner: Callable[[], bool] | None = None,
    ):
        """Retain a snapshot and optional ownership check for failed writes."""
        self._snapshot = snapshot
        self._marker = marker
        self._is_owner = is_owner

    @classmethod
    def prepare(cls, content: ClipboardContent | str) -> PendingPaste:
        """Replace the clipboard with marked content and retain its snapshot."""
        marker = uuid.uuid4().bytes
        return cls(_replace_clipboard(content, marker), marker)

    def require_ownership(self) -> None:
        """Verify the paste marker after activation, before sending any keys."""
        try:
            _open_clipboard()
            try:
                owned = self._owns_clipboard()
            finally:
                # The target must be able to open the clipboard for Ctrl+V.
                user32.CloseClipboard()
        except ClipboardError as error:
            raise PasteTargetError(
                "paste_clipboard_unavailable",
                "The clipboard could not be checked before pasting.",
            ) from error
        if not owned:
            raise PasteTargetError(
                "paste_clipboard_changed",
                "The clipboard changed before the snippet could be pasted.",
            )

    def restore_clipboard(self) -> None:
        """Restore every old format unless another app changed the clipboard."""
        # Check the private marker (or a failed replacement's sequence) while
        # holding the clipboard open through restoration. New external copies
        # discard the snapshot without being overwritten.
        self._snapshot.restore(is_owner=self._owns_clipboard)

    def _owns_clipboard(self) -> bool:
        """Check the open clipboard's marker or failed replacement sequence."""
        if self._is_owner is not None:
            return self._is_owner()
        return _read_clipboard_bytes(_MARKER_FORMAT) == self._marker

    def read_text(self) -> str | None:
        """Read user text without exposing this paste's temporary content."""
        return self._snapshot.read_text(is_owner=self._owns_clipboard)

    def discard_snapshot(self) -> None:
        """Release the saved clipboard data without attempting another restore."""
        self._snapshot.close()


class ClipboardPasteSession:
    """Coordinate temporary clipboard contents for UI-thread paste operations."""

    def __init__(self) -> None:
        self._pending: PendingPaste | None = None

    def read_text(self) -> str | None:
        """Read the current user clipboard, including a pending paste's backup."""
        if self._pending is not None:
            return self._pending.read_text()
        return clipboard.read_text()

    def prepare(self, content: ClipboardContent | str) -> PendingPaste:
        """Finish the previous restore before capturing another clipboard item."""
        if self._pending is not None:
            # The marker check preserves newer external copies. If restoration
            # fails, retain the old snapshot and reject this replacement so its
            # existing delayed restore can retry without losing the original.
            self._pending.restore_clipboard()
            self._pending = None
        try:
            pending = PendingPaste.prepare(content)
        except ClipboardRestoreError as error:
            # A failed preparation can leave a partial clipboard item. Finish
            # its recovery before any later paste captures another baseline.
            self._pending = error.pending_paste
            raise
        self._pending = pending
        # Old timers may still run, but their successfully restored or discarded
        # snapshots are closed and cannot change this new clipboard item.
        return pending


def paste_text(
    target: windows.WindowIdentity,
    content: ClipboardContent | str,
    *,
    session: ClipboardPasteSession | None = None,
) -> PendingPaste:
    """Activate an unchanged target, populate the clipboard, and paste."""
    if not windows.matches_window_identity(target):
        raise PasteTargetError(
            "paste_target_window_missing",
            "The previously active window no longer exists.",
        )

    pending = (
        session.prepare(content)
        if session is not None
        else PendingPaste.prepare(content)
    )
    try:
        if not windows.activate_window_identity(target):
            raise PasteTargetError(
                "paste_target_window_activation_failed",
                "The previously active window could not be activated.",
            )
        pending.require_ownership()
        # Opening a busy clipboard can take several attempts.
        if windows.get_foreground_window() != target.handle:
            raise PasteTargetError(
                "paste_target_window_activation_failed",
                "The previously active window could not be activated.",
            )
        keyboard_input.send_ctrl_v()
    except Exception as operation_error:
        restore_after_failure(
            pending.restore_clipboard, operation_error, pending_paste=pending,
        )
        raise
    return pending
