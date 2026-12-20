"""Exercise the actual Inno Setup script under a disposable Windows identity."""

import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
import uuid

if os.name == "nt":
    import winreg

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "installer/btText.iss").read_text(encoding="utf-8")
SILENT = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"]


def find_compiler():
    if os.environ.get("BTTEXT_INNO_COMPILER"):
        return os.environ["BTTEXT_INNO_COMPILER"]
    for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        if os.environ.get(variable):
            compiler = Path(os.environ[variable]) / "Inno Setup 7/ISCC.exe"
            if compiler.is_file():
                return str(compiler)
    compiler = shutil.which("ISCC.exe")
    if compiler:
        version = subprocess.run(
            [compiler, "--version"], capture_output=True, timeout=10,
        )
        if version.returncode == 0 and version.stdout.startswith(b"7."):
            return compiler
    return None


class InstallerDefinitionTests(unittest.TestCase):
    def test_per_user_identity_and_platform(self):
        for directive in (
            '#define MyAppId "btText.AdrianKurz"',
            "PrivilegesRequired=lowest",
            "SetupArchitecture=x64",
            "ArchitecturesAllowed=x64os",
            "MinVersion=10.0",
            "AppVersion={#MyAppVersion}",
            "UninstallDisplayName={#MyAppName}",
            r"{localappdata}\Programs\{#MyAppName}",
            "Flags: nowait postinstall skipifsilent",
            "Local\\btText.UpdateShutdown",
            "{#MyAppName}-{username}",
        ):
            self.assertIn(directive, SCRIPT)

    def test_localized_directory_label_and_explicit_data_removal(self):
        self.assertIn("english.SelectDirBrowseLabel=&Install location:", SCRIPT)
        self.assertIn("german.SelectDirBrowseLabel=&Installationsordner:", SCRIPT)
        self.assertIn("SelectDirBrowseLabel.FocusControl := WizardForm.DirEdit", SCRIPT)
        self.assertIn("Möchten Sie zusätzlich", SCRIPT)
        self.assertIn("MB_YESNO or MB_DEFBUTTON2, IDNO", SCRIPT)
        self.assertIn("or UninstallSilent then Exit", SCRIPT)
        self.assertEqual(SCRIPT.count("DelTree("), 1)
        self.assertIn("DelTree(DataDir, True, True, True)", SCRIPT)
        self.assertNotIn("Exec(", SCRIPT)


