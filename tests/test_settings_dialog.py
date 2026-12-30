import dataclasses
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import wx
from wx.lib.scrolledpanel import ScrolledPanel

from core.app_settings import APPEARANCE_DARK, AppSettings
from core.shortcuts import DEFAULT_TOGGLE_HOTKEY, Hotkey
from i18n import _
from ui.settings_dialog import SettingsDialog


class SettingsDialogTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = wx.GetApp() or wx.App(False)

    def setUp(self):
        self.settings = AppSettings(database_file="selected.db")
        self.controller = Mock(settings=self.settings)
        self.controller.apply.return_value = True
        self.view = SettingsDialog(self.controller, ("en", "de"))

    def _click(self, button_id):
        button = self.view.dialog.FindWindow(button_id)
        event = wx.CommandEvent(wx.EVT_BUTTON.typeId, button_id)
        event.SetEventObject(button)
        button.ProcessWindowEvent(event)

    def _record_hotkey(self, hotkey):
        self.view.notebook.SetSelection(3)
        self.view._start_recording(Mock())
        event = Mock()
        event.GetKeyCode.return_value = ord("T")
        event.AltDown.return_value = False
        with (
            patch("ui.settings_dialog.hotkey_from_event", return_value=hotkey),
            patch("ui.settings_dialog.is_modifier_event", return_value=False),
        ):
            self.view._on_character(event)

    def _run_modal(self, action):
        errors = []

        def run_action():
            try:
                self.assertTrue(self.view.dialog.IsModal())
                action()
                self.assertFalse(self.view.dialog.IsShown())
            except BaseException as error:
                errors.append(error)
                if self.view.dialog and self.view.dialog.IsModal():
                    self.view.dialog.EndModal(wx.ID_ABORT)

        def abort():
            errors.append(AssertionError("Preferences editor failed to close"))
            self.view.dialog.EndModal(wx.ID_ABORT)

        timer = wx.CallLater(50, run_action)
        timeout = wx.CallLater(3000, abort)
        try:
            self.view.show(None)
        finally:
            timer.Stop()
            timeout.Stop()
        if errors:
            raise errors[0]
        self.assertTrue(timer.HasRun())

    def test_first_tab_receives_initial_focus_only_on_open(self):
        requests = []
        set_focus = wx.Notebook.SetFocus

        def track_focus(notebook):
            requests.append((notebook, notebook.GetSelection()))
            set_focus(notebook)

        def inspect():
            view = self.view
            self.assertEqual(requests, [(view.notebook, 0)])
            notify.assert_called_once_with(
                wx.ACC_EVENT_OBJECT_FOCUS, view.notebook, wx.OBJID_CLIENT, 1
            )
            view.notebook.SetSelection(1)
            view.notebook.SetSelection(0)
            self.assertEqual(requests, [(view.notebook, 0)])
            notify.assert_called_once()
            self._click(wx.ID_CANCEL)

        with (
            patch.object(wx.Notebook, "SetFocus", track_focus),
            patch.object(wx.Accessible, "NotifyEvent") as notify,
        ):
            self._run_modal(inspect)

    def test_initial_tab_notification_is_discarded_after_navigation_or_close(self):
        with patch.object(wx.Accessible, "NotifyEvent") as notify:
            for shown, focused, selection in (
                (True, False, 0),
                (True, True, 1),
                (False, True, 0),
            ):
                notebook = Mock()
                notebook.IsShownOnScreen.return_value = shown
                notebook.HasFocus.return_value = focused
                notebook.GetSelection.return_value = selection
                self.view._notify_initial_tab_focus(notebook)
            notify.assert_not_called()

    def test_native_pages_and_stock_buttons(self):
        kinds = []
        add_page = wx.PreferencesEditor.AddPage

        def register(editor, page):
            kinds.append(
                page.GetKind() if isinstance(page, wx.StockPreferencesPage) else None
            )
            return add_page(editor, page)

        def inspect():
            view = self.view
            self.assertEqual(kinds, [wx.StockPreferencesPage.Kind_General, None, None, None])
            self.assertTrue(view.dialog.HasFlag(wx.RESIZE_BORDER))
            self.assertIsNone(view.dialog.FindWindow(wx.ID_APPLY))
            self.assertIsInstance(view.dialog.FindWindow(wx.ID_OK), wx.Button)
            self.assertIsInstance(view.dialog.FindWindow(wx.ID_CANCEL), wx.Button)
            self.assertEqual(view.notebook.GetPageCount(), 4)
            self.assertEqual(view.notebook.GetSelection(), 0)
            self.assertEqual(
                [view.notebook.GetPageText(i) for i in range(1, 4)],
                [_("Design"), _("Hotstrings"), _("Keyboard")],
            )
            controls = (
                view.language_choice, view.appearance_choice,
                view.hotstrings_checkbox, view.hotkey_display,
            )
            for index, control in enumerate(controls):
                view.notebook.SetSelection(index)
                page = view.notebook.GetCurrentPage()
                name = view.notebook.GetPageText(index)
                self.assertTrue(name)
                self.assertIsInstance(page, ScrolledPanel)
                self.assertIs(control.GetParent(), page)
                accessible = page.GetAccessible()
                self.assertEqual(accessible.GetName(wx.ACC_SELF), (wx.ACC_OK, name))
                self.assertEqual(
                    accessible.GetRole(wx.ACC_SELF),
                    (wx.ACC_OK, wx.ROLE_SYSTEM_PROPERTYPAGE),
                )
            self._click(wx.ID_CANCEL)

        with patch.object(wx.PreferencesEditor, "AddPage", register):
            self._run_modal(inspect)
        self.controller.apply.assert_not_called()

    def test_each_control_can_revert_to_the_unchanged_settings(self):
        def revert():
            view = self.view
            cases = (
                (view.language_choice, "language", "en", 1),
                (view.appearance_choice, "appearance", APPEARANCE_DARK, 2),
                (view.clipboard_history_checkbox,
                 "include_copied_text_in_clipboard_history", False, None),
                (view.cloud_clipboard_checkbox,
                 "allow_copied_text_cloud_upload", False, None),
                (view.hotstrings_checkbox, "hotstrings_enabled", False, None),
                (view.preserve_hotstring_boundary_checkbox,
                 "preserve_hotstring_boundary", False, None),
                (view.notify_hotstring_expansion_checkbox,
                 "notify_hotstring_expansion", True, None),
                (view.play_hotstring_sound_checkbox, "play_hotstring_sound", True, None),
            )
            for control, field, value, selection in cases:
                with self.subTest(field=field):
                    if selection is None:
                        original = control.GetValue()
                        control.SetValue(value)
                    else:
                        original = control.GetSelection()
                        control.SetSelection(selection)
                    self.assertEqual(
                        view._read_settings(),
                        dataclasses.replace(self.settings, **{field: value}),
                    )
                    if selection is None:
                        control.SetValue(original)
                    else:
                        control.SetSelection(original)
                    self.assertEqual(view._read_settings(), self.settings)

            self._record_hotkey(Hotkey.parse("CTRL+ALT+F8"))
            self._record_hotkey(self.settings.toggle_window_hotkey)
            self._click(wx.ID_OK)

        self._run_modal(revert)
        self.controller.apply.assert_not_called()

    def test_unchanged_ok_preserves_a_language_missing_since_startup(self):
        self.controller.settings = dataclasses.replace(self.settings, language="fr")

        def confirm():
            self.assertEqual(self.view._read_settings(), self.controller.settings)
            self._click(wx.ID_OK)

        self._run_modal(confirm)
        self.controller.apply.assert_not_called()

    def test_ok_passes_one_complete_snapshot(self):
        hotkey = Hotkey.parse("CTRL+ALT+F8")
        expected = dataclasses.replace(
            self.settings, toggle_window_hotkey=hotkey, language="de",
            appearance=APPEARANCE_DARK,
            include_copied_text_in_clipboard_history=False,
            allow_copied_text_cloud_upload=False, hotstrings_enabled=False,
            preserve_hotstring_boundary=False, notify_hotstring_expansion=True,
            play_hotstring_sound=True,
        )

        def edit():
            view = self.view
            view.language_choice.SetSelection(view._language_values.index("de"))
            view.appearance_choice.SetSelection(2)
            view.clipboard_history_checkbox.SetValue(False)
            view.cloud_clipboard_checkbox.SetValue(False)
            view.hotstrings_checkbox.SetValue(False)
            view.preserve_hotstring_boundary_checkbox.SetValue(False)
            view.notify_hotstring_expansion_checkbox.SetValue(True)
            view.play_hotstring_sound_checkbox.SetValue(True)
            self._record_hotkey(hotkey)
            self.controller.apply.assert_not_called()
            self._click(wx.ID_OK)
            self.controller.apply.assert_called_once_with(expected, parent=view.dialog)

        self._run_modal(edit)
        self.assertEqual(self.settings, AppSettings(database_file="selected.db"))

    def test_failed_ok_keeps_draft_open_and_retry_applies_the_same_values(self):
        self.controller.apply.side_effect = (False, True)
        draft = dataclasses.replace(
            self.settings, appearance=APPEARANCE_DARK, allow_copied_text_cloud_upload=False
        )

        def retry():
            view = self.view
            view.appearance_choice.SetSelection(2)
            view.cloud_clipboard_checkbox.SetValue(False)
            self._click(wx.ID_OK)
            self.assertTrue(view.dialog.IsShown())
            self.assertEqual(view._read_settings(), draft)
            self.assertEqual(view.appearance_choice.GetSelection(), 2)
            self.assertFalse(view.cloud_clipboard_checkbox.GetValue())
            self._click(wx.ID_OK)
            self.assertEqual(
                self.controller.apply.call_args_list, [call(draft, parent=view.dialog)] * 2
            )

        self._run_modal(retry)

    def test_cancel_and_close_discard_edits_and_resume_recording_hotkey(self):
        def cancel_changes():
            view = self.view
            self.assertEqual(view._read_settings(), self.settings)
            view.appearance_choice.SetSelection(2)
            view.hotstrings_checkbox.SetValue(False)
            view.notebook.SetSelection(3)
            view._start_recording(Mock())
            if close:
                view.dialog.Close()
            else:
                self._click(wx.ID_CANCEL)

        for close in (False, True):
            with self.subTest(close=close):
                self.controller.reset_mock()
                self._run_modal(cancel_changes)
                self.controller.apply.assert_not_called()
                self.controller.suspend_hotkey.assert_called_once_with()
                self.controller.resume_hotkey.assert_called_once_with()

    def test_page_change_cancels_recording_without_saving(self):
        def change_page():
            view = self.view
            view.notebook.SetSelection(3)
            view._start_recording(Mock())
            view.notebook.SetSelection(0)
            self.assertFalse(view._recording)
            self.controller.resume_hotkey.assert_called_once_with(parent=view.dialog)
            self._click(wx.ID_CANCEL)

        self._run_modal(change_page)
        self.controller.resume_hotkey.assert_called_once()
        self.controller.apply.assert_not_called()

    def test_saved_design_and_sound_are_loaded_and_sound_can_be_disabled(self):
        self.controller.settings = dataclasses.replace(
            self.settings, appearance=APPEARANCE_DARK, play_hotstring_sound=True
        )

        def edit():
            self.assertEqual(self.view.appearance_choice.GetSelection(), 2)
            self.assertTrue(self.view.play_hotstring_sound_checkbox.GetValue())
            self.view.play_hotstring_sound_checkbox.SetValue(False)
            self._click(wx.ID_OK)
            self.controller.apply.assert_called_once_with(
                dataclasses.replace(self.settings, appearance=APPEARANCE_DARK),
                parent=self.view.dialog,
            )

        self._run_modal(edit)

    def test_use_default_retries_unchanged_hotkey_on_ok(self):
        self.controller.apply.return_value = False

        def retry():
            self.view._use_default(Mock())
            self.controller.apply.assert_not_called()
            self._click(wx.ID_OK)
            self.assertTrue(self.view.dialog.IsShown())
            self.controller.apply.assert_called_once_with(
                self.settings, parent=self.view.dialog
            )
            self._click(wx.ID_CANCEL)

        self._run_modal(retry)


