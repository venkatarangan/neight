#Requires -Version 5.1
<#
.SYNOPSIS
    One command from a clean checkout to dist\Neight.msix, ready for Partner Center.

.DESCRIPTION
    Run from a normal (non-admin) PowerShell window in the repository folder:

        powershell -ExecutionPolicy Bypass -File .\build_store.ps1
        powershell -ExecutionPolicy Bypass -File .\build_store.ps1 -InstallTools

    (-ExecutionPolicy Bypass because the default policy refuses unsigned scripts.
    -InstallTools first installs whatever tool is missing.)

    What it needs, and nothing else:
      * Windows 10/11 with PowerShell 5.1 (already there).
      * uv      - fetches Python 3.14 and every locked dependency by itself,
                  so NO separate Python install is required.
      * git     - build_msix.ps1 ties the package to a clean, committed tree.
      * Windows SDK - only for makeappx.exe, the tool that writes .msix files.
    -InstallTools installs any of those that are missing, using winget.

    What it does:
      1. Checks the tools and the working tree.
      2. uv sync --locked --group build   (runtime deps + PyInstaller, nothing wider)
      3. buildme.bat --no-bump --store-only -> dist\Neight\  (the onedir Store build)
         and refuses a layout Windows would block (packaging\check_package_layout.py).
      4. Launches the build once, from a throwaway copy, and checks that the window
         really opens.  A failure to start is the one thing that must never ship.
      5. build_msix.ps1 -> dist\Neight.msix

    It does not bump the version (the version in neight.py is what gets packaged)
    and it never uploads anything or touches git history.

.PARAMETER InstallTools
    Install missing uv, git and Windows SDK with winget.

.PARAMETER Direct
    Also build the unsigned direct-download dist\Neight.exe (onefile).  Not needed
    for the Store.

.PARAMETER NoSmoke
    Skip the launch test.  Needed only on a PC with Smart App Control ON, because
    it blocks any unsigned loose build in a folder, which says nothing about the
    Store package.  The Store build itself is checked by the layout check.
#>
param(
    [switch]$InstallTools,
    [switch]$Direct,
    [switch]$NoSmoke
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Step($text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host ""; Write-Host "FAILED: $text" -ForegroundColor Red; exit 1 }
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}

if (-not (Test-Path "neight.py")) { Fail "Run this from the Neight repository folder (neight.py not found)." }

# -- 1. Tools ------------------------------------------------------------------------

function Find-Uv {
    $c = Get-Command uv -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    foreach ($p in @("$env:USERPROFILE\.local\bin\uv.exe", "$env:LOCALAPPDATA\Microsoft\WinGet\Links\uv.exe")) {
        if (Test-Path $p) { return $p }
    }
    return $null
}
function Find-Git { $c = Get-Command git -ErrorAction SilentlyContinue; if ($c) { return $c.Source }; return $null }
function Find-MakeAppx {
    $c = Get-Command makeappx.exe -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    foreach ($root in @("C:\Program Files (x86)\Windows Kits\10\bin", "C:\Program Files\Windows Kits\10\bin")) {
        if (Test-Path $root) {
            $hit = Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending |
                ForEach-Object { Join-Path $_.FullName "x64\makeappx.exe" } | Where-Object { Test-Path $_ } | Select-Object -First 1
            if ($hit) { return $hit }
        }
    }
    return $null
}

Step "Checking tools"
$tools = @(
    @{ Name = "uv";            Find = { Find-Uv };      Winget = "astral-sh.uv";                 Hint = "winget install astral-sh.uv" },
    @{ Name = "git";           Find = { Find-Git };     Winget = "Git.Git";                      Hint = "winget install Git.Git" },
    @{ Name = "Windows SDK (makeappx.exe)"; Find = { Find-MakeAppx }; Winget = "Microsoft.WindowsSDK.10.0.26100";
       Hint = "winget install Microsoft.WindowsSDK.10.0.26100   (or Visual Studio's 'Windows SDK' component)" }
)
$missing = @($tools | Where-Object { -not (& $_.Find) })
foreach ($t in $tools) {
    $found = & $t.Find
    if ($found) { Write-Host ("  ok       {0,-28} {1}" -f $t.Name, $found) }
    else        { Write-Host ("  MISSING  {0}" -f $t.Name) -ForegroundColor Yellow }
}
if ($missing.Count -gt 0) {
    if (-not $InstallTools) {
        Write-Host ""
        Write-Host "Install the missing tool(s), or just rerun with -InstallTools:"
        $missing | ForEach-Object { Write-Host ("  " + $_.Hint) }
        Fail "Missing tools."
    }
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Fail "winget is not available on this PC; install the missing tools by hand (commands above)."
    }
    foreach ($t in $missing) {
        Step ("Installing " + $t.Name)
        & winget install --id $t.Winget -e --silent --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) { Fail ("winget could not install " + $t.Name + ". Try by hand: " + $t.Hint) }
    }
    Refresh-Path
}
$Uv = Find-Uv
$Git = Find-Git
if (-not $Uv)  { Fail "uv still not found. Open a NEW PowerShell window (so PATH refreshes) and run this again." }
if (-not $Git) { Fail "git still not found. Open a NEW PowerShell window and run this again." }
if (-not (Find-MakeAppx)) { Fail "makeappx.exe still not found. Install the Windows SDK, then run this again." }
$uvDir = Split-Path $Uv
if ($env:Path -notlike "*$uvDir*") { $env:Path = "$uvDir;$env:Path" }
Write-Host "  Python   not needed on PATH: uv installs the exact 3.14 the build uses."

