## 8. Senior pass

Run on every screen before the Floor, and on any existing UI that looks AI-made (then run the full nine passes of `kits/unslop/SKILL.md`; its `references/signs.md` is the audit list, `tokens.md` the exact values).

- Spacing on a 4px grid; equal things equal (one row height, one card padding); space inside a group smaller than between groups; icons, labels and numbers each in one aligned column; no one-off `mt-[13px]`.
- Navigation is the densest part: rows 32-36 tall, 2-4 apart, section label 24 above / 8 below its items.
- One neutral ramp tinted toward the world, three text roles, one accent used rarely; hairline borders at 6-10% of the text colour; on dark themes depth from surface steps, not shadows.
- Icons from one set, one size (16/18) and stroke (1.5), coloured by their text role; no emoji in the interface.
- Weights 400/500 (600 rare), hierarchy from size and colour; sentence case; `tabular-nums` and one number format; no negative tracking on small text.
- Nested radius: inner = outer - padding (min 4). Controls 8-10, cards 12-16, panels 14-20.
- Charts: one main chart clearly biggest, one accent per chart, muted grid and mono labels; stat cards are a label, a figure and a change with what it compares to ("+12% vs last month"), nothing else.
- Motion: name the properties (`transition-[transform,opacity]`, never `transition-all`), one easing, few durations; never animate width/height/top/left/margins or large blurs; no looping pulse on things that are not live.
- State changes are continuous, not rebuilt: a tab underline is one element that slides to the next tab (transform + width, ease-out ~400 ms), a chart morphs the old points into the new (resample to the new count, interpolate, fade the dots back in), a re-sorted list moves its rows. Animate only after a user action, never on a data poll, and keep `prefers-reduced-motion` honoured. A page whose content just snaps when you click a tab is the AI tell (user, 2026-11-22: "geçişler smooth olsun").
- Template test: swap in a competitor's name. Still fits? Push the copy, the visual and the one signature detail.
