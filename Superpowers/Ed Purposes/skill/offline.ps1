param(
  [Parameter(Mandatory=$true)]
  [ValidateSet('find','isolate','run','status','restore')]
  [string]$Action,
  [string]$Game = '',
  [string]$GameArgs = ''
)

# Make any installed game offline: block its process at the firewall, then edit saves/memory locally.
# State lives in Windows Firewall rules named ed-offline-<hash>.

function Get-Roots {
  $roots = @('C:\Program Files','C:\Program Files (x86)',"$env:ProgramFiles","${env:ProgramFiles(x86)}",
             "$env:LOCALAPPDATA","$env:APPDATA","$env:USERPROFILE\Documents\My Games",'C:\Games')
  $steam = "${env:ProgramFiles(x86)}\Steam"
  if (-not $steam) { $steam = "$env:ProgramFiles\Steam" }
  if (Test-Path $steam) {
    $roots += "$steam\steamapps\common"
    $vdf = "$steam\steamapps\libraryfolders.vdf"
    if (Test-Path $vdf) {
      Select-String -Path $vdf -Pattern '"path"\s+"([^"]+)"' | ForEach-Object {
        $roots += (Join-Path ($_.Matches[0].Groups[1].Value -replace '\\\\','\') 'steamapps\common')
      }
    }
  }
  $roots | Where-Object { $_ -and (Test-Path $_) } | Select-Object -Unique
}

function Find-Game([string]$name) {
  if ($name -match '\.exe$' -and (Test-Path $name)) { return @((Resolve-Path $name).Path) }
  $key = ($name -replace '[^a-z0-9]', '').ToLowerInvariant()
  $hits = @()
  foreach ($root in (Get-Roots)) {
    $exes = Get-ChildItem -LiteralPath $root -Filter '*.exe' -Recurse -Depth 4 -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -notmatch 'unins|updater|crash|launcher|setup|redist' }
    $hits += $exes | Where-Object { (($_.BaseName -replace '[^a-z0-9]', '').ToLowerInvariant()) -like "$key*" } | Select-Object -ExpandProperty FullName
    $dirs = Get-ChildItem -LiteralPath $root -Directory -Recurse -Depth 3 -ErrorAction SilentlyContinue |
            Where-Object { (($_.Name -replace '[^a-z0-9]', '').ToLowerInvariant()) -like "$key*" }
    foreach ($d in $dirs) {
      $hits += Get-ChildItem -LiteralPath $d.FullName -Filter '*.exe' -File -ErrorAction SilentlyContinue |
               Where-Object { $_.Name -notmatch 'unins|updater|crash|launcher|setup|redist' } |
               Select-Object -ExpandProperty FullName
    }
  }
  $hits | Select-Object -Unique
}

function Rule-Name([string]$exe) {
  $h = (Get-FileHash -LiteralPath $exe -Algorithm SHA256 -ErrorAction SilentlyContinue).Hash
  if (-not $h) { $h = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($exe)) }
  'ed-offline-' + $h.Substring(0,12)
}

function Is-Admin {
  $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
  $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Elevate([string]$exe) {
  $a = @('-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$PSCommandPath`"",'-Action','isolate','-Game',"`"$exe`"")
  Start-Process powershell -Verb RunAs -ArgumentList $a -Wait
}

function Resolve-Exe([string]$g) {
  $hits = @(Find-Game $g)
  if ($hits.Count -eq 0) { throw "Game not found: $g" }
  if ($hits.Count -gt 1) { $hits | ForEach-Object { Write-Host $_ }; throw "Multiple matches; pass the full .exe path" }
  $hits[0]
}

switch ($Action) {
  'find' {
    $r = @(Find-Game $Game)
    if ($r.Count -eq 0) { "not found: $Game" } else { $r }
  }
  'isolate' {
    $exe = Resolve-Exe $Game
    if (-not (Is-Admin)) { Elevate $exe; "elevated; rules:"; Get-NetFirewallRule -DisplayName "ed-offline-*" | Select-Object DisplayName,Enabled; return }
    $n = Rule-Name $exe
    foreach ($dir in @('Inbound','Outbound')) {
      if (-not (Get-NetFirewallRule -DisplayName "$n-$dir" -ErrorAction SilentlyContinue)) {
        New-NetFirewallRule -DisplayName "$n-$dir" -Direction $dir -Program $exe -Action Block -Profile Any | Out-Null
      }
    }
    "blocked $exe"
    Get-NetFirewallRule -DisplayName "$n-*" | Select-Object DisplayName,Enabled,Direction
  }
  'status' {
    Get-NetFirewallRule -DisplayName 'ed-offline-*' -ErrorAction SilentlyContinue |
      ForEach-Object { $r=$_; $f=$_ | Get-NetFirewallApplicationFilter; [pscustomobject]@{Name=$r.DisplayName;Enabled=$r.Enabled;Direction=$r.Direction;Program=$f.Program} }
  }
  'restore' {
    Get-NetFirewallRule -DisplayName 'ed-offline-*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    'all ed-offline rules removed'
  }
  'run' {
    $exe = Resolve-Exe $Game
    & $PSCommandPath -Action isolate -Game $exe
    Start-Process -FilePath $exe -ArgumentList $GameArgs
    "launched offline: $exe"
  }
}
