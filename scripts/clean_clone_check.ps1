# Thin wrapper for scripts/clean_clone_check.py (Windows PowerShell).
# Example: .\scripts\clean_clone_check.ps1 --ml --report-dir artifacts\clean-clone-check
# Uses $env:AMASCA_PYTHON (a Python 3.11 interpreter) if set, otherwise `python` from PATH.
$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "clean_clone_check.py"
if ($env:AMASCA_PYTHON) {
    & $env:AMASCA_PYTHON $script @args
} else {
    & python $script @args
}
exit $LASTEXITCODE
