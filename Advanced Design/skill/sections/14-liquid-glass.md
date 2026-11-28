## 14. Liquid glass

Real glass bends what is behind it: edges magnify and warp, a bright rim catches light, colour splits slightly at the border. CSS `backdrop-filter: blur()` only smears it into grey mush. Use glass only where there is something worth bending behind it (video, a map, photos, a moving texture from section 12) and only on the few surfaces that float over it (a player bar, a dock, a card over a hero). On a flat background it is the decorative glass of the Spent list.

Build it one of three ways, best first:

1. **WebGL refraction library** in the user's project, loaded from npm or a CDN:
   - liquid-glass-js (MIT, https://github.com/dashersw/liquid-glass-js): containers and buttons with refraction, blur and nested glass.
   - archisvaze/liquid-glass (MIT, https://github.com/archisvaze/liquid-glass): an SVG engine and a Three.js GLSL ray-refraction engine with specular highlights.
   - liquidGL (https://github.com/naughtyduk/liquidGL): good results, but no clear license: link it, do not copy its code.
2. **SVG displacement** (Chromium only): an inline `<filter>` with `feImage` (a generated displacement map: strong at the edges, flat in the middle) into `feDisplacementMap`, plus a thin `feSpecularLighting` rim, applied with `backdrop-filter: url(#glass)`. Safari and Firefox get a tinted blur fallback through `@supports`.
3. **3D glass** in a Three.js scene: `MeshPhysicalMaterial` with `transmission: 1`, `ior` 1.4-1.5, `thickness`, low `roughness`, an environment map, and a slight `dispersion` for the colour split.

Checks before showing it:
- Text on glass keeps 4.5:1 contrast on every backdrop it can float over: add a tint layer under the text, never thinner type.
- `prefers-reduced-transparency` and `prefers-reduced-motion` get a solid or plain-blur surface.
- Phone: cap device pixel ratio at 2, pause the effect when off screen, hold 60 fps.
- Prove it like the reference reel did: the same card over at least three different backdrops, side by side with plain CSS blur, screenshotted and compared.
