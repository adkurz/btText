"""Coordinate inserting snippets into an external Windows application."""

from collections.abc import Callable
from dataclasses import dataclass
import logging
import time

import wx

from core import datamodel
from core.rich_text import ClipboardContent
from core.error_messages import format_user_error
from core.variables import (
    RenderedSnippet,
    VariableError,
    VariableRenderingCancelled,
)
from i18n import _
from platform_support import clipboard, clipboard_paste, keyboard_input, windows
from ui.variable_resolver import prepare_snippet_content, show_variable_error

CLIPBOARD_RESTORE_DELAY_MS = 500
PASTE_AFTER_HIDE_DELAY_MS = 50
CLIPBOARD_RESTORE_ATTEMPTS = 3
CLIPBOARD_RESTORE_RETRY_DELAY_MS = 100

logger = logging.getLogger("bttext.paste")


@dataclass(frozen=True)
class _ScheduledRestore:
    """Retain the timer and the earliest safe clipboard restore time."""

    timer: wx.CallLater
    deadline: float


class PasteController:
    """Manage the external paste target and delayed clipboard restoration."""

    def __init__(
        self,
        parent: wx.Window,
        model: datamodel.DataModel,
        before_paste: Callable[[], None],
        reveal_after_error: Callable[[str, str], None],
        render_snippet: Callable[[str, int | None, bool], RenderedSnippet],
        *,
        clipboard_session: clipboard_paste.ClipboardPasteSession | None = None,
    ):
        """Initialize paste coordination with explicit frame callbacks."""
        self._parent = parent
        self._model = model
        self._before_paste = before_paste
        self._reveal_after_error = reveal_after_error
        self._render_snippet = render_snippet
        self._closed = False
        self._pending_restores: dict[
            clipboard_paste.PendingPaste, _ScheduledRestore
        ] = {}
        self._clipboard_session = (
            clipboard_session
            if clipboard_session is not None
            else clipboard_paste.ClipboardPasteSession()
        )
        self._target_window: windows.WindowIdentity | None = None
        self._foreground_observer: windows.ForegroundWindowObserver | None = None
        self.remember_foreground_window()

    def start_tracking(self) -> None:
        """Keep the latest application target while the frame is hidden."""
        if self._foreground_observer is None:
            try:
                self._foreground_observer = windows.ForegroundWindowObserver(
                    self.remember_window,
                )
            except OSError:
                self._target_window = None
                logger.exception("Could not observe foreground window changes")
                return
            self.remember_foreground_window()

    def stop_tracking(self) -> None:
        """Release foreground observation before the frame is destroyed."""
        if self._foreground_observer is not None:
            self._foreground_observer.close()

    def shutdown(self) -> None:
        """Finish pending restores before the wx event loop can terminate."""
        if self._closed:
            return
        self._closed = True
        self.stop_tracking()
        pending_restores = sorted(
            self._pending_restores.items(), key=lambda item: item[1].deadline,
        )
        self._pending_restores.clear()
        for _pending, scheduled in pending_restores:
            scheduled.timer.Stop()
        for pending, scheduled in pending_restores:
            self._restore_on_shutdown(pending, scheduled.deadline)

    def _restore_on_shutdown(
        self, pending: clipboard_paste.PendingPaste, deadline: float,
    ) -> None:
        """Allow paste processing, then restore with bounded synchronous retries."""
        # Keep the normal paste grace period without pumping wx events that
        # could start another insertion while the frame is being destroyed.
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(remaining)
        for attempt in range(CLIPBOARD_RESTORE_ATTEMPTS):
            try:
                # PendingPaste checks ownership under the clipboard lock, so
                # shutdown preserves newer copies from other applications too.
                pending.restore_clipboard()
                return
            except clipboard.ClipboardError:
                if attempt + 1 == CLIPBOARD_RESTORE_ATTEMPTS:
                    logger.exception("Could not restore the clipboard during shutdown")
                    pending.discard_snapshot()
                    return
                time.sleep(CLIPBOARD_RESTORE_RETRY_DELAY_MS / 1_000)

    def remember_foreground_window(self) -> None:
        """Remember a valid external foreground window as the paste target."""
        handle = windows.get_foreground_window()
        if (
            self._foreground_observer is None
            and windows.is_external_window(handle)
            and windows.is_shell_window(handle)
        ):
            # If observation was unavailable, a tray command cannot establish
            # which application preceded the shell. Do not reuse an old app.
            self._target_window = None
        self.remember_window(handle)

    def remember_window(self, handle: int | None) -> None:
        """Retain application windows without replacing them with the taskbar."""
        if windows.is_external_window(handle) and not windows.is_shell_window(handle):
            self._target_window = windows.get_window_identity(handle)

    @property
    def target_window(self) -> int | None:
        """Return the currently remembered external paste target."""
        return self._target_window.handle if self._target_window is not None else None

    def insert_snippet(self, snippet_id: int) -> None:
        """Hide the frame and schedule insertion into the previous window."""
        if self._closed:
            return
        target = self._target_window
        if target is None:
            wx.MessageBox(
                # Translators: Error when no previously active external window is
                # available as the destination for inserting a snippet.
                _("There is no previous window to insert the snippet into."),
                # Translators: Title of an error inserting a snippet externally.
                _("Paste error"),
                wx.OK | wx.ICON_ERROR,
                self._parent,
            )
            return
        try:
            snippet = self._model.get_snippet(snippet_id)
        except datamodel.DataModelError as error:
            wx.MessageBox(
                format_user_error(error),
                # Translators: Generic title for a failed snippet operation.
                _("Error"),
                wx.OK | wx.ICON_ERROR,
                self._parent,
            )
            return

        try:
            rendered = self._render_snippet(
                snippet.content,
                target.handle,
                snippet.markdown_enabled,
            )
        except VariableRenderingCancelled:
            return
        except VariableError as error:
            show_variable_error(self._parent, error)
            return

        # A modal input dialog may have processed an application exit request.
        if self._closed:
            return
        content = prepare_snippet_content(self._parent, rendered, snippet.markdown_enabled)
        if content is None:
            return
        self._before_paste()
        wx.CallLater(
            PASTE_AFTER_HIDE_DELAY_MS,
            self._paste_after_hide,
            target,
            content,
        )

    def _paste_after_hide(
        self,
        target: windows.WindowIdentity,
        content: ClipboardContent,
    ) -> None:
        """Paste after native window activation has settled."""
        if self._closed:
            return
        try:
            pending = clipboard_paste.paste_text(
                target,
                content,
                session=self._clipboard_session,
            )
        except clipboard.ClipboardError as error:
            if (
                isinstance(error, clipboard_paste.ClipboardRestoreError)
                and error.pending_paste is not None
            ):
                self.schedule_restore(error.pending_paste)
            self._reveal_after_error(
                format_user_error(error),
                # Translators: Title of an error inserting a snippet externally.
                _("Paste error"),
            )
            return
        try:
            if content.cursor_offset_from_end is not None:
                keyboard_input.move_cursor_left(content.cursor_offset_from_end)
        except clipboard.ClipboardError as error:
            self.schedule_restore(pending)
            self._reveal_after_error(
                format_user_error(error),
                # Translators: Title for a failed cursor instruction after paste.
                _("Cursor movement error"),
            )
            return
        self.schedule_restore(pending)

    def schedule_restore(
        self,
        pending: clipboard_paste.PendingPaste,
    ) -> None:
        """Schedule restoration of clipboard contents retained by a paste."""
        if self._closed:
            # A native paste already in progress may return during shutdown.
            self._restore_on_shutdown(
                pending, time.monotonic() + CLIPBOARD_RESTORE_DELAY_MS / 1_000,
            )
            return
        self._schedule_restore(
            pending, CLIPBOARD_RESTORE_DELAY_MS, CLIPBOARD_RESTORE_ATTEMPTS,
        )

    def _schedule_restore(
        self, pending: clipboard_paste.PendingPaste, delay_ms: int, attempts: int,
    ) -> None:
        """Keep every initial or retry timer available for shutdown cleanup."""
        previous = self._pending_restores.pop(pending, None)
        if previous is not None:
            previous.timer.Stop()
        deadline = time.monotonic() + delay_ms / 1_000
        timer = wx.CallLater(
            delay_ms,
            self._restore_clipboard,
            pending,
            attempts,
        )
        self._pending_restores[pending] = _ScheduledRestore(timer, deadline)

    def _restore_clipboard(
        self,
        pending: clipboard_paste.PendingPaste,
        attempts_remaining: int,
    ) -> None:
        """Restore the saved clipboard, retrying transient access failures."""
        if self._closed:
            return
        self._pending_restores.pop(pending, None)
        try:
            pending.restore_clipboard()
        except clipboard.ClipboardError as error:
            if attempts_remaining > 1:
                self._schedule_restore(
                    pending, CLIPBOARD_RESTORE_RETRY_DELAY_MS, attempts_remaining - 1,
                )
                return
            pending.discard_snapshot()
            self._reveal_after_error(
                # Translators: Error after inserting a snippet when restoring the
                # user's old clipboard repeatedly failed. {} is a technical error.
                _(
                    "The previous clipboard contents could not be restored "
                    "after multiple attempts. The clipboard may still contain "
                    "the inserted snippet.\n\n{}"
                ).format(error),
                # Translators: Title of an error restoring the user's clipboard
                # after a snippet was inserted.
                _("Clipboard restore error"),
            )
