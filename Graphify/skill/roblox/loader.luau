-- AIContext loader: send this whole file as the code of execute_luau (datamodel Edit).
-- Installs a ModuleScript into CoreGui with Archivable=false: never saved into the place.
local cg=game:GetService('CoreGui') local o=cg:FindFirstChild('AIContext') if o then o:Destroy() end
local m=Instance.new('ModuleScript') m.Name='AIContext' m.Archivable=false m.Source=[==[
--!nocheck
-- AIContext: token-cheap map of a Roblox place for AI assistants.
-- Read-only. Usage (Studio command bar / MCP execute_luau):
--   local C = require(game:GetService("CoreGui").AIContext)
--   return C.digest()                                  -- whole place, compact
--   return C.digest({root = "ReplicatedStorage.Modules", depth = 8})
--   return C.digest({root = "StarterGui.ShopGui", full = true})   -- expand non-code too (UI work)
--   return C.index()                -- every game script, 1 line each (paged: C.index(2)...)
--   return C.assets()               -- every model/part/VFX/sound/anim/UI (paged: C.assets(2)..., or C.assets("ReplicatedStorage.Utils"))
--   return C.locate("naoya special")  -- which scripts + lines implement a feature (1 call)
--   return C.find("Coin")            -- name substring search -> paths
--   return C.find("", "RemoteEvent") -- every instance of a class
--   return C.props("Workspace.Map.Door") -- key props + attributes + tags
--   return C.diff()                  -- what changed since last digest()/diff(): scripts + inst counts
--   return C.stamp()                 -- one-line fingerprint, cheap change check

local CollectionService = game:GetService("CollectionService")

local M = {}
M.VERSION = 4

local SERVICES = {
	-- code-heavy services first so truncation eats assets, not logic
	"ServerScriptService", "ReplicatedStorage", "StarterPlayer", "ReplicatedFirst", "StarterGui",
	"StarterPack", "ServerStorage", "Workspace", "Lighting", "SoundService", "Teams", "TextChatService",
}

local AB = {
	Script = "S", LocalScript = "LS", ModuleScript = "MS", Folder = "F", Model = "M", Part = "P",
	MeshPart = "Mesh", UnionOperation = "U", WedgePart = "Wedge", RemoteEvent = "RE", RemoteFunction = "RF",
	UnreliableRemoteEvent = "URE", BindableEvent = "BE", BindableFunction = "BF", ScreenGui = "Gui",
	Frame = "Fr", ScrollingFrame = "SFr", TextLabel = "TL", TextButton = "TB", TextBox = "TBox",
	ImageLabel = "IL", ImageButton = "IB", Sound = "Snd", Animation = "Anim", Configuration = "Cfg",
	StringValue = "Str", NumberValue = "Num", IntValue = "Int", BoolValue = "Bool", ObjectValue = "Obj",
	Attachment = "Att", WeldConstraint = "WC", Decal = "Dec", Texture = "Tex", SurfaceGui = "SGui",
	BillboardGui = "BGui", Humanoid = "Hum", SpawnLocation = "Spawn", ProximityPrompt = "PP",
	ClickDetector = "CD", ParticleEmitter = "PE", PointLight = "PL", UICorner = "UIC", UIStroke = "UIS",
	UIListLayout = "UIL", UIGridLayout = "UIG", UIPadding = "UIPad",
}

local CODE = { LuaSourceContainer = true, RemoteEvent = true, RemoteFunction = true,
	UnreliableRemoteEvent = true, BindableEvent = true, BindableFunction = true }

local function isCode(i)
	for c in CODE do
		if i:IsA(c) then return true end
	end
	return false
end

local function resolve(path)
	if not path or path == "" or path == "game" then return game end
	local cur = game
	for seg in string.gmatch(path, "[^%.]+") do
		local nxt = cur == game and (pcall(game.GetService, game, seg) and game:GetService(seg)) or nil
		nxt = nxt or cur:FindFirstChild(seg)
		if not nxt then return nil, "not found: " .. seg .. " in " .. cur:GetFullName() end
		cur = nxt
	end
	return cur
end

local function pathOf(i)
	local s = i:GetFullName()
	return (string.gsub(s, "^game%.", ""))
end

local function short(v)
	local t = typeof(v)
	if t == "number" then
		return (string.format("%.3g", v))
	elseif t == "string" then
		return #v > 24 and ('"' .. string.sub(v, 1, 21) .. '..."') or ('"' .. v .. '"')
	elseif t == "Vector3" then
		return string.format("(%.3g,%.3g,%.3g)", v.X, v.Y, v.Z)
	elseif t == "Color3" then
		return string.format("#%02x%02x%02x", v.R * 255, v.G * 255, v.B * 255)
	elseif t == "Instance" then
		return pathOf(v)
	end
	return tostring(v)
end

-- lines, top-level functions, requires, services used
local FN_CAP = 8

local function scriptInfo(s)
	local ok, src = pcall(function() return s.Source end)
	if not ok or type(src) ~= "string" then return "" end
	local _, nl = string.gsub(src, "\n", "")
	local fns, reqs, svcs, seen = {}, {}, {}, {}
	for line in string.gmatch(src, "[^\n]+") do
		local f = string.match(line, "^local%s+function%s+([%w_]+)")
			or string.match(line, "^function%s+([%w_%.:]+)")
			or string.match(line, "^([%w_]+[%.:][%w_]+)%s*=%s*function")
		if f then table.insert(fns, f) end
		for r in string.gmatch(line, "require%s*%(([^%)]+)%)?") do
			local n = string.match(r, "([%w_]+)[\"']?%]?%s*$") or r
			if not seen["r" .. n] then seen["r" .. n] = true; table.insert(reqs, n) end
		end
		for sv in string.gmatch(line, "GetService%(%s*[\"']([%w_]+)") do
			if not seen["s" .. sv] then seen["s" .. sv] = true; table.insert(svcs, sv) end
		end
	end
	local function list(tag, t, cap)
		if #t == 0 then return "" end
		local out = {}
		for k = 1, math.min(cap, #t) do out[k] = t[k] end
		local s = " " .. tag .. "[" .. table.concat(out, ",")
		if #t > cap then s ..= ",+" .. (#t - cap) end
		return s .. "]"
	end
	local flags = ""
	if s:IsA("BaseScript") then
		if s.Disabled then flags ..= " OFF" end
		local okRc, rc = pcall(function() return s.RunContext end)
		if okRc and rc and rc ~= Enum.RunContext.Legacy then flags ..= " rc=" .. rc.Name end
	end
	return " " .. (nl + 1) .. "L" .. flags .. list("req", reqs, 8) .. list("fn", fns, FN_CAP) .. list("svc", svcs, 6)
end

local function meta(i)
	local s = ""
	local okA, attrs = pcall(i.GetAttributes, i)
	if okA and next(attrs) then
		local parts, n = {}, 0
		for k, v in attrs do
			n += 1
			if n <= 4 then table.insert(parts, k .. "=" .. short(v)) end
		end
		if n > 4 then table.insert(parts, "+" .. (n - 4)) end
		s ..= " @{" .. table.concat(parts, ",") .. "}"
	end
	local tags = CollectionService:GetTags(i)
	if #tags > 0 then s ..= " #" .. table.concat(tags, " #") end
	if i:IsA("ObjectValue") and i.Value then s ..= " ->" .. pathOf(i.Value)
	elseif i:IsA("ValueBase") then
		local okV, v = pcall(function() return i.Value end)
		if okV then s ..= " =" .. short(v) end
	end
	if i:IsA("LuaSourceContainer") then s ..= scriptInfo(i) end
	return s
end

function M.digest(cfg)
	cfg = cfg or {}
	local root, err = resolve(cfg.root)
	if not root then return "ERR " .. err end
	-- whole-place overview stays shallow; drill into branches with root=
	local maxDepth = cfg.depth or (root == game and 3 or 6)
	local maxGroups = cfg.maxChildren or 40
	local maxChars = cfg.maxChars or 16000
	local full = cfg.full == true
	FN_CAP = cfg.fnCap or 8
	-- vendor/library internals stay folded unless you drill into them with root=
	local skip = cfg.skip or { _Index = true, node_modules = true }
	-- at game root show only code-bearing branches; assets become one summary line per folder
	local assets = cfg.assets
	if assets == nil then assets = full or root ~= game end

	local used, lines, chars, cut = {}, {}, 0, false
	local limit, cutHint = maxChars, "root=..."
	local codeCache = {}
	local stats = { inst = 0, scripts = 0, lines = 0 }

	local function ab(c)
		local a = AB[c]
		if a then used[c] = a; return a end
		return c
	end
	local function emit(s)
		if cut then return end
		if chars + #s + 1 > limit then
			cut = true
			table.insert(lines, " …[cut; digest({" .. cutHint .. "})]")
			return
		end
		chars += #s + 1
		table.insert(lines, s)
	end
	local function hasCode(i)
		local c = codeCache[i]
		if c ~= nil then return c end
		c = isCode(i)
		for _, d in i:GetChildren() do
			if hasCode(d) then c = true end -- no break: fills cache for whole subtree
		end
		codeCache[i] = c
		return c
	end
	local function summarize(i)
		local counts, arr = {}, {}
		for _, d in i:GetDescendants() do
			counts[d.ClassName] = (counts[d.ClassName] or 0) + 1
		end
		for k, v in counts do table.insert(arr, { k, v }) end
		if #arr == 0 then return "" end
		table.sort(arr, function(a, b) return a[2] > b[2] end)
		local out = {}
		for k = 1, math.min(4, #arr) do out[k] = ab(arr[k][1]) .. ":" .. arr[k][2] end
		if #arr > 4 then table.insert(out, "+" .. (#arr - 4) .. "types") end
		return " {" .. table.concat(out, ",") .. "}"
	end

	local function walk(i, depth, ind)
		local groups, order = {}, {}
		for _, c in i:GetChildren() do
			if c:IsA("Terrain") or c:IsA("Camera") then continue end
			local k = c.Name .. "\0" .. c.ClassName
			if not groups[k] then groups[k] = {}; table.insert(order, k) end
			table.insert(groups[k], c)
		end
		local shown, hidden, hiddenBy = 0, 0, {}
		for _, k in order do
			local g = groups[k]
			local c = g[1]
			if not assets and not hasCode(c) then
				hidden += #g
				hiddenBy[c.ClassName] = (hiddenBy[c.ClassName] or 0) + #g
				continue
			end
			shown += 1
			if shown > maxGroups then
				emit(ind .. "…more (digest({root=\"" .. pathOf(i) .. "\",maxChildren=200}))")
				break
			end
			local line = ind .. c.Name .. "(" .. ab(c.ClassName) .. ")"
			if #g > 1 then line ..= "x" .. #g end
			line ..= meta(c)
			if #c:GetChildren() > 0 then
				local folded = skip[c.Name] or (c:IsA("ModuleScript") and not full)
				if (full or hasCode(c)) and depth < maxDepth and not folded then
					emit(line)
					walk(c, depth + 1, ind .. " ")
				else
					emit(line .. summarize(c) .. ((hasCode(c) and " <code>") or ""))
				end
			else
				emit(line)
			end
		end
		if hidden > 0 then
			local arr = {}
			for cls, n in hiddenBy do table.insert(arr, { cls, n }) end
			table.sort(arr, function(a, b) return a[2] > b[2] end)
			local out = {}
			for k = 1, math.min(4, #arr) do out[k] = ab(arr[k][1]) .. ":" .. arr[k][2] end
			emit(ind .. "~" .. hidden .. " assets {" .. table.concat(out, ",") .. (#arr > 4 and ",…" or "") .. "}")
		end
	end

	for _, d in root:GetDescendants() do
		stats.inst += 1
		if d:IsA("LuaSourceContainer") then
			stats.scripts += 1
			local ok, src = pcall(function() return d.Source end)
			if ok and type(src) == "string" then
				local _, n = string.gsub(src, "\n", "")
				stats.lines += n + 1
			end
		end
	end

	if root == game then
		-- render each service separately, then share maxChars fairly (small ones get all they
		-- need, the rest is split among the big ones) so no service is starved
		local parts = {}
		for _, name in SERVICES do
			local ok, svc = pcall(game.GetService, game, name)
			if ok and svc and #svc:GetChildren() > 0 then
				lines, chars, cut = {}, 0, false
				cutHint = "root=\"" .. svc.Name .. "\""
				emit(svc.Name)
				walk(svc, 1, " ")
				table.insert(parts, { lines = lines, size = chars, hint = cutHint })
			end
		end
		local bySize = table.clone(parts)
		table.sort(bySize, function(a, b) return a.size < b.size end)
		local budget = maxChars
		for k, p in bySize do
			p.alloc = math.min(p.size, math.floor(budget / (#bySize - k + 1)))
			budget -= p.alloc
		end
		lines = {}
		for _, p in parts do
			local used2 = 0
			for _, l in p.lines do
				if used2 + #l + 1 > p.alloc then
					table.insert(lines, " …[cut; digest({" .. p.hint .. "})]")
					break
				end
				used2 += #l + 1
				table.insert(lines, l)
			end
		end
	else
		cutHint = "root=\"" .. pathOf(root) .. ".<child>\""
		emit(pathOf(root) .. "(" .. ab(root.ClassName) .. ")" .. meta(root))
		walk(root, 1, " ")
	end

	local legend = {}
	for c, a in used do table.insert(legend, a .. "=" .. c) end
	table.sort(legend)
	local header = string.format(
		"# AIContext v%d | %s | placeId %d | %d inst, %d scripts, %d lines\n" ..
		"# fmt: Name(Class)xN @{attrs} #tags =val | script: NL req[] fn[] svc[] | {Class:n}=folded subtree, <code>=has scripts, drill with root=\n# %s",
		M.VERSION, game.Name, game.PlaceId, stats.inst, stats.scripts, stats.lines, table.concat(legend, " "))
	M._snap = M._takeSnap()
	return header .. "\n" .. table.concat(lines, "\n")
end

-- script sources + per-service instance counts, kept in memory for diff()
function M._takeSnap()
	local snap = { scripts = {}, counts = {} }
	for _, name in SERVICES do
		local ok, svc = pcall(game.GetService, game, name)
		if not ok then continue end
		local d = svc:GetDescendants()
		snap.counts[name] = #d
		for _, x in d do
			if x:IsA("LuaSourceContainer") then
				local okS, src = pcall(function() return x.Source end)
				snap.scripts[x] = { path = pathOf(x), src = okS and src or "" }
			end
		end
	end
	return snap
end

function M.stamp()
	local s = M._takeSnap()
	local inst, sc, chars = 0, 0, 0
	for _, n in s.counts do inst += n end
	for _, v in s.scripts do sc += 1; chars += #v.src end
	return string.format("%d inst, %d scripts, %d src chars", inst, sc, chars)
end

local function lineCount(src)
	local _, n = string.gsub(src, "\n", "")
	return n + 1
end

function M.diff()
	local old = M._snap
	local new = M._takeSnap()
	M._snap = new
	if not old then return "no baseline yet; baseline taken now. Call diff() again after changes." end
	local out = {}
	for name, n in new.counts do
		local o = old.counts[name] or 0
		if n ~= o then table.insert(out, string.format("%s inst %+d (now %d)", name, n - o, n)) end
	end
	for inst, v in new.scripts do
		local o = old.scripts[inst]
		if not o then
			table.insert(out, "+ " .. v.path .. " " .. lineCount(v.src) .. "L")
		elseif o.src ~= v.src then
			table.insert(out, "~ " .. v.path .. " " .. lineCount(o.src) .. "L->" .. lineCount(v.src) .. "L")
		elseif o.path ~= v.path then
			table.insert(out, "> " .. o.path .. " moved to " .. v.path)
		end
	end
	for inst, o in old.scripts do
		if not new.scripts[inst] then table.insert(out, "- " .. o.path) end
	end
	return #out == 0 and "no changes" or table.concat(out, "\n")
end

-- Full map of every game script (vendor libs hidden), one line each, grouped by folder.
-- Meant to be read once per session so the AI knows where everything lives.
local ROBLOX_SVC = {}
for _, s in {
	"Players", "ReplicatedStorage", "ServerStorage", "ServerScriptService", "RunService", "TweenService",
	"Debris", "UserInputService", "HttpService", "DataStoreService", "MarketplaceService", "CollectionService",
	"TextChatService", "TextService", "SoundService", "Lighting", "Workspace", "StarterGui", "StarterPlayer",
	"ReplicatedFirst", "ContentProvider", "GuiService", "ContextActionService", "PhysicsService",
	"TeleportService", "MessagingService", "MemoryStoreService", "BadgeService", "AssetService",
	"PathfindingService", "LogService", "GamepadService", "AvatarEditorService", "TestService",
	"ProximityPromptService", "SocialService", "PolicyService", "LocalizationService", "HapticService",
	"VRService", "Chat", "Teams", "InsertService", "KeyframeSequenceProvider", "StarterPack",
	"UserGameSettings", "GroupService", "Stats", "VoiceChatService", "ScriptContext",
} do ROBLOX_SVC[s] = true end
local INDEX_VENDOR = { "_index", "node_modules", "packages", "cmdr", "profileservice" }
local SKIP_FN = { KnitInit = true, KnitStart = true, _ = true }

function M.index(page)
	page = page or 1
	local PAGE = 30000
	local rows, vendor = {}, 0
	for inst, v in M._takeSnap().scripts do
		local seg = "." .. string.lower(v.path) .. "."
		local isV = false
		for _, vn in INDEX_VENDOR do
			if string.find(seg, "." .. vn .. ".", 1, true) then isV = true break end
		end
		if isV then vendor += 1; continue end
		local parent = inst.Parent and pathOf(inst.Parent) or "?"
		local line = inst.Name .. " " .. lineCount(v.src) .. (inst:IsA("ModuleScript") and "" or inst:IsA("LocalScript") and "LS" or "S")
		if inst:IsA("BaseScript") and inst.Disabled then line ..= " OFF" end
		-- a module's child modules are usually library internals: name + size only
		if not (inst.Parent and inst.Parent:IsA("LuaSourceContainer")) then
			local fns, svcs, seen = {}, {}, {}
			for l in string.gmatch(v.src, "[^\n]+") do
				local f = string.match(l, "^local%s+function%s+([%w_]+)")
					or string.match(l, "^function%s+[%w_%.:]-([%w_]+)%s*%(")
					or string.match(l, "^[%w_]+[%.:]([%w_]+)%s*=%s*function")
				if f and not SKIP_FN[f] and not seen[f] and #fns < 14 then seen[f] = true; table.insert(fns, f) end
				for sv in string.gmatch(l, "GetService%(%s*[\"']([%w_]+)") do
					if not ROBLOX_SVC[sv] and not seen["s" .. sv] then seen["s" .. sv] = true; table.insert(svcs, sv) end
				end
			end
			if #fns > 0 then line ..= ": " .. table.concat(fns, ",") end
			if #svcs > 0 then line ..= " <" .. table.concat(svcs, ",") .. ">" end
		end
		table.insert(rows, { parent, line })
	end
	table.sort(rows, function(a, b) return a[1] == b[1] and a[2] < b[2] or a[1] < b[1] end)
	local out, last = {}, nil
	for _, r in rows do
		if r[1] ~= last then table.insert(out, "## " .. r[1]); last = r[1] end
		table.insert(out, r[2])
	end
	-- paginate on line boundaries
	local pages, cur, size = {}, {}, 0
	for _, l in out do
		if size + #l + 1 > PAGE and #cur > 0 then table.insert(pages, cur); cur, size = {}, 0 end
		table.insert(cur, l); size += #l + 1
	end
	table.insert(pages, cur)
	page = math.clamp(page, 1, #pages)
	local head = string.format(
		"# script index p%d/%d | %s | %d game scripts, %d vendor hidden | line: Name <lines>[S=Script LS=LocalScript, none=Module] [OFF]: top-level fns <Knit/custom services used>%s",
		page, #pages, game.Name, #rows, vendor, page < #pages and (" | next: C.index(" .. (page + 1) .. ")") or "")
	return head .. "\n" .. table.concat(pages[page], "\n")
end

-- Full map of every non-code thing: models, parts, VFX, sounds, animations, UI.
-- Plain leaves are folded into one "class(count): names" line per folder; anything with
-- structure gets its own line with the effects inside it named (fx[PE:Sparks,Smoke Beam:Line]).
local ASSET_SERVICES = { "ReplicatedStorage", "ServerStorage", "Workspace", "StarterGui", "StarterPack",
	"StarterPlayer", "ReplicatedFirst", "Lighting", "SoundService", "Teams" }
local FX = { ParticleEmitter = "PE", Beam = "Beam", Trail = "Trail", PointLight = "PL", SpotLight = "SL",
	SurfaceLight = "SfL", Sound = "Snd", Fire = "Fire", Smoke = "Smoke", Sparkles = "Spk", Highlight = "HL",
	Animation = "Anim", Decal = "Dec", Texture = "Tex", SurfaceAppearance = "SA" }
local NOISE = { Weld = true, WeldConstraint = true, Motor6D = true, ManualWeld = true, Snap = true,
	UICorner = true, UIStroke = true, UIGradient = true, UIPadding = true, UIAspectRatioConstraint = true,
	UIListLayout = true, UIGridLayout = true, UIScale = true, UISizeConstraint = true,
	UITextSizeConstraint = true, SpecialMesh = true, BlockMesh = true, CylinderMesh = true,
	TouchTransmitter = true, Pose = true, Keyframe = true, CFrameValue = true, NumberValue = true,
	Vector3Value = true, BodyPartDescription = true, AccessoryDescription = true }
local EXPAND = { Folder = true, Configuration = true, Actor = true, Model = true, WorldModel = true,
	ScreenGui = true, SurfaceGui = true, BillboardGui = true, Frame = true, ScrollingFrame = true,
	CanvasGroup = true, Tool = true, StarterPlayerScripts = true, StarterCharacterScripts = true }

local function fxSummary(i)
	local fx, geo, nGeo = {}, {}, 0
	for _, d in i:GetDescendants() do
		local tag = FX[d.ClassName]
		if tag then
			local t = fx[tag]
			if not t then t = { n = 0, names = {}, seen = {} }; fx[tag] = t end
			t.n += 1
			if not t.seen[d.Name] and #t.names < 5 then t.seen[d.Name] = true; table.insert(t.names, d.Name) end
		elseif not NOISE[d.ClassName] and not d:IsA("LuaSourceContainer") then
			geo[d.ClassName] = (geo[d.ClassName] or 0) + 1
			nGeo += 1
		end
	end
	local s = ""
	local parts = {}
	for tag, t in fx do
		local more = t.n - #t.names
		table.insert(parts, tag .. ":" .. table.concat(t.names, ",") .. (more > 0 and ("+" .. more) or ""))
	end
	if #parts > 0 then table.sort(parts); s ..= " fx[" .. table.concat(parts, " ") .. "]" end
	if nGeo > 0 then
		local arr = {}
		for c, n in geo do table.insert(arr, { c, n }) end
		table.sort(arr, function(a, b) return a[2] > b[2] end)
		local out = {}
		for k = 1, math.min(3, #arr) do out[k] = (AB[arr[k][1]] or arr[k][1]) .. ":" .. arr[k][2] end
		s ..= " {" .. table.concat(out, ",") .. (#arr > 3 and ",…" or "") .. "}"
	end
	return s
end

local function assetMeta(i)
	local s = ""
	local okA, attrs = pcall(i.GetAttributes, i)
	if okA and next(attrs) then
		local keys = {}
		for k in attrs do table.insert(keys, k) end
		table.sort(keys)
		s ..= " @" .. table.concat(keys, ",", 1, math.min(5, #keys)) .. (#keys > 5 and ",…" or "")
	end
	local tags = CollectionService:GetTags(i)
	if #tags > 0 then s ..= " #" .. table.concat(tags, " #") end
	return s
end

local function meaningfulKids(i)
	local n = 0
	for _, c in i:GetChildren() do
		if not NOISE[c.ClassName] and not c:IsA("LuaSourceContainer") then n += 1 end
	end
	return n
end

function M.assets(a, b)
	local rootPath, page = nil, 1
	if type(a) == "string" then rootPath, page = a, b or 1 else page = a or 1 end
	local maxDepth, PAGE = 7, 30000
	local out = {}
	local function walk(i, depth, ind)
		local groups, order = {}, {}
		for _, c in i:GetChildren() do
			if NOISE[c.ClassName] or c:IsA("LuaSourceContainer") or c:IsA("Terrain") or c:IsA("Camera") then continue end
			local k = c.Name .. "\0" .. c.ClassName
			if not groups[k] then groups[k] = {}; table.insert(order, k) end
			table.insert(groups[k], c)
		end
		local leaves, leafOrder = {}, {}
		for _, k in order do
			local g = groups[k]
			local c = g[1]
			if meaningfulKids(c) == 0 and #CollectionService:GetTags(c) == 0 then
				-- plain leaf: fold into a per-class name list
				local cls = AB[c.ClassName] or c.ClassName
				local L = leaves[cls]
				if not L then L = { n = 0, names = {} }; leaves[cls] = L; table.insert(leafOrder, cls) end
				L.n += #g
				table.insert(L.names, #g > 1 and (c.Name .. "x" .. #g) or c.Name)
				continue
			end
			local line = ind .. c.Name .. "(" .. (AB[c.ClassName] or c.ClassName) .. ")" .. (#g > 1 and ("x" .. #g) or "") .. assetMeta(c)
			if EXPAND[c.ClassName] and depth < maxDepth then
				table.insert(out, line)
				walk(c, depth + 1, ind .. " ")
			else
				table.insert(out, line .. fxSummary(c))
			end
		end
		for _, cls in leafOrder do
			local L = leaves[cls]
			local shown = {}
			for k = 1, math.min(40, #L.names) do shown[k] = L.names[k] end
			local more = #L.names - #shown
			table.insert(out, ind .. "·" .. cls .. "(" .. L.n .. "): " .. table.concat(shown, ",") .. (more > 0 and (",+" .. more .. " names") or ""))
		end
	end
	if rootPath then
		local r, err = resolve(rootPath)
		if not r then return "ERR " .. err end
		table.insert(out, "## " .. pathOf(r))
		walk(r, 1, "")
	else
		for _, name in ASSET_SERVICES do
			local ok, svc = pcall(game.GetService, game, name)
			if ok and svc and #svc:GetChildren() > 0 then
				table.insert(out, "## " .. name)
				walk(svc, 1, "")
			end
		end
	end
	local pages, cur, size = {}, {}, 0
	for _, l in out do
		if size + #l + 1 > PAGE and #cur > 0 then table.insert(pages, cur); cur, size = {}, 0 end
		table.insert(cur, l); size += #l + 1
	end
	table.insert(pages, cur)
	page = math.clamp(page, 1, #pages)
	local nextCall = rootPath and ("C.assets(\"" .. rootPath .. "\"," .. (page + 1) .. ")") or ("C.assets(" .. (page + 1) .. ")")
	return string.format(
		"# asset index p%d/%d | %s | Name(Class)xN @attrKeys #tags fx[PE/Beam/Trail/Snd..:names] {other contents} | ·Class(count): plain items%s",
		page, #pages, game.Name, page < #pages and (" | next: " .. nextCall) or "") .. "\n" .. table.concat(pages[page], "\n")
end

-- one-call "where is the code for X": ranks scripts by query terms in path + source,
-- returns path, size and the matching line numbers to script_read around
local VENDOR = { "_index", "node_modules", "packages.", "cmdr", "profileservice" }

function M.locate(query, limit)
	limit = limit or 12
	local terms = {}
	for w in string.gmatch(string.lower(query or ""), "[%w_]+") do
		if #w >= 3 then table.insert(terms, w) end
	end
	if #terms == 0 then return "give 1+ words of 3+ chars" end
	local ranked = {}
	for _, v in M._takeSnap().scripts do
		local p, src = string.lower(v.path), string.lower(v.src)
		local matched, score, lns = 0, 0, {}
		for _, t in terms do
			local inPath = string.find(p, t, 1, true) ~= nil
			local inSrc = string.find(src, t, 1, true) ~= nil
			if inPath or inSrc then matched += 1 end
			if inPath then score += 25 end
		end
		if matched == 0 then continue end
		if score > 0 or matched == #terms then
			local ln, pos = 1, 1
			while pos <= #src do
				local e = string.find(src, "\n", pos, true) or (#src + 1)
				local line = string.sub(src, pos, e - 1)
				for _, t in terms do
					if string.find(line, t, 1, true) then
						score += 1
						if #lns < 10 and lns[#lns] ~= ln then table.insert(lns, ln) end
					end
				end
				pos, ln = e + 1, ln + 1
			end
			score += matched * 10
			for _, vn in VENDOR do
				if string.find(p, vn, 1, true) then score = math.floor(score / 4) break end
			end
			table.insert(ranked, { v.path, lineCount(v.src), score, lns })
		end
	end
	table.sort(ranked, function(a, b) return a[3] > b[3] end)
	local out = {}
	for k = 1, math.min(limit, #ranked) do
		local r = ranked[k]
		table.insert(out, string.format("%s %dL s%d @%s", r[1], r[2], r[3], table.concat(r[4], ",")))
	end
	if #ranked > limit then table.insert(out, "…+" .. (#ranked - limit) .. " more") end
	return #out == 0 and "no match" or table.concat(out, "\n")
end

function M.find(pattern, className, limit)
	pattern = string.lower(pattern or "")
	limit = limit or 60
	local out, n = {}, 0
	for _, name in SERVICES do
		local ok, svc = pcall(game.GetService, game, name)
		if not ok then continue end
		for _, d in svc:GetDescendants() do
			if (className == nil or d:IsA(className))
				and (pattern == "" or string.find(string.lower(d.Name), pattern, 1, true)) then
				n += 1
				if n <= limit then table.insert(out, pathOf(d) .. "(" .. d.ClassName .. ")") end
			end
		end
	end
	if n > limit then table.insert(out, "…+" .. (n - limit) .. " more") end
	return n == 0 and "no match" or table.concat(out, "\n")
end

local PROPS = {
	BasePart = { "Size", "Position", "Anchored", "CanCollide", "Transparency", "Color", "Material" },
	Model = { "PrimaryPart" },
	GuiObject = { "Size", "Position", "Visible", "AnchorPoint", "BackgroundColor3", "ZIndex" },
	TextLabel = { "Text", "TextSize", "Font" }, TextButton = { "Text", "TextSize" }, TextBox = { "Text", "PlaceholderText" },
	ImageLabel = { "Image" }, ImageButton = { "Image" }, Sound = { "SoundId", "Volume", "Looped" },
	Animation = { "AnimationId" }, Decal = { "Texture" }, MeshPart = { "MeshId", "TextureID" },
	Humanoid = { "WalkSpeed", "JumpPower", "Health", "MaxHealth" },
	ProximityPrompt = { "ActionText", "HoldDuration", "MaxActivationDistance" },
}

function M.props(path)
	local i, err = resolve(path)
	if not i then return "ERR " .. err end
	local out = { pathOf(i) .. "(" .. i.ClassName .. ")" .. meta(i) }
	for cls, list in PROPS do
		if i:IsA(cls) then
			for _, p in list do
				local ok, v = pcall(function() return i[p] end)
				if ok then table.insert(out, " " .. p .. "=" .. short(v)) end
			end
		end
	end
	local kids = i:GetChildren()
	if #kids > 0 then
		local names = {}
		for k = 1, math.min(30, #kids) do names[k] = kids[k].Name .. "(" .. kids[k].ClassName .. ")" end
		table.insert(out, " children[" .. #kids .. "]: " .. table.concat(names, ", "))
	end
	return table.concat(out, "\n")
end

return M

]==]
m.Parent=cg local C=require(m) return 'AIContext v'..C.VERSION..' loaded | '..C.stamp()