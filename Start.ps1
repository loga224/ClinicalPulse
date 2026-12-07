param([ValidateRange(1024,65535)][int]$Port = 8771,[switch]$Background)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (!(Test-Path dist/index.html)) { throw 'Run Setup.ps1 before launch.' }
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    throw "Port $Port is in use. Select another port with -Port."
}
$python = (Resolve-Path .venv/Scripts/python.exe).Path
$argsList = @('-m','uvicorn','pulse.main:app','--host','127.0.0.1','--port',"$Port",'--no-proxy-headers','--no-access-log','--limit-concurrency','100')
$runtime = New-Item -ItemType Directory -Path runtime -Force
Write-Output "ClinicalPulse http://127.0.0.1:$Port"
if ($Background) {
    $process = Start-Process -FilePath $python -ArgumentList $argsList -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput "$runtime/app-$Port.out.log" -RedirectStandardError "$runtime/app-$Port.err.log" -PassThru
    @{ pid = $process.Id; started = $process.StartTime.ToFileTimeUtc() } | ConvertTo-Json | Set-Content "$runtime/app-$Port.json"
} else {
    & $python @argsList
    exit $LASTEXITCODE
}
