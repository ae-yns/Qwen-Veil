# Qwen Veil for Windows

Qwen Veil is a modular, privacy-focused customization suite for [Qwen Code](https://github.com/QwenLM/qwen-code) Desktop (`0.30.9`, Windows x64) designed for local OpenAI-compatible servers (such as Basalt), featuring a customized isolated Brave integration powered by [Vercel's Agent Browser](https://github.com/vercel-labs/agent-browser).

Veil installs into its own isolated working copy (`%LOCALAPPDATA%\Qwen Veil` by default) with a separate profile, workspace, and conversations folder — leaving your upstream Qwen Code Desktop installation untouched.

## What's included

- **Temporary Chat (`temp`):** Ephemeral chats with no history or memory writes, `Unpersonalized` / `Personalized` toggle, No-tools attachment extraction (`pypdf`, `openpyxl`, `defusedxml`), and optional one-click save to Normal Chat.
- **Strict `anyOf` Tool Proxy (`Strict: ON` default):** Loopback OpenAI-compatible proxy (`chat/strict_proxy.py` on `127.0.0.1:18083` → local server on `127.0.0.1:18082`) with dual-rendered parameter descriptions, mutually exclusive `skill` routing, up to 4 parallel file calls, and live mid-run **Strict: ON / OFF** switching. Measured at **`194/209 (92.8%)`** across the isolated tool-calling matrix (`100%` on skill routing and file ops) on **Qwen4-35B-A3B (`Q4_K_XL`)**. See [BENCHMARKS.md](BENCHMARKS.md).
- **12 Tuned Skills (`skills/`):** 11 offline local workflows for documents, OCR, LaTeX, data, math, charts, and ML, plus 1 isolated web-browsing skill (`agent-browser`).
- **Isolated Brave Browser (`browser`):** Dedicated `BraveProfile` separate from your daily browser, per-action permission controls (`Ask to download`, `Auto-save OFF`), and a code-level `VEIL_BROWSER_AGENT=1` guard preventing the model from changing browser permissions or launching raw CDP.
- **Native Permission & Completion Alerts (`alerts`):** Windows notification helper and generated chime tone with live `[A]` toggle and `[T]` preview.
- **Offline-Locked UI & Atomic Staging Installer:** Launches the chat UI in a loopback-only Brave window (`Window-UI\`, fallback to offline-locked Edge) with sync, telemetry, crash reporting, and non-loopback DNS/HTTP blocked by default. Every install and `--update` verifies all 4,231 stock files, patches, and syntax checks inside a disposable temporary staging folder before swapping in atomically.

## Included skills (12)

The 11 `local-*` skills are portable, offline-first `SKILL.md` workflows designed for local Python/CLI toolchains (no private helper binaries or fonts are bundled — install the underlying libraries in your working environment as needed). `agent-browser` is installed with the `browser` component.

| Skill | Component | What it covers |
|---|---|---|
| `agent-browser` | `browser` | Live web search, opening HTTPS URLs, inspecting links/tabs, filling forms, visual checks, and guarded downloads in isolated Brave |
| `local-pdf` | `local-pdf` | Extract selectable text/tables/links, create, merge, split, rotate, reorder, and verify digital `.pdf` files (`pypdf`, ReportLab) |
| `local-ocr` | `local-ocr` | Transcribe text from images, photos, screenshots, handwriting, and scanned/image-only PDFs offline (Tesseract) |
| `local-docx` | `local-docx` | Create, read, edit, reformat, extract footnotes/comments, and verify Word `.docx` files (`python-docx`) |
| `local-pptx` | `local-pptx` | Create, edit, reorder slides, fix layout/overflow, update charts/tables/notes, and verify PowerPoint `.pptx` decks (`python-pptx`) |
| `local-spreadsheets` | `local-spreadsheets` | Create, inspect, edit, format, recalculate, fix formulas, add charts, and convert CSV to Excel `.xlsx` (`openpyxl`) |
| `local-svg` | `local-svg` | Create, draw, inspect, edit by ID/`viewBox`, optimize, and rasterize `.svg` vector artwork, logos, icons, and diagrams (`defusedxml`) |
| `local-latex` | `local-latex` | Write, convert, debug, and compile LaTeX `.tex` articles, equations, BibTeX citations, and Beamer slides to PDF (local TeX) |
| `local-data-analysis` | `local-data-analysis` | Tabular analysis on CSV/Parquet datasets: summaries, grouping, missing values, correlations, quartiles, and regressions (`pandas`, NumPy, SciPy, statsmodels) |
| `local-visualization` | `local-visualization` | Offline data charts and plots (bar, boxplot, violin, scatter, line, heatmap, distributions) exported as PNG or SVG (`matplotlib`, seaborn) |
| `local-mathematics` | `local-mathematics` | Symbolic and numerical math: equations, linear systems, eigenvalues, roots, calculus, ODEs, transforms, and optimization (`SymPy`, NumPy, SciPy) |
| `local-machine-learning` | `local-machine-learning` | Train, tune, cross-validate, and evaluate tabular ML models (classification, regression, clustering, out-of-sample scoring with `scikit-learn`) |

For full component details and maintenance notes, see [INTEGRATION.md](INTEGRATION.md).

## Requirements

- **OS:** Windows x64 (regular user account — no admin rights needed)
- **Runtime:** Clean **Qwen Code Desktop `0.30.9`** runtime (`%LOCALAPPDATA%\Qwen Code Desktop\runtime\qwen-code`) or the `Qwen-Code-Desktop_0.30.9_x64-setup.exe` NSIS installer (Veil extracts `runtime\qwen-code\*` via 7-Zip without executing the installer)
- **Python:** Python 3.13 with `Tk` and `venv`
- **Browser:** Brave (preferred offline-locked UI host, required for `browser`; UI falls back to offline-locked Microsoft Edge if Brave is absent)
- **Local LLM server:** OpenAI-compatible local server (e.g., Basalt) on `127.0.0.1:18082` (vision-capable model recommended)

No model weights or upstream Qwen binaries are bundled. Python and npm packages are downloaded as needed during setup.

## Install

1. Clone this repository or extract the source ZIP into a folder separate from Qwen.
2. Double-click **Install-Veil.cmd** (or **Update-Veil.cmd** to inspect a runtime or safely update an existing Veil install).
3. Choose a preset (or pick custom component numbers separated by commas) and enter the exact model ID served by your local Basalt endpoint.
4. Start your local server on port `18082`, then open **`%LOCALAPPDATA%\Qwen Veil\Start Qwen Veil.cmd`**.
   - Keep the console window open: **`O`** reopens the UI window, **`S`** toggles strict `anyOf` tool mode (when `temp` or `browser` is installed), **`T`** previews alerts / **`A`** toggles alerts (when `alerts` is installed), and **`Q`** stops Veil cleanly.

| Choice | Preset | What it installs |
|---|---|---|
| `1` | `full` | Temporary Chat, Brave (`agent-browser`), all 11 local skills, strict proxy, and alerts |
| `2` | `temporary` | Temporary Chat, attachment readers, and strict proxy |
| `3` | `skills` | All 11 local skills, `agent-browser` with Brave controls, and strict proxy |
| `4` | `local` | All 11 offline local skills without browser integration |
| `5` | *(custom)* | Any combination of the 14 components (`temp`, `browser`, `alerts`, and each `local-*` skill) |

### Command line

Run from the repository folder (replace `example-model` with your local model ID):

```powershell
.\Install-Veil.cmd --preset full --model example-model
.\Install-Veil.cmd --preset temporary --model example-model
.\Install-Veil.cmd --components temp,local-pdf,alerts --model example-model --dest "D:\Veil Test"
.\Update-Veil.cmd --mode update --installer "C:\Path\To\Qwen-Code-Desktop_0.30.9_x64-setup.exe"
.\Rewind-Veil.cmd --dest "D:\Veil Test"
```

Useful flags:
- `--runtime <dir-or-exe>` / `--installer <exe>`: read a clean runtime folder or extract `runtime\qwen-code\*` from an NSIS `.exe` via 7-Zip without running it.
- `--ui-browser {auto,brave,edge}`: pick the UI host browser (`auto` prefers Brave, falls back to Edge; stored in `ui.json`).
- `--no-offline-ui-lock`: opt out of loopback-only network/DNS blocking on the UI window (`agent-browser` browsing is never affected by the UI lock).

**Disposable staging & atomic updates:** Every install and `--update` stages, verifies all 4,231 SHA-256 hashes, applies patches, syntax-checks JS/Python, and validates feature invariants inside a temporary folder on the same volume first. If any check fails, staging is discarded and your existing install is untouched. On `--update`, your previous folder moves to a timestamped `.backup-*` directory while carrying forward `Conversations`, `Workspace`, `Window`/`Window-UI`, `ui.json`, `STRICT_TOOLS`, `Notifications.enabled`, and your configured model ID.

### Optional Windows Firewall helper (opt-in, Admin)

Standalone `Veil.py` runs without admin rights and locks its Brave/Edge UI window to loopback by default. If you also run native `qwen-code-desktop.exe` (WebView2) and want OS-level outbound blocking strictly on that executable (never touching `msedgewebview2.exe`, other apps, or Brave `agent-browser`), run **`optional\Block-Qwen-Desktop-Firewall.cmd`** (`add`, `remove`, or `status`) — and **`optional\Rewind-Qwen-Desktop-Firewall.cmd`** removes the rule anytime.

## Strict tool mode (`anyOf`, default ON)

When `temp` or `browser` is installed, Veil runs `chat/strict_proxy.py` on `127.0.0.1:18083` (forwarding to `127.0.0.1:18082`) with **`Strict: ON` by default**:
- Dynamically converts incoming OpenAI `tools` (including any custom skills or MCP tools you add) into constrained `anyOf` JSON schemas with dual-rendered parameter descriptions.
- Splits `skill` into mutually exclusive modes (`query_skills`, `load_skill`, gated `run_skill_args`), batches up to 4 independent file reads/writes, caps `skill` and shell calls at 1 per turn, and streams plain chat unconstrained on `{"calls": []}`.
- Click **Strict: ON / OFF** in the chat bar or press **`S`** in the console anytime — even mid-run (takes effect on the next model call for both Normal Chat and Temporary Chat). State is saved in `Profile\Qwen4-Local\STRICT_TOOLS`.
- When **OFF**, requests pass straight through to port `18082` untouched.

## Rewind or change selections

Close temporary chats, the dedicated Brave window, and the Veil window (`Window-UI` or `Window`), then press **`Q`** in the console. Double-click **`Rewind-Veil.cmd`** (or pass `--dest` if you used a custom folder). Rewind renames only the marked Veil folder with a timestamp and never deletes conversations, external downloads, or package caches. To restore an archived setup, move it back to its original path while that path is free. Keep only one Veil instance running at a time (uses port `4187` and a fixed browser approval pipe).

## Repository layout

- `setup_veil.py`, `Install-Veil.cmd`, `Update-Veil.cmd`, `Rewind-Veil.cmd`, `check_runtime.py` — disposable-staging installer, atomic updater, runtime checker, and rewind scripts
- `Veil.py` — isolated Veil server, strict-proxy supervisor, and offline-locked Brave/Edge UI launcher
- `patches/` — 7 feature-tagged patch specs pinned to Qwen Code Desktop `0.30.9`
- `chat/` — Temporary Chat client/server fragments, attachment extractor, and `strict_proxy.py`
- `browser/` — isolated Brave wrapper (`agent-browser`), download/approval pipe, and DuckDuckGo helper
- `skills/` — 12 tuned `SKILL.md` skill definitions (`agent-browser` + 11 `local-*` skills)
- `alerts/` — Windows notification hook helper and audio tone generator
- `optional/` — opt-in Admin Windows Firewall rule + rewind scripts for native `qwen-code-desktop.exe`
- `tests/` — menu/component installer checks (`components.py`) and browser download/approval tests (`downloads.py`)

## Documentation & License

- [BENCHMARKS.md](BENCHMARKS.md) — 209-case tool-calling matrix, live smoke suite, real-world skill tests, and known limits
- [INTEGRATION.md](INTEGRATION.md) — component architecture and upstream version-porting guide
- [PRIVACY.md](PRIVACY.md) — privacy boundaries, verification commands, and test scope
- [THIRD_PARTY.md](THIRD_PARTY.md) — upstream credits, licenses, and notices

Qwen Veil's original contributions are licensed under the [Apache License, Version 2.0](LICENSE). See [THIRD_PARTY.md](THIRD_PARTY.md) for upstream terms and attribution.
