#!/usr/bin/env pwsh
# Is the remote llama-server actively decoding?
#
# TRANSPORT NOTE, because this cost an hour: `ssh.exe` on this machine cannot resolve the DSH alias
# `win-5090`, and has no usable credential for the raw address (`Permission denied
# (publickey,password)`). The DSH `ssh_exec` tool reaches the host through its own host table, but a
# pwsh script cannot call a DSH tool. A watcher that shells out to ssh therefore reports
# "Could not resolve hostname" and silently loses the only signal that separates a long generation
# from a hang. Two earlier watchers in this project declared a running sweep finished by making
# exactly that kind of mistake.
#
# The route that DOES work from a plain script is HTTP to the server. It gives a real liveness
# signal - `is_processing` on a slot, sampled twice - rather than an inference from file mtimes.
#
# Exit codes: 0 = decoding, 1 = idle/not processing, 2 = unreachable (UNKNOWN, not idle).
param(
    [string]$BaseUrl = 'http://192.168.3.70:1236',
    [int]$SampleGapSeconds = 20
)

$ErrorActionPreference = 'Stop'

function Get-Slots {
    try {
        return Invoke-RestMethod -Uri "$BaseUrl/slots" -TimeoutSec 8
    } catch {
        return $null
    }
}

$first = Get-Slots
if ($null -eq $first) {
    Write-Output "unreachable: no response from $BaseUrl/slots (treat as UNKNOWN, not idle)"
    exit 2
}

$proc1 = @($first | Where-Object { $_.is_processing }).Count
Start-Sleep -Seconds $SampleGapSeconds
$second = Get-Slots
if ($null -eq $second) {
    Write-Output "unreachable on the second sample; UNKNOWN"
    exit 2
}
$proc2 = @($second | Where-Object { $_.is_processing }).Count

Write-Output "slots_processing: $proc1 -> $proc2 (sampled ${SampleGapSeconds}s apart)"
if ($proc2 -gt 0) {
    Write-Output "decoding: yes"
    exit 0
}
Write-Output "decoding: no"
exit 1
