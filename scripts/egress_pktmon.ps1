# E-2 egress check with Windows pktmon (PRIV-34, SEC-18). RUN AS ADMINISTRATOR.
#
# What it does:
#   1. Starts a pktmon packet capture on all network adapters, HEADERS ONLY (first 96 bytes of each packet),
#      so no image or body data can end up in the capture file.
#   2. Runs one automatic mirror session with the TEST-ONLY fixture camera (public-domain NASA photo, no person):
#      evidence/2026-12-03-d1-e2e/run_e2e_gpu.py (service + headless Chrome).
#   3. While the session runs, samples every 200 ms which TCP connections and UDP endpoints are owned by the
#      mirror service and the test Chrome (pktmon cannot tell which program sent a packet).
#   4. Stops the capture, converts it to text, counts packets to/from non-loopback addresses, and writes a
#      summary to evidence/<date>-e2-pktmon/. The raw capture and text files are deleted afterwards.
#
# Usage (from an elevated PowerShell, repo root):
#   powershell -ExecutionPolicy Bypass -File scripts\egress_pktmon.ps1
#
# Result to look for in the summary: "mirror_external_connections": [] (no connection from the mirror service
# or its browser to anything but 127.0.0.1). Other traffic on the machine (Windows, other apps) is listed for
# context only; it does not come from the mirror.

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Host 'Run this from PowerShell started with "Run as administrator".' -ForegroundColor Yellow
  exit 1
}

$python = Join-Path $repo 'backend\.venv\Scripts\python.exe'
$e2e = Join-Path $repo 'evidence\2026-12-03-d1-e2e\run_e2e_gpu.py'
foreach ($p in @($python, $e2e)) { if (-not (Test-Path $p)) { Write-Host "Missing: $p"; exit 1 } }

