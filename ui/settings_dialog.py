"""Settings dialog with keyboard-accessible global-hotkey recording."""

from collections.abc import Callable
import dataclasses

import wx
from wx.lib.scrolledpanel import ScrolledPanel

from core.app_settings import APPEARANCES, AppSettings
from core.error_messages import format_user_error
from core.shortcuts import DEFAULT_TOGGLE_HOTKEY
from i18n import SYSTEM_LANGUAGE, _, get_language_display_name
from ui.controls import FocusableReadOnlyTextCtrl
from ui.hotkey_recorder import hotkey_from_event, is_modifier_event
from ui.settings_controller import SettingsController
from ui.shortcut_display import format_hotkey


class _PropertyPageAccessible(wx.Accessible):
    """Report the tab name and property page role for the panel itself."""

    def __init__(self, panel: ScrolledPanel, name: str):
        super().__init__(panel)
        self._name = name

    def GetName(self, childId: int) -> tuple[wx.AccStatus, str]:
        if childId == wx.ACC_SELF:
            return wx.ACC_OK, self._name
        return super().GetName(childId)

    def GetRole(self, childId: int) -> tuple[wx.AccStatus, wx.AccRole]:
        if childId == wx.ACC_SELF:
            return wx.ACC_OK, wx.ROLE_SYSTEM_PROPERTYPAGE
        return super().GetRole(childId)


def _create_panel(
    parent: wx.Window, name: str, build: Callable[[ScrolledPanel], None]
) -> ScrolledPanel:
    panel = ScrolledPanel(parent)
    panel.SetAccessible(_PropertyPageAccessible(panel, name))
    build(panel)
    panel.SetupScrolling()
    return panel


class _GeneralPage(wx.StockPreferencesPage):
    def __init__(self, build: Callable[[ScrolledPanel], None]):
        super().__init__(wx.StockPreferencesPage.Kind_General)
        self._build = build

    def CreateWindow(self, parent: wx.Window) -> wx.Window:
        return _create_panel(parent, self.GetName(), self._build)


class _SettingsPage(wx.PreferencesPage):
    def __init__(self, name: str, build: Callable[[ScrolledPanel], None]):
        super().__init__()
        self._name = name
        self._build = build

    def GetName(self) -> str:
        return self._name

    def CreateWindow(self, parent: wx.Window) -> wx.Window:
        return _create_panel(parent, self.GetName(), self._build)


