$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $projectRoot
try {
    if (-not $env:UV_CACHE_DIR) {
        $env:UV_CACHE_DIR = Join-Path $projectRoot '.cache\uv'
    }
    $commands = @(
        @('sync', '--locked', '--dev'),
        @('run', '--locked', '--no-sync', 'ruff', 'check', '.'),
        @('run', '--locked', '--no-sync', 'ruff', 'format', '--check', '.'),
        @('run', '--locked', '--no-sync', 'mypy'),
        @('run', '--locked', '--no-sync', 'python', 'scripts/run_tests.py'),
        @('pip', 'check')
    )
    foreach ($arguments in $commands) {
        & uv @arguments
        if ($LASTEXITCODE -ne 0) { throw "uv $($arguments -join ' ') failed" }
    }
}
finally {
    Pop-Location
}
