$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Output "FAIL: virtualenv python not found at $Python"
    exit 1
}

Push-Location $RepoRoot
try {
    Write-Output "==> Step 1: Running full pytest suite"
    & $Python -m pytest
    if ($LASTEXITCODE -ne 0) {
        Write-Output "FAIL: full pytest suite failed (exit code $LASTEXITCODE)"
        exit 1
    }

    Write-Output "==> Step 2: Running golden regression tests"
    & $Python -m pytest tests/test_golden_regression.py -v
    if ($LASTEXITCODE -ne 0) {
        Write-Output "FAIL: golden regression tests failed (exit code $LASTEXITCODE)"
        exit 1
    }

    $WebDir = Join-Path $RepoRoot "web"
    $WebPackageJson = Join-Path $WebDir "package.json"
    if (Test-Path $WebPackageJson) {
        Write-Output "==> Step 3: Testing and building frontend (web/)"
        Push-Location $WebDir
        try {
            if (-not (Test-Path (Join-Path $WebDir "node_modules"))) {
                npm ci
                if ($LASTEXITCODE -ne 0) {
                    Write-Output "FAIL: npm ci failed (exit code $LASTEXITCODE)"
                    exit 1
                }
            }
            npm test
            if ($LASTEXITCODE -ne 0) {
                Write-Output "FAIL: frontend unit tests failed (exit code $LASTEXITCODE)"
                exit 1
            }
            npm run build
            if ($LASTEXITCODE -ne 0) {
                Write-Output "FAIL: npm run build failed (exit code $LASTEXITCODE)"
                exit 1
            }
        }
        finally {
            Pop-Location
        }
    }
    else {
        Write-Output "==> Step 3: Skipping web build (web/package.json not found)"
    }

    $SmokeScript = Join-Path $RepoRoot "scripts\smoke_e2e.py"
    if (Test-Path $SmokeScript) {
        Write-Output "==> Step 4: Running HTTP E2E smoke walkthrough"
        & $Python $SmokeScript
        if ($LASTEXITCODE -ne 0) {
            Write-Output "FAIL: smoke_e2e.py failed (exit code $LASTEXITCODE)"
            exit 1
        }
    }

    Write-Output "PASS: pytest, golden regression, web, and smoke E2E checks succeeded."
    exit 0
}
finally {
    Pop-Location
}
