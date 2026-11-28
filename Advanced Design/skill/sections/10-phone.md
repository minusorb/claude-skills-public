## 10. Phone

Phone is its own composition, then checked in the browser pane at 390 and 360 wide, portrait and landscape:
- No horizontal scroll at any width (check `document.documentElement.scrollWidth <= innerWidth`); no text overflowing its box; long words wrap.
- Tap targets 44x44 px minimum, 8 px apart; primary actions in thumb reach (lower half); `tel:` and `mailto:` links clickable.
- Forms: right `type` / `inputmode` / `autocomplete`, labels visible, 16 px inputs (no iOS zoom), errors next to the field.
- No pop-up covering the screen; sticky bars short; `100dvh` not `100vh`; safe-area insets.
- Nothing jumps while loading: width/height on images and embeds, font fallback metrics, skeletons sized like the content. Images responsive (`srcset`, AVIF/WebP, lazy below the fold); test on throttled "Slow 4G".
