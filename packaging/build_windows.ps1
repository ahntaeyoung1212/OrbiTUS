# Build OrbiTUS for Windows x64: PyInstaller one-folder app, zip and Inno Setup installer.
#
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 [-SkipInstaller] [-SelfTest]
#
# Run from a checkout on Windows x64 (Windows 10/11). Needs:
#   - Python 3.12 x64 (python.org installer; found with "py -3.12", or -Python C:\path\to\python.exe)
#   - Inno Setup 6.3+ for the installer (https://jrsoftware.org/isinfo.php), unless -SkipInstaller
# Steps: (re)create .venv with Python 3.12, install packaging\requirements-windows.txt and the
# project, run PyInstaller with packaging\orbitus.spec, optionally run the self-test of the
# frozen app, zip the folder, build the installer, print sizes and SHA-256 (also written to
# dist\SHA256SUMS-Windows-x64.txt).
# Outputs in dist\:
#   OrbiTUS\OrbiTUS.exe                     (one-folder build)
#   OrbiTUS-<version>-Windows-x64.zip       (the same folder, zipped)
#   OrbiTUS-<version>-Windows-x64-Setup.exe (installer)
# Other switches: -Python <python.exe> (base interpreter for a new .venv), -SkipInstall (use .venv
# as it is), -InstallOnly (stop after the venv), -SelfTestDir / -SelfTestTimeout.
#
# English edition: -Edition en (or the environment variable ORBITUS_EDITION=en). It is not a
# second PyInstaller run: the finished standard folder dist\OrbiTUS is copied to
# dist\en\OrbiTUS and one file, _internal\orbitus\edition.txt ("en"), is added; so both
# editions have identical binaries, and the build takes minutes less.
#   ... -Edition en             build the standard folder first, then the English edition from it
#   ... -Edition en -ReuseApp   take the existing dist\OrbiTUS (no venv, no PyInstaller)
# Outputs in dist\en\ (a folder of its own, so that dist\OrbiTUS-*-Setup.exe stays the
# standard installer only):
#   OrbiTUS\OrbiTUS.exe, OrbiTUS-<version>-en-Windows-x64.zip,
#   OrbiTUS-<version>-en-Windows-x64-Setup.exe, SHA256SUMS-Windows-x64-en.txt
# PowerShell 5.1 compatible; keep this file ASCII-only.
[CmdletBinding()]
param(
    [switch]$SkipInstaller,
    [switch]$SelfTest,
    [string]$SelfTestDir = '',
    [int]$SelfTestTimeout = 900,
    [string]$Python = '',
    [switch]$SkipInstall,     # reuse .venv as it is (no pip install)
    [switch]$InstallOnly,     # only create/refresh .venv (CI runs pytest in it before building)
    [string]$Edition = $env:ORBITUS_EDITION,   # '' = standard, 'en' = English edition
    [switch]$ReuseApp         # with -Edition en: use the existing dist\OrbiTUS as it is
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0

$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Spec = Join-Path $Root 'packaging\orbitus.spec'
$Req = Join-Path $Root 'packaging\requirements-windows.txt'
$Iss = Join-Path $Root 'packaging\windows\installer.iss'
$Dist = Join-Path $Root 'dist'
$Work = Join-Path $Root 'build\pyinstaller'
$AppDir = Join-Path $Dist 'OrbiTUS'
$Exe = Join-Path $AppDir 'OrbiTUS.exe'
$Venv = Join-Path $Root '.venv'
$VenvPy = Join-Path $Venv 'Scripts\python.exe'

function Fail([string]$msg) {
    Write-Host "error: $msg" -ForegroundColor Red
    exit 1
}

function Invoke-Native {
    # run a native command; stop on a non-zero exit code
    param([string]$File, [string[]]$Arguments)
    Write-Host "> $File $($Arguments -join ' ')"
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) { Fail "'$File' exited with code $LASTEXITCODE" }
}

function Test-Python312x64([string[]]$cmd) {
    # $cmd: executable followed by its fixed arguments (e.g. 'py','-3.12')
    try {
        $exeName = $cmd[0]
        $pre = @()
        if ($cmd.Count -gt 1) { $pre = $cmd[1..($cmd.Count - 1)] }
        $out = & $exeName @pre -c "import sys, struct, platform; print('%d.%d %d %s' % (sys.version_info[0], sys.version_info[1], struct.calcsize('P') * 8, platform.machine()))" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $out) { return $false }
        return ([string]$out).Trim() -match '^3\.12 64 (AMD64|x86_64)$'
    } catch {
        return $false
    }
}

# ------------------------------------------------------------------ checks
if ($Edition -and $Edition -cne 'en') { Fail "-Edition / ORBITUS_EDITION is '$Edition': use 'en', or leave it unset" }
if ($ReuseApp -and -not $Edition) { Fail '-ReuseApp is only for -Edition en' }
if ($ReuseApp -and $InstallOnly) { Fail '-ReuseApp and -InstallOnly exclude each other' }
$arch = $env:PROCESSOR_ARCHITECTURE
if ($env:PROCESSOR_ARCHITEW6432) { $arch = $env:PROCESSOR_ARCHITEW6432 }
if ($arch -ne 'AMD64') { Fail "this build needs Windows x64 (PROCESSOR_ARCHITECTURE = $arch)" }