$stamp = Get-Date -Format 'yyyy-MM-dd'
$outDir = Join-Path $repo "evidence\$stamp-e2-pktmon"
New-Item -ItemType Directory -Force $outDir | Out-Null
$work = Join-Path $env:TEMP ("vtom-pktmon-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force $work | Out-Null
$etl = Join-Path $work 'capture.etl'
$txt = Join-Path $work 'capture.txt'
$samples = Join-Path $work 'owners.jsonl'

try {
  pktmon stop 2>$null | Out-Null
  pktmon filter remove 2>$null | Out-Null
  Write-Host 'Starting packet capture (headers only)...'
  pktmon start --capture --comp nics --pkt-size 96 --file-name $etl | Out-Null

  # Sample connection owners in the background while the session runs.
  $sampler = Start-Job -ArgumentList $samples -ScriptBlock {
    param($file)
    while ($true) {
      $t = Get-Date -Format o
      $tcp = Get-NetTCPConnection -ErrorAction SilentlyContinue | ForEach-Object {
        @{ t = $t; proto = 'tcp'; pid = $_.OwningProcess; local = "$($_.LocalAddress):$($_.LocalPort)"; remote = "$($_.RemoteAddress):$($_.RemotePort)"; state = "$($_.State)" }
      }
      $udp = Get-NetUDPEndpoint -ErrorAction SilentlyContinue | ForEach-Object {
        @{ t = $t; proto = 'udp'; pid = $_.OwningProcess; local = "$($_.LocalAddress):$($_.LocalPort)"; remote = ''; state = 'bound' }
      }
      @($tcp + $udp) | ForEach-Object { $_ | ConvertTo-Json -Compress } | Add-Content -Path $file -Encoding utf8
      Start-Sleep -Milliseconds 200
    }
  }

  Write-Host 'Running one automatic mirror session (fixture camera, headless Chrome)...'
  $sessionStart = Get-Date
  & $python $e2e | Out-File -Encoding utf8 (Join-Path $outDir 'session-output.txt')
  $sessionExit = $LASTEXITCODE
  $sessionEnd = Get-Date

  Stop-Job $sampler | Out-Null
  Remove-Job $sampler -Force | Out-Null
  pktmon stop | Out-Null
  Write-Host 'Capture stopped. Converting...'
  pktmon etl2txt $etl --out $txt | Out-Null

  # Connection samples taken during the session.
  $ownerRows = @()
  if (Test-Path $samples) { $ownerRows = Get-Content $samples | ForEach-Object { $_ | ConvertFrom-Json } }

  # External = not loopback and not unspecified.
  function Test-External([string]$addr) {
    if (-not $addr) { return $false }
    $ip = ($addr -replace ':\d+$', '') -replace '^\[|\]$', ''
    return -not ($ip -match '^(127\.|0\.0\.0\.0$|::1$|::$|\*$)')
  }

  # pktmon text: count packets per non-loopback IPv4 endpoint pair (context only; all machine traffic).
  $pairs = @{}
  if (Test-Path $txt) {
    Select-String -Path $txt -Pattern '(\d{1,3}(?:\.\d{1,3}){3})\.(\d+) > (\d{1,3}(?:\.\d{1,3}){3})\.(\d+)' -AllMatches |
      ForEach-Object { $_.Matches } | ForEach-Object {
        $src = $_.Groups[1].Value; $dst = $_.Groups[3].Value
        if (-not ($src -like '127.*' -and $dst -like '127.*')) {
          $key = "$src > $dst"
          $pairs[$key] = 1 + [int]($pairs[$key])
        }
      }
  }

  # Mirror processes: every PID that owned a socket on port 8765 during the session (the service, and Chrome's
  # network process that talks to it). Any of their TCP connections to a non-loopback address counts as egress.
  # Limit: UDP endpoints have no remote address in Windows, so UDP egress is visible only in the pktmon pairs.
  $mirrorPids = @{}
  $owners = $ownerRows | Group-Object pid
  $mirrorExternal = @()
  foreach ($g in $owners) {
    $pidNum = [int]$g.Name
    $local8765 = $g.Group | Where-Object { $_.local -match ':8765$' -or $_.remote -match ':8765$' }
    if ($local8765) { $mirrorPids[$pidNum] = 'loopback-8765 user (service or browser)' }
  }
  foreach ($row in $ownerRows) {
    if ($mirrorPids.ContainsKey([int]$row.pid) -and $row.proto -eq 'tcp' -and (Test-External $row.remote)) {
      $mirrorExternal += "$($row.pid) $($row.local) -> $($row.remote) $($row.state)"
    }
  }
  $mirrorExternal = $mirrorExternal | Sort-Object -Unique

  $summary = [ordered]@{
    date = $stamp
    session_start = $sessionStart.ToString('o')
    session_end = $sessionEnd.ToString('o')
    session_exit_code = $sessionExit
    capture = 'pktmon, all NICs, headers only (96 bytes)'
    mirror_pids = @($mirrorPids.Keys)
    mirror_external_connections = @($mirrorExternal)
    machine_external_packet_pairs = $pairs.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 40 | ForEach-Object { "$($_.Key) x$($_.Value)" }
    note = 'Mirror PIDs are those owning a socket on port 8765 (service and its browser). machine_external_packet_pairs is all traffic on the machine during the window, for context; pktmon has no process attribution.'
  }
  $summary | ConvertTo-Json -Depth 4 | Out-File -Encoding utf8 (Join-Path $outDir 'egress-summary.json')
  Write-Host ''
  Write-Host "Session exit code: $sessionExit"
  Write-Host "Mirror processes (port 8765 users): $(@($mirrorPids.Keys).Count)"
  if ($mirrorExternal.Count -eq 0) {
    Write-Host 'RESULT: no external connection from the mirror service or its browser.' -ForegroundColor Green
  } else {
    Write-Host 'RESULT: the mirror opened external connections (see egress-summary.json):' -ForegroundColor Red
    $mirrorExternal | ForEach-Object { Write-Host "  $_" }
  }
  Write-Host "Summary: $outDir\egress-summary.json"
}
finally {
  pktmon stop 2>$null | Out-Null
  Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue  # raw capture never kept
}
