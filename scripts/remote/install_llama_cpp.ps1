<#
  Install (or reinstall) the llama.cpp runtime on the RTX 5090 host.

  Written after 2026-10-03, when `C:\Users\taco\llama.cpp` was found missing after the host
  rebooted: all 20 retry attempts of the remote plan failed at
  `scp: dest open "C:/Users/taco/llama.cpp/": No such file or directory`, and the failure
  surfaced as an ordinary ServerDied, which reads like a flaky host rather than a missing
  installation.

  Why this runs as a SCHEDULED TASK rather than over SSH:

    * A long download inside an interactive SSH command dies with the session. The first
      attempt at this download was cut off mid-transfer, leaving a 291 MB file where 423 MB
      was expected -- a truncated zip that tar refuses to open, so the CUDA runtime silently
      never appeared and `llama-server --list-devices` reported `(none)` while the GPU was
      perfectly healthy.
    * BITS is not an option: over a non-interactive SSH session it fails with 0x800704DD
      ("the user has not logged on to the network"), which is the standard BITS behaviour
      without an interactive session.
    * The host's sshd throttles aggressively under connection churn. Hammering it produced
      0/25 successful connections; backing off to one attempt every ~45 s produced 2/3. So
      the goal is to need as few connections as possible, each doing as much as possible.

  The task therefore does the whole job -- download, verify, extract, verify -- and drops a
  `llama_install.done` marker this script's caller polls for. Poll slowly.

  Usage (registered and run from scripts/remote/ensure_host_ready.ps1, or by hand):

    schtasks /create /tn llama-install /tr "powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\taco\llama.cpp\install_llama_cpp.ps1" /sc once /st 00:00 /ru <user> /rp <pw> /rl HIGHEST /f
    schtasks /run /tn llama-install
#>
param(
    [string]$Dest = 'C:\Users\taco\llama.cpp',
    [string]$Release = 'b11368',
    [string]$CudaTag = 'cuda-13.4'
)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

New-Item -ItemType Directory -Force -Path $Dest | Out-Null
$log = Join-Path $Dest 'install.log'
$done = Join-Path $Dest 'llama_install.done'
Remove-Item $done -Force -ErrorAction SilentlyContinue

function Note($m) { "[$(Get-Date -Format s)] $m" | Out-File $log -Append -Encoding ascii }

# 13.4 is not arbitrary: the card is sm_120, and CUDA 12.4 does not compile for it.
$base = "https://github.com/ggml-org/llama.cpp/releases/download/$Release"
$archives = @(
    @{ Name = "llama-$Release-bin-win-$CudaTag-x64.zip"; MinBytes = 100000000 },
    @{ Name = "cudart-llama-bin-win-$CudaTag-x64.zip";   MinBytes = 300000000 }
)

Note "install start: release=$Release cuda=$CudaTag dest=$Dest"

$results = @()
foreach ($archive in $archives) {
    $zip = Join-Path $Dest $archive.Name
    $valid = $false

    # Resume-capable, and validated by actually opening the archive rather than by size
    # alone. A truncated zip has a plausible size and a useless payload.
    for ($attempt = 1; $attempt -le 40 -and -not $valid; $attempt++) {
        $size = 0
        if (Test-Path $zip) { $size = (Get-Item $zip).Length }
        if ($size -lt $archive.MinBytes) {
            & curl.exe -L --retry 2 --retry-delay 2 -C - -s -o $zip "$base/$($archive.Name)"
        }
        $size = 0
        if (Test-Path $zip) { $size = (Get-Item $zip).Length }
        if ($size -ge $archive.MinBytes) {
            & tar.exe -tf $zip > $null 2>&1
            if ($LASTEXITCODE -eq 0) { $valid = $true }
        }
        Note "$($archive.Name): attempt $attempt size=$size valid=$valid"
        if (-not $valid) { Start-Sleep -Seconds 3 }
    }

    if ($valid) {
        & tar.exe -xf $zip -C $Dest 2>&1 | Out-File $log -Append -Encoding ascii
        Note "$($archive.Name): extracted"
    } else {
        Note "$($archive.Name): FAILED after 40 attempts"
    }
    $results += [pscustomobject]@{ archive = $archive.Name; ok = $valid }
}

# Verify by asking the binary, not by listing files: the whole failure mode this replaces was
# a directory that looked populated while the CUDA runtime was absent.
$server = Join-Path $Dest 'llama-server.exe'
$devices = ''
if (Test-Path $server) {
    $devices = (& $server --list-devices 2>&1 | Out-String).Trim()
    Note "list-devices: $devices"
} else {
    Note "llama-server.exe MISSING after extraction"
}

$cudaSeen = $devices -match 'CUDA0'
Note "cuda_visible=$cudaSeen"

@(
    "valid_zips=$((($results | Where-Object ok).Count))/$($results.Count)"
    "llama_server=$([bool](Test-Path $server))"
    "cuda_visible=$cudaSeen"
) | Out-File $done -Encoding ascii

Note "install finished: cuda_visible=$cudaSeen"
