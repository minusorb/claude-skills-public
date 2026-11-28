--[[ Exact Roblox rigs, built by the engine itself (never hand-made blocks, never broken):
     R6, R6_Woman (classic: R6 with ONLY the ROBLOX Girl Torso, catalog 48474356, CharacterMesh 48112070), R15, R15_Woman (Woman bundle parts).
     Look: classic Roblox dummy - Medium stone grey head and limbs, dark grey torso, classic smile face.
     R15 heads are swapped for the classic Head (SpecialMesh Head, scale 1.25): the default R15 head is a dynamic
     head with its own face painted on, which clashes with a face decal.
     Run with execute_luau (Edit). Returns the models' names. Data and attachments: rigs.json next to this file. ]]
local Players = game:GetService("Players")
local GREY = Color3.fromRGB(163, 162, 165)
local DARK = Color3.fromRGB(105, 102, 106)
local FACE = "rbxasset://textures/face.png"

local function desc()
	local d = Instance.new("HumanoidDescription")
	d.HeadColor, d.LeftArmColor, d.RightArmColor, d.LeftLegColor, d.RightLegColor = GREY, GREY, GREY, GREY, GREY
	d.TorsoColor = DARK
	return d
end

local function classicHead(m)
	local head = m:FindFirstChild("Head")
	if not head or not head:IsA("MeshPart") then return end
	local h = Instance.new("Part")
	h.Name, h.Size, h.Color, h.Material = "Head", Vector3.new(2, 1, 1), GREY, Enum.Material.SmoothPlastic
	h.TopSurface, h.BottomSurface = Enum.SurfaceType.Smooth, Enum.SurfaceType.Smooth
	local sm = Instance.new("SpecialMesh") sm.MeshType = Enum.MeshType.Head sm.Scale = Vector3.new(1.25, 1.25, 1.25) sm.Parent = h
	for _, c in ipairs(head:GetChildren()) do
		if c:IsA("Attachment") or c:IsA("JointInstance") or c:IsA("Constraint") then c.Parent = h end
	end
	for _, j in ipairs(m:GetDescendants()) do                -- joints that pointed at the old head now hold the new one
		if j:IsA("JointInstance") then
			if j.Part0 == head then j.Part0 = h end
			if j.Part1 == head then j.Part1 = h end
		end
	end
	local pos = {NeckRigAttachment = Vector3.new(0, -0.5, 0), HatAttachment = Vector3.new(0, 0.6, 0), HairAttachment = Vector3.new(0, 0.6, 0),
		FaceFrontAttachment = Vector3.new(0, 0, -0.6), FaceCenterAttachment = Vector3.new(0, 0, 0)}
	for _, a in ipairs(h:GetChildren()) do if a:IsA("Attachment") and pos[a.Name] then a.Position = pos[a.Name] end end
	local neck = h:FindFirstChild("Neck")
	if neck and neck:IsA("Motor6D") then neck.C1 = CFrame.new(pos.NeckRigAttachment) end
	local ut = m:FindFirstChild("UpperTorso")
	local na = ut and ut:FindFirstChild("NeckRigAttachment")
	h.CFrame = na and (ut.CFrame * na.CFrame * CFrame.new(0, 0.5, 0)) or head.CFrame
	head:Destroy()
	h.Parent = m
end

-- New R15 rigs come with AnimationConstraint joints (Roblox's avatar joint upgrade). Games whose scripts touch
-- Motor6D (Neck.C0, Waist.C0, ...) need classic joints: MOTOR6D = true rebuilds every one as a Motor6D in the Part1.
local MOTOR6D = true
local function toMotor6D(m)
	for _, ac in ipairs(m:GetDescendants()) do
		if ac:IsA("AnimationConstraint") and ac.Attachment0 and ac.Attachment1 then
			local a0, a1 = ac.Attachment0, ac.Attachment1
			local j = Instance.new("Motor6D")
			j.Name, j.Part0, j.Part1, j.C0, j.C1 = ac.Name, a0.Parent, a1.Parent, a0.CFrame, a1.CFrame
			j.Parent = a1.Parent
		end
	end
	for _, x in ipairs(m:GetDescendants()) do
		if x:IsA("AnimationConstraint") or (x:IsA("BallSocketConstraint") and x.Name:match("BallSocket$")) then x:Destroy() end
	end
end

local function make(name, rigType, d, cf, parent)
	local m = Players:CreateHumanoidModelFromDescription(d, rigType)
	m.Name = name
	if rigType == Enum.HumanoidRigType.R15 then
		if MOTOR6D then toMotor6D(m) end                     -- joints first: swapping the head would destroy the Neck
		classicHead(m)
	end
	local head = m:FindFirstChild("Head")
	for _, x in ipairs(head:GetChildren()) do if x:IsA("Decal") then x:Destroy() end end
	local f = Instance.new("Decal") f.Name = "face" f.Face = Enum.NormalId.Front f.Texture = FACE f.Parent = head
	for _, b in ipairs(m:GetDescendants()) do
		if b:IsA("BasePart") and b.Name ~= "HumanoidRootPart" then
			b.Material = Enum.Material.SmoothPlastic
			b.Color = (b.Name == "Torso" or b.Name == "UpperTorso" or b.Name == "LowerTorso") and DARK or GREY
		end
	end
	m:PivotTo(cf)
	local box, size = m:GetBoundingBox()                     -- feet exactly on the ground plane: the pivot is not at the feet
	m:PivotTo(m:GetPivot() + Vector3.new(0, cf.Position.Y - (box.Position.Y - size.Y / 2), 0))
	m.Parent = parent or workspace
	return m
end

local GROUND = 0.5                                           -- top of the surface the rigs stand on
local made = {}
table.insert(made, make("R6", Enum.HumanoidRigType.R6, desc(), CFrame.new(9, GROUND, 0)).Name)
local w6 = make("R6_Woman", Enum.HumanoidRigType.R6, desc(), CFrame.new(3, GROUND, 0))
local cm = Instance.new("CharacterMesh") cm.Name, cm.BodyPart, cm.MeshId = "ROBLOX Girl Torso", Enum.BodyPart.Torso, 48112070 cm.Parent = w6
table.insert(made, w6.Name)
table.insert(made, make("R15", Enum.HumanoidRigType.R15, desc(), CFrame.new(-3, GROUND, 0)).Name)
local dw = desc()
dw.Torso, dw.RightArm, dw.LeftArm, dw.LeftLeg, dw.RightLeg = 86499666, 86499698, 86499716, 86499753, 86499793
table.insert(made, make("R15_Woman", Enum.HumanoidRigType.R15, dw, CFrame.new(-9, GROUND, 0)).Name)
return table.concat(made, ", ")
