# Claude Skills - single-file installer (self-elevating, logs every error).
# Keep Continue: native commands (git/node) write progress to stderr and Stop turns that into a false error.
$ErrorActionPreference = 'Continue'
$log = 'C:\Users\Public\claude-skills-install.log'
function Log([string]$m) { $line = "$(Get-Date -Format 'HH:mm:ss') $m"; Write-Host $line; Add-Content -Path $log -Value $line -ErrorAction SilentlyContinue }
Log '=== installer started ==='

# --- self-elevate once ---
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  $script = $MyInvocation.MyCommand.Path
  Log 'not admin - relaunching elevated'
  try {
    Start-Process -FilePath 'powershell.exe' -Verb RunAs -Wait -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + $script + '"'))
  } catch { Log "ELEVATION FAILED: $($_.Exception.Message)" }
  exit
}
Log 'running as admin'

function Refresh-Path {
  $machine = [Environment]::GetEnvironmentVariable('Path','Machine')
  $user = [Environment]::GetEnvironmentVariable('Path','User')
  $env:Path = "$machine;$user"
}
function Ensure-Tool([string]$command, [string]$id) {
  if (Get-Command $command -ErrorAction SilentlyContinue) { Log "$command already present"; return }
  $winget = Get-Command winget -ErrorAction SilentlyContinue
  if (-not $winget) {
    $fallback = "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe"
    if (Test-Path $fallback) { $winget = $fallback } else { throw "winget missing - install App Installer from Microsoft Store first" }
  }
  Log "installing $id"
  & $winget install -e --id $id --silent --accept-package-agreements --accept-source-agreements --no-upgrade 2>&1 | ForEach-Object { Log "  $_" }
  Refresh-Path
  if (-not (Get-Command $command -ErrorAction SilentlyContinue)) {
    throw "$command still not on PATH after installing $id - open a new terminal and run again"
  }
}

try {
  try { Ensure-Tool 'git' 'Git.Git' } catch { Log "git: $($_.Exception.Message) - using zip" }
  Ensure-Tool 'node' 'OpenJS.NodeJS.LTS'
  Ensure-Tool 'python' 'Python.Python.3.12'

  $dir = Join-Path ([Environment]::GetFolderPath('Desktop')) 'claude-skills'
  $url = 'https://github.com/minusorb/Claude-Skills'
  if (Test-Path (Join-Path $dir '.git')) {
    Log 'repo already cloned - updating'
    git -C $dir pull --ff-only 2>&1 | ForEach-Object { Log "  $_" }
  } elseif (Get-Command git -ErrorAction SilentlyContinue) {
    Log "cloning into $dir"
    if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
    git clone --depth 1 "$url.git" $dir 2>&1 | ForEach-Object { Log "  $_" }
    if ($LASTEXITCODE -ne 0) { throw "git clone failed - is $url public and reachable?" }
  } else {
    Log 'git missing - downloading zip'
    $zip = Join-Path $env:TEMP 'claude-skills.zip'
    Invoke-WebRequest -UseBasicParsing "$url/archive/refs/heads/main.zip" -OutFile $zip
    $tmp = Join-Path $env:TEMP 'claude-skills-unzip'
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    Expand-Archive -Force $zip $tmp
    if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
    Move-Item (Get-ChildItem $tmp -Directory | Select-Object -First 1).FullName $dir
  }

  Push-Location $dir
  try {
    node install-all.js 2>&1 | ForEach-Object { Log "  $_" }
    if ($LASTEXITCODE -ne 0) { throw 'install-all.js failed' }
  } finally { Pop-Location }
  Log '=== DONE - open a new Claude chat ==='
} catch {
  Log "ERROR: $($_.Exception.Message)"
  Log '=== FAILED ==='
} finally {
  Write-Host "`nLog: $log"
}
