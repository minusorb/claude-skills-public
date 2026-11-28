## Exact scenes and physics

What the pool table taught:

- Few objects, real dimensions, one area lamp over the subject, the room left dark, a long lens with depth of field, motion blur on anything moving. That is most of "photoreal".
- Materials from what the thing is made of: polished resin is very low roughness with a clear coat; cloth is fully rough with a little sheen; lacquered wood is mid roughness.
- Physics: `bpy.ops.rigidbody` with enough substeps and split impulse. Scale an object with `transform_apply(location=False, rotation=False, scale=True)`: applying the location moves the origin, and the collision shape sits on the origin.
- To launch something, carry it as a kinematic body with a key on every frame, then release it; it leaves with the speed of the last step.
- Test the physics with `--dry` and read the numbers (hit frame, how many stayed on the table, how far they spread) before spending minutes on a render.
- Check exposure on the first render. A lamp that is too strong turns every colour pale.
