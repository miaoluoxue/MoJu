# Run .\install.ps1 in a trusted source tree or beside the beta wheel.
$ErrorActionPreference = 'Stop'
$version = '2.0.0rc1'
$wheel = Join-Path $PSScriptRoot "moju_codex-$version-py3-none-any.whl"
$venv = Join-Path $PSScriptRoot '.venv'

if (Test-Path -LiteralPath $wheel -PathType Leaf) {
    $package = $wheel
} elseif ((Test-Path -LiteralPath (Join-Path $PSScriptRoot 'pyproject.toml')) -and
          (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'moju.py'))) {
    $package = $PSScriptRoot
} else {
    throw "Expected the MoJu source tree or $wheel"
}

if (Get-Command py.exe -ErrorAction SilentlyContinue) {
    & py.exe -3 -I -m venv $venv
} else {
    & python.exe -I -m venv $venv
}
if ($LASTEXITCODE -ne 0) { throw 'Cannot create .venv. Install Python 3.9 or newer.' }
$python = Join-Path $venv 'Scripts\python.exe'
& $python -I -c 'import sys; sys.exit(sys.version_info < (3, 9) or sys.prefix == sys.base_prefix)'
if ($LASTEXITCODE -ne 0) { throw 'A Python 3.9+ virtual environment is required.' }
& $python -I -m pip install --disable-pip-version-check --force-reinstall $package
if ($LASTEXITCODE -ne 0) { throw 'MoJu installation failed.' }
$moju = Join-Path $venv 'Scripts\moju.exe'
Write-Host "Installed CLI: $moju"
& $moju doctor
if ($LASTEXITCODE -ne 0) { throw 'Installed, but moju doctor reported a problem. Review the output above.' }
