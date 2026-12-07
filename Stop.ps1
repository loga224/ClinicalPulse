param([ValidateRange(1024,65535)][int]$Port = 8771)
$ErrorActionPreference = 'Stop'
$file = Join-Path $PSScriptRoot "runtime/app-$Port.json"
if (!(Test-Path -LiteralPath $file)) { throw 'No background launch record exists for that port.' }
$entry = Get-Content -LiteralPath $file -Raw | ConvertFrom-Json
$process = Get-Process -Id $entry.pid -ErrorAction SilentlyContinue
if ($process -and $process.StartTime.ToFileTimeUtc() -eq $entry.started) {
    $children = Get-CimInstance Win32_Process -Filter "ParentProcessId=$($entry.pid)"
    foreach ($child in $children) {
        if ($child.Name -eq 'python.exe' -and $child.CommandLine -match 'pulse\.main:app') {
            Stop-Process -Id $child.ProcessId -ErrorAction SilentlyContinue
        }
    }
    Stop-Process -Id $entry.pid -ErrorAction SilentlyContinue
}
Remove-Item -LiteralPath $file
