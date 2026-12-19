param([string]$Script,[string]$Name)
$ErrorActionPreference='Stop'
$action=New-ScheduledTaskAction -Execute (Get-Command python.exe).Source -WorkingDirectory $PWD.Path -Argument "-Bu $Script"
$who=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$settings=New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Hidden
Register-ScheduledTask -TaskName $Name -Action $action -Principal $who -Settings $settings
Start-ScheduledTask -TaskName $Name
