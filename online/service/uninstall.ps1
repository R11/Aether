# online/service/uninstall.ps1 -- removes what install.ps1 added: the task "Aether sbhelper", its helper,
# %LOCALAPPDATA%\aether-sbhelper and our [server:7926] / [server:199469] blocks (netlink_config.ini is left as it was before).
#   powershell -ExecutionPolicy Bypass -File uninstall.ps1 [-DryRun]
param([switch]$DryRun)
$ErrorActionPreference = "Stop"

$Root = if ($env:AETHER_HOME) { $env:AETHER_HOME } else { $env:LOCALAPPDATA }
$Dest = Join-Path $Root "aether-sbhelper"
$Task = "Aether sbhelper"
function Say($m) { Write-Output "aether-uninstall: $m" }
$CfgFile = Join-Path $Dest "netlink-config.txt"
$Config = if (Test-Path $CfgFile) { (Get-Content $CfgFile -TotalCount 1).Trim() } else { "" }

if ($DryRun) {
    Say "would: Stop-ScheduledTask / Unregister-ScheduledTask '$Task'"
    if ($Config) { Say "would remove our [server:7926] / [server:199469] blocks from $Config" }
    Say "would remove $Dest"
    exit 0
}

Stop-ScheduledTask -TaskName $Task -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName $Task -Confirm:$false -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -like "*$Dest*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
if ($Config) {
    $Exe = (Get-Content (Join-Path $Dest "python.txt") -TotalCount 1).Trim()
    & $Exe (Join-Path $Dest "aether_service.py") remove-dial-code $Config
}
if (Test-Path $Dest) { Remove-Item -Recurse -Force $Dest }
Say "done"
