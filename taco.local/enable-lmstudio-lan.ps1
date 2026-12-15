<#
  enable-lmstudio-lan.ps1

  RUN THIS **ON 192.168.3.68** (the Windows 10 Home / RTX 5090 box),
  in an ELEVATED PowerShell ("Run as administrator").

  What it does
    1. Finds the LM Studio CLI (lms.exe).
    2. Adds/refreshes the Windows Firewall inbound rule for the API port.
    3. Restarts the LM Studio server bound to 0.0.0.0 so the LAN can reach it.
    4. Verifies the OpenAI-compatible endpoint locally and prints the LAN URL.
    5. Optionally enables OpenSSH Server (for future headless management).

  Usage
    Set-ExecutionPolicy Bypass -Scope Process -Force
    .\enable-lmstudio-lan.ps1                          # port 1234, no SSH
    .\enable-lmstudio-lan.ps1 -EnableSsh               # also enable OpenSSH
    .\enable-lmstudio-lan.ps1 -Port 1234 -AuthToken "your-secret"
#>
[CmdletBinding()]
param(
  [int]$Port = 1234,
  [switch]$EnableSsh,
  [string]$AuthToken
)

$ErrorActionPreference = 'Stop'
function Say($m, $c = 'Gray') { Write-Host $m -ForegroundColor $c }

# ---------------------------------------------------------------- 0. admin ---
$pr = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Say 'ERROR: This script must run in an ELEVATED PowerShell (Run as administrator).' Red
  exit 1
}
Say "== LM Studio LAN setup on $env:COMPUTERNAME ==" Cyan

# ------------------------------------------------------------ 1. find lms ----
Say "`n[1/5] Locating the LM Studio CLI (lms.exe) ..."
$lms = $null
$cmd = Get-Command lms.exe -ErrorAction SilentlyContinue
if ($cmd) { $lms = $cmd.Source }
if (-not $lms) {
  $candidates = @(
    (Join-Path $env:USERPROFILE '.lmstudio\bin\lms.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\LM Studio\resources\app\.webpack\lms.exe'),
    (Join-Path $env:LOCALAPPDATA 'LM-Studio\lms.exe'),
    (Join-Path $env:ProgramFiles 'LM Studio\lms.exe')
  )
  foreach ($c in $candidates) { if (Test-Path $c) { $lms = $c; break } }
}
if (-not $lms) {
  foreach ($root in @((Join-Path $env:USERPROFILE '.lmstudio'), (Join-Path $env:LOCALAPPDATA 'Programs\LM Studio'))) {
    if (Test-Path $root) {
      $hit = Get-ChildItem -Path $root -Filter 'lms.exe' -Recurse -ErrorAction SilentlyContinue |
             Select-Object -First 1
      if ($hit) { $lms = $hit.FullName; break }
    }
  }
}
if ($lms) { Say "      found: $lms" Green }
else      { Say '      NOT FOUND - falling back to GUI instructions (see end).' Yellow }

# ------------------------------------------------------- 2. firewall rule ----
Say "`n[2/5] Opening Windows Firewall for TCP $Port ..."
$ruleName = "LM Studio API (TCP $Port)"
Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue |
  Remove-NetFirewallRule -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow `
  -Protocol TCP -LocalPort $Port -Profile Any -Enabled True | Out-Null
Say "      inbound allow rule active for TCP $Port (all profiles)" Green

# ---------------------------------------------------------- 3. start srv ----
Say "`n[3/5] Starting the LM Studio server on 0.0.0.0:$Port ..."
if ($lms) {
  # best effort: a headless daemon is only available on newer builds
  try { & $lms daemon up 2>$null | Out-Null } catch { }
  try { & $lms server stop 2>$null | Out-Null } catch { }
  Start-Sleep -Seconds 2
  $lmsArgs = @('server', 'start', '--port', "$Port", '--bind', '0.0.0.0')
  if ($AuthToken) { Say '      (a token was supplied - set it in the GUI: Developer > Server Settings)' Yellow }
  & $lms @lmsArgs
} else {
  Say '      skipped - start it from the GUI instead:' Yellow
  Say '        LM Studio > Developer (the </> icon) > Start Server,' Yellow
  Say '        then switch ON "Serve on Local Network".' Yellow
}

# ------------------------------------------------------------ 4. verify ----
Say "`n[4/5] Verifying ..."
Start-Sleep -Seconds 3
$ok = $false
foreach ($h in @('127.0.0.1', $null)) {
  try {
    if ($h) { $u = "http://${h}:$Port/v1/models" } else { $u = "http://localhost:$Port/v1/models" }
    $r = Invoke-RestMethod -Uri $u -TimeoutSec 8
    Say "      OK  $u  ->  $($r.data.Count) model(s) listed" Green
    if ($r.data) { $r.data | ForEach-Object { Say "          - $($_.id)" DarkGray } }
    $ok = $true
    break
  } catch { }
}
if (-not $ok) {
  Say '      server did not answer yet. Check the LM Studio window, then re-run.' Yellow
}

# --------------------------------------------------------- 5. OpenSSH ------
if ($EnableSsh) {
  Say "`n[5/5] Enabling OpenSSH Server ..."
  $cap = Get-WindowsCapability -Online -Name 'OpenSSH.Server*' -ErrorAction SilentlyContinue
  if ($cap -and $cap.State -ne 'Installed') {
    Say '      installing the OpenSSH.Server capability (needs internet) ...'
    Add-WindowsCapability -Online -Name $cap.Name | Out-Null
  }
  Set-Service -Name sshd -StartupType Automatic -ErrorAction SilentlyContinue
  Start-Service sshd -ErrorAction SilentlyContinue
  if (-not (Get-NetFirewallRule -DisplayName 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName 'OpenSSH-Server-In-TCP' -Direction Inbound -Action Allow `
      -Protocol TCP -LocalPort 22 -Profile Any | Out-Null
  }
  $s = Get-Service sshd -ErrorAction SilentlyContinue
  Say "      sshd status: $($s.Status)" Green
} else {
  Say "`n[5/5] OpenSSH not requested (pass -EnableSsh to enable it)."
}

# ----------------------------------------------------------- summary -------
Say "`n== DONE ==" Cyan
Say "IPv4 addresses on this machine:"
Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
  ForEach-Object { Say ("   {0,-16} ({1})" -f $_.IPAddress, $_.InterfaceAlias) }
Say "`nGive this to the client machine:"
Say "   Base URL : http://192.168.3.68:$Port/v1"
Say "   Models   : http://192.168.3.68:$Port/v1/models"
Say "   Chat     : POST http://192.168.3.68:$Port/v1/chat/completions"
if ($EnableSsh) { Say "   SSH      : ssh taco@192.168.3.68" }
Say "`nNote: Windows 10 Home + Fast Startup can drop the binding after a reboot."
Say "      Re-run this script (or re-toggle 'Serve on Local Network') if that happens." Yellow
