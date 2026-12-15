<#
  Make the RTX 5090 host survive a reboot. Run ON 192.168.3.68 as administrator.

  Measured failure, 2026-10-03: the box rebooted mid-arm and came back with only its
  auto-start services. RustDesk's listener answered on 21118 from two different machines
  while 22, 1234 and 1236 were all gone -- a machine that is up, has rebooted, and cannot be
  driven at all until somebody logs in. That is the difference between "a crash costs one
  arm" and "a crash costs the rest of the night".

  What this fixes:
    * sshd startup type and state. It was believed to be Automatic because a start-up
      command had been run once, which is not the same thing as verifying it.
    * the inbound firewall rules for 22 / 1234 / 1236.
    * the llama-server scheduled task, if it is missing.

  What this deliberately does NOT do: give the llama task a boot trigger. The task holds
  4-20 GB of VRAM while it runs, and this is somebody's gaming desktop -- it is started on
  demand by RemoteLlamaServer and stopped when an arm ends. Only the *ability to reach the
  box* needs to survive a reboot.

  Usage:
    ssh ... 'powershell -NoProfile -File C:\Users\taco\llama.cpp\ensure_host_ready.ps1'
#>

$ErrorActionPreference = 'Continue'
$report = @()

function Note($m) { $script:report += $m; Write-Output $m }

# --- 1. sshd must come back by itself -------------------------------------------------
$svc = Get-Service sshd -ErrorAction SilentlyContinue
if (-not $svc) {
    Note "sshd: SERVICE MISSING -- the OpenSSH.Server capability is not installed. Without it"
    Note "      this host can only be reached through RustDesk's GUI, which is not automatable."
} else {
    $wmi = Get-CimInstance Win32_Service -Filter "Name='sshd'" -ErrorAction SilentlyContinue
    Note "sshd: state=$($svc.Status) startMode=$($wmi.StartMode)"
    if ($wmi.StartMode -ne 'Auto') {
        Set-Service sshd -StartupType Automatic
        Note "sshd: startMode -> Automatic"
    }
    if ((Get-Service sshd).Status -ne 'Running') {
        Start-Service sshd
        Note "sshd: started"
    }
    Note "sshd: final state=$((Get-Service sshd).Status) startMode=$((Get-CimInstance Win32_Service -Filter "Name='sshd'").StartMode)"
}

# --- 2. firewall ----------------------------------------------------------------------
foreach ($rule in @(@{ Name = 'OpenSSH-Server-In-TCP'; Port = 22 },
                    @{ Name = 'llama.cpp server (TCP 1236)'; Port = 1236 },
                    @{ Name = 'LM Studio API (TCP 1234)'; Port = 1234 })) {
    $existing = Get-NetFirewallRule -DisplayName $rule.Name -ErrorAction SilentlyContinue
    if ($existing) {
        Note "firewall: '$($rule.Name)' present (enabled=$($existing.Enabled))"
        if (-not $existing.Enabled) { Enable-NetFirewallRule -DisplayName $rule.Name; Note "firewall: '$($rule.Name)' enabled" }
    } else {
        New-NetFirewallRule -DisplayName $rule.Name -Direction Inbound -Action Allow `
            -Protocol TCP -LocalPort $rule.Port -Profile Any -Enabled True | Out-Null
        Note "firewall: '$($rule.Name)' created for TCP $($rule.Port)"
    }
}

# --- 3. the llama-server task ---------------------------------------------------------
$taskName = 'llama-dsr1-8b'
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($task) {
    Note "task: $taskName present, state=$($task.State)"
} else {
    $dir = 'C:\Users\taco\llama.cpp'
    if (-not (Test-Path (Join-Path $dir 'serve_budget.cmd'))) {
        Note "task: $taskName MISSING and $dir\serve_budget.cmd is not there either."
        Note "      Re-push scripts/remote/ (serve_budget.ps1, serve_budget.cmd, remote_config.json)"
        Note "      from the controlling machine before recreating the task."
    } else {
        $action = New-ScheduledTaskAction -Execute (Join-Path $dir 'serve_budget.cmd') -WorkingDirectory $dir
        # Deliberately no trigger: started on demand, so it does not hold VRAM after a reboot.
        Register-ScheduledTask -TaskName $taskName -Action $action -RunLevel Highest -Force | Out-Null
        Note "task: $taskName recreated (no trigger -- start it with schtasks /run)"
    }
}

# --- summary --------------------------------------------------------------------------
Note ""
Note "=== reachability check ==="
foreach ($p in 22, 1234, 1236) {
    $listening = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue
    Note ("  port {0,-5} {1}" -f $p, $(if ($listening) { "LISTENING" } else { "nothing bound" }))
}
Note ""
Note "If sshd now reads state=Running startMode=Auto, this host will come back on its own"
Note "after a reboot. If it reads startMode=Manual, the reboot WILL strand it again."