# -- 2. Tree and version ---------------------------------------------------------------

Step "Checking the working tree"
$dirty = @(& $Git status --porcelain --untracked-files=no)
if ($dirty.Count -gt 0) {
    $dirty | ForEach-Object { Write-Host "  $_" }
    Fail "Tracked files have uncommitted changes. Commit them first: a Store package must trace back to a commit."
}
$verLine = Select-String -Path "neight.py" -Pattern '^VERSION = "(\d{4})\.(\d{3})"' | Select-Object -First 1
if (-not $verLine) { Fail "Could not read VERSION from neight.py." }
$AppVersion = $verLine.Matches[0].Groups[1].Value + "." + $verLine.Matches[0].Groups[2].Value
$PackageVersion = $verLine.Matches[0].Groups[1].Value + "." + [int]$verLine.Matches[0].Groups[2].Value + ".0.0"
Write-Host "  Building Neight $AppVersion  (package version $PackageVersion)"
Write-Host "  Commit: $((& $Git rev-parse --short HEAD))"

# -- 3. Build ----------------------------------------------------------------------------

Step "Installing the locked build environment (runtime + PyInstaller only)"
& $Uv sync --locked --group build
if ($LASTEXITCODE -ne 0) { Fail "uv sync failed. If it complains the lock is out of date, run 'uv lock' and commit." }

Step "Building the Store folder (dist\Neight\)"
$env:NEIGHT_NO_PAUSE = "1"
$batArgs = "--no-bump"
if (-not $Direct) { $batArgs += " --store-only" }
& $Uv run --no-sync cmd /c "buildme.bat $batArgs"
if ($LASTEXITCODE -ne 0) { Fail "buildme.bat failed (see the messages above)." }
if (-not (Test-Path "dist\Neight\Neight.exe")) { Fail "dist\Neight\Neight.exe was not produced." }

# -- 4. Launch test ------------------------------------------------------------------------

if ($NoSmoke) {
    Step "Launch test skipped (-NoSmoke)"
} else {
    Step "Launch test: does the window actually open?"
    # From a copy: Neight writes settings.json beside its exe, and that must never
    # end up inside the package.
    $copy = Join-Path $env:TEMP ("neight-smoke-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
    Copy-Item "dist\Neight" $copy -Recurse
    # Seed the copy's own settings file.  Neight prefers a settings.json beside the
    # exe, but if none exists and one is already in %LOCALAPPDATA%\Neight it would
    # read and rewrite THAT, i.e. this PC's real settings.
    Set-Content -Path (Join-Path $copy "settings.json") -Value "{}" -Encoding ASCII
    $proc = $null
    $ok = $false
    $why = ""
    try {
        try {
            $proc = Start-Process (Join-Path $copy "Neight.exe") -PassThru
        } catch {
            $why = "Windows refused to start it ($($_.Exception.Message))"
        }
        for ($i = 0; $proc -and $i -lt 120; $i++) {
            Start-Sleep -Milliseconds 500
            $proc.Refresh()
            if ($proc.HasExited) { $why = "the process exited with code $($proc.ExitCode) before showing a window"; break }
            $title = $proc.MainWindowTitle
            if ($title -match ' - Neight' -and $title -notmatch 'Bad Image|Unhandled|Error') { $ok = $true; break }
            if ($title) { $why = "an error window appeared instead: '$title'" }
        }
        if (-not $ok -and -not $why) { $why = "no Neight window appeared within 60 seconds" }
        if ($ok) { Write-Host "  ok       window '$title' opened" }
    } finally {
        if ($proc -and -not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
        Start-Sleep -Milliseconds 500
        Remove-Item $copy -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (-not $ok) {
        Write-Host ""
        Write-Host "The build did not start: $why." -ForegroundColor Red
        Write-Host "If Smart App Control is ON for this PC, it blocks unsigned loose files like these,"
        Write-Host "so this test cannot pass here even though the Store package would be signed."
        Write-Host "Check Settings > Privacy & security > Windows Security > App & browser control."
        Write-Host "On such a PC, rerun with -NoSmoke and test via a Partner Center package flight."
        Fail "Launch test."
    }
}

# -- 5. Package ----------------------------------------------------------------------------

Step "Packaging dist\Neight.msix"
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_msix.ps1")
if ($LASTEXITCODE -ne 0) { Fail "build_msix.ps1 failed (see the messages above)." }

$msix = Get-Item "dist\Neight.msix"
$hash = (Get-FileHash $msix.FullName -Algorithm SHA256).Hash
Write-Host ""
Write-Host "==========================================================" -ForegroundColor Green
Write-Host " Ready for Partner Center" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
Write-Host ("  File     : {0}" -f $msix.FullName)
Write-Host ("  Size     : {0:N1} MB" -f ($msix.Length / 1MB))
Write-Host ("  Version  : {0}  (package {1})" -f $AppVersion, $PackageVersion)
Write-Host ("  SHA-256  : {0}" -f $hash)
Write-Host ""
Write-Host "Next: Partner Center > Neight > Packages > upload this .msix and submit."
Write-Host "Optional but wise: upload it first as a *package flight* to your own account,"
Write-Host "install it on a PC with Smart App Control ON, and confirm it opens, then submit publicly."
Write-Host "Afterwards, 'uv sync --group dev' brings the pre-commit hooks back."
