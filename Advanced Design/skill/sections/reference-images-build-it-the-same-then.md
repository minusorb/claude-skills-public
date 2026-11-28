## Reference images: build it the same, then prove it

A picture of a page, an app screen or a design to copy ("make it like this", "the same as this") is a target, not inspiration. Build it, then compare and fix in a loop until it matches; never hand over the first build, and never answer "make it the same" with the same page again.

1. Measure the picture first: its width, the grid and margins, every text size and weight, colours (sample them), radii, shadows, images and icons. Write them down; guessed values are where copies drift.
2. Build at the picture's width with those values. Real text, the same images where the user owns them, placeholders of the same size and colour where not.
3. `python "C:/Users/ladr0k/.claude/skills/advanced-design/scripts/refsite.py" REF.png page.html OUT [--width 1440] [--grid 6x10] [--full]` screenshots the page at the picture's size in Chrome and scores it (0-100): colour, edges (layout, text) and structure per cell, writes side.png, diff.png (heat map), tiles.png (worst cells side by side) and report.md.
4. Look at every listed cell, fix what differs (position, size, weight, colour, spacing, a missing element), run again. Stop only when the score stops rising above 90 and no cell stands out; then check the phone width too. Report the score before and after.
