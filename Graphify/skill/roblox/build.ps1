# Regenerates loader.luau from core/AIContext.luau (single source of truth).
$root = $PSScriptRoot
$core = [IO.File]::ReadAllText("$root\core\AIContext.luau")
if ($core.Contains(']==]')) { throw 'core must not contain ]==]' }
$loader = @"
-- AIContext loader: send this whole file as the code of execute_luau (datamodel Edit).
-- Installs a ModuleScript into CoreGui with Archivable=false: never saved into the place.
local cg=game:GetService('CoreGui') local o=cg:FindFirstChild('AIContext') if o then o:Destroy() end
local m=Instance.new('ModuleScript') m.Name='AIContext' m.Archivable=false m.Source=[==[
$core
]==]
m.Parent=cg local C=require(m) return 'AIContext v'..C.VERSION..' loaded | '..C.stamp()
"@
[IO.File]::WriteAllText("$root\loader.luau", $loader, (New-Object Text.UTF8Encoding $false))
"loader.luau: $($loader.Length) chars"
