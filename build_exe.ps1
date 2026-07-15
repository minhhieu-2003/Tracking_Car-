param(
    [switch]$Console
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
$spec = Join-Path $projectRoot "TrackingCar.spec"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Khong tim thay moi truong Python: $python"
}

Push-Location $projectRoot
try {
    $previousConsoleSetting = $env:TRACKINGCAR_CONSOLE
    $env:TRACKINGCAR_CONSOLE = if ($Console) { "1" } else { "0" }

    $legacyOneFile = Join-Path $projectRoot "dist\TrackingCar.exe"
    if (Test-Path -LiteralPath $legacyOneFile -PathType Leaf) {
        Remove-Item -LiteralPath $legacyOneFile -Force
    }

    & $python -m PyInstaller --noconfirm --clean $spec
    if ($LASTEXITCODE -ne 0) {
        throw "Dong goi EXE that bai (exit code $LASTEXITCODE)."
    }

    # Torch and Qt may contribute different patch releases of the Microsoft
    # runtime. Keep the newer Qt-bundled runtime at the onedir root so Windows
    # does not load an older MSVCP/VCRUNTIME before QtWidgets.
    $qtBin = Join-Path $projectRoot ".venv\Lib\site-packages\PyQt6\Qt6\bin"
    $internal = Join-Path $projectRoot "dist\TrackingCar\_internal"
    $runtimeNames = @(
        "concrt140.dll",
        "msvcp140.dll",
        "msvcp140_1.dll",
        "msvcp140_2.dll",
        "msvcp140_atomic_wait.dll",
        "msvcp140_codecvt_ids.dll",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
        "vcruntime140_threads.dll"
    )
    foreach ($runtimeName in $runtimeNames) {
        $runtimeSource = Join-Path $qtBin $runtimeName
        if (Test-Path -LiteralPath $runtimeSource -PathType Leaf) {
            Copy-Item -LiteralPath $runtimeSource -Destination $internal -Force
        }
    }

    $output = Join-Path $projectRoot "dist\TrackingCar\TrackingCar.exe"
    if (-not (Test-Path -LiteralPath $output -PathType Leaf)) {
        throw "Khong tim thay file EXE sau khi dong goi."
    }

    Write-Host "Da tao: $output"
}
finally {
    $env:TRACKINGCAR_CONSOLE = $previousConsoleSetting
    Pop-Location
}
