Write-Host "Step 1: Checking for Python..."
# Prioritize standard python command
$pythonPath = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $pythonPath) {
    $pythonPath = (Get-Command py -ErrorAction SilentlyContinue).Source
}

if (-not $pythonPath) {
    Write-Error "Python not found! Please install Python and make sure to check 'Add to PATH' during installation."
    Write-Host "If you just installed it, please close this window and open a NEW PowerShell window."
    exit 1
}
Write-Host "Using Python: $pythonPath"

Write-Host "`nStep 2: Creating virtual environment..."
if (-not (Test-Path ".venv")) {
    & $pythonPath -m venv .venv
}
else {
    Write-Host ".venv already exists."
}

$venvPython = ".\.venv\Scripts\python.exe"

Write-Host "`nStep 3: Installing dependencies..."
if (Test-Path $venvPython) {
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -e .
}
else {
    Write-Error "Virtual environment python not found at $venvPython"
    exit 1
}

Write-Host "`nStep 4: Running Strategy (Fresh Start)..."
& $venvPython -m scripts.run_strategy --fresh-start --log-level INFO --log-to-file --strat-log
Write-Host "`nStrategy execution check complete. Check the logs for details."
