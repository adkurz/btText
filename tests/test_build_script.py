"""Static contracts for portable and installer build outputs."""

import unittest
from pathlib import Path

BUILD_SCRIPT = Path(__file__).resolve().parents[1] / "build.ps1"
PYINSTALLER_SPEC = Path(__file__).resolve().parents[1] / "btText.spec"


class BuildScriptTests(unittest.TestCase):
    """Keep both release variants and their safety checks wired."""

    @classmethod
    def setUpClass(cls):
        cls.script = BUILD_SCRIPT.read_text(encoding="utf-8")

    def test_default_build_creates_portable_archive_and_installer(self):
        self.assertIn(
            '"btText-{0}-portable-windows.zip" -f $Version',
            self.script,
        )
        self.assertIn("installer\\btText.iss", self.script)
        self.assertIn('"--define=MySourceDir=$ApplicationDirectory"', self.script)

    def test_pyinstaller_disables_upx_for_all_build_outputs(self):
        specification = PYINSTALLER_SPEC.read_text(encoding="utf-8")

        self.assertEqual(specification.count("upx=False"), 2)
        self.assertNotIn("upx=True", specification)

    def test_portable_only_build_does_not_require_inno_setup(self):
        self.assertIn("[switch]$PortableOnly", self.script)
        self.assertIn("if (-not $PortableOnly)", self.script)

    def test_inno_setup_build_uses_the_checked_compiler_and_payload(self):
        self.assertIn('[string]$InnoCompiler = ""', self.script)
        self.assertIn(r'"Inno Setup 7\ISCC.exe"', self.script)
        self.assertIn('& $ResolvedInnoCompiler --version', self.script)
        self.assertIn('$env:BTTEXT_INNO_COMPILER = $ResolvedInnoCompiler', self.script)
        self.assertIn('"--no-ide-signtools"', self.script)
        self.assertIn('"--define=MyAppVersion=$Version"', self.script)
        self.assertIn('"--define=MyWindowsVersion=$FileVersion"', self.script)
        self.assertIn('"--output-dir=$BuildDirectory"', self.script)
        self.assertIn('"btText-$Version-setup-windows.exe"', self.script)
        self.assertNotIn("makensis", self.script)

    def test_portable_payload_rejects_user_data_and_install_marker(self):
        for forbidden_name in (
            "uninstall.exe",
            "ReparsePoint",
            "data.db",
            "settings.ini",
            "settings.ini.tmp",
            "bttext-install-mode.json",
        ):
            self.assertIn(forbidden_name, self.script)

    def test_build_checks_expected_outputs(self):
        self.assertIn(
            '"Inno Setup 7 did not create exactly one installer."',
            self.script,
        )
        self.assertIn(
            "The btText archive was not created.",
            self.script,
        )

    def test_runtime_is_checked_before_installation_and_packaging(self):
        python_check = self.script.index(
            "& $VirtualEnvironmentPython tools/check_build_runtime.py"
        )
        dependency_installation = self.script.index(
            "& $VirtualEnvironmentPython -m pip install"
        )
        wx_check = self.script.index("tools/check_build_runtime.py --with-wx")
        packaging = self.script.index("& $VirtualEnvironmentPython -m PyInstaller")
        self.assertLess(python_check, dependency_installation)
        self.assertLess(dependency_installation, wx_check)
        self.assertLess(wx_check, packaging)
        self.assertIn("& $Python tools/check_build_runtime.py", self.script)

    def test_bundle_requires_python_315_and_matching_wx_abi(self):
        self.assertIn("_internal\\python315.dll", self.script)
        self.assertIn("_internal\\wx\\_core.cp315-win_amd64.pyd", self.script)

    def test_build_generates_and_checks_all_markdown_documentation(self):
        self.assertIn("tools/build_documentation.py", self.script)
        self.assertIn("BTTEXT_DOCUMENTATION_DIRECTORY", self.script)
        self.assertIn('-Filter "*.md"', self.script)
        self.assertIn("_internal\\docs", self.script)


if __name__ == "__main__":
    unittest.main()
