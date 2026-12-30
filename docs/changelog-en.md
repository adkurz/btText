# Changelog for btText

## [Unreleased] 

- Improved: The settings dialog is now native and offers improved accessibility.

## [v1.3.3] 2026-12-21

- Changed: btText uses Inno Setup again. Updates keep your installation folder and your choices for starting btText at sign-in and creating a desktop shortcut.

- Changed: btText now prevents you from saving conflicting hotstrings. For example, you cannot use `addr` and `addr.home` together because typing the period would trigger `addr`. You can still use `addr` and `address` together. At startup, btText warns you about existing conflicts and leaves your saved hotstrings unchanged.

- Changed: All dependencies have been updated.

- Changed: Before upgrading an older database, btText checks its structure and saves a `.bak` backup in the same folder. If btText cannot identify the structure or if the backup or upgrade fails, the database remains unchanged.

- Fixed: Opening a current btText database restored from an SQL dump now preserves the category hierarchy, hotstrings and Markdown settings even when the schema version is missing.

- Fixed: Creating a snippet in the current category now selects only the new snippet, so pressing Enter inserts its text. Enter and F2 do nothing when multiple snippets are selected.

- Fixed: Deleted hotstrings no longer expand if a reload fails. In this case, btText displays an error message and pauses automatic expansion until it can reload the hotstrings.

- Fixed: If btText temporarily cannot verify that the clipboard still contains the pasted snippet, it keeps the backup and retries the restore. Anything copied in the meantime is preserved.

- Fixed: If the clipboard changes while btText activates the target window, btText cancels the paste and preserves the new clipboard contents. When expanding a hotstring, it also leaves the typed hotstring in place.

- Fixed: If typing continues quickly after a hotstring or a variable query is canceled, the entered space or punctuation mark is retained. Pressing the Shift key alone no longer cancels the extension.

- Fixed: If btText cannot convert a Markdown snippet, it displays an error message during preview, copying, pasting, and with hotstrings. The clipboard remains unchanged. When pasting manually, the main window remains open; with automatic expansion, the abbreviation remains.

## [v1.3.2] 2026-11-01

- Changed: Tab no longer acts as a hotstring boundary. Tab and Shift+Tab pass through unchanged and reset abbreviation matching, preventing accidental expansion in the next input field.

- Fixed: During rapid successive snippet insertions and hotstring expansions, `{{clipboard}}` now reads the previous user clipboard contents instead of temporary snippet text. Newer copies from other applications take precedence, and reading the variable does not change the clipboard.

- Fixed: Exiting btText shortly after inserting a snippet or expanding a hotstring now completes pending clipboard restoration before the application closes, while preserving newer copies from other applications.

- Fixed: Opening btText from the notification area now inserts snippets into the most recently active application, even after switching applications while btText was hidden. The taskbar, desktop, and their helper and menu windows are not used as paste targets.

- Fixed: Metafile graphics in the previous clipboard contents are now restored correctly after inserting a snippet or expanding a hotstring.

- Fixed: Hotstrings with input variables are now executed in the original target window after the input dialog is confirmed, replacing the entered shortcut. This works without an input timeout and without focus loss when switching windows. The original input field is refocused if it is still present. Closed or reused target windows will still be rejected.

- Fixed: Hotstrings now also work in applications where Windows does not expose the input field focus. Target window identity is still checked before insertion. For hotstrings without an input dialog, available field focus and intervening keyboard and mouse actions also guard replacement.

## [v1.3.1] 2026-10-27

- changed: Large snippet lists now sort faster by preparing weight and name sort keys once per operation. The existing sort order, selection, and focus are preserved.

- Changed: Large Markdown snippets with many paragraphs are now rendered faster as plain text, while preserving line breaks and indentation.

- Changed: Copying, moving, or deleting multiple snippets now refreshes the category tree and hotstrings once per operation, avoiding repeated full reloads for every snippet.

- Changed: Updated to Python 3.15.2.

- Fixed: Invalid or unreadable settings no longer reset the database selection or privacy options. btText now reports the error and stops without overwriting the settings file.

- Fixed: Delayed hotstring expansions are now cancelled if you continue typing or change the target input field, preventing text entered in the meantime or text in another field from being replaced.

