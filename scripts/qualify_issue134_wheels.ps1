# Meridian #134 G1: isolated official/main/candidate wheel qualification.
# Run in a fresh pwsh child, not dot-sourced. No classroom or developer venv writes.
[CmdletBinding()]
param(
    [string] $Repo = "C:\Dev\Python\Paper-Data-Suite\pds-meridian",
    [string] $SeedPythonRelative = ".\.venv\Scripts\python.exe",
    [Parameter(Mandatory)][string] $ExpectedCommit,
    [Parameter(Mandatory)][string] $ExpectedTree
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $false
$ProgressPreference = "SilentlyContinue"

function Check([string] $Step) {
    if ($LASTEXITCODE -ne 0) {
        throw "$Step failed (exit code $LASTEXITCODE)."
    }
}

function Digest([string] $Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Get-Wheel([string] $Module, [string] $Tag, [string] $Name, [string] $Hash) {
    $path = Join-Path $Official $Name
    $uri = "https://github.com/Paper-Data-Suite/$Module/releases/download/$Tag/$Name"
    Invoke-WebRequest -Uri $uri -OutFile $path -ErrorAction Stop
    if ((Digest $path) -ne $Hash) {
        throw "Published wheel digest mismatch: $Name"
    }
    Write-Host "Official wheel verified: $Name" -ForegroundColor Green
    return $path
}

function Export-Source([string] $Label, [string] $Commit) {
    $archive = Join-Path $RunRoot "$Label-source.zip"
    $directory = Join-Path $RunRoot "$Label-source"
    Push-Location $Repo
    try {
        git archive --format=zip "--output=$archive" $Commit
        Check "Archive exact $Label source"
    }
    finally { Pop-Location }
    Expand-Archive -LiteralPath $archive -DestinationPath $directory
    return $directory
}

function Build-Wheel([string] $Label, [string] $Source) {
    $destination = Join-Path $RunRoot "$Label-wheel"
    $null = New-Item -ItemType Directory -Path $destination
    $log = Join-Path $Receipts "$Label-build.txt"
    & $BuilderPython -m pip --isolated --no-cache-dir --log $log wheel --disable-pip-version-check --no-input --no-deps --wheel-dir $destination $Source | Out-Host
    Check "Build $Label wheel from exported source"
    $wheels = @(Get-ChildItem -LiteralPath $destination -Filter "pds_meridian-0.4.3-*.whl")
    if ($wheels.Count -ne 1) { throw "Expected one $Label Meridian wheel." }
    return $wheels[0].FullName
}

function New-Stage([string] $Label, [string] $Source) {
    $destination = Join-Path $RunRoot "$Label-stage"
    $null = New-Item -ItemType Directory -Path $destination
    foreach ($name in @("tests", "scripts")) {
        Copy-Item -LiteralPath (Join-Path $Source $name) -Destination $destination -Recurse
    }
    foreach ($name in @("meridian", "pds_core", "scoreform", "quillan", "concord")) {
        if (Test-Path -LiteralPath (Join-Path $destination $name)) {
            throw "Unexpected package source in staged tests: $name"
        }
    }
    return $destination
}

# Verify package origins, exact versions and the archive hash recorded by pip.
$originCheck = @'
import importlib
import importlib.metadata as metadata
import json
import platform
import sys
import sysconfig
from pathlib import Path

packages = (
    ("pds-core", "pds_core", "0.6.7"),
    ("scoreform", "scoreform", "0.13.0"),
    ("quillan", "quillan", "0.10.6"),
    ("pds-concord", "concord", "0.3.4"),
    ("pds-meridian", "meridian", "0.4.3"),
)
expected = sys.argv[1:]
assert len(expected) == len(packages)
purelib = Path(sysconfig.get_path("purelib")).resolve(strict=True)
results = []
for (name, module_name, version), digest in zip(packages, expected, strict=True):
    dist = metadata.distribution(name)
    assert dist.version == version, (name, dist.version)
    module = importlib.import_module(module_name)
    path = Path(module.__file__).resolve(strict=True)
    assert path.is_relative_to(purelib), (name, path)
    assert Path(dist.locate_file("")).resolve() == purelib, name
    direct = json.loads(dist.read_text("direct_url.json") or "{}")
    assert not direct.get("dir_info", {}).get("editable"), name
    archive = direct.get("archive_info", {})
    observed = archive.get("hashes", {}).get("sha256")
    if observed is None:
        observed = archive.get("hash", "").removeprefix("sha256=")
    assert observed == digest, (name, observed)
    results.append({
        "distribution": name, "version": version,
        "archive_sha256": observed, "module": module_name,
        "site_packages_relative_origin": str(path.relative_to(purelib)),
    })
print(json.dumps({
    "python": platform.python_version(),
    "machine": platform.machine(),
    "system": platform.system(),
    "packages": results,
}, indent=2))
'@

function New-Composition([string] $Label, [string] $Wheel, [string] $Stage) {
    $directory = Join-Path $RunRoot "$Label-venv"
    & $SeedPython -m venv $directory | Out-Host
    Check "Create isolated $Label venv"
    $python = Join-Path $directory "Scripts\python.exe"
    Push-Location $Stage
    try {
        & $python -m pip --isolated --no-cache-dir install --disable-pip-version-check --no-input --no-index --find-links $Wheelhouse $CoreWheel $ScoreFormWheel $QuillanWheel $ConcordWheel $Wheel pytest | Out-Host
        Check "Install $Label wheel composition"
        & $python -m pip check | Out-Host
        Check "$Label dependency integrity"
        $freeze = & $python -m pip freeze
        Check "$Label package inventory"
        $freeze | Set-Content -LiteralPath (Join-Path $Receipts "$Label-freeze.txt")
        $origin = & $python -c $originCheck (Digest $CoreWheel) (Digest $ScoreFormWheel) (Digest $QuillanWheel) (Digest $ConcordWheel) (Digest $Wheel)
        Check "$Label exact installed wheel origin and hash"
        $origin | Set-Content -LiteralPath (Join-Path $Receipts "$Label-origins.json") -Encoding utf8
        $origin | Out-Host
    }
    finally { Pop-Location }
    return $python
}

function Invoke-Tests([string] $Label, [string] $Interpreter, [string] $Stage, [string[]] $Tests) {
    Write-Host "=== $Label ===" -ForegroundColor Cyan
    $log = Join-Path $Receipts "$Label-pytest.txt"
    Push-Location $Stage
    try {
        $lines = & $Interpreter -m pytest -q -ra --durations=10 @Tests 2>&1
        $status = $LASTEXITCODE
        $lines | Tee-Object -FilePath $log | Out-Host
        $summary = @($lines | ForEach-Object { "$_" } | Where-Object { $_ -match '\d+ passed|\d+ failed|\d+ skipped|\d+ errors?' })
        $hasSkip = [bool](@($summary | Where-Object { $_ -match '\b[1-9]\d* (skipped|xfailed|xpassed)\b' }).Count)
        $hasPass = [bool](@($summary | Where-Object { $_ -match '\b[1-9]\d* passed\b' }).Count)
        return [pscustomobject]@{
            name = $Label; exit_code = $status; no_skips = (-not $hasSkip)
            passed_tests_reported = $hasPass; summary = $summary
            log_sha256 = (Digest $log)
        }
    }
    finally { Pop-Location }
}

$Branch = "134-report9-operative-attempt-statistics"
$Main = "d7ec7b2cfeabb30f5782e37dc53c6e8f63e112fe"
$MainTree = "802e872158b6b58484f6f4e5f8a105ab494a60ed"
$GapWitness = "1e82346093544a4c3051a96919c3e4586c493856"
$GapTree = "1bfe1cb38e48d6baf25688bd6ef2d679649a79d2"
$AcceptedF = "7dbeccbad650fd8bc610eb7b0b61bb6bbf61effb"

$Repo = (Resolve-Path -LiteralPath $Repo).Path
Push-Location $Repo
try {
    if ((git branch --show-current).Trim() -ne $Branch) { throw "Unexpected branch." }
    if (@(git status --porcelain --untracked-files=all).Count) { throw "Unclean checkout." }
    git fetch origin
    Check "Fetch"
    if ((git rev-parse origin/main).Trim() -ne $Main) { throw "Main changed." }
    if ((git rev-parse 'origin/main^{tree}').Trim() -ne $MainTree) { throw "Main tree changed." }
    if ((git rev-parse "origin/$Branch").Trim() -ne $ExpectedCommit) { throw "Remote candidate changed." }
    if ((git rev-parse HEAD).Trim() -ne $ExpectedCommit) { throw "Local candidate mismatch." }
    if ((git rev-parse 'HEAD^{tree}').Trim() -ne $ExpectedTree) { throw "Candidate tree mismatch." }
    if ((git rev-parse "$GapWitness^{tree}").Trim() -ne $GapTree) { throw "Gap witness tree mismatch." }
    git merge-base --is-ancestor $AcceptedF $ExpectedCommit
    Check "Accepted F ancestry"
    $delta = @(git diff --name-only $AcceptedF $ExpectedCommit)
    Check "Compare accepted production source"
    if (@($delta | Where-Object { $_ -notin @("scripts/qualify_issue134_wheels.ps1", "docs/development/issue134-g-installed-qualification.md") }).Count) {
        throw "Unexpected post-F changes; review qualification scope."
    }
    $SeedPython = (Resolve-Path -LiteralPath $SeedPythonRelative).Path
}
finally { Pop-Location }

$RunRoot = Join-Path $env:LOCALAPPDATA (
    "PDS-Acceptance\Issue134\G1-" + (Get-Date -Format "yyyyMMdd-HHmmss") +
    "-" + $ExpectedCommit.Substring(0, 8)
)
if (Test-Path -LiteralPath $RunRoot) { throw "Refusing existing acceptance directory." }
$null = New-Item -ItemType Directory -Path $RunRoot
foreach ($name in @("official", "wheelhouse", "receipts", "home", "tmp")) {
    $null = New-Item -ItemType Directory -Path (Join-Path $RunRoot $name)
}
$Official = Join-Path $RunRoot "official"
$Wheelhouse = Join-Path $RunRoot "wheelhouse"
$Receipts = Join-Path $RunRoot "receipts"

# Keep even subprocess-relative writes outside the checkout. This is a child.
Set-Location -LiteralPath $RunRoot

# Sanitize only this child process. No actual workspace, OneDrive or user policy.
Get-ChildItem Env: | Where-Object {
    $_.Name -like "PDS_*" -or $_.Name -like "OneDrive*" -or
    $_.Name -like "PYTHON*" -or $_.Name -like "PYTEST_*" -or
    $_.Name -like "PIP_*"
} | ForEach-Object { Remove-Item -LiteralPath ("Env:\" + $_.Name) -ErrorAction SilentlyContinue }
Remove-Item Env:\VIRTUAL_ENV -ErrorAction SilentlyContinue
$env:PDS_REQUIRE_INSTALLED_WHEEL_ORIGINS = "1"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$env:PYTHONNOUSERSITE = "1"
$env:HOME = Join-Path $RunRoot "home"
$env:USERPROFILE = $env:HOME
$env:APPDATA = Join-Path $env:HOME "Roaming"
$env:LOCALAPPDATA = Join-Path $env:HOME "Local"
$env:TEMP = Join-Path $RunRoot "tmp"
$env:TMP = $env:TEMP
$env:PIP_CACHE_DIR = Join-Path $env:TEMP "pip-cache"
$env:PIP_CONFIG_FILE = "NUL"
foreach ($folder in @($env:APPDATA, $env:LOCALAPPDATA, $env:PIP_CACHE_DIR)) {
    $null = New-Item -ItemType Directory -Path $folder -Force
}

$CoreWheel = Get-Wheel "pds-core" "v0.6.7" "pds_core-0.6.7-py3-none-any.whl" "f2e6cc3ce38683a9eb574782a6f61369be0f237ed4d19dd3e6a3fd55596dd0dd"
$ScoreFormWheel = Get-Wheel "pds-scoreform" "v0.13.0" "scoreform-0.13.0-py3-none-any.whl" "4a4d158fda6e899f1835f3312ca8291622e2b1c7da219b349adf5e88b9b7c9b7"
$QuillanWheel = Get-Wheel "pds-quillan" "v0.10.6" "quillan-0.10.6-py3-none-any.whl" "7dbe975c969e60cfda9a8489154450f95c4dc58a8d75afcfad92e7a3c026afbb"
$ConcordWheel = Get-Wheel "pds-concord" "v0.3.4" "pds_concord-0.3.4-py3-none-any.whl" "35fbebf4338420c83047f0cb4a09d06b22bb493abf4d67e6082e59ae4fc35b23"
$ReleasedWheel = Get-Wheel "pds-meridian" "v0.4.3" "pds_meridian-0.4.3-py3-none-any.whl" "4ce73b90202e626f7772b77bdad7a63c1ba1b27709d51d2bebb41b0aaf9f2fed"

$CandidateSource = Export-Source "candidate" $ExpectedCommit
$BaselineSource = Export-Source "reconciled-main" $Main
$WitnessSource = Export-Source "gap-witness" $GapWitness
$Builder = Join-Path $RunRoot "builder"
& $SeedPython -m venv $Builder
Check "Create isolated builder"
$BuilderPython = Join-Path $Builder "Scripts\python.exe"
$CandidateWheel = Build-Wheel "candidate" $CandidateSource
$BaselineWheel = Build-Wheel "reconciled-main" $BaselineSource
$CandidateHash = Digest $CandidateWheel
$BaselineHash = Digest $BaselineWheel

# Resolve and retain one common third-party wheel set; all installations offline.
& $BuilderPython -m pip --isolated --no-cache-dir download --disable-pip-version-check --no-input --only-binary=:all: --dest $Wheelhouse $CoreWheel $ScoreFormWheel $QuillanWheel $ConcordWheel $ReleasedWheel pytest
Check "Resolve common wheelhouse"
$wheelManifest = @(Get-ChildItem -LiteralPath $Wheelhouse -Filter "*.whl" | Sort-Object Name | ForEach-Object {
    [pscustomobject]@{ name = $_.Name; sha256 = (Digest $_.FullName) }
})
$wheelManifest | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $Receipts "wheelhouse.json") -Encoding utf8

$WitnessStage = New-Stage "baseline" $WitnessSource
$CandidateStage = New-Stage "candidate" $CandidateSource
$ReleasedPython = New-Composition "released" $ReleasedWheel $WitnessStage
$BaselinePython = New-Composition "reconciled-main" $BaselineWheel $WitnessStage
$CandidatePython = New-Composition "candidate" $CandidateWheel $CandidateStage

$results = @()
# Published v0.4.3 predates #133 population/no-scale changes; qualify its native
# configured-scale generation and denied reporting path, not #133's newer API.
$results += Invoke-Tests "released-native-smoke" $ReleasedPython $WitnessStage @(
    "tests/test_issue133_a3_native_scoreform_report9.py::test_real_native_core_scoreform_report9_generates_without_snapshot_or_proficiency",
    "tests/test_issue133_a3_native_scoreform_report9.py::test_unapproved_teacher_reporting_cannot_generate_or_modify_report"
)
# The exact historical A witness asserts the original omission, not an xfail.
$results += Invoke-Tests "reconciled-main-gap" $BaselinePython $WitnessStage @(
    "tests/test_issue134_a_native_selection_gap.py"
)
$results += Invoke-Tests "candidate-native-report" $CandidatePython $CandidateStage @(
    "tests/test_issue126_slicei1_native_scoreform_29x6.py",
    "tests/test_issue126_slicei2a_native_correction_current.py",
    "tests/test_issue134_a_native_selection_gap.py",
    "tests/test_issue134_c2_live_native_statistics.py",
    "tests/test_issue134_d1_coverage.py",
    "tests/test_issue134_d2b_native_producer_observations.py",
    "tests/test_issue133_a3_native_scoreform_report9.py"
)
$results += Invoke-Tests "candidate-producer-authority" $CandidatePython $CandidateStage @(
    "tests/test_issue117_producer_teacher_acceptance.py",
    "tests/test_issue126_slicei3a_installed_three_producer_teacher_journey.py",
    "tests/test_quillan_integration.py",
    "tests/test_concord_integration.py"
)
$results += Invoke-Tests "candidate-live-planner" $CandidatePython $CandidateStage @(
    "tests/test_issue134_e_currentness_and_planner.py"
)

$summary = [ordered]@{
    issue = 134; gate = "G1"; candidate_commit = $ExpectedCommit
    candidate_tree = $ExpectedTree; accepted_f = $AcceptedF
    baseline_main_commit = $Main; baseline_main_tree = $MainTree
    gap_witness_commit = $GapWitness; gap_witness_tree = $GapTree
    official_core_sha256 = (Digest $CoreWheel)
    official_scoreform_sha256 = (Digest $ScoreFormWheel)
    official_quillan_sha256 = (Digest $QuillanWheel)
    official_concord_sha256 = (Digest $ConcordWheel)
    official_meridian_sha256 = (Digest $ReleasedWheel)
    reconciled_main_wheel_sha256 = $BaselineHash
    candidate_wheel_sha256 = $CandidateHash
    results = $results
}
$receipt = Join-Path $Receipts "G1-Summary.json"
$summary | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $receipt -Encoding utf8

Push-Location $Repo
try {
    git fetch origin
    Check "Final fetch"
    if ((git rev-parse origin/main).Trim() -ne $Main) { throw "Main changed." }
    if ((git rev-parse HEAD).Trim() -ne $ExpectedCommit) { throw "HEAD changed." }
    if ((git rev-parse 'HEAD^{tree}').Trim() -ne $ExpectedTree) { throw "Tree changed." }
    if ((git rev-parse "origin/$Branch").Trim() -ne $ExpectedCommit) { throw "Remote changed." }
    $checkoutChanges = @(git status --porcelain --untracked-files=all)
    Check "Final Git status"
    if ($checkoutChanges.Count) {
        $checkoutChanges | Out-Host
        throw "Checkout changed."
    }
    git diff --check origin/main...HEAD
    Check "Diff integrity"
}
finally { Pop-Location }
Get-Content -LiteralPath $receipt
Write-Host "Receipt: $receipt"
Write-Host "Candidate interpreter: $CandidatePython"
Write-Host "Candidate wheel: $CandidateWheel"
if (@($results | Where-Object { $_.exit_code -ne 0 -or -not $_.no_skips -or -not $_.passed_tests_reported }).Count) {
    throw "G1 qualification incomplete; inspect individual test receipts."
}
Write-Host "MERIDIAN #134 BATCH G1 INSTALLED QUALIFICATION PASS" -ForegroundColor Green
