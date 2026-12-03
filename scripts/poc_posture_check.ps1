# Read-only posture check for the PoC machine (docs/architecture/poc-machine-runbook.md).
# Changes nothing. Most lines need no admin rights; lines that do say so.
# Do not commit the output to the public repository: it describes this machine's security posture.

$ErrorActionPreference = 'SilentlyContinue'

function Show($name, $value) { "{0,-38} {1}" -f $name, $value }

$up = Get-NetAdapter | Where-Object Status -eq 'Up' | Select-Object -ExpandProperty Name
Show 'Network adapters up (SEC-18)' ($(if ($up) { $up -join ', ' } else { 'none' }))

$hib = (powercfg /a) -join ' '
Show 'Hibernate available (SEC-16)' ($(if ($hib -match 'Hibernate' -and $hib -notmatch 'Hibernation has not been enabled') { 'yes' } else { 'no' }))

$wer = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting' -Name Disabled
Show 'WER disabled (SEC-16)' ($(if ($wer.Disabled -eq 1) { 'yes' } else { 'no' }))

$dump = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CrashControl' -Name CrashDumpEnabled
Show 'CrashDumpEnabled (3 = small) (SEC-16)' $dump.CrashDumpEnabled

$fw = (netsh advfirewall show allprofiles state) | Select-String 'State' | ForEach-Object { ($_ -split '\s+')[-1] }
Show 'Firewall profiles state (SEC-18)' ($fw -join ', ')

$rdp = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server' -Name fDenyTSConnections
Show 'Remote Desktop denied (SEC-23)' ($(if ($rdp.fDenyTSConnections -eq 1) { 'yes' } else { 'no' }))

$chrome = Get-ItemProperty 'HKLM:\SOFTWARE\Policies\Google\Chrome'
if ($chrome) {
  $names = $chrome.PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | ForEach-Object { "$($_.Name)=$($_.Value)" }
  Show 'Chrome machine policies (C-3)' ($names -join '; ')
} else {
  Show 'Chrome machine policies (C-3)' 'none set'
}

Show 'BitLocker (SEC-15)' 'run as admin: manage-bde -status C:  (record Protection On/Off only)'
