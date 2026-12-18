---
name: motion-vocabulary
description: Choose and implement named UI transitions, scroll effects and 3D illusions in React or CSS. Use for motion design, accessible microinteractions and reduced-motion adaptations.
---

# Motion vocabulary

Start with the task the visitor is trying to complete. Pick one effect for that change. Keep the final value in the document and animate decoration inside a reserved box. Never delay a real action until an animation ends.

Open [React examples](assets/effects.jsx) by export name and pair them with [styles](assets/effects.css). Wrap the first ten in .mv and toggle its .on class and the active prop together. The last five take progress from 0 to 1. See [the gallery](assets/main.jsx) for replay, gestures and scroll mapping.

| Effect | Use when | Reduced motion | Export |
|---|---|---|---|
| Dark-mode wipe | Show where a theme change started | Switch palette instantly | ThemeWipe |
| Number odometer | A measured total changes | Show final digits | Odometer |
| Text decode | Introduce a short display title | Keep readable title | Decode |
| Drag lift | Preview an item leaving a list | Highlight selected row | Lift |
| Avatar fan-out | Reveal collaborators | Show a static row | Fan |
| Toast stack | Inspect older notifications | Toggle directly to a list | Toasts |
| Swipe actions | Reveal a secondary row command | Show command immediately via button | Swipe |
| Checkmark draw | Confirm a completed action | Show full tick | Check |
| Carousel depth | Distinguish the selected slide | Outline selection, skip blur | Depth |
| Delete collapse | Preview removal with undo | Replace row immediately | Collapse |
| Exploded view | Explain assembly order | Separate layers once | Exploded |
| Liquid distortion | Give a decorative mark a fluid surface | Show undistorted mark | Liquid |
| Particle portrait | Assemble a face from points | Show assembled face | Portrait |
| Spiral gallery | Browse a small spatial collection | Show stationary arrangement | Spiral |
| ASCII art | Translate shading into characters | Show completed character art | Ascii |

In assets run `npm ci`, `npm run dev` for the gallery or `npm run build` for a local preview bundle. Run `npx playwright install chromium` if needed, then `npm test`. Keep this private until founder approval.

When adapting, replace sample content with real data. Give every gesture a keyboard control. Use a live motion preference, keep focus outside disappearing layers, and verify both motion settings on a phone and desktop. Scroll progress must never capture the page's scroll.
