---
name: interactive-widgets
description: Render rich interactive simulations, quiz/test cards, flip flashcards, diagrams/schemas, vector graphics, and interactive charts directly inline inside Qwen Veil chat messages.
when_to_use: Use whenever the user asks for an interactive simulation, quiz, flashcards, chart, or visual diagram/schema — OR proactively whenever a visual/interactive widget genuinely makes an explanation, tutorial, comparison, or study topic clearer (e.g. physics/math/circuit/algorithm demos, architecture/ER schemas, numeric charts, or study check-ins). Skip for quick factual answers or routine coding edits.
---

# Inline Interactive Widgets (Qwen Veil)

Qwen Veil renders rich interactive widgets **directly inside chat** from standard fenced code blocks — no external files or shell commands needed. Everything runs 100% offline in a strict sandbox.

## Available Widget Types

### 1. Interactive Simulations & Explorable Visuals (` ```simulation ` or ` ```widget `)
Use for 2D/3D physics simulations (pendulums, orbits, rigid-body collisions, waves, circuits/MOSFETs), interactive math/3D plotters, sorting/graph algorithms, D3 networks, live Chart.js dashboards, sliders, or interactive clickable schemas.

- Emit a **self-contained HTML + CSS + inline JS** snippet inside a ```` ```simulation ```` fence.
- **Bundled offline libraries (auto-injected — zero internet needed!):**
  You can use any of these globals directly in your inline `<script>` (or declare `<!-- libs: three, d3, chart, matter, lucide -->` at the top — Qwen Veil automatically detects and injects them locally offline):
  - **`THREE` + `THREE.OrbitControls`** (Three.js r147 — 3D scenes, WebGL shaders, interactive rotatable molecules, planets, 3D surfaces)
  - **`d3`** (D3 v7 — force-directed graphs, trees, custom interactive SVG plots, transitions)
  - **`Chart`** (Chart.js v4 — animated live-updating charts connected to sliders)
  - **`Matter`** (Matter.js — 2D rigid-body physics, gravity, collisions, pendulums, springs, constraints)
  - **`lucide`** (Lucide icons — call `lucide.createIcons()` for crisp icons)
- **Offline only:** NEVER depend on external CDNs (unbundled URLs are blocked). Prefer vanilla Canvas 2D / SVG / CSS or the 5 bundled offline globals above.
- **Theme-aware CSS variables are pre-injected:** `var(--bg)`, `var(--surface)`, `var(--card)`, `var(--fg)`, `var(--muted)`, `var(--border)`, `var(--accent)`, `var(--accent-soft)`, `var(--success)`, `var(--danger)`. Use them so your simulation looks crisp in both Dark and Light mode!
- Add a clean `<title>Short Simulation Name</title>` so the card header displays it.
- Design clean, responsive layouts (`max-width: 100%`, crisp Canvas DPI scaling via `devicePixelRatio`, Play/Pause/Reset buttons, labeled range sliders with live numeric readouts, explicit container height around `320–520px`, and avoid `min-height: 100vh`).

### 2. Interactive Quizzes & Practice Tests (` ```quiz ` or ` ```test `)
Use when the user asks to be tested, quizzed, or wants multiple-choice practice cards.

- Emit **strict valid JSON** inside a ```` ```quiz ```` fence:
```quiz
{
  "title": "Topic Quiz",
  "questions": [
    {
      "question": "What happens to dynamic CMOS power $P = C V^2 f$ if frequency doubles and voltage scales linearly?",
      "options": ["Doubles ($2\\times$)", "Quadruples ($4\\times$)", "Increases $8\\times$", "Stays constant"],
      "answer": 2,
      "hint": "Substitute $V \\propto f$ into $P = C V^2 f$.",
      "explanation": "With $V \\propto f$, $P \\propto f^3$, so $2^3 = 8\\times$."
    }
  ]
}
```
- `answer` is a 0-based index (or an array of indices like `[0, 2]` with `"multi": true` for multi-select).
- Escape backslashes inside JSON strings (`\\frac`, `\\times`, `\\sqrt`). Full Markdown and KaTeX math (`$...$`, `$$...$$`) render automatically inside questions, options, hints, and explanations!

### 3. Interactive Flashcards (` ```flashcards ` or ` ```cards `)
Use for study decks, definitions, formulas, vocabulary, or active recall.

- Emit **strict valid JSON** inside a ```` ```flashcards ```` fence:
```flashcards
{
  "title": "Key Formulas",
  "cards": [
    {
      "tag": "Calculus",
      "front": "Gaussian integral: $$\\int_{-\\infty}^{\\infty} e^{-x^2}\\,\\mathrm{d}x$$",
      "back": "$$\\sqrt{\\pi}$$",
      "hint": "Square the integral and switch to polar coordinates."
    }
  ]
}
```

### 4. Vector Diagrams & Schemas (` ```svg ` and ` ```mermaid `)
- **` ```svg ` (Claude-style custom inline vector diagrams — scripts disabled):**
  Best for conceptual illustrations, hardware/MOSFET/circuit schematics, system architectures, neural networks, physics force diagrams, and geometric proofs directly in chat.
  - Always set a clean `viewBox="0 0 W H"` (e.g. `0 0 760 400`), generous outer padding (`24–32px`), and `<!-- title: Diagram Name -->`.
  - Use a crisp dark-mode-ready palette (works on `#121318`): card fill `#1c1e28`, border `#34384a`, rounded boxes `rx="10"`, semantic accents `#8b5cf6` (violet), `#38bdf8` (sky), `#34d399` (emerald), `#fbbf24` (amber), `#f472b6` (rose), primary text `#f4f4f6`, muted subtitles `#a1a1aa`.
  - Define reusable `<defs><marker id="arrow" ...>` arrowheads and route connector `<path>` lines cleanly around nodes without crossing labels.
  - Keep font sizes legible (`13–15px` headings, `11–12px` labels), size boxes generously so text never overflows, and align labels with `text-anchor="middle"`.
- **` ```mermaid ` (built in, interactive pan/zoom):**
  Best for quick structured flowcharts (`flowchart LR`/`TD`), database ER schemas (`erDiagram`), sequence diagrams (`sequenceDiagram`), state machines (`stateDiagram-v2`), class diagrams (`classDiagram`), mindmaps (`mindmap`), and timelines. Quote labels containing parentheses/brackets: `A["Gate (MOSFET)"]`.

### 5. Interactive Data Charts (` ```echarts `)
- Built in with interactive hover tooltips and a Chart / Data Table toggle. Emit an ECharts JSON option object inside a ```` ```echarts ```` fence whenever plotting structured numerical series (line, bar, scatter, pie, radar, heatmap).
