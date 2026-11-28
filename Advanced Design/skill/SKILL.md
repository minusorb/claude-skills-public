---
name: advanced-design
description: "Design anything visual, animate it, edit video. No AI look, never the same twice."
---

# advanced design

Work like a design lead whose client has turned down every template. Contrast, spacing and states are the floor; the direction is the job.

## Sections (read only the one you need)

- `sections/named-styles.md`: the user names a look ("like Apple", "Linear", "brutalist", "Y2K").
- `sections/reference-links.md`: a URL in the request: open it first, capture it with copyweb.
- `sections/reference-images-build-it-the-same-then.md`: a picture to copy: build it the same, then prove it.
- `sections/6-websites.md`: websites, real copy before layout.
- `sections/8-senior-pass.md`: every screen before the Floor, and any UI that looks AI-made.
- `sections/9-look-like-a-real-site.md`: hard gate for every page, dashboard, tool or site before the user sees it.
- `sections/10-phone.md`: phone composition, checked in the browser pane at 390 and 360 wide.
- `sections/11-motion-and-video-edit.md`: UI and web animation, scroll scenes, 3D on a page, video edits.
- `sections/12-textures.md`: 15 live backgrounds (thermal, particles, fluted glass, rugs, ASCII, marbling, CRT, velvet, pressed flowers, damaged film, water, wasp nest, iridescent, foggy glass, liquid metal).
- `sections/13-3d-film.md`: Three.js scenes, camera moves, styles (raw, cinematic, toon, clay, noir) rendered to MP4; no Blender.
- `sections/14-liquid-glass.md`: real refracting glass (Apple style) instead of CSS blur, and when it earns its place.
- `sections/references.md`: deep references and their tools (impeccable, ...); one only when needed.

## 1. The brief wins

- List what the user said: subject, audience, mood words, colours, references, dislikes. Each becomes a decision; anything named is fixed, even if it is on the Spent list.
- A one-line request ("make a pool game", "a landing page") gets the whole process; never make them ask for quality.
- A thin brief is no reason to ask: derive the rest from the subject, say the idea in one sentence before building.
- Restyling keeps the identity unless a new look was asked.

## 2. Find the idea

1. Learn the subject: what only it has (place, materials, objects, numbers, rituals, its people's words).
2. Picture the page this request gets without trying, and its obvious twist. Neither ships.
3. Three directions as far apart as possible, two lines each (idea, build, look). Build the one a design lead would fight for.
4. One idea runs everything: type, colour, structure, motion, controls. An idea that stops at the header is a template.

Test: put a competitor's name on it. If it still works, it is not specific yet.

5. Plan before code: four to six named hex colours, faces and roles, the layout as one sentence plus an ASCII wireframe (with alignment), two or three principles that make it unique.
6. Review the plan: if a similar request would land in the same place, that part is a default. Change it, say in one line what and why. Then code.

## 3. Never the same twice

Before faces and colours: `node "C:/Users/ladr0k/.claude/advanced-design/history.js" recent`; reuse no display face, palette family or layout idea from it unless asked. After shipping:
`node "C:/Users/ladr0k/.claude/advanced-design/history.js" add "<subject>" "<faces>" "<palette in words>" "<idea in a few words>"`

## 4. Spent

What every model ships. Refuse each unless the brief names it:

- Colour: near-black (#0B0B0B, #111) with one bright accent (yellow, acid green, vermilion, orange); cream paper (near #F4F1EA) with a high-contrast serif and a terracotta accent (near #D97757, Claude's own colour, a tell); purple into blue; a pale ground with one timid accent; a hue by category (blue software, green health).
- Type: Inter, Roboto, Open Sans, Lato, Poppins, Montserrat, DM Sans, Plus Jakarta Sans or system-ui as the voice; Space Grotesk, Playfair Display, Fraunces, Instrument Serif, Bebas Neue or Geist as the first answer; condensed capitals for "sporty"; monospace as a "technical" costume.
- Labels: small tracked capitals, an eyebrow over a heading, 01 / 02 / 03 on non-sequences, one coloured, italic or bold word in a heading, middle-dot strings, "WORD — fragment", a → on links and buttons, monospace data labels.
- Structure: centred heading over three equal cards; hero, features, call to action, footer; big number + small label + gradient as hero; big-number stat tiles; cards in cards; the broadsheet look (hairlines, zero radius, dense columns).
- Surface: gradient text and washes, decorative glass and blur, a coloured stripe on a card edge, one radius and one soft grey shadow on everything, emoji as icons.
- The tasteful generated look that replaced the purple one: white cards with thin grey borders and one blue accent, an icon in a tinted rounded square on every row, tracked capitals over every heading, a coloured dot beside every label, "New ✨" badges.
- Motion: fade-and-slide-up on every section, a hover transition on every card.
- Words: two clipped fragments as a headline; any line a competitor could use unchanged.

## 5. Decide

- Type: pick the class the idea calls for, set the real headline in two or three faces, choose by shape on the page, not reputation. One display + one body face (clearly different) or one family. Real scale (The Elements of Typographic Style), deliberate weights, widths, spacing. Candidates by class: `references/hallmark/fonts.md`.
- Colour: from the subject's world, not its category. OKLCH; neutrals tinted toward the main hue; light or dark from where it is used.
- Layout: content decides structure; every screen has one thing strong enough to be its reason.
- Controls and HUDs share the world: same faces and colours, sentence case, sized to use.
- Structure is information: borders, numbers, labels, dividers say something or go. Numbers only for real sequences.
- Motion: one authored moment from an already visible state, not an entrance per section. Motion that answers the person (open, expand, confirm) is always welcome. Respect reduced motion.
- Spend boldness in one place; the rest stays quiet. Before shipping, remove one accessory.

## 7. Floor

Check on the render at shipping sizes; fix everything one look shows before looking again.

- Awkward cases: long names, empty lists, narrowest screen, edges, overlaps. Go and look; the first view never shows them.
- Contrast: body 4.5:1, large 3:1. Secondary text tinted from its surface, never plain grey.
- Type: body measure 65-75 characters (never over 80; serif a little longer with more line-height), clear size and weight steps, real copy at every width, nothing clipped.
- Spacing: tight groups, generous separation, more room above a heading than below.
- States: hover, focus, disabled, loading, empty, error; visible keyboard focus.
- Browser surfaces themed: selection, caret, scrollbars, focus rings, underline offset, tabular numerals.
- Copy: the subject's words from the user's side ("notifications", not "webhook config"). Plain and specific, active voice, sentence case, no filler, one job per line.
- A control names its action ("Save changes", not "Submit") and keeps it through the flow: "Publish" -> toast "Published".
- Errors say what happened and how to fix it, no apology; an empty screen invites the next action.
- Unslop pass on every UI, new or existing, before it is shown: walk `kits/unslop` against the render. Rank what blocks a task first (a slow list, a moved or missing control, a popup mid-task, layout that jumps while loading, "Oops" errors, a missing back button), the look second. For an existing app's codebase also run the unslop-anything detector (MIT, https://github.com/erkamyaman/unslop-anything): clone it into the project's scratch folder, `node skills/unslop-anything/scripts/detect.js <src> --json`, and treat each hit as evidence to check in context, not a finding.
- Last, read the Spent list against the result once more.
