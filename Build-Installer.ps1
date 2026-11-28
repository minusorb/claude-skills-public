# Builds Claude-Skills-Install.ps1: ONE self-contained PowerShell file with the whole (private) repo inside it.
# Send that file to someone; they run it in PowerShell and get everything installed. The repo stays private.
# Your own memory and CLAUDE.md (the Memory folder) are left out. Run this on your PC (needs gh signed in).
$out = Join-Path $env:USERPROFILE 'Downloads\Claude-Skills-Install.ps1'
$tmp = Join-Path $env:TEMP ('cs-build-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force $tmp | Out-Null
gh repo clone minusorb/claude-skills "$tmp\src" -- --depth 1 -q
Remove-Item -Recurse -Force "$tmp\src\.git", "$tmp\src\Memory" -ErrorAction SilentlyContinue
Compress-Archive -Path "$tmp\src\*" -DestinationPath "$tmp\cs.zip" -CompressionLevel Optimal
$b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes("$tmp\cs.zip"))
$head = @'
$ErrorActionPreference = 'Stop'
$dir = Join-Path $env:TEMP ('claude-skills-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force $dir | Out-Null
$zip = Join-Path $dir 'cs.zip'
[IO.File]::WriteAllBytes($zip, [Convert]::FromBase64String($b64))
Expand-Archive -Force $zip (Join-Path $dir 'src')
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  winget install -e --id OpenJS.NodeJS.LTS --silent --accept-package-agreements --accept-source-agreements
  $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
}
node (Join-Path $dir 'src\install-all.js')
'@
Set-Content -Path $out -Value ("`$b64 = '" + $b64 + "'`n" + $head) -Encoding UTF8
Remove-Item -Recurse -Force $tmp
"{0}  {1:N1} MB" -f $out, ((Get-Item $out).Length / 1MB)
