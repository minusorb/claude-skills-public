## Roblox rigs and characters: the engine's own, never hand-made

Library in `~/.claude/bettermodel/assets/roblox/` (all four read from Roblox Studio itself on 2026-11-21; no guessed proportions):
- `rigs.json`: R6, R6_Woman, R15, R15_Woman. For each: part sizes, part positions relative to HumanoidRootPart, joints (C0/C1 pivots), every accessory attachment (Hat, Hair, FaceFront, BodyFront/Back, Waist, Shoulder, Grip), and hipHeight. Read it whenever a Roblox character, armour, accessory, weapon grip or animation needs real numbers.
- `make_rigs.luau`: run with `execute_luau` (Edit). The engine builds all four with `Players:CreateHumanoidModelFromDescription`.
  - Look: classic dummy, Medium stone grey head and limbs, dark grey torso (105,102,106), classic smile face.
  - R6_Woman is the classic one: an R6 block rig with ONLY the ROBLOX Girl Torso (catalog 48474356, CharacterMesh mesh 48112070, the hourglass torso); limbs and head stay blocks. These are the user's picks: first "only the torso", then "not the Woman torso, the ROBLOX Girl Torso". R15_Woman uses the Woman bundle body parts: Torso 86499666, RArm 86499698, LArm 86499716, LLeg 86499753, RLeg 86499793.
  - Every model's feet are put on the ground by its bounding box; the pivot is not at the feet, and PivotTo alone sank the R6s.
  - Checked in Play: R6 has 6 Motor6D, R15 has 15 including Neck; all stand (Running).
  - `HumanoidDescription` colours default to BLACK: always set them. In an empty place, set Lighting Ambient/OutdoorAmbient (~110/140), or everything renders near-black.
- New R15 rigs come with AnimationConstraint + BallSocket joints (Roblox's avatar joint upgrade), not Motor6D. `MOTOR6D = true` in the script rebuilds them as Motor6D, which scripts that touch `Neck.C0` etc. need. Convert the joints BEFORE swapping the head, or the Neck dies with the old head.
- The default R15 head is a dynamic head with its own painted face. A face decal on top doubles the face, so the script puts the classic Head (SpecialMesh Head, 1.25) on the neck.
- `rigs.rbxlx`: the four rigs in a place file, ready to open.
- `meshes/*.mesh`: Roblox's body meshes, mesh format v2.00, downloaded without login from `assetdelivery.roblox.com/v1/asset/?id=` (gzip). Newer assets such as the dynamic head 123480233606534 answer 401. The real classic head is `meshes/classic_head.mesh`, copied from Studio's own `content/avatar/heads/head.mesh` (1.2 studs each way). The real face is `face.png`, from `content/textures/face.png`. Never draw a head shape yourself: the user spotted the fake one at once ("o kafa ne").
- Blender versions: `blender -b --factory-startup -P scripts/roblox_rigs.py -- OUT [--rigs R6,R6_Woman,R15,R15_Woman]`.
  - Writes per-rig `.fbx` plus `roblox_rigs.blend`, with one object per body part (Roblox names) and an armature with Roblox's joint names at the exact pivots.
  - Each part is weighted 100% to its bone; 1 unit = 1 stud; the rig faces -Y.
  - Also writes front, three-quarter, side and back renders; each rig turns in place, because a row seen from the side overlaps.
  - All four PASS meshcheck. The Woman meshes warn about joint openings hidden inside the next part.
  - Textures for FBX/GLB: one image wired straight to Base Color, saved to disk first. A memory-only image came back pink, and a texture behind a Mix node came back white: FBX keeps only a direct image -> Base Color link. meshcheck now FAILs on missing textures. Always look at the gate's `color_sheet` of the EXPORTED file, not only the Blender render.
- Building any Roblox character, outfit or animation: start from these rigs (Studio: run `make_rigs.luau`; Blender: `roblox_rigs.py`). Never block one out by eye.