- Fixed: The Copy path, Open folder, and Close buttons in the database location dialog are now arranged without overlapping.

- Fixed: Hotstrings now retain the originally typed punctuation mark even when modifier keys are released during a variable prompt. Cancelling the prompt also restores the correct character.

- Fixed: Holding Shift while ending a hotstring with punctuation such as ? no longer changes the paste shortcut or inserts a control character instead of the snippet.

- Fixed: If pasting a snippet or expanding a hotstring fails and the previous clipboard contents cannot be restored immediately, btText now retries restoration automatically. New clipboard contents copied by other applications are preserved.

- Fixed: Databases with missing required columns are now rejected upon opening with an error message specifying the missing columns. This prevents btText from failing to load the main window. A different database can then be selected.

- Fixed: Drag and drop now accepts only active internal category and snippet moves. Text dragged from other applications can no longer trigger unintended moves or errors.

- Fixed: Hotstrings longer than 256 characters are now rejected when saving with a clear error message. This prevents saving triggers that cannot be expanded; your editor input remains available for correction.

- Fixed: Characters entered with Ctrl+Alt, such as backslash (`\`) on a German keyboard, now work as hotstring ending characters, just like characters entered with AltGr.

- Fixed: Inserting snippets through the interface or a hotstring now preserves maximized windows and Windows Snap layouts. The target window is no longer reset to its previous normal size and position.

## [v1.3.0] 2026-10-25

- Added: Text snippets can now optionally be formatted using simple Markdown. When inserted, they are output not only as plain text but also as HTML and RTF, so that the formatting is preserved if supported by the target program. This allows for simple formatting (bold, italics, etc.), links, and citations.

- Changed: Updated to Python 3.15.

- Changed: Dependencies updated.

- Changed: UPX is no longer used to compress the program files in order to achieve faster performance.

- Fixed: Privacy settings for Windows clipboard history and cloud synchronization are now respected even when copying or pasting fails.

- Fixed: Percent signs in database paths no longer cause unexpected issues.

- Fixed: With hotstrings enabled, accents such as ´ were inserted twice instead of combining with the following letter (e.g. to produce é).

- Fixed: A timing issue when pasting snippets could cause newly copied clipboard contents from other applications to be lost and replaced with older contents.

- Fixed: The installer can no longer accidentally update portable versions of btText, which could lead to data loss.

## [v1.2.1] 2026-08-23

- Improved: The installer now ensures that btText is not installed into an existing folder that does not contain btText itself. New installations and updates are still possible without any problems.

- Fixed: Hotstrings now work more reliably during various system events, when switching between windows, and in conjunction with modifier keys (Ctrl, Alt, Shift).

- Fixed: Pasting into other applications now reliably checks whether the window still exists.

- Fixed: Changing the global keyboard shortcut might have caused a misleading error message to appear.

## [v1.2] 2026-08-22

- Added: The **Insert Variable** dialog now shows a preview of the currently selected variable, if possible.

- Added: There is now a setting to play a sound when expanding a hotstring.

- Changed: The installer now uses NSIS, an upgrade is possible without any problems.

- Fixed: If the language is set to the system standard, language-dependent variables, such as date and time, are output in the currently set language of the operating system, even if a suitable btText translation does not yet exist.

## [v1.1] 2026-08-10

- Added: New variable system to automatically fill in certain values, such as date, time or interactively queried values, when inserting snippets. Further information can be found in the user manual.

- Added: The name of the active database is now displayed in the title bar.

- Added: The full path of the active database can now be displayed, copied, and opened in File Explorer.

- Added: Setting to installer to automatically start btText after login.

- Changed: The search now also takes hotstrings into account.

- Fixed: Hotstring expansion for unavailable clipboard formats is now possible.

- Fixed: Hotstring expansions and other temporary paste operations are now reliably prevented from being saved to the Windows clipboard history or synced via the cloud clipboard. Clipboard privacy settings now only apply when snippets are explicitly copied via the context menu or Ctrl+Shift+C.

- Fixed: If the list of snippets is focused after changing a category, the first list entry now receives the focus correctly.

- Fixed: The installer can now close btText for an upgrade.

## [v1.0] 2026-08-02

First Version
