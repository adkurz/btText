; Per-user installer for the PyInstaller onedir build.
#ifndef MyAppVersion
  #error MyAppVersion must be supplied by build.ps1
#endif
#ifndef MyWindowsVersion
  #error MyWindowsVersion must be supplied by build.ps1
#endif
#ifndef MySourceDir
  #error MySourceDir must be supplied by build.ps1
#endif

#define MyAppId "btText.AdrianKurz"
#define MyAppName "btText"
#define MyAppExe "btText.exe"
#define MyPublisher "Adrian Kurz"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyPublisher}
DefaultDirName={code:DefaultDirectory}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DirExistsWarning=no
PrivilegesRequired=lowest
SetupArchitecture=x64
ArchitecturesAllowed=x64os
MinVersion=10.0
OutputBaseFilename=btText-{#MyAppVersion}-setup-windows
SetupIconFile=..\assets\icon.ico
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2/ultra
SolidCompression=yes
WizardStyle=modern dynamic
CloseApplications=no
RestartApplications=no
VersionInfoVersion={#MyWindowsVersion}
VersionInfoCompany={#MyPublisher}
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyWindowsVersion}
VersionInfoProductTextVersion={#MyAppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Messages]
english.SelectDirBrowseLabel=&Install location:
german.SelectDirBrowseLabel=&Installationsordner:

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; \
    GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked; Check: not HadDesktopIcon
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; \
    GroupDescription: "{cm:AdditionalIcons}"; Check: HadDesktopIcon
Name: "autostart"; Description: "{cm:AutoStartProgram,{#MyAppName}}"; \
    GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked; Check: not HadAutostart
Name: "autostart"; Description: "{cm:AutoStartProgram,{#MyAppName}}"; \
    GroupDescription: "{cm:AdditionalIcons}"; Check: HadAutostart

[InstallDelete]
Type: files; Name: "{userdesktop}\{#MyAppName}.lnk"; Tasks: not desktopicon; Check: Upgrading
Type: files; Name: "{userstartup}\{#MyAppName}.lnk"; Tasks: not autostart; Check: Upgrading

[Files]
Source: "{#MySourceDir}\*"; DestDir: "{app}"; \
    Flags: ignoreversion recursesubdirs createallsubdirs
Source: "bttext-install-mode.json"; DestDir: "{app}\_internal"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: dirifempty; Name: "{app}\_internal"
Type: dirifempty; Name: "{app}"

[CustomMessages]
german.CreateDesktopIcon=Desktop-Symbol erstellen
english.AutoStartProgram=Start %1 automatically when I sign in
german.AutoStartProgram=%1 bei der Anmeldung automatisch starten
english.UseEmptyDirectory=Choose an empty folder. To use a portable database, open it in btText after installation.
german.UseEmptyDirectory=Wählen Sie einen leeren Ordner. Eine portable Datenbank können Sie nach der Installation in btText öffnen.
english.UseInstalledDirectory=Select the folder of your existing btText installation to update it.
german.UseInstalledDirectory=Wählen Sie zum Aktualisieren den Ordner Ihrer vorhandenen btText-Installation.
english.InvalidInstallation=Setup could not verify the existing btText installation. Check the program folder and try again.
german.InvalidInstallation=Die vorhandene btText-Installation konnte nicht überprüft werden. Prüfen Sie den Programmordner und versuchen Sie es erneut.
english.ApplicationStillRunning=btText is still running. Close btText and try again.
german.ApplicationStillRunning=btText wird noch ausgeführt. Schließen Sie btText und versuchen Sie es erneut.
english.CleanupFailed=Setup could not remove the previous uninstaller. Close other setup programs and run this setup again.
german.CleanupFailed=Das bisherige Deinstallationsprogramm konnte nicht entfernt werden. Schließen Sie andere Installationsprogramme und führen Sie dieses Setup erneut aus.
english.RemoveUserData=Also permanently delete all settings and databases in %1? External databases will be kept. This cannot be undone.
german.RemoveUserData=Möchten Sie zusätzlich alle Einstellungen und Datenbanken in %1 dauerhaft löschen? Externe Datenbanken bleiben erhalten. Dies kann nicht rückgängig gemacht werden.
english.RemoveUserDataFailed=Some user data could not be removed. Check the remaining files in %1.
german.RemoveUserDataFailed=Einige Nutzerdaten konnten nicht gelöscht werden. Prüfen Sie die verbleibenden Dateien in %1.

[Code]
const
  LegacyKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#MyAppId}';
  InnoKey = LegacyKey + '_is1';
  ReparsePoint = $400;

var
  MigrateNSIS, CleanupFailed: Boolean;
  LegacyHandle: THandle;

function OpenEvent(Access: LongWord; Inherit: Boolean; Name: String): THandle;
  external 'OpenEventW@kernel32.dll stdcall';
function SetEvent(Event: THandle): Boolean;
  external 'SetEvent@kernel32.dll stdcall';
function CloseHandle(Handle: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';
function GetFileAttributes(Path: String): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';
function OpenForDelete(Path: String; Access, Share: LongWord; Security: NativeInt;
  Disposition, Flags: LongWord; Template: THandle): THandle;
  external 'CreateFileW@kernel32.dll stdcall';

function WaitForApplication: Boolean;
var
  MutexName: String;
  Signal: THandle;
  Attempt: Integer;
begin
  MutexName := ExpandConstant('{#MyAppName}-{username}');
  Result := not CheckForMutexes(MutexName);
  if Result then Exit;
  Signal := OpenEvent($0002, False, 'Local\btText.UpdateShutdown');
  if Signal <> 0 then
  begin
    SetEvent(Signal);
    CloseHandle(Signal);
  end;
  for Attempt := 1 to 50 do
  begin
    Sleep(100);
    Result := not CheckForMutexes(MutexName);
    if Result then Exit;
  end;
end;

function DefaultDirectory(Param: String): String;
begin
  if not RegQueryStringValue(HKCU, LegacyKey, 'InstallLocation', Result) or
    (Result = '') then
    Result := ExpandConstant('{localappdata}\Programs\{#MyAppName}');
end;

function Upgrading: Boolean;
begin
  Result := RegKeyExists(HKCU, LegacyKey) or RegKeyExists(HKCU, InnoKey);
end;

procedure InitializeWizard;
begin
  WizardForm.SelectDirBrowseLabel.FocusControl := WizardForm.DirEdit;
end;

function HadDesktopIcon: Boolean;
begin
  Result := RegKeyExists(HKCU, LegacyKey) and
    FileExists(ExpandConstant('{userdesktop}\{#MyAppName}.lnk'));
end;

function HadAutostart: Boolean;
begin
  Result := RegKeyExists(HKCU, LegacyKey) and
    FileExists(ExpandConstant('{userstartup}\{#MyAppName}.lnk'));
end;

{ Never install or uninstall through a junction into an unrelated directory. }
function SafeParents(Path: String): Boolean;
var
  Parent: String;
begin
  Result := False;
  repeat
    if DirExists(Path) and ((GetFileAttributes(Path) and ReparsePoint) <> 0) then Exit;
    Parent := RemoveBackslashUnlessRoot(ExtractFileDir(Path));
    if (Parent = '') or (Parent = Path) then Break;
    Path := Parent;
  until False;
  Result := True;
end;

function SafeDirectory(Path: String; RequireEmpty: Boolean): Boolean;
var
  Entry: TFindRec;
begin
  Result := False;
  if (GetFileAttributes(Path) and ReparsePoint) <> 0 then Exit;
  if not FindFirst(AddBackslash(Path) + '*', Entry) then Exit;
  try
    repeat
      if (Entry.Name <> '.') and (Entry.Name <> '..') then
      begin
        if RequireEmpty or ((Entry.Attributes and ReparsePoint) <> 0) then Exit;
        if ((Entry.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0) and
          not SafeDirectory(AddBackslash(Path) + Entry.Name, False) then Exit;
      end;
    until not FindNext(Entry);
    Result := True;
  finally
    FindClose(Entry);
  end;
end;

function SupportedNSISInstall(Target, Version: String): Boolean;
var
  Marker: AnsiString;
begin
  { The 1.2 installers could accept a populated or portable folder. Verify
    the marker shipped by both releases before adopting that directory. }
  if (Version = '1.2') or (Version = '1.2.1') then
    Result := LoadStringFromFile(Target + '\_internal\bttext-install-mode.json', Marker) and
      (Trim(String(Marker)) = '{"mode": "installed"}')
  else
    Result := (Version = '1.3.0') or (Version = '1.3.1') or (Version = '1.3.2');
end;

function ValidateDirectory: String;
var
  Target, Previous, Version, Command, Key: String;
begin
  Target := RemoveBackslashUnlessRoot(ExpandFileName(WizardDirValue));
  Result := CustomMessage('InvalidInstallation');
  if not SafeParents(Target) then Exit;
  Result := '';
  MigrateNSIS := RegKeyExists(HKCU, LegacyKey);
  if not Upgrading then
  begin
    if DirExists(Target) and not SafeDirectory(Target, True) then
      Result := CustomMessage('UseEmptyDirectory');
    Exit;
  end;

  Result := CustomMessage('InvalidInstallation');
  if MigrateNSIS then Key := LegacyKey else Key := InnoKey;
  if not RegQueryStringValue(HKCU, Key, 'InstallLocation', Previous) or
    (Previous = '') then Exit;
  if CompareText(Target, RemoveBackslashUnlessRoot(Previous)) <> 0 then
  begin
    Result := CustomMessage('UseInstalledDirectory');
    Exit;
  end;
  if not FileExists(Target + '\{#MyAppExe}') or
    not FileExists(Target + '\_internal\bttext-install-mode.json') or
    not SafeDirectory(Target, False) then Exit;
  { A retry may see both entries after an interrupted post-install cleanup.
    Only accept them when both point at this verified installation. }
  if RegKeyExists(HKCU, InnoKey) then
    if not RegQueryStringValue(HKCU, InnoKey, 'InstallLocation', Previous) or
      (CompareText(Target, RemoveBackslashUnlessRoot(Previous)) <> 0) or
      not RegQueryStringValue(HKCU, InnoKey, 'UninstallString', Command) or
      not FileExists(RemoveQuotes(Command)) or
      (CompareText(ExtractFileDir(RemoveQuotes(Command)), Target) <> 0) then Exit;
  if MigrateNSIS then
  begin
    if not RegQueryStringValue(HKCU, LegacyKey, 'DisplayVersion', Version) or
      not SupportedNSISInstall(Target, Version) or
      not RegQueryStringValue(HKCU, LegacyKey, 'UninstallString', Command) or
      (CompareText(RemoveQuotes(Command), Target + '\uninstall.exe') <> 0) or
      (not FileExists(Target + '\uninstall.exe') and not RegKeyExists(HKCU, InnoKey)) then Exit;
  end;
  Result := '';
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Error: String;
begin
  Result := True;
  if CurPageID <> wpSelectDir then Exit;
  Error := ValidateDirectory;
  Result := Error = '';
  if not Result then SuppressibleMsgBox(Error, mbError, MB_OK, IDOK);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Path: String;
begin
  Result := ValidateDirectory;
  if Result <> '' then Exit;
  if not WaitForApplication then
  begin
    Result := CustomMessage('ApplicationStillRunning');
    Exit;
  end;
  Path := AddBackslash(WizardDirValue) + 'uninstall.exe';
  if MigrateNSIS and FileExists(Path) then
  begin
    { Reserve DELETE access before writing anything. A locked NSIS uninstaller
      must not leave two active uninstall entries after an upgrade. }
    LegacyHandle := OpenForDelete(Path, $10000, $5, 0, 3, 0, 0);
    if LegacyHandle = THandle(-1) then Result := CustomMessage('CleanupFailed');
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  { Only retire the previous registration once Inno has installed its own
    files and uninstaller. Never run the NSIS uninstaller. Version 1.2
    recursively deletes _internal and 1.2.1 deletes the entire install folder. }
  if (CurStep = ssPostInstall) and MigrateNSIS then
  begin
    CleanupFailed := (LegacyHandle <> 0) and not DeleteFile(ExpandConstant('{app}\uninstall.exe'));
    if LegacyHandle <> 0 then CloseHandle(LegacyHandle);
    if not CleanupFailed then CleanupFailed := not RegDeleteKeyIncludingSubkeys(HKCU, LegacyKey);
    if CleanupFailed then SuppressibleMsgBox(CustomMessage('CleanupFailed'), mbError, MB_OK, IDOK);
  end;
end;

function GetCustomSetupExitCode: Integer;
begin
  if CleanupFailed then Result := 1 else Result := 0;
end;

function InitializeUninstall: Boolean;
begin
  Result := SafeParents(ExpandConstant('{app}')) and SafeDirectory(ExpandConstant('{app}'), False);
  if not Result then
  begin
    SuppressibleMsgBox(CustomMessage('InvalidInstallation'), mbError, MB_OK, IDOK);
    Exit;
  end;
  while not WaitForApplication do
    if UninstallSilent or (SuppressibleMsgBox(CustomMessage('ApplicationStillRunning'),
      mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY) then
    begin
      Result := False;
      Exit;
    end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if (CurUninstallStep <> usPostUninstall) or UninstallSilent then Exit;
  DataDir := ExpandConstant('{userappdata}\{#MyAppName}');
  if DirExists(DataDir) and (SuppressibleMsgBox(
    FmtMessage(CustomMessage('RemoveUserData'), [DataDir]), mbConfirmation,
    MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES) then
    if not DelTree(DataDir, True, True, True) then
      SuppressibleMsgBox(FmtMessage(CustomMessage('RemoveUserDataFailed'), [DataDir]),
        mbError, MB_OK, IDOK);
end;
