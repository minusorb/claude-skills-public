import bpy
SH = 0.76
n_done = 0
for m in bpy.data.materials:
    if not m.node_tree:
        continue
    nt = m.node_tree
    g = nt.nodes.get("mmd_shader"); tex = nt.nodes.get("mmd_base_tex")
    if not g:
        continue
    alpha = g.inputs["Alpha"].default_value if "Alpha" in g.inputs else 1.0
    diff = g.inputs["Diffuse Color"].default_value[:] if "Diffuse Color" in g.inputs else (1, 1, 1, 1)
    out = nt.nodes["Material Output"]
    d = nt.nodes.new("ShaderNodeBsdfDiffuse"); s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.color_ramp.interpolation = "EASE"
    ramp.color_ramp.elements[0].position = 0.18; ramp.color_ramp.elements[0].color = (SH, SH * 0.94, SH * 0.94, 1)
    ramp.color_ramp.elements[1].position = 0.32; ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs[0].default_value = 1.0
    em = nt.nodes.new("ShaderNodeEmission"); tr = nt.nodes.new("ShaderNodeBsdfTransparent"); mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(d.outputs[0], s2r.inputs[0]); nt.links.new(s2r.outputs[0], ramp.inputs[0])
    if tex and tex.image:
        nt.links.new(tex.outputs["Color"], mul.inputs[6])
        am = nt.nodes.new("ShaderNodeMath"); am.operation = "MULTIPLY"; am.inputs[1].default_value = alpha
        nt.links.new(tex.outputs["Alpha"], am.inputs[0]); nt.links.new(am.outputs[0], mx.inputs[0])
    else:
        mul.inputs[6].default_value = diff
        mx.inputs[0].default_value = alpha
    nt.links.new(ramp.outputs[0], mul.inputs[7])
    nt.links.new(mul.outputs[2], em.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    n_done += 1
print("CEL", n_done)
