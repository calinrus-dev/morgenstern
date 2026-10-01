param([string]$Extras = "dev", [switch]$Desktop, [switch]$SkipConfig, [switch]$BuildNative)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "El comando $Program terminó con código $LASTEXITCODE" }
}

$Python = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
Invoke-Checked $Python @("-c", "import sys; assert sys.version_info >= (3, 11), 'Se requiere Python 3.11+'")
if (-not (Test-Path ".venv\Scripts\python.exe")) { Invoke-Checked $Python @("-m", "venv", ".venv") }
$VenvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
Invoke-Checked $VenvPython @("-m", "pip", "install", "--upgrade", "pip")
$Spec = if ($Extras) { ".[${Extras}]" } else { "." }
Invoke-Checked $VenvPython @("-m", "pip", "install", "-e", $Spec)
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
Invoke-Checked $VenvPython @("-m", "herramientas.setup_assistant", "--actualizar-env", "--env", ".env")
if (-not $SkipConfig) {
    & $VenvPython -m herramientas.setup_assistant --falta-llm --env .env
    if ($LASTEXITCODE -ne 0) { Invoke-Checked $VenvPython @("-m", "herramientas.cli", "config") }
}
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "FFmpeg es necesario para audio y vídeo. Puedes instalarlo con: winget install Gyan.FFmpeg"
}
if ((Test-Path ".git") -and (Test-Path ".githooks")) { Invoke-Checked "git" @("config", "core.hooksPath", ".githooks") }
if ($BuildNative) {
    Invoke-Checked "cargo" @("build", "--release", "--locked", "--manifest-path", "herramientas/native/Cargo.toml")
    New-Item -ItemType Directory -Path "bin" -Force | Out-Null
    Copy-Item "herramientas/native/target/release/morgenstern-native.exe" "bin/morgenstern-native.exe" -Force
}
if ($Desktop) {
    Invoke-Checked "node" @("-e", "const [major,minor]=process.versions.node.split('.').map(Number); if (major < 22 || (major === 22 && minor < 12)) process.exit(1)")
    Push-Location "escritorio"
    try { Invoke-Checked "npm.cmd" @("ci") } finally { Pop-Location }
}
& $VenvPython -m herramientas.cli doctor --offline
if ($LASTEXITCODE -ne 0) { Write-Warning "El diagnóstico detectó componentes pendientes. Ejecuta morgen doctor." }
Write-Host "Instalación terminada. TUI: .venv\Scripts\morgenstern.exe"
if ($Desktop) { Write-Host "Escritorio: cd escritorio; npm run desktop:dev" }
