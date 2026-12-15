# Run a command on OSC from Windows, non-interactively.
#
# WHY THIS EXISTS. OSC enforces a second factor after public-key auth: `ssh -vv` shows the server
# printing "Server accepts key" and then "Permission denied (publickey,password,hostbased)". The key
# is cryptographically fine -- the AUTHORIZATION step after it is what fails, which is why installing
# an `authorized_keys` entry on its own does not enable automation here. Password auth does work, so
# PuTTY's plink is the transport, and it is the only one on this box that can take a password without
# a terminal.
#
# THE PASSWORD IS NOT IN THIS FILE AND MUST NEVER BE. It lives at %USERPROFILE%\.ssh\osc_pw.txt with
# an ACL that grants only the current user read access. That path is outside the repository on
# purpose: anything inside it can be committed, and a committed password cannot be un-leaked.
#
#   .\scripts\osc\osc.ps1 -Command "whoami; hostname"
#   .\scripts\osc\osc.ps1 -Command "OSCusage -A" -HostName ascend.osc.edu
#
# The host keys below are the ones OpenSSH recorded when it first connected, checked against
# `ssh-keyscan` and pinned here so plink cannot be talked into trusting a different machine.

param(
    [string]$Command,
    [string]$ScriptFile,
    [string]$HostName = "pitzer.osc.edu",
    [string]$User = "tacoin"
)

$ErrorActionPreference = "Stop"

$fingerprints = @{
    "pitzer.osc.edu" = "SHA256:zUgn1K3+FK+25JtG6oFI9hVZjVxty1xEqw/K7DEwZdc"
    "cardinal-login01.hpc.osc.edu" = "SHA256:AQ/cDcms8EPV3bd9x8w2SVrl6sJMDSdITBEbNCQ5w+A"
}
# If the user adds other OSC cluster names later, they need their own pinned fingerprint rather than a
# fallback: an unpinned host key is exactly the trap this parameter exists to close.
$fp = $fingerprints[$HostName]
if (-not $fp) {
    Write-Error "no pinned host key for '$HostName'. Add one after verifying it against ssh-keyscan, rather than skipping the check."
    exit 2
}

$pwFile = Join-Path $env:USERPROFILE ".ssh\osc_pw.txt"
if (-not (Test-Path $pwFile)) {
    Write-Error "OSC password file missing: $pwFile (expected one line, ACL-restricted to this user)"
    exit 3
}
$pw = (Get-Content $pwFile -Raw).Trim()

$plink = "C:\Program Files\PuTTY\plink.exe"
if (-not (Test-Path $plink)) {
    Write-Error "plink not found at $plink (install PuTTY, or use ssh interactively)"
    exit 4
}

# Two ways in, and the second exists because the first is a trap.
#
# -Command runs one line. Anything with nested quotes -- a python -c, a for loop, a $VAR that must
# survive to the remote shell -- turns into an escaping puzzle through PowerShell, which expands
# $vars itself. One attempt died with "A positional parameter cannot be found that accepts argument
# '$m'" for exactly that reason.
#
# -ScriptFile pipes a LOCAL file into a REMOTE `bash -s`. Nothing is interpolated on either side, so
# the script is byte-identical to what was written. Use this for anything longer than a couple of
# words; it is the reason the environment checks below are readable.
if ($ScriptFile) {
    if (-not (Test-Path $ScriptFile)) { Write-Error "script file not found: $ScriptFile"; exit 5 }
    Get-Content -Raw $ScriptFile | & $plink -ssh -batch -hostkey $fp -l $User -pw $pw $HostName "bash -s" 2>&1
} elseif ($Command) {
    & $plink -ssh -batch -hostkey $fp -l $User -pw $pw $HostName $Command 2>&1
} else {
    Write-Error "give -Command or -ScriptFile"
    exit 6
}
exit $LASTEXITCODE
