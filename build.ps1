param(
    [string]$Python = "python",
    [switch]$PortableOnly,
    [string]$InnoCompiler = ""
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VirtualEnvironmentDirectory = Join-Path $ProjectRoot ".venv"
$VirtualEnvironmentPython = Join-Path (
    $VirtualEnvironmentDirectory
) "Scripts\python.exe"
$BuildDirectory = Join-Path $ProjectRoot "build"
$ExpectedBuildDirectory = [IO.Path]::GetFullPath(
    (Join-Path $ProjectRoot "build")
)
$ResolvedBuildDirectory = [IO.Path]::GetFullPath($BuildDirectory)
if ($ResolvedBuildDirectory -ne $ExpectedBuildDirectory) {
    throw "Refusing to use an unexpected build directory."
}

function Resolve-InnoCompiler {
    param([string]$RequestedCompiler)

    if ($RequestedCompiler) {
        if (-not (Test-Path -LiteralPath $RequestedCompiler -PathType Leaf)) {
            throw "The specified Inno Setup 7 compiler does not exist: $RequestedCompiler"
        }
        return [IO.Path]::GetFullPath($RequestedCompiler)
    }

    $Candidates = @()
    foreach ($Root in @($env:ProgramW6432, $env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if ($Root) {
            $Candidates += Join-Path $Root "Inno Setup 7\ISCC.exe"
        }
    }
    $Command = Get-Command "ISCC.exe" -CommandType Application -ErrorAction SilentlyContinue
    if ($Command) {
        $Candidates += $Command.Source
    }
    foreach ($Candidate in $Candidates) {
        if (Test-Path -LiteralPath $Candidate -PathType Leaf) {
            return $Candidate
        }
    }

    throw "Inno Setup 7 was not found. Install it, pass -InnoCompiler, or use -PortableOnly."
}

$ResolvedInnoCompiler = $null
if (-not $PortableOnly) {
    $ResolvedInnoCompiler = Resolve-InnoCompiler $InnoCompiler
    $CompilerVersion = & $ResolvedInnoCompiler --version
    if ($LASTEXITCODE -ne 0 -or $CompilerVersion -notmatch '^7\.\d+(\.\d+)*$') {
        throw "Expected Inno Setup 7 at $ResolvedInnoCompiler."
    }
}

$TemporaryRoot = Join-Path (
    [IO.Path]::GetTempPath()
) ("btText-build-" + [guid]::NewGuid().ToString("N"))
$WorkDirectory = Join-Path $TemporaryRoot "work"
$DistributionDirectory = Join-Path $TemporaryRoot "dist"
$DocumentationDirectory = Join-Path $TemporaryRoot "documentation"

Push-Location $ProjectRoot
try {
    if (-not (Test-Path -LiteralPath $VirtualEnvironmentPython -PathType Leaf)) {
        if (Test-Path -LiteralPath $VirtualEnvironmentDirectory) {
            throw "The .venv directory is incomplete. Remove or repair it."
        }
        & $Python tools/check_build_runtime.py
        if ($LASTEXITCODE -ne 0) {
            throw "The selected Python interpreter is unsupported."
        }
        Write-Host "Creating project virtual environment..."
        & $Python -m venv $VirtualEnvironmentDirectory
        if ($LASTEXITCODE -ne 0) {
            throw "Virtual environment creation failed: $LASTEXITCODE."
        }
    }

    Write-Host "Validating the project Python runtime..."
    & $VirtualEnvironmentPython tools/check_build_runtime.py
    if ($LASTEXITCODE -ne 0) {
        throw "The project .venv uses an unsupported Python interpreter."
    }

    Write-Host "Installing build dependencies in .venv..."
    & $VirtualEnvironmentPython -m pip install `
        --disable-pip-version-check `
        -r requirements-dev.txt
    if ($LASTEXITCODE -ne 0) {
        throw "Dependency installation failed with exit code $LASTEXITCODE."
    }

    & $VirtualEnvironmentPython tools/check_build_runtime.py --with-wx
    if ($LASTEXITCODE -ne 0) {
        throw "The project .venv uses an unsupported wxPython runtime."
    }

    Write-Host "Validating translation sources..."
    & $VirtualEnvironmentPython tools/translations.py check
    if ($LASTEXITCODE -ne 0) {
        throw "Translation validation failed with exit code $LASTEXITCODE."
    }

    Write-Host "Compiling runtime translation catalogs..."
    & $VirtualEnvironmentPython tools/translations.py compile
    if ($LASTEXITCODE -ne 0) {
        throw "Translation compilation failed with exit code $LASTEXITCODE."
    }

    Write-Host "Building HTML documentation..."
    & $VirtualEnvironmentPython tools/build_documentation.py `
        (Join-Path $ProjectRoot "docs") `
        $DocumentationDirectory
    if ($LASTEXITCODE -ne 0) {
        throw "Documentation build failed with exit code $LASTEXITCODE."
    }

    Write-Host "Running tests..."
    $PreviousCompiler = $env:BTTEXT_INNO_COMPILER
    try {
        $env:BTTEXT_INNO_COMPILER = $ResolvedInnoCompiler
        & $VirtualEnvironmentPython -m unittest discover -s tests -v
    }
    finally {
        $env:BTTEXT_INNO_COMPILER = $PreviousCompiler
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Tests failed with exit code $LASTEXITCODE."
    }

    Write-Host "Creating portable Windows application..."
    New-Item -ItemType Directory -Path $TemporaryRoot -Force | Out-Null
    $env:BTTEXT_DOCUMENTATION_DIRECTORY = $DocumentationDirectory
    & $VirtualEnvironmentPython -m PyInstaller `
        --noconfirm `
        --clean `
        --workpath $WorkDirectory `
        --distpath $DistributionDirectory `
        btText.spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE."
    }
    Remove-Item Env:BTTEXT_DOCUMENTATION_DIRECTORY -ErrorAction SilentlyContinue

    $ApplicationDirectory = Join-Path $DistributionDirectory "btText"
    $Executable = Join-Path $ApplicationDirectory "btText.exe"
    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
        throw "PyInstaller did not create btText.exe."
    }

    $RequiredRuntimeFiles = @(
        "_internal\python315.dll",
        "_internal\wx\_core.cp315-win_amd64.pyd"
    )
    foreach ($RuntimeFile in $RequiredRuntimeFiles) {
        $BundledRuntimeFile = Join-Path $ApplicationDirectory $RuntimeFile
        if (-not (Test-Path -LiteralPath $BundledRuntimeFile -PathType Leaf)) {
            throw "The application bundle is missing a runtime file: $RuntimeFile"
        }
    }

    $SourceDocuments = Get-ChildItem `
        -LiteralPath (Join-Path $ProjectRoot "docs") `
        -Filter "*.md" `
        -Recurse `
        -File
    $DocumentationSourceRoot = [IO.Path]::GetFullPath(
        (Join-Path $ProjectRoot "docs")
    ).TrimEnd("\", "/")
    foreach ($SourceDocument in $SourceDocuments) {
        $RelativeDocument = $SourceDocument.FullName.Substring(
            $DocumentationSourceRoot.Length
        ).TrimStart("\", "/")
        $RelativeHtml = [IO.Path]::ChangeExtension($RelativeDocument, ".html")
        $BundledDocument = Join-Path $ApplicationDirectory (
            "_internal\docs\{0}" -f $RelativeHtml
        )
        if (-not (Test-Path -LiteralPath $BundledDocument -PathType Leaf)) {
            throw "The application bundle is missing documentation: $BundledDocument"
        }
    }

    $ApplicationCatalogs = Get-ChildItem `
        -LiteralPath (Join-Path $ProjectRoot "locale") `
        -Filter "bttext.mo" `
        -Recurse `
        -File
    foreach ($Catalog in $ApplicationCatalogs) {
        $Language = $Catalog.Directory.Parent.Name
        $WxCatalog = Join-Path $ApplicationDirectory (
            "_internal\wx\locale\{0}\LC_MESSAGES\wxstd.mo" -f $Language
        )
        if (-not (Test-Path -LiteralPath $WxCatalog -PathType Leaf)) {
            throw "The application bundle is missing the wxWidgets catalog: $WxCatalog"
        }
    }

    $Links = Get-ChildItem -LiteralPath $ApplicationDirectory -Force -Recurse -Attributes ReparsePoint
    if ($Links) {
        throw "Linked payload paths are not supported: $($Links.FullName -join ', ')"
    }
    $ForbiddenNames = @("data.db", "settings.ini", "settings.ini.tmp", "uninstall.exe")
    $ForbiddenFiles = Get-ChildItem `
        -LiteralPath $ApplicationDirectory `
        -Recurse `
        -Force `
        -File |
        Where-Object { $_.Name -in $ForbiddenNames }
    if ($ForbiddenFiles) {
        $Paths = ($ForbiddenFiles.FullName -join ", ")
        throw "The application bundle contains forbidden user data: $Paths"
    }
    $InstallModeMarker = Join-Path (
        $ApplicationDirectory
    ) "_internal\bttext-install-mode.json"
    if (Test-Path -LiteralPath $InstallModeMarker) {
        throw "The portable application contains the installed-mode marker."
    }

    $Version = (
        & $VirtualEnvironmentPython -c "import info; print(info.version)"
    ).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $Version) {
        throw "The application version could not be read from info.py."
    }
    if ($Version -notmatch "^[0-9A-Za-z._-]+$") {
        throw "The application version contains unsafe filename characters."
    }
    $NumericVersionParts = @($Version.Split(".") | Where-Object { $_ -match "^\d+$" })
    if ($NumericVersionParts.Count -ne $Version.Split(".").Count -or $NumericVersionParts.Count -gt 4) {
        throw "The application version cannot be represented as a Windows file version."
    }
    while ($NumericVersionParts.Count -lt 4) {
        $NumericVersionParts += "0"
    }
    $FileVersion = $NumericVersionParts -join "."

    if (Test-Path -LiteralPath $BuildDirectory) {
        Remove-Item -LiteralPath $BuildDirectory -Recurse -Force
    }
    New-Item -ItemType Directory -Path $BuildDirectory | Out-Null
    $Archive = Join-Path $BuildDirectory (
        "btText-{0}-portable-windows.zip" -f $Version
    )
    Compress-Archive `
        -LiteralPath $ApplicationDirectory `
        -DestinationPath $Archive `
        -CompressionLevel Optimal

    if (-not (Test-Path -LiteralPath $Archive -PathType Leaf)) {
        throw "The btText archive was not created."
    }

    $Installer = $null
    if (-not $PortableOnly) {
        Write-Host "Creating per-user Windows installer..."
        & $ResolvedInnoCompiler `
            "--no-ide-signtools" `
            "--quiet-progress" `
            "--define=MyAppVersion=$Version" `
            "--define=MyWindowsVersion=$FileVersion" `
            "--define=MySourceDir=$ApplicationDirectory" `
            "--output-dir=$BuildDirectory" `
            (Join-Path $ProjectRoot "installer\btText.iss")
        if ($LASTEXITCODE -ne 0) {
            throw "Inno Setup 7 failed with exit code $LASTEXITCODE."
        }
        $Installers = @(
            Get-ChildItem -LiteralPath $BuildDirectory `
                -Filter "*.exe" `
                -File
        )
        if ($Installers.Count -ne 1 -or $Installers[0].Length -eq 0 -or
            $Installers[0].Name -ne "btText-$Version-setup-windows.exe") {
            throw "Inno Setup 7 did not create exactly one installer."
        }
        $Installer = $Installers[0].FullName
    }

    Write-Host "Build completed successfully:"
    Write-Host $Archive
    if ($Installer) {
        Write-Host $Installer
    }
}
finally {
    Remove-Item Env:BTTEXT_DOCUMENTATION_DIRECTORY -ErrorAction SilentlyContinue
    Pop-Location
    if (
        (Test-Path -LiteralPath $TemporaryRoot) -and
        ([IO.Path]::GetFullPath($TemporaryRoot)).StartsWith(
            [IO.Path]::GetFullPath([IO.Path]::GetTempPath()),
            [StringComparison]::OrdinalIgnoreCase
        )
    ) {
        Remove-Item -LiteralPath $TemporaryRoot -Recurse -Force
    }
}
