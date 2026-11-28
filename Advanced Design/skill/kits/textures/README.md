# textures: 15 live backgrounds

One file (`textures.js`, no dependencies, WebGL1 + canvas 2D). Each texture is drawn live, takes the page's palette, reacts to the pointer, pauses off screen, draws one still frame under reduced motion and falls back to a CSS gradient without WebGL. `demo.html` shows all of them (`demo.html?only=fluted` full screen).

```html
<section class="hero" id="hero">...</section>
<script src="textures.js"></script>
<script>Textures.mount(document.getElementById('hero'), 'fluted', { colors: ['#ff5a36', '#ffc46b', '#2b6bff', '#f2efe9', '#101820'] });</script>
<!-- or declarative: <section data-texture="marble" data-colors="#f1e6cf,#1f3a68"></section> + Textures.auto() -->
```
The canvas is prepended to the element (absolute, z-index 0): give the content `position: relative; z-index: 1`.
Options: `colors` (up to 5, roles below), `seed`, `speed`, `image` (url: fluted, ascii, crt, film use it as their picture; same-origin or CORS), `interactive`, `text` (fog: words written in the glass), `still`, `dpr`.
In a render.mjs film: `Textures.seek(t)` (set as `window.__seek` if the page has none) renders every texture at time t.

| name | what it is | colours (C0..C4) | fits |
|---|---|---|---|
| `thermal` | heat-camera gradient, body heat follows the pointer | 5-stop ramp, cold to hot | health, sleep, sport, energy |
| `particles` | 3D spiral galaxy of 70k points, tilts with the pointer | space, core, arm 1, arm 2, sparks | space, data, AI, launches |
| `fluted` | reeded glass over moving colour blobs (or `image`) | blob 1, blob 2, blob 3, ground, deep | finance, wellness, product |
| `rug` | knotted Persian rug: borders, lattice field, medallion, abrash, wear | ground red, navy, ivory, gold, teal | craft, interiors, food, heritage |
| `ascii` | ASCII art of a moving field (or `image`), stray pixels | ground, light ink, dark ink, pixel, - | type, dev tools, music |
| `marble` | combed paper marbling with fibre | paper, ink 1-4 | books, stationery, fashion |
| `crt` | curved phosphor screen, RGB mask, scanlines, roll (or `image`) | black, phosphor, hot, dim, amber | radio, games, retro, night |
| `velvet` | crushed velvet with sheen following the light | shadow, body, sheen, highlight, - | film, theatre, luxury, fashion |
| `flowers` | pressed flowers taped on paper (2D, static) | paper, petal 1, petal 2, leaf, petal 3 | florists, prints, weddings |
| `film` | damaged 35 mm: weave, scratches, dust, burn hole, light leak, sprockets (or `image`) | sky, ground, dark, burn, light | cinema, photo, nostalgia |
| `water` | pool caustics over tiles, pointer ripples | deep, water, caustic, glint, grout | travel, swim, calm, health |
| `nest` | wasp-paper honeycomb, capped cells, striated paper | paper, mid, shadow, wall, ochre | infra, uptime, structure, nature |
| `iridescent` | ray-marched floating shapes with thin-film colour | ground top, ground low, glow, base, - | materials, beauty, design tools |
| `fog` | fogged window over city bokeh, drops, drips; pointer wipes it, `text` writes in it | night, light 1-3, fog | restaurants, bars, rain, night |
| `metal` | liquid chrome, ripples at the pointer | black, chrome, mid, hot line, tint | hardware, AI infra, cars |

Rules: one texture per screen, under the hero or one band, never behind body text. Words on a texture keep contrast (put them on the calm part, or a scrim). Pick the texture from the subject, not the other way round; the same one never twice in a row (history.js).
