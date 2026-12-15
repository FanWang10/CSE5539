# Run a LOCAL shell script on OSC. Uploads with pscp, then executes with plink.
#
# WHY UPLOAD RATHER THAN PIPE. The first version piped the script into a remote `bash -s`, which
# breaks on two things:
#   * a heredoc inside the script (`python3 - <<'PY'`) needs stdin, and stdin is already the script;
#   * a stray `$($p)` in one line literally EXECUTED python3, which then swallowed the remaining
#     script as its own input and died with "SyntaxError: echo is invalid syntax". The failure looked
#     like a Python compatibility problem and was actually a quoting mistake in the probe itself.
#
# Uploading the file removes the whole class: bash reads a real file, heredocs work, and the local
# script's bytes are exactly what runs. It also means the script is visible on the cluster for a
# post-mortem if something goes wrong.
#
#   .\scripts\osc\osc-run.ps1 -ScriptFile .\scripts\osc\_recon.sh
#   .\scripts\osc\osc-run.ps1 -ScriptFile .\job.sh -RemoteDir '~/CSE5539/scripts/osc'

param(
    [Parameter(Mandatory = $true)][string]$ScriptFile,
    [string]$HostName = "pitzer.osc.edu",
    [string]$User = "tacoin",
    [string]$RemoteDir = "~/osc_scripts"
)

$ErrorActionPreference = "Stop"

$fingerprints = @{
    "pitzer.osc.edu" = "SHA256:zUgn1K3+FK+25JtG6oFI9hVZjVxty1xEqw/K7DEwZdc"
    "cardinal-login01.hpc.osc.edu" = "SHA256:AQ/cDcms8EPV3bd9x8w2SVrl6sJMDSdITBEbNCQ5w+A"
}
$fp = $fingerprints[$HostName]
if (-not $fp) {
    Write-Error "no pinned host key for '$HostName' (verify against ssh-keyscan before adding one)"
    exit 2
}

$pwFile = Join-Path $env:USERPROFILE ".ssh\osc_pw.txt"
if (-not (Test-Path $pwFile)) { Write-Error "missing password file: $pwFile"; exit 3 }
$pw = (Get-Content $pwFile -Raw).Trim()

$pscp = "C:\Program Files\PuTTY\pscp.exe"
$plink = "C:\Program Files\PuTTY\plink.exe"

if (-not (Test-Path $ScriptFile)) { Write-Error "local script not found: $ScriptFile"; exit 5 }
$name = Split-Path $ScriptFile -Leaf
# PuTTY's pscp does not expand ~ in a remote path, so resolve the home directory on the far side first.
$remoteHome = (& $plink -ssh -batch -hostkey $fp -l $User -pw $pw $HostName 'echo $HOME' 2>&1 |
    Where-Object { $_ -notmatch 'This system is for|monitored|authorized users|computer system without|course of monitoring|system personnel|activities of authorized|expressly consents|reveals possible|law enforcement|\*\*\*\*|^\s*$' } |
    Select-Object -Last 1).Trim()
if (-not $remoteHome) { Write-Error "could not resolve remote HOME"; exit 6 }

$target = "$remoteHome/" + ($RemoteDir -replace '^~/', '')
& $plink -ssh -batch -hostkey $fp -l $User -pw $pw $HostName "mkdir -p '$target'" 2>&1 | Out-Null

& $pscp -batch -hostkey $fp -pw $pw $ScriptFile "${User}@${HostName}:$target/$name" 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Error "upload failed"; exit 7 }

& $plink -ssh -batch -hostkey $fp -l $User -pw $pw $HostName "bash '$target/$name'" 2>&1
exit $LASTEXITCODE
