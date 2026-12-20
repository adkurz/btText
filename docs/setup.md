# btText - Installation, Portable Use, and Development

btText is available as a per-user Windows installation and as a portable
archive. Neither packaged version requires Python to be installed.

## Install btText on Windows

1. Run `btText-<version>-setup-windows.exe`.
2. Select the installer language.
3. Choose whether to create a desktop shortcut and start btText at sign-in.
4. Complete the installation and start btText.

The installer does not request administrator privileges. It installs the
program for the current user in:

```text
%LOCALAPPDATA%\Programs\btText
```

It also creates a Start menu entry and a standard Windows uninstaller.

Choose an empty folder or an existing installed btText folder. The installer
rejects portable btText folders; install separately and open the portable
database from the installed application instead.

On first start, btText asks whether to create a new snippet database or open an
existing one. Settings and the default database of the installed version are
stored separately from the program files:

```text
%APPDATA%\btText\settings.ini
%APPDATA%\btText\data.db
```

## Use the portable version

1. Extract `btText-<version>-portable-windows.zip` to a writable directory.
2. Start `btText.exe` from the extracted `btText` directory.

The portable version stores `settings.ini` and its default `data.db` beside
`btText.exe`. Keep the complete directory together when moving the portable
installation.

Do not run the portable version from a protected directory such as
`C:\Program Files`, because it must be able to write its settings and default
database beside the executable.

## Move from portable to installed

btText does not search for, move, or delete portable data automatically.

There are two supported ways to continue using an existing portable database:

- Start the installed version, choose **Open existing database**, and select
  the portable `data.db`. The database remains in its original location, and
  the installed settings store its absolute path.
- Before the first installed start, copy the portable `data.db` to
  `%APPDATA%\btText\data.db`. btText adopts it as the installed default
  database.

Back up `data.db` before copying or moving it. Do not overwrite an existing
database unless its contents are no longer needed.

## Change the active database

Use the database selection command in btText to choose another existing
database or create a new one. btText validates the selected file before saving
the setting. Restart btText after changing the active database.

A database inside the active data directory is stored as a relative filename.
A database in any other directory is stored as an absolute path.

## Update btText

For an installed version, run the new setup executable or use
`winget upgrade --id adkurz.btText --exact`. Setup asks btText to exit,
updates the existing installation in place and preserves settings and databases
in `%APPDATA%\btText`. If btText cannot exit, close it and retry the update.

Inno Setup takes over the registered NSIS installation directory and uses the
existing desktop and startup shortcuts as defaults. It replaces the old
uninstall entry without launching the previous uninstaller. Additional files
and obsolete files outside the new payload may remain in the program folder.

For a portable version:

1. Close btText.
2. Extract the new archive to a new directory.
3. Copy the previous `settings.ini` and `data.db` into the new `btText`
   directory, or continue opening an externally stored database.
4. Start the new executable and verify the data before deleting the old
   directory.

## Uninstall btText

Uninstall btText from Windows **Installed apps**. Silent removal always keeps user data.

The uninstaller removes the files supplied by its release and the shortcuts.
Additional files in the program folder are preserved, including databases,
settings, and logs. Only empty program directories are removed. It then offers
to delete the user data in:

```text
%APPDATA%\btText
```

The removal option is disabled by default. Keeping the data allows a later
installation to reuse the settings and default database.

Select the data-removal option only after backing up `data.db`. It permanently
deletes the complete `%APPDATA%\btText` directory, including the installed
version's settings and default database, and cannot be undone. Databases
selected from other directories are external and are not deleted.

To remove btText without leaving its program-managed files behind:

1. Back up any database that may still be needed.
2. Start the uninstaller.
3. Confirm the optional removal of settings and databases.

To remove the portable version, close btText and delete its extracted
directory. This also deletes a portable `settings.ini` and `data.db` stored in
that directory, so back up the database first.

## Run from source

Running from source is intended for development. It requires standard CPython
3.15 for Windows x64 and wxPython 4.4.0. Other Python versions and free-threaded
builds are not supported. The project targets the
current Python version as soon as its dependencies support it and does not add
compatibility layers for older interpreters.

Create a virtual environment and install the runtime dependencies:

```powershell
py -3.15 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe btText.py
```

The source version stores `settings.ini` and its default `data.db` in the
project directory.

For development, translation work, tests, and packaging, install:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

## Build the Windows releases

The default build requires Inno Setup 7 and creates both release artifacts:

```powershell
.\build.ps1
```

```text
build\btText-<version>-portable-windows.zip
build\btText-<version>-setup-windows.exe
```

The build script:

1. creates or reuses the project `.venv` and checks for CPython 3.15 x64;
2. installs the declared build dependencies;
3. validates and compiles translation catalogs;
4. runs the complete test suite;
5. creates the PyInstaller onedir application;
6. verifies the Python 3.15/wxPython runtime files and absence of user data;
7. creates the portable ZIP;
8. locates and invokes the Inno Setup 7 compiler;
9. creates the per-user x64 installer.

The script locates `ISCC.exe` in the standard Inno Setup 7 installation
directory or on `PATH`. Supply a non-standard location explicitly:

```powershell
.\build.ps1 -InnoCompiler "C:\Path\To\Inno Setup 7\ISCC.exe"
```

Create only the portable artifact without Inno Setup 7:

```powershell
.\build.ps1 -PortableOnly
```

Select the Python interpreter used when creating a missing `.venv`:

```powershell
.\build.ps1 -Python "C:\Path\To\python.exe"
```

An existing `.venv` is reused only if it contains standard CPython 3.15 for
Windows x64. The build stops before installing dependencies if the interpreter
is unsupported. Recreate an older `.venv` with Python 3.15 before building;
`-Python` selects the interpreter only when `.venv` is missing. The build also
checks for wxPython 4.4.0 after installing dependencies.

## Publish a WinGet update

Keep the package ID `adkurz.btText` and the per-user x64 scope. Use
`InstallerType: inno` and `UpgradeBehavior: install` so the setup can upgrade
the existing installation in place. Use the new release URL and SHA-256,
and let WinGet choose the Inno Setup silent switches. Verify the manifest with
`winget validate` and test a silent upgrade in an isolated Windows profile.
Check that Windows lists one btText entry with the new version and that
WinGet recognizes it before submitting the manifest.