class SettingsDialogHotkeyRecordingTestCase(unittest.TestCase):
    @patch("ui.settings_dialog.hotkey_from_event")
    @patch("ui.settings_dialog.is_modifier_event", return_value=True)
    def test_modifier_event_keeps_recording(
        self,
        is_modifier,
        hotkey_from_event,
    ):
        dialog = SimpleNamespace(_recording=True)

        SettingsDialog._on_character(dialog, Mock())

        hotkey_from_event.assert_not_called()

    def test_navigation_outside_recording_is_left_to_wx(self):
        for key in (wx.WXK_TAB, wx.WXK_LEFT, wx.WXK_RIGHT, wx.WXK_PAGEUP):
            with self.subTest(key=key):
                event = Mock()
                event.GetKeyCode.return_value = key
                event.ControlDown.return_value = True
                SettingsDialog._on_character(SimpleNamespace(_recording=False), event)
                event.Skip.assert_called_once_with()

    def test_tab_cancels_recording_and_continues_navigation(self):
        event = Mock()
        event.GetKeyCode.return_value = wx.WXK_TAB
        dialog = SimpleNamespace(
            _recording=True,
            _cancel_recording=Mock(),
        )

        SettingsDialog._on_character(dialog, event)

        dialog._cancel_recording.assert_called_once_with()
        event.Skip.assert_called_once_with()

    @patch(
        "ui.settings_dialog.format_hotkey",
        return_value="Ctrl+Shift+Alt+T",
    )
    @patch(
        "ui.settings_dialog.hotkey_from_event",
        return_value=DEFAULT_TOGGLE_HOTKEY,
    )
    @patch("ui.settings_dialog.is_modifier_event", return_value=False)
    def test_valid_event_updates_candidate_and_finishes_recording(
        self,
        is_modifier,
        hotkey_from_event,
        format_hotkey,
    ):
        event = Mock()
        event.GetKeyCode.return_value = ord("T")
        event.AltDown.return_value = False
        dialog = SimpleNamespace(
            _recording=True,
            _hotkey=Hotkey.parse("CTRL+ALT+F8"),
            hotkey_display=Mock(),
            _finish_recording=Mock(),
        )

        SettingsDialog._on_character(dialog, event)

        self.assertEqual(dialog._hotkey, DEFAULT_TOGGLE_HOTKEY)
        dialog.hotkey_display.SetValue.assert_called_once_with("Ctrl+Shift+Alt+T")
        dialog._finish_recording.assert_called_once()