$version = $null
$init = Get-Content -LiteralPath (Join-Path $Root 'src\orbitus\__init__.py') -Raw
if ($init -match '(?m)^__version__\s*=\s*["'']([^"'']+)["'']') { $version = $Matches[1] }
if (-not $version) { Fail '__version__ not found in src\orbitus\__init__.py' }
$numeric = (([regex]::Matches($version, '\d+') | Select-Object -First 4 | ForEach-Object { $_.Value }) -join '.')
$tag = ''
if ($Edition) { $tag = "-$Edition" }
Write-Host "== OrbiTUS $version$tag (Windows x64)"

if (-not $ReuseApp) {   # ---- venv and PyInstaller; -ReuseApp skips both

# ------------------------------------------------------------------ venv
if (-not $SkipInstall) {
    $venvOk = (Test-Path -LiteralPath $VenvPy) -and (Test-Python312x64 @($VenvPy))
    if (-not $venvOk) {
        $base = $null
        if ($Python) {
            if (Test-Python312x64 @($Python)) { $base = @($Python) }
            else { Fail "-Python $Python is not a 64-bit Python 3.12" }
        } elseif ((Get-Command py -ErrorAction SilentlyContinue) -and (Test-Python312x64 @('py', '-3.12'))) {
            $base = @('py', '-3.12')
        } elseif ((Get-Command python -ErrorAction SilentlyContinue) -and (Test-Python312x64 @('python'))) {
            $base = @('python')
        } else {
            Fail ("Python 3.12 (64-bit) not found. Install it from https://www.python.org/downloads/windows/ " +
                  "(Windows installer 64-bit, with the 'py' launcher) or pass -Python C:\path\to\python.exe")
        }
        if (Test-Path -LiteralPath $Venv) {
            Write-Host "== removing $Venv (not a 64-bit Python 3.12 venv)"
            Remove-Item -LiteralPath $Venv -Recurse -Force
        }
        Write-Host "== creating $Venv with $($base -join ' ')"
        $pre = @()
        if ($base.Count -gt 1) { $pre = $base[1..($base.Count - 1)] }
        Invoke-Native $base[0] ($pre + @('-m', 'venv', $Venv))
    }
    Invoke-Native $VenvPy @('-m', 'pip', 'install', '--disable-pip-version-check', '--upgrade', 'pip')
    Invoke-Native $VenvPy @('-m', 'pip', 'install', '--disable-pip-version-check',
                            '--only-binary', ':all:', '--no-binary', 'geometric,proxy-tools', '-r', $Req)
    Invoke-Native $VenvPy @('-m', 'pip', 'install', '--disable-pip-version-check', '--no-deps', '-e', $Root)
} elseif (-not (Test-Path -LiteralPath $VenvPy)) {
    Fail "-SkipInstall given but $VenvPy does not exist"
}
Invoke-Native $VenvPy @('-c', "import pyscf, webview, clr, PyInstaller; print('pyscf', pyscf.__version__, '/ pywebview', webview.__version__ if hasattr(webview, '__version__') else '?')")
Invoke-Native $VenvPy @('-m', 'orbitus', '--help')
if ($InstallOnly) { Write-Host "== .venv ready: $VenvPy"; exit 0 }

# ------------------------------------------------------------------ PyInstaller
$t0 = Get-Date
# dist\OrbiTUS is always the standard edition: hide the variable from orbitus.spec
$savedEdition = $env:ORBITUS_EDITION
$env:ORBITUS_EDITION = $null
try {
    Invoke-Native $VenvPy @('-m', 'PyInstaller', '--noconfirm', '--clean', '--workpath', $Work, '--distpath', $Dist, $Spec)
} finally {
    $env:ORBITUS_EDITION = $savedEdition
}
$secs = [int]((Get-Date) - $t0).TotalSeconds
if (-not (Test-Path -LiteralPath $Exe)) { Fail "PyInstaller finished but $Exe is missing" }
$appBytes = (Get-ChildItem -LiteralPath $AppDir -Recurse -File | Measure-Object -Property Length -Sum).Sum
Write-Host ("== built {0} in {1} s ({2:N0} MB)" -f $Exe, $secs, ($appBytes / 1MB))
foreach ($must in @('_internal\pyscf\lib\libcint.dll', '_internal\pyscf\lib\libxc.dll', '_internal\pyscf\lib\libgomp-1.dll',
                    '_internal\webview\lib\Microsoft.Web.WebView2.Core.dll',
                    '_internal\webview\lib\runtimes\win-x64\native\WebView2Loader.dll',
                    '_internal\pythonnet\runtime\Python.Runtime.dll',
                    '_internal\orbitus\web\index.html', '_internal\pyscf\gto\basis\bse_meta.json')) {
    if (-not (Test-Path -LiteralPath (Join-Path $AppDir $must))) {
        Write-Host "warning: expected file missing from the build: $must" -ForegroundColor Yellow
    }
}

}   # ---- end of: if (-not $ReuseApp)