class SettingsDialog:
    """Edit one settings draft in the modal Windows preferences editor."""

    def __init__(
        self, controller: SettingsController, available_languages: tuple[str, ...]
    ):
        self._controller = controller
        self._available_languages = available_languages

    def show(self, parent: wx.Window | None) -> None:
        self._settings = self._controller.settings
        self._hotkey = self._settings.toggle_window_hotkey
        self._force_hotkey_apply = False
        self._recording = False

        # Translators: Window title for application settings.
        editor = wx.PreferencesEditor(_("Settings"))
        editor.AddPage(_GeneralPage(self._create_general_page))
        # Translators: Tab for selecting the application's visual appearance.
        editor.AddPage(_SettingsPage(_("Design"), self._create_design_page))
        # Translators: Tab for configuring automatic snippet hotstrings.
        editor.AddPage(_SettingsPage(_("Hotstrings"), self._create_hotstrings_page))
        # Translators: Tab for configuring the global keyboard shortcut.
        editor.AddPage(_SettingsPage(_("Keyboard"), self._create_hotkey_page))
        try:
            editor.Show(parent)
        finally:
            # Cancel and window close can destroy the controls during recording.
            if self._recording:
                self._recording = False
                self._controller.resume_hotkey()

    def _on_init_dialog(self, event: wx.InitDialogEvent) -> None:
        """Configure the native dialog once wxMSW has created its buttons."""
        dialog = self.dialog
        dialog.Unbind(wx.EVT_INIT_DIALOG, handler=self._on_init_dialog)
        dialog.SetWindowStyleFlag(dialog.GetWindowStyleFlag() | wx.RESIZE_BORDER)
        dialog.SetMinSize(dialog.FromDIP((620, 430)))
        dialog.SetSize(dialog.FromDIP((720, 500)))
        dialog.CentreOnParent()
        dialog.Bind(wx.EVT_BUTTON, self._on_ok, id=wx.ID_OK)
        dialog.Bind(wx.EVT_CHAR_HOOK, self._on_character)
        self.notebook.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, self._on_page_changed)
        self.notebook.SetFocus()
        wx.CallAfter(self._notify_initial_tab_focus, self.notebook)
        event.Skip()

    @staticmethod
    def _notify_initial_tab_focus(notebook: wx.Notebook) -> None:
        """Report the focused tab after Windows finishes activating the dialog."""
        if not notebook or not notebook.IsShownOnScreen() or not notebook.HasFocus():
            return
        # On opening, Windows reports only the tab list (child 0). MSAA
        # identifies the first tab as child 1, just as on arrow navigation.
        if notebook.GetSelection() == 0:
            wx.Accessible.NotifyEvent(
                wx.ACC_EVENT_OBJECT_FOCUS, notebook, wx.OBJID_CLIENT, 1
            )

    def _on_page_changed(self, event: wx.BookCtrlEvent) -> None:
        """Stop capturing keys on a hidden page and leave focus to wx."""
        self._cancel_recording()
        event.Skip()

    def _create_general_page(self, page: ScrolledPanel) -> None:
        """Create controls for language and clipboard privacy."""
        self.notebook = page.GetParent()
        self.dialog = page.GetTopLevelParent()
        self.dialog.Bind(wx.EVT_INIT_DIALOG, self._on_init_dialog)
        # Translators: Label for the user-interface language selector.
        # "&" marks the keyboard mnemonic for the adjacent choice control.
        language_label = wx.StaticText(page, label=_("&Language"))
        self._language_values = (SYSTEM_LANGUAGE, *self._available_languages)
        # A catalog removed since startup must not reset the saved choice on OK.
        if self._settings.language not in self._language_values:
            self._language_values += (self._settings.language,)
        language_labels = tuple(
            get_language_display_name(language, wx) for language in self._language_values
        )
        self.language_choice = wx.Choice(page, choices=language_labels)
        self.language_choice.SetSelection(
            self._language_values.index(self._settings.language)
        )

        restart_note = wx.StaticText(
            page,
            # Translators: Explains that a newly selected interface language is
            # loaded the next time the application starts.
            label=_("Language changes take effect after restarting btText."),
        )
        restart_note.Wrap(540)

        self.clipboard_history_checkbox = wx.CheckBox(
            page,
            # Translators: General setting that controls whether text copied from
            # a snippet is added to the Windows clipboard history. "&" marks the
            # keyboard mnemonic.
            label=_("Include copied snippet &text in the Windows clipboard history"),
        )
        self.clipboard_history_checkbox.SetValue(
            self._settings.include_copied_text_in_clipboard_history
        )
        self.cloud_clipboard_checkbox = wx.CheckBox(
            page,
            # Translators: General setting that controls whether copied snippet
            # text may be synchronized through the Windows cloud clipboard.
            # "&" marks the keyboard mnemonic.
            label=_("Allow copied snippet text to be stored in the Windows &cloud"),
        )
        self.cloud_clipboard_checkbox.SetValue(
            self._settings.allow_copied_text_cloud_upload
        )
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(language_label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 12)
        sizer.Add(
            self.language_choice,
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            12,
        )
        sizer.Add(
            restart_note,
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            12,
        )
        sizer.Add(
            self.clipboard_history_checkbox,
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            12,
        )
        sizer.Add(
            self.cloud_clipboard_checkbox,
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            12,
        )
        page.SetSizer(sizer)

    def _create_design_page(self, page: ScrolledPanel) -> None:
        """Create controls for selecting the application appearance."""
        self.appearance_choice = wx.RadioBox(
            page,
            # Translators: Group label for choosing the light or dark design.
            # "&" marks the keyboard mnemonic.
            label=_("&Appearance"),
            choices=(
                # Translators: Follow the operating system's light/dark mode.
                _("Use &system setting"),
                # Translators: Always use the light application design.
                _("&Light"),
                # Translators: Always use the dark application design.
                _("&Dark"),
            ),
            majorDimension=1,
            style=wx.RA_SPECIFY_COLS,
        )
        try:
            selection = APPEARANCES.index(self._settings.appearance)
        except ValueError:
            selection = 0
        self.appearance_choice.SetSelection(selection)
        restart_note = wx.StaticText(
            page,
            # Translators: Explains when a newly selected design is loaded.
            label=_("Design changes take effect after restarting btText."),
        )
        restart_note.Wrap(540)

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(
            self.appearance_choice,
            0,
            wx.EXPAND | wx.ALL,
            12,
        )
        sizer.Add(
            restart_note,
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            12,
        )
        page.SetSizer(sizer)

    def _create_hotstrings_page(self, page: ScrolledPanel) -> None:
        """Create controls for automatic snippet expansion."""
        description = wx.StaticText(
            page,
            # Translators: Explanation on the hotstring settings page.
            label=_(
                "Hotstrings expand a snippet after its abbreviation is followed "
                "by Space, Enter, or punctuation."
            ),
        )
        description.Wrap(540)
        self.hotstrings_checkbox = wx.CheckBox(
            page,
            # Translators: Setting that enables automatic expansion of snippet
            # hotstrings. "&" marks the keyboard mnemonic.
            label=_("&Enable hotstrings"),
        )
        self.hotstrings_checkbox.SetValue(self._settings.hotstrings_enabled)
        self.preserve_hotstring_boundary_checkbox = wx.CheckBox(
            page,
            # Translators: Hotstring setting that keeps the typed Space, Enter,
            # or punctuation after the expanded snippet.
            label=_("&Keep the ending character after expansion"),
        )
        self.preserve_hotstring_boundary_checkbox.SetValue(
            self._settings.preserve_hotstring_boundary
        )
        self.notify_hotstring_expansion_checkbox = wx.CheckBox(
            page,
            # Translators: Hotstring setting that shows a Windows notification
            # after a snippet was expanded. "&" marks the keyboard mnemonic.
            label=_("Show a Windows &notification after expansion"),
        )
        self.notify_hotstring_expansion_checkbox.SetValue(
            self._settings.notify_hotstring_expansion
        )
        self.play_hotstring_sound_checkbox = wx.CheckBox(
            page,
            # Translators: Hotstring setting that plays an audible confirmation
            # after a successful expansion. "&" marks the keyboard mnemonic.
            label=_("Play a &sound after expansion"),
        )
        self.play_hotstring_sound_checkbox.SetValue(
            self._settings.play_hotstring_sound
        )
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(description, 0, wx.EXPAND | wx.ALL, 12)
        sizer.Add(
            self.hotstrings_checkbox,
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            12,
        )
        sizer.Add(
            self.preserve_hotstring_boundary_checkbox,
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            12,
        )
        sizer.Add(
            self.notify_hotstring_expansion_checkbox,
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            12,
        )
        sizer.Add(
            self.play_hotstring_sound_checkbox,
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            12,
        )
        page.SetSizer(sizer)

    def _create_hotkey_page(self, page: ScrolledPanel) -> None:
        """Create controls for displaying and recording the global hotkey."""
        description = wx.StaticText(
            page,
            # Translators: Settings-page explanation of the global shortcut and
            # its required modifier keys.
            label=_(
                "Configure the global shortcut used to show or hide the main "
                "window. A shortcut must contain Ctrl, Shift, Alt or the "
                "Windows key."
            ),
        )
        description.Wrap(540)

        # Translators: Label for the currently configured global shortcut.
        # "&" marks the keyboard mnemonic for the adjacent read-only field.
        hotkey_label = wx.StaticText(page, label=_("Current &hotkey"))
        self.hotkey_display = FocusableReadOnlyTextCtrl(
            page,
            value=format_hotkey(self._hotkey),
        )
        self.hotkey_display.SetName(
            # Translators: Accessible name for the read-only field displaying
            # the currently configured global show-or-hide shortcut.
            _("Current show or hide window shortcut")
        )

        self.record_button = wx.Button(
            page,
            # Translators: Button that starts listening for a new global
            # shortcut. "&" marks the keyboard mnemonic.
            label=_("&Record new shortcut"),
        )
        self.record_button.Bind(wx.EVT_BUTTON, self._start_recording)
        self.cancel_recording_button = wx.Button(
            page,
            # Translators: Button that stops the current shortcut recording
            # without accepting it. "&" marks the keyboard mnemonic.
            label=_("Cancel &recording"),
        )
        self.cancel_recording_button.Enable(False)
        self.cancel_recording_button.Bind(
            wx.EVT_BUTTON,
            self._cancel_recording,
        )
        # Translators: Button that selects btText's default global shortcut as
        # the pending setting. "&" marks the keyboard mnemonic.
        default_button = wx.Button(page, label=_("Use &default"))
        default_button.Bind(wx.EVT_BUTTON, self._use_default)

        self.recording_status = wx.StaticText(
            page,
            # Translators: Initial status before shortcut recording starts.
            label=_("Recording is not active."),
        )
        # Translators: Accessible name for the text that reports shortcut
        # recording instructions and results.
        self.recording_status.SetName(_("Shortcut recording status"))

        button_sizer = wx.BoxSizer(wx.HORIZONTAL)
        button_sizer.Add(self.record_button, 0, wx.RIGHT, 8)
        button_sizer.Add(self.cancel_recording_button, 0, wx.RIGHT, 8)
        button_sizer.Add(default_button)

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(description, 0, wx.EXPAND | wx.ALL, 12)
        sizer.Add(hotkey_label, 0, wx.LEFT | wx.RIGHT, 12)
        sizer.Add(
            self.hotkey_display,
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            12,
        )
        sizer.Add(button_sizer, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)
        sizer.Add(
            self.recording_status,
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            12,
        )
        page.SetSizer(sizer)

    def _start_recording(self, event: wx.CommandEvent):
        """Suspend the global binding and begin capturing key events."""
        # Release the global registration while the dialog captures its keys.
        if self._recording:
            return
        self._controller.suspend_hotkey()
        self._recording = True
        # Translators: Temporary button label while btText waits for the user to
        # press a new global shortcut.
        self.record_button.SetLabel(_("Press shortcut now"))
        self.record_button.SetName(
            # Translators: Accessible name while btText is waiting for a shortcut;
            # Escape cancels and Tab leaves the recording control.
            _(
                "Recording shortcut. Press Escape to cancel or Tab to leave "
                "recording."
            )
        )
        self.cancel_recording_button.Enable(True)
        self.recording_status.SetLabel(
            # Translators: Instructions shown while recording a new global
            # shortcut. Keep Escape, Tab, and Shift+Tab recognizable key names.
            _(
                "Press one shortcut now. Escape cancels; Tab and Shift+Tab "
                "remain available."
            )
        )
        self.recording_status.Wrap(540)
        self.record_button.SetFocus()

    def _cancel_recording(self, event=None):
        """Cancel recording and retain the previously selected hotkey."""
        if not self._recording:
            return
        # Translators: Status after the user cancels shortcut recording.
        self._finish_recording(_("Shortcut recording cancelled."))

    def _finish_recording(self, status: str):
        """Leave recording mode, resume the binding, and report status."""
        was_recording = self._recording
        self._recording = False
        # Translators: Button label restored after shortcut recording ends; it
        # starts listening for another shortcut. "&" marks the mnemonic.
        self.record_button.SetLabel(_("&Record new shortcut"))
        # Translators: Accessible button name restored after recording ends; the
        # button starts recording another global shortcut.
        self.record_button.SetName(_("Record new shortcut"))
        self.cancel_recording_button.Enable(False)
        self.recording_status.SetLabel(status)
        self.recording_status.Wrap(540)
        if was_recording:
            self._controller.resume_hotkey(parent=self.dialog)

    def _on_character(self, event: wx.KeyEvent):
        """Interpret one captured key event as navigation or a hotkey."""
        if not self._recording:
            event.Skip()
            return

        key_code = event.GetKeyCode()
        if key_code == wx.WXK_ESCAPE:
            self._cancel_recording()
            return
        if key_code == wx.WXK_TAB or (event.AltDown() and key_code == wx.WXK_F4):
            self._cancel_recording()
            event.Skip()
            return
        if is_modifier_event(event):
            return

        try:
            hotkey = hotkey_from_event(event)
        except ValueError as error:
            wx.Bell()
            self._finish_recording(
                # Translators: Status announced after an invalid shortcut ends
                # recording. {error} explains why the key was rejected.
                _("Shortcut not accepted: {error}. Recording has stopped.").format(
                    error=format_user_error(error)
                )
            )
            return

        self._hotkey = hotkey
        self.hotkey_display.SetValue(format_hotkey(hotkey))
        self._finish_recording(
            # Translators: Status after recording a shortcut such as Ctrl+Alt+T.
            _("Shortcut {shortcut} recorded. Choose OK to activate it.").format(
                shortcut=format_hotkey(hotkey)
            )
        )

    def _use_default(self, event: wx.CommandEvent):
        """Retry registration even if the default is already configured."""
        self._cancel_recording()
        self._hotkey = DEFAULT_TOGGLE_HOTKEY
        self._force_hotkey_apply = True
        self.hotkey_display.SetValue(format_hotkey(self._hotkey))
        self.recording_status.SetLabel(
            # Translators: Status after selecting btText's default shortcut.
            _("Default shortcut selected. Choose OK to activate it.")
        )

    def _read_settings(self) -> AppSettings:
        """Collect all pages into a single immutable snapshot."""
        return dataclasses.replace(
            self._settings,
            language=self._language_values[self.language_choice.GetSelection()],
            appearance=APPEARANCES[self.appearance_choice.GetSelection()],
            include_copied_text_in_clipboard_history=(
                self.clipboard_history_checkbox.GetValue()
            ),
            allow_copied_text_cloud_upload=self.cloud_clipboard_checkbox.GetValue(),
            hotstrings_enabled=self.hotstrings_checkbox.GetValue(),
            preserve_hotstring_boundary=(
                self.preserve_hotstring_boundary_checkbox.GetValue()
            ),
            notify_hotstring_expansion=(
                self.notify_hotstring_expansion_checkbox.GetValue()
            ),
            play_hotstring_sound=self.play_hotstring_sound_checkbox.GetValue(),
            toggle_window_hotkey=self._hotkey,
        )

    def _on_ok(self, event: wx.CommandEvent) -> None:
        """Only let wx close the editor after a successful save."""
        self._cancel_recording()
        draft = self._read_settings()
        if self._force_hotkey_apply or draft != self._settings:
            if not self._controller.apply(draft, parent=self.dialog):
                return
        event.Skip()
