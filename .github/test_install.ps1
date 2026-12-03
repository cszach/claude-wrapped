# Runs, installs, and removes the app on Windows, from a local copy of the site.

$ErrorActionPreference = 'Stop'
$address = 'http://127.0.0.1:8931'
$site = Join-Path (Get-Location).Path 'site'
$server = Start-Process python -PassThru -WindowStyle Hidden -ArgumentList @(
    '-m', 'http.server', '8931', '--bind', '127.0.0.1', '--directory', "`"$site`""
)

try {
    Start-Sleep -Seconds 3
    $env:CLAUDE_WRAPPED_URL = "$address/claude-wrapped.tar.gz"
    $script = [scriptblock]::Create((Invoke-RestMethod "$address/run.ps1" -UseBasicParsing))
    $command = Join-Path $env:USERPROFILE '.local\bin\claude-wrapped.cmd'

    & $script --demo --print
    if ($LASTEXITCODE -ne 0) { throw 'running failed' }

    & $script --install
    if (-not (Test-Path $command)) { throw 'installing failed' }

    & $command --demo --print
    if ($LASTEXITCODE -ne 0) { throw 'the command failed' }

    & $script --uninstall
    if (Test-Path $command) { throw 'removing failed' }

    if (Get-ChildItem ([IO.Path]::GetTempPath()) -Filter 'claude-wrapped-*') {
        throw 'left files behind'
    }
} finally {
    Stop-Process $server
}