@unittest.skipUnless(os.name == "nt" and find_compiler(), "Inno Setup 7 required")
class NativeInstallerTests(unittest.TestCase):
    @staticmethod
    def remove_fixture(temporary):
        # Inno's temporary uninstaller can outlive the original process.
        deadline = time.monotonic() + 8
        while True:
            try:
                temporary.cleanup()
                return
            except PermissionError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.05)

    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(prefix="btText setup ä ")
        cls.addClassCleanup(cls.remove_fixture, temporary)
        cls.root = Path(temporary.name)
        cls.name = "btText-Test-" + uuid.uuid4().hex
        cls.legacy = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{cls.name}"
        cls.current = cls.legacy + "_is1"
        cls.folder = cls.root / "Custom path ä"
        cls.startup = cls.root / "startup" / (cls.name + ".lnk")
        cls.desktop = cls.root / "desktop" / (cls.name + ".lnk")
        cls.data = cls.root / "roaming" / cls.name / "data.db"
        cls.signal = rf"Local\{cls.name}.UpdateShutdown"
        cls.mutex = cls.name + "-running"
        payload = cls.root / "payload"
        (payload / "_internal/nested").mkdir(parents=True)
        (payload / "btText.exe").write_bytes(b"new")
        (payload / "_internal/nested/$literal.dll").write_bytes(b"runtime")
        script = cls.root / "installer.iss"
        definition = (
            SCRIPT.replace("btText.AdrianKurz", cls.name)
            .replace('#define MyAppName "btText"', f'#define MyAppName "{cls.name}"')
            .replace(r"Local\btText.UpdateShutdown", cls.signal)
            .replace("{#MyAppName}-{username}", cls.mutex)
            .replace(r"..\assets\icon.ico", str(ROOT / "assets/icon.ico"))
            .replace("{userstartup}", str(cls.startup.parent).replace("{", "{{"))
            .replace("{userdesktop}", str(cls.desktop.parent).replace("{", "{{"))
            .replace("{userappdata}", str(cls.data.parent.parent).replace("{", "{{"))
            .replace("{localappdata}", str(cls.root).replace("{", "{{"))
            .replace("{group}", str(cls.root / "group").replace("{", "{{"))
        )
        script.write_text(definition, encoding="utf-8")
        shutil.copy(ROOT / "installer/bttext-install-mode.json", cls.root)
        subprocess.run(
            [find_compiler(), "--no-ide-signtools", "--quiet-progress",
             "--define=MyAppVersion=1.3.3", "--define=MyWindowsVersion=1.3.3.0",
             f"--define=MySourceDir={payload}", f"--output-dir={cls.root}", str(script)],
            check=True, timeout=60,
        )
        cls.setup = cls.root / "btText-1.3.3-setup-windows.exe"

    def setUp(self):
        self.addCleanup(self.clean_installation)
        self.folder.mkdir()
        self.data.parent.mkdir(parents=True, exist_ok=True)
        self.data.write_bytes(b"state")
        for link in (self.startup, self.desktop):
            link.parent.mkdir(exist_ok=True)
            link.unlink(missing_ok=True)

    def clean_installation(self):
        for key in (self.current, self.legacy):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
            except FileNotFoundError:
                pass
        if self.folder.exists():
            shutil.rmtree(self.folder)

    def execute(self, executable, *options, success=True):
        log = self.root / "setup.log"
        result = subprocess.run(
            [str(executable), *SILENT, f"/LOG={log}", *options],
            timeout=35, env=dict(os.environ, TEMP=str(self.root), TMP=str(self.root)),
        )
        self.assertEqual(
            result.returncode == 0, success,
            f"Exit {result.returncode}\n" + (log.read_text(encoding="utf-8-sig")[-1800:]
                                            if log.exists() else "No setup log"),
        )

    def uninstall(self):
        executable, = self.folder.glob("unins???.exe")
        self.execute(executable)
        deadline = time.monotonic() + 8
        while executable.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertFalse(executable.exists())
        self.assertEqual(self.data.read_bytes(), b"state")
        with self.assertRaises(FileNotFoundError):
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.current)

    def legacy_install(self, version="1.3.2"):
        (self.folder / "btText.exe").write_bytes(b"old")
        (self.folder / "_internal").mkdir()
        (self.folder / "_internal/bttext-install-mode.json").write_bytes(
            b'{"mode": "installed"}\r\n'
        )
        uninstaller = self.folder / "uninstall.exe"
        uninstaller.write_bytes(b"must not run")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.legacy) as key:
            for name, value in (
                ("InstallLocation", str(self.folder)), ("DisplayVersion", version),
                ("UninstallString", f'"{uninstaller}"'),
            ):
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    def test_fresh_install_upgrade_and_uninstall(self):
        self.execute(self.setup, f"/DIR={self.folder}", "/LANG=german")
        self.assertFalse(self.desktop.exists())
        self.assertFalse(self.startup.exists())
        self.assertTrue((self.folder / "_internal/bttext-install-mode.json").is_file())
        self.execute(self.setup, "/MERGETASKS=autostart,desktopicon")
        self.assertTrue(self.desktop.is_file())
        self.assertTrue(self.startup.is_file())
        self.execute(self.setup, "/MERGETASKS=!autostart,!desktopicon")
        self.assertFalse(self.desktop.exists())
        self.assertFalse(self.startup.exists())
        self.uninstall()
        self.assertFalse(self.folder.exists(), list(self.folder.rglob("*")))

    def test_migration_from_1_2_preserves_files_inside_internal(self):
        self.check_migration("1.2")

    def test_migration_from_1_2_1_preserves_files_in_the_install_directory(self):
        self.check_migration("1.2.1")

    def test_migration_keeps_custom_path_shortcuts_and_user_files(self):
        self.check_migration("1.3.2")

    def check_migration(self, version):
        self.legacy_install(version)
        self.startup.write_bytes(b"existing")
        self.desktop.write_bytes(b"existing")
        files = ("data.db", "settings.ini", "logs/btText.log", "_internal/custom.db",
                 "_internal/nested/keep.txt")
        for name in files:
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"keep")
        self.execute(self.setup, f"/DIR={self.root / 'wrong'}", success=False)
        self.assertTrue((self.folder / "uninstall.exe").exists())
        self.execute(self.setup)
        self.assertEqual((self.folder / "btText.exe").read_bytes(), b"new")
        for name in files:
            self.assertEqual((self.folder / name).read_bytes(), b"keep")
        self.assertFalse((self.folder / "uninstall.exe").exists())
        with self.assertRaises(FileNotFoundError):
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.legacy)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.current) as key:
            self.assertEqual(winreg.QueryValueEx(key, "DisplayVersion")[0], "1.3.3")
            self.assertGreater(winreg.QueryValueEx(key, "EstimatedSize")[0], 0)
            self.assertIn("/SILENT", winreg.QueryValueEx(key, "QuietUninstallString")[0])
        self.assertGreater(self.startup.stat().st_size, len(b"existing"))
        self.assertGreater(self.desktop.stat().st_size, len(b"existing"))
        self.execute(self.setup)
        self.assertTrue(self.startup.is_file())
        self.assertTrue(self.desktop.is_file())
        self.uninstall()
        self.assertFalse(self.startup.exists())
        self.assertFalse(self.desktop.exists())
        self.assertFalse((self.folder / "_internal/nested/$literal.dll").exists())
        for name in files:
            self.assertEqual((self.folder / name).read_bytes(), b"keep")

    def test_locked_legacy_uninstaller_blocks_writes_and_allows_retry(self):
        self.legacy_install("1.3.1")
        with (self.folder / "uninstall.exe").open("rb"):
            self.execute(self.setup, success=False)
        with self.assertRaises(FileNotFoundError):
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.current)
        self.assertEqual((self.folder / "btText.exe").read_bytes(), b"old")
        self.execute(self.setup)
        self.uninstall()

    def test_interrupted_cleanup_recovers_only_in_the_same_directory(self):
        self.legacy_install("1.3.0")
        self.execute(self.setup)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.legacy) as key:
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, "1.3.0")
            winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ,
                              str(self.folder / "uninstall.exe"))
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(self.root))
            self.execute(self.setup, success=False)
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(self.folder))
        self.execute(self.setup)
        with self.assertRaises(FileNotFoundError):
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.legacy)
        self.uninstall()

    def test_1_2_requires_the_installed_marker_and_matching_uninstaller(self):
        self.legacy_install("1.2.1")
        marker = self.folder / "_internal/bttext-install-mode.json"
        marker.write_bytes(b'{"mode": "portable"}')
        self.execute(self.setup, success=False)
        marker.write_bytes(b'{"mode": "installed"}')
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.legacy, 0, winreg.KEY_WRITE) as key:
            winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ,
                              str(self.root / "uninstall.exe"))
        self.execute(self.setup, success=False)
        self.assertEqual((self.folder / "uninstall.exe").read_bytes(), b"must not run")
        self.assertEqual((self.folder / "btText.exe").read_bytes(), b"old")

    def test_rejects_portable_partial_and_unsupported_installations(self):
        self.legacy_install("1.2.10")
        self.execute(self.setup, success=False)
        (self.folder / "_internal/bttext-install-mode.json").unlink()
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.legacy, 0, winreg.KEY_WRITE) as key:
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, "1.3.0")
        self.execute(self.setup, success=False)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, self.legacy)
        (self.folder / "data.db").write_bytes(b"portable")
        self.execute(self.setup, f"/DIR={self.folder}", success=False)
        self.assertEqual((self.folder / "data.db").read_bytes(), b"portable")
        self.assertEqual((self.folder / "btText.exe").read_bytes(), b"old")

    def test_junction_does_not_redirect_upgrade(self):
        self.legacy_install()
        outside = self.root / "external"
        outside.mkdir()
        protected = outside / "$literal.dll"
        protected.write_bytes(b"keep")
        junction = self.folder / "_internal/nested"
        subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(junction), str(outside)],
                       capture_output=True, check=True, timeout=10)
        try:
            self.execute(self.setup, success=False)
            self.assertEqual(protected.read_bytes(), b"keep")
        finally:
            junction.rmdir()

    def test_blocked_shutdown_signals_application_and_preserves_installation(self):
        self.legacy_install()
        kernel = ctypes.WinDLL("kernel32")
        kernel.CreateMutexW.restype = kernel.CreateEventW.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        mutex = kernel.CreateMutexW(None, False, self.mutex)
        event = kernel.CreateEventW(None, True, False, self.signal)
        self.assertTrue(mutex and event)
        try:
            self.execute(self.setup, success=False)
            self.assertEqual(kernel.WaitForSingleObject(event, 0), 0)
            self.assertEqual((self.folder / "btText.exe").read_bytes(), b"old")
            self.assertTrue((self.folder / "uninstall.exe").is_file())
        finally:
            kernel.CloseHandle(event)
            kernel.CloseHandle(mutex)

    def test_uninstaller_refuses_to_remove_a_running_application(self):
        self.execute(self.setup, f"/DIR={self.folder}")
        kernel = ctypes.WinDLL("kernel32")
        kernel.CreateMutexW.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        mutex = kernel.CreateMutexW(None, False, self.mutex)
        self.assertTrue(mutex)
        try:
            executable, = self.folder.glob("unins???.exe")
            self.execute(executable, success=False)
            self.assertEqual((self.folder / "btText.exe").read_bytes(), b"new")
        finally:
            kernel.CloseHandle(mutex)
        self.uninstall()