# ------------------------------------------------------------------ English edition
$OutDir = $Dist
if ($Edition) {
    if (-not (Test-Path -LiteralPath $Exe)) { Fail "$Exe not found; build the standard edition first (or drop -ReuseApp)" }
    $built = [string](Get-Item -LiteralPath $Exe).VersionInfo.ProductVersion
    if ($built.Trim() -ne $version) { Fail "$Exe is version '$built', the source is $version; build again without -ReuseApp" }
    if (Test-Path -LiteralPath (Join-Path $AppDir '_internal\orbitus\edition.txt')) {
        Fail "$AppDir has an edition file; it must be the standard edition"
    }
    $OutDir = Join-Path $Dist $Edition
    if (Test-Path -LiteralPath $OutDir) { Remove-Item -LiteralPath $OutDir -Recurse -Force }
    New-Item -ItemType Directory -Path $OutDir | Out-Null
    $source = $AppDir
    $AppDir = Join-Path $OutDir 'OrbiTUS'
    $Exe = Join-Path $AppDir 'OrbiTUS.exe'
    Write-Host "== copying $source to $AppDir"
    Copy-Item -LiteralPath $source -Destination $AppDir -Recurse -Force
    # one ASCII word and a line feed, no BOM: the same bytes as in the macOS build
    [System.IO.File]::WriteAllText((Join-Path $AppDir '_internal\orbitus\edition.txt'), "$Edition`n", [System.Text.Encoding]::ASCII)
    $n0 = @(Get-ChildItem -LiteralPath $source -Recurse -File -Force).Count
    $n1 = @(Get-ChildItem -LiteralPath $AppDir -Recurse -File -Force).Count
    if ($n1 -ne $n0 + 1) { Fail "the copy has $n1 files, expected $n0 + 1" }
    Write-Host "== English edition: $n0 files of the standard edition + edition.txt"
}

# ------------------------------------------------------------------ self-test (optional)
if ($SelfTest) {
    if (-not $SelfTestDir) { $SelfTestDir = Join-Path $Root "build\selftest-windows$tag" }
    & (Join-Path $Root 'packaging\windows\run_selftest.ps1') -Exe $Exe -OutDir $SelfTestDir -TimeoutSeconds $SelfTestTimeout -ExpectLanguage $Edition
    if ($LASTEXITCODE -ne 0) { Fail "self-test of the frozen app failed (see $SelfTestDir)" }
}

# ------------------------------------------------------------------ zip
$zip = Join-Path $OutDir ("OrbiTUS-{0}{1}-Windows-x64.zip" -f $version, $tag)
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
Add-Type -AssemblyName System.IO.Compression.FileSystem
Write-Host "== zipping $AppDir"
[System.IO.Compression.ZipFile]::CreateFromDirectory($AppDir, $zip, [System.IO.Compression.CompressionLevel]::Optimal, $true)
$outputs = @($zip)

# ------------------------------------------------------------------ installer
if (-not $SkipInstaller) {
    $iscc = $null
    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { $iscc = $cmd.Path }
    if (-not $iscc) {
        $candidates = @()
        if (${env:ProgramFiles(x86)}) { $candidates += (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe') }
        if ($env:ProgramFiles) { $candidates += (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe') }
        if ($env:LOCALAPPDATA) { $candidates += (Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe') }
        foreach ($c in $candidates) { if (Test-Path -LiteralPath $c) { $iscc = $c; break } }
    }
    if (-not $iscc) {
        Fail ("Inno Setup 6 (ISCC.exe) not found. Install it from https://jrsoftware.org/isdl.php " +
              "(or 'winget install JRSoftware.InnoSetup'), or run with -SkipInstaller to build only the zip.")
    }
    $isccArgs = @('/Q', "/DAppVersion=$version", "/DAppVersionNumeric=$numeric",
                  "/DAppSourceDir=$AppDir", "/DOutputDir=$OutDir")
    if ($Edition) { $isccArgs += "/DEdition=$Edition" }
    Invoke-Native $iscc ($isccArgs + @($Iss))
    $setup = Join-Path $OutDir ("OrbiTUS-{0}{1}-Windows-x64-Setup.exe" -f $version, $tag)
    if (-not (Test-Path -LiteralPath $setup)) { Fail "ISCC finished but $setup is missing" }
    $outputs = @($setup) + $outputs
}

# ------------------------------------------------------------------ sizes and SHA-256
$sums = Join-Path $OutDir "SHA256SUMS-Windows-x64$tag.txt"
$lines = @()
Write-Host ''
Write-Host '== outputs'
foreach ($f in $outputs) {
    $item = Get-Item -LiteralPath $f
    $hash = (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLower()
    Write-Host ("{0}  {1,8:N1} MB  sha256 {2}" -f $item.Name, ($item.Length / 1MB), $hash)
    $lines += ("{0}  {1}" -f $hash, $item.Name)
}
[System.IO.File]::WriteAllLines($sums, [string[]]$lines)
Write-Host "== SHA-256 written to $sums"
exit 0
