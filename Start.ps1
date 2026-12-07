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
if ($Background) {
    $process = Start-Process -FilePath $python -ArgumentList $argsList -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput "$runtime/app-$Port.out.log" -RedirectStandardError "$runtime/app-$Port.err.log" -PassThru
    @{ pid = $process.Id; started = $process.StartTime.ToFileTimeUtc() } | ConvertTo-Json | Set-Content "$runtime/app-$Port.json"
    $deadline = [DateTime]::UtcNow.AddSeconds(25)
    do {
        if ($process.HasExited) { throw "ClinicalPulse exited. See runtime/app-$Port.err.log." }
        try {
            Invoke-WebRequest -Uri "http://127.0.0.1:$Port/health" -UseBasicParsing -TimeoutSec 2 | Out-Null
            Write-Output "ClinicalPulse http://127.0.0.1:$Port"
            return
        } catch {
            Start-Sleep -Milliseconds 250
        }
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "ClinicalPulse readiness timed out. See runtime/app-$Port.err.log."
} else {
    Write-Output "Starting ClinicalPulse at http://127.0.0.1:$Port"
    & $python @argsList
    exit $LASTEXITCODE
}
