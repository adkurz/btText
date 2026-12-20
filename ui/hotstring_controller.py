"""Coordinate global hotstring monitoring and expansion."""

from collections.abc import Callable
from functools import partial
from itertools import islice
import threading

import wx

from core import datamodel
from core.app_settings import AppSettings
from core.error_messages import format_user_error
from core.events import EventEmitter
from core.hotstrings import (
    HotstringExpansionCancelled,
    HotstringExpansionError,
    hotstring_conflicts,
)
from core.variables import (
    VariableError,
    VariableRenderingCancelled,
)
from i18n import _
from platform_support import (
    clipboard,
    hotstring_expansion,
    hotstrings,
    keyboard_input,
    sounds,
    windows,
)
from platform_support.clipboard_paste import (
    ClipboardPasteSession,
    ClipboardRestoreError,
    PendingPaste,
)
from ui.variable_resolver import (
    SnippetRenderer,
    prepare_snippet_content,
    show_variable_error,
)


HOTSTRING_SOUND_FILENAME = "hotstring.wav"


class HotstringController:
    """Own the keyboard hook and expand recognized snippet hotstrings."""

    def __init__(
        self,
        parent: wx.Window,
        ee: EventEmitter,
        model: datamodel.DataModel,
        get_settings: Callable[[], AppSettings],
        schedule_clipboard_restore: Callable[[PendingPaste], None],
        notify_expansion: Callable[[datamodel.Snippet], None],
        render_snippet: SnippetRenderer,
        *,
        clipboard_session: ClipboardPasteSession | None = None,
    ):
        """Create the hook and subscribe to mutations affecting hotstrings."""
        self._parent = parent
        self._model = model
        self._get_settings = get_settings
        self._schedule_clipboard_restore = schedule_clipboard_restore
        self._notify_expansion = notify_expansion
        self._render_snippet = render_snippet
        self._checked_stored_conflicts = False
        self._queue_lock = threading.Lock()
        self._clipboard_session = (
            clipboard_session
            if clipboard_session is not None
            else ClipboardPasteSession()
        )
        self._hook = hotstrings.KeyboardHook(
            self._queue_expansion,
            lambda: windows.is_external_window(windows.get_foreground_window()),
        )
        ee.on("snippet.added", self.refresh)
        ee.on("snippet.edited", self.refresh)
        ee.on("snippets.added", self.refresh)
        ee.on("snippets.edited", self.refresh)
        ee.on("snippets.deleted", self.refresh)
        # Category deletion cascades to snippets without emitting snippet events.
        ee.on("category.deleted", self.refresh)

    def start(self) -> bool:
        """Start monitoring and report whether the hook was installed."""
        try:
            self._hook.start()
        except OSError as error:
            wx.MessageBox(
                str(error),
                # Translators: Title for a failure to monitor or expand a
                # globally typed snippet hotstring.
                _("Hotstring error"),
                wx.OK | wx.ICON_ERROR,
                self._parent,
            )
            return False
        return True

    def stop(self) -> None:
        """Stop monitoring; repeated calls are harmless."""
        self._hook.stop()

    def refresh(self, *_arguments) -> None:
        """Reload active hotstrings after snippet changes or category deletion."""
        try:
            snippets = self._model.get_hotstring_snippets()
            triggers = {
                snippet.hotstring: snippet for snippet in snippets if snippet.hotstring
            }
            self._hook.update(triggers)
        except Exception as error:
            # Changes are already committed. Invalidate queued and future matches
            # before any error dialog can pump pending expansion callbacks.
            self._hook.update({})
            if not isinstance(error, datamodel.DataModelError):
                raise
            wx.MessageBox(
                # Translators: Hotstring matching is paused after a database
                # read failure. {reason} describes the database error.
                _(
                    "btText could not reload hotstrings. Hotstrings are paused. "
                    "Save a snippet or restart btText to try again.\n\n{reason}"
                ).format(reason=format_user_error(error)),
                _("Hotstring error"),
                wx.OK | wx.ICON_ERROR,
                self._parent,
            )
            return

        # Warn once after a successful load. Keep the existing matching order
        # and allow users to correct legacy assignments at their own pace.
        if not self._checked_stored_conflicts:
            self._checked_stored_conflicts = True
            conflicts = hotstring_conflicts(triggers.keys())
            examples = [
                # Translators: The shorter hotstring expands first.
                _("“{shorter}” interrupts “{longer}”").format(
                    shorter=shorter, longer=longer,
                )
                for shorter, longer in islice(conflicts, 5)
            ]
            if examples:
                if next(conflicts, None) is not None:
                    examples.append("…")
                details = "\n".join(examples)
                wx.MessageBox(
                    # Translators: {examples} lists conflicting hotstring pairs.
                    _(
                        "Some hotstrings expand before you can finish typing "
                        "another hotstring.\n\n{examples}\n\n"
                        "Your snippets are unchanged. Use F3 to find a hotstring "
                        "and F2 to edit it."
                    ).format(examples=details),
                    # Translators: Title of the warning about existing hotstring conflicts.
                    _("Conflicting hotstrings"),
                    wx.OK | wx.ICON_WARNING,
                    self._parent,
                )

    def _queue_expansion(
        self,
        snippet: datamodel.Snippet,
        boundary_key: keyboard_input.BoundaryInput,
        checkpoint: hotstrings.InputCheckpoint,
    ) -> bool:
        """Queue expansion only when the foreground window is external."""
        if checkpoint.cancelled.is_set():
            return False
        target_window = checkpoint.context[0]
        if not windows.is_external_window(target_window):
            return False
        target_identity = windows.get_window_identity(target_window)
        if target_identity is None:
            return False
        # A modal variable prompt can pump CallAfter callbacks. Keep later
        # matches native instead of nesting expansion dialogs or deleting text.
        if not self._queue_lock.acquire(blocking=False):
            return False
        try:
            wx.CallAfter(
                self._run_queued_expansion,
                target_identity,
                snippet,
                boundary_key,
                checkpoint,
            )
        except Exception:
            self._queue_lock.release()
            raise
        return True

    def _run_queued_expansion(
        self,
        target: windows.WindowIdentity,
        snippet: datamodel.Snippet,
        boundary_key: keyboard_input.BoundaryInput,
        checkpoint: hotstrings.InputCheckpoint,
    ) -> None:
        """Release the queue reservation even after rendering or native errors."""
        try:
            self._expand(target, snippet, boundary_key, checkpoint)
        finally:
            self._queue_lock.release()

    def _expand(
        self,
        target: windows.WindowIdentity,
        snippet: datamodel.Snippet,
        boundary_key: keyboard_input.BoundaryInput,
        checkpoint: hotstrings.InputCheckpoint,
    ) -> None:
        """Replace a recognized hotstring through the clipboard paste path."""
        with self._hook.expansion(checkpoint):
            self._expand_in_session(target, snippet, boundary_key, checkpoint)

    def _expand_in_session(
        self,
        target: windows.WindowIdentity,
        snippet: datamodel.Snippet,
        boundary_key: keyboard_input.BoundaryInput,
        checkpoint: hotstrings.InputCheckpoint,
    ) -> None:
        """Keep prompt ownership through rendering, activation and insertion."""
        if not self._hook.is_current(checkpoint):
            return
        settings = self._get_settings()
        if not settings.hotstrings_enabled:
            return
        is_current = partial(
            self._hook.is_current, checkpoint, allow_own_foreground=True,
        )
        is_target_current = partial(self._hook.is_current, checkpoint)
        # Text boundaries already reached the application. Only Enter was
        # swallowed because it can submit the current input immediately.
        enter = boundary_key == hotstrings.VK_RETURN
        typed_length = len(snippet.hotstring or "") + int(not enter)
        restore_input = partial(
            self._restore_unexpanded_input, target, enter, checkpoint, is_current,
            is_target_current,
        )
        try:
            rendered = self._render_snippet(
                snippet.content,
                target.handle,
                snippet.markdown_enabled,
                on_input_requested=partial(self._hook.begin_input, checkpoint),
            )
        except VariableRenderingCancelled:
            restore_input()
            return
        except VariableError as error:
            restore_input()
            show_variable_error(self._parent, error)
            return
        content = prepare_snippet_content(
            self._parent, rendered, snippet.markdown_enabled, before_error=restore_input,
        )
        if content is None:
            return
        pending = None
        # Some editors trim trailing spaces on paste. Replay the boundary
        # after Ctrl+V in the same input batch, outside all clipboard formats.
        replay_key = boundary_key if settings.preserve_hotstring_boundary else None
        try:
            pending = hotstring_expansion.expand_hotstring(
                target,
                content,
                typed_length,
                replay_key,
                session=self._clipboard_session,
                is_current=is_current,
                is_target_current=is_target_current,
                target_focus=(
                    checkpoint.context[1] if checkpoint.interactive.is_set() else None
                ),
                on_prepare_failure=restore_input,
            )
            if content.cursor_offset_from_end is not None and is_target_current():
                keyboard_input.move_cursor_left(
                    content.cursor_offset_from_end + int(replay_key is not None)
                )
        except HotstringExpansionCancelled:
            return
        except (clipboard.ClipboardError, HotstringExpansionError) as error:
            if pending is None and isinstance(error, ClipboardRestoreError):
                pending = error.pending_paste
            if pending is not None:
                self._schedule_clipboard_restore(pending)
            self._show_hotstring_error(error)
            return
        self._schedule_clipboard_restore(pending)
        if settings.play_hotstring_sound:
            sounds.play_sound(HOTSTRING_SOUND_FILENAME)
        if settings.notify_hotstring_expansion:
            self._notify_expansion(snippet)

    def _restore_unexpanded_input(
        self,
        target: windows.WindowIdentity,
        enter: bool,
        checkpoint: hotstrings.InputCheckpoint,
        is_current: Callable[[], bool],
        is_target_current: Callable[[], bool],
    ) -> None:
        """Return focus after a prompt without duplicating native text."""
        interactive = checkpoint.interactive.is_set()
        if not enter and not interactive:
            return

        def safe_target() -> bool:
            return is_target_current() and not checkpoint.external_input.is_set()

        try:
            hotstring_expansion.replay_suppressed_boundary(
                target,
                hotstrings.VK_RETURN if enter else None,
                is_current=is_current if interactive else is_target_current,
                is_target_current=safe_target,
                target_focus=checkpoint.context[1] if interactive else None,
            )
        except HotstringExpansionCancelled:
            return
        except (clipboard.ClipboardError, HotstringExpansionError) as error:
            self._show_hotstring_error(error)

    def _show_hotstring_error(self, error: Exception) -> None:
        """Present a localized hotstring operation failure."""
        wx.MessageBox(
            format_user_error(error),
            # Translators: Title for a failure to monitor or expand a
            # globally typed snippet hotstring.
            _("Hotstring error"),
            wx.OK | wx.ICON_ERROR,
            self._parent,
        )
