# Meridian #133 A10: wheel-only Report 9 baseline/candidate comparison.
# Execute in a fresh process: pwsh -NoProfile -File .\scripts\qualify_issue133_wheels.ps1
# Does not alter the existing virtualenv, source checkout, or classroom workspace.
[CmdletBinding()]
param(
    [string] $Repo = "C:\Dev\Python\Paper-Data-Suite\pds-meridian",
    [string] $SeedPythonRelative = ".\.venv\Scripts\python.exe"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $false
$ProgressPreference = "SilentlyContinue"

function Check {
    param([string] $Step)
    if ($LASTEXITCODE -ne 0) {
        throw "$Step failed (exit code $LASTEXITCODE)."
    }
}

function Verify-Hash {
    param([string] $FilePath, [string] $Expected)
    $actual = (Get-FileHash -LiteralPath $FilePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $Expected) {
        throw "Official wheel SHA-256 mismatch: $(Split-Path $FilePath -Leaf)."
    }
}

function Get-PinnedWheel {
    param([string] $Name, [string] $Url, [string] $Digest)
    $destination = Join-Path $Official $Name
    Invoke-WebRequest -Uri $Url -OutFile $destination -ErrorAction Stop
    Verify-Hash $destination $Digest
    Write-Host "Verified official wheel: $Name" -ForegroundColor Green
    return $destination
}

function New-InstalledEnvironment {
    param([string] $Label, [string] $MeridianWheel)
    $directory = Join-Path $RunRoot ("venvs\" + $Label)
    & $SeedPython -m venv $directory | Out-Host
    Check "Create isolated $Label venv"
    $interpreter = Join-Path $directory "Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $interpreter)) {
        throw "Missing isolated Python: $Label."
    }
    & $interpreter -m pip install --disable-pip-version-check --no-input $CoreWheel $ScoreFormWheel $MeridianWheel pytest | Out-Host
    Check "Install $Label wheel composition"
    & $interpreter -m pip check | Out-Host
    Check "$Label dependency integrity"
    $freeze = & $interpreter -m pip freeze
    Check "$Label package inventory"
    $freeze | Set-Content -LiteralPath (Join-Path $Receipts "$Label-freeze.txt")
    return $interpreter
}

function Invoke-IsolatedTest {
    param([string] $Label, [string] $Interpreter)
    Write-Host "=== ${Label}: native Report 9 wheel regression ===" -ForegroundColor Cyan
    $log = Join-Path $Receipts "$Label-pytest.txt"
    Push-Location $Stage
    try {
        $testArgs = @("-q", "-ra", "tests/test_issue133_a3_native_scoreform_report9.py")
        if ($Label -eq "baseline") {
            $testArgs += @("-k", "not population_review and not native_only")
        }
        $lines = & $Interpreter -m pytest @testArgs 2>&1
        $status = $LASTEXITCODE
        $lines | Tee-Object -FilePath $log | Out-Host
        return [pscustomobject]@{ name = $Label; exit_code = $status; log = $log }
    }
    finally { Pop-Location }
}

# Preflight: exact source identity, clean branch and published-release ancestry.
$Repo = (Resolve-Path -LiteralPath $Repo).Path
Push-Location $Repo
try {
    if ((git branch --show-current).Trim() -ne "133-report9-failure-diagnosis") {
        throw "Unexpected branch; A4 requires #133."
    }
    if (@(git status --porcelain --untracked-files=all).Count -ne 0) {
        throw "Source worktree must be clean."
    }
    git fetch --prune origin
    Check "Git fetch"
    $Main = (git rev-parse origin/main).Trim()
    if ($Main -ne "082dab1e6fa2958aaf901cf5d58d748d8051cd8b") {
        throw "Published main has changed; review before qualification."
    }
    $CandidateHead = (git rev-parse HEAD).Trim()
    if ($CandidateHead -ne (git rev-parse origin/133-report9-failure-diagnosis).Trim()) {
        throw "Local candidate differs from origin; fast-forward before qualifying."
    }
    git merge-base --is-ancestor $Main $CandidateHead
    Check "Release-base ancestry"
    $SeedPython = (Resolve-Path -LiteralPath $SeedPythonRelative).Path
}
finally { Pop-Location }

$RunRoot = Join-Path $env:LOCALAPPDATA (
    "PDS-Acceptance\Issue133\A10-" + (Get-Date -Format "yyyyMMdd-HHmmss") +
    "-" + $CandidateHead.Substring(0, 8)
)
if (Test-Path -LiteralPath $RunRoot) {
    throw "Refusing to reuse an existing acceptance directory."
}
$null = New-Item -ItemType Directory -Path $RunRoot
foreach ($name in @("official", "candidate", "source", "stage", "receipts", "tmp", "home")) {
    $null = New-Item -ItemType Directory -Path (Join-Path $RunRoot $name)
}
$Official = Join-Path $RunRoot "official"
$CandidateDir = Join-Path $RunRoot "candidate"
$SourceDir = Join-Path $RunRoot "source"
$Stage = Join-Path $RunRoot "stage"
$Receipts = Join-Path $RunRoot "receipts"

# Only this fresh pwsh child is sanitized; the invoking user's environment
# is unchanged. The test cannot discover an actual school workspace or policy.
Get-ChildItem Env: | Where-Object { $_.Name -like "PDS_*" } | ForEach-Object {
    Remove-Item -LiteralPath ("Env:\" + $_.Name) -ErrorAction SilentlyContinue
}
foreach ($variable in @("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "PYTEST_ADDOPTS")) {
    Remove-Item -LiteralPath ("Env:\" + $variable) -ErrorAction SilentlyContinue
}
$env:PDS_REQUIRE_INSTALLED_WHEEL_ORIGINS = "1"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$env:HOME = Join-Path $RunRoot "home"
$env:USERPROFILE = Join-Path $RunRoot "home"
$env:APPDATA = Join-Path $RunRoot "home\Roaming"
$env:LOCALAPPDATA = Join-Path $RunRoot "home\Local"
$env:TEMP = Join-Path $RunRoot "tmp"
$env:TMP = Join-Path $RunRoot "tmp"
$env:PIP_CACHE_DIR = Join-Path $RunRoot "tmp\pip-cache"
foreach ($folder in @($env:APPDATA, $env:LOCALAPPDATA, $env:PIP_CACHE_DIR)) {
    $null = New-Item -ItemType Directory -Path $folder -Force
}

$CoreWheel = Get-PinnedWheel -Name "pds_core-0.6.7-py3-none-any.whl" -Digest "f2e6cc3ce38683a9eb574782a6f61369be0f237ed4d19dd3e6a3fd55596dd0dd" -Url "https://github.com/Paper-Data-Suite/pds-core/releases/download/v0.6.7/pds_core-0.6.7-py3-none-any.whl"
$ScoreFormWheel = Get-PinnedWheel -Name "scoreform-0.13.0-py3-none-any.whl" -Digest "4a4d158fda6e899f1835f3312ca8291622e2b1c7da219b349adf5e88b9b7c9b7" -Url "https://github.com/Paper-Data-Suite/pds-scoreform/releases/download/v0.13.0/scoreform-0.13.0-py3-none-any.whl"
$BaselineWheel = Get-PinnedWheel -Name "pds_meridian-0.4.3-py3-none-any.whl" -Digest "4ce73b90202e626f7772b77bdad7a63c1ba1b27709d51d2bebb41b0aaf9f2fed" -Url "https://github.com/Paper-Data-Suite/pds-meridian/releases/download/v0.4.3/pds_meridian-0.4.3-py3-none-any.whl"

# Git archive rather than building in the checkout: no build/ or egg-info writes.
$archive = Join-Path $RunRoot "candidate-source.zip"
Push-Location $Repo
try {
    git archive --format=zip "--output=$archive" $CandidateHead
    Check "Archive exact candidate"
}
finally { Pop-Location }
Expand-Archive -LiteralPath $archive -DestinationPath $SourceDir
# A separate frontend venv and PEP 517 build isolation honor pyproject.toml's
# setuptools>=77 requirement without using or upgrading the seed's setuptools.
$BuilderDir = Join-Path $RunRoot "builder"
& $SeedPython -m venv $BuilderDir
Check "Create disposable wheel builder"
$BuilderPython = Join-Path $BuilderDir "Scripts\python.exe"
if (-not (Test-Path -LiteralPath $BuilderPython)) {
    throw "Missing disposable build interpreter."
}
$BuildLog = Join-Path $Receipts "candidate-build.txt"
& $BuilderPython -m pip --isolated --log $BuildLog wheel --disable-pip-version-check --no-input --no-deps --wheel-dir $CandidateDir $SourceDir
Check "Build candidate wheel from exported snapshot"
$built = @(Get-ChildItem -LiteralPath $CandidateDir -Filter "pds_meridian-0.4.3-*.whl")
if ($built.Count -ne 1) {
    throw "Expected one unreleased Meridian candidate wheel."
}
$CandidateWheel = $built[0].FullName
$CandidateDigest = (Get-FileHash -LiteralPath $CandidateWheel -Algorithm SHA256).Hash.ToLowerInvariant()

# Only test/fixture helpers are staged, never a meridian/ or pds_core/ source tree.
foreach ($folder in @("tests", "scripts")) {
    $null = New-Item -ItemType Directory -Path (Join-Path $Stage $folder)
}
foreach ($relative in @(
    "tests/test_issue133_a3_native_scoreform_report9.py",
    "tests/test_issue126_slicei1_native_scoreform_29x6.py",
    "scripts/installed_benchmark_helpers.py",
    "scripts/__init__.py"
)) {
    Copy-Item -LiteralPath (Join-Path $SourceDir $relative) -Destination (Join-Path $Stage $relative)
}

$BaselinePython = New-InstalledEnvironment -Label "baseline" -MeridianWheel $BaselineWheel
$CandidatePython = New-InstalledEnvironment -Label "candidate" -MeridianWheel $CandidateWheel
$Baseline = Invoke-IsolatedTest -Label "baseline" -Interpreter $BaselinePython
$Candidate = Invoke-IsolatedTest -Label "candidate" -Interpreter $CandidatePython

$summary = [ordered]@{
    issue = 133
    gate = "A10"
    candidate_commit = $CandidateHead
    published_main = $Main
    core_wheel_sha256 = "f2e6cc3ce38683a9eb574782a6f61369be0f237ed4d19dd3e6a3fd55596dd0dd"
    scoreform_wheel_sha256 = "4a4d158fda6e899f1835f3312ca8291622e2b1c7da219b349adf5e88b9b7c9b7"
    baseline_meridian_sha256 = "4ce73b90202e626f7772b77bdad7a63c1ba1b27709d51d2bebb41b0aaf9f2fed"
    candidate_meridian_sha256 = $CandidateDigest
    baseline_exit_code = $Baseline.exit_code
    candidate_exit_code = $Candidate.exit_code
}
$receiptFile = Join-Path $Receipts "A10-Summary.json"
$summary | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $receiptFile -Encoding utf8

Push-Location $Repo
try {
    if ((git rev-parse HEAD).Trim() -ne $CandidateHead) {
        throw "Source HEAD changed during qualification."
    }
    if (@(git status --porcelain --untracked-files=all).Count -ne 0) {
        throw "Source checkout changed during qualification."
    }
}
finally { Pop-Location }

Write-Host ""
Write-Host "=== ISSUE #133 A10 RESULTS ===" -ForegroundColor Cyan
Write-Host "Source commit: $CandidateHead"
Write-Host "Unreleased candidate wheel SHA-256: $CandidateDigest"
Write-Host "Published baseline test exit: $($Baseline.exit_code)"
Write-Host "Unreleased candidate test exit: $($Candidate.exit_code)"
Write-Host "Receipt: $receiptFile"
if ($Baseline.exit_code -ne 0 -or $Candidate.exit_code -ne 0) {
    throw "One or both isolated wheel compositions failed; inspect test receipts."
}
Write-Host "MERIDIAN #133 A10 TWO-COMPOSITION INSTALLED WHEEL PASS" -ForegroundColor Green
