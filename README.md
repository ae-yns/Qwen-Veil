# Qwen Veil for Windows

Qwen Veil is a modular, privacy-focused customization suite for [Qwen Code](https://github.com/QwenLM/qwen-code) Desktop (`0.30.9+`, Windows x64 — pinned `0.30.9` plus verified dynamic patching on `0.31.1`, `0.33.1`, and `0.35.0`) built for local OpenAI-compatible inference engines (**Basalt**, **Basalt-Ada**, **Strata**, **LM Studio**, **llama.cpp**, **Ollama**, **vLLM**, or any custom OpenAI-compatible URL), featuring a customized isolated Brave integration powered by [Vercel's Agent Browser](https://github.com/vercel-labs/agent-browser).

Veil installs into its own isolated working copy (`%LOCALAPPDATA%\Qwen Veil` by default) with a separate profile, workspace, and conversations folder, leaving your upstream Qwen Code Desktop installation untouched.

| Normal Chat (`Brave: Ask`, `Auto-save OFF`, `Strict: ON`) | Temporary Chat (`Unpersonalized`, `No history or memory writes`) |
|---|---|
| ![Qwen Veil Normal Chat](docs/screenshots/normal-chat.png) | ![Qwen Veil Temporary Chat](docs/screenshots/temporary-chat.png) |

## What's included

- **All-in-One Setup Wizard (`Qwen-Veil-Setup.cmd`):** Single native Windows GUI installer (with full CLI mode) that checks **WebView2**, **Brave**, and **7-Zip** upfront (with 1-click `winget` install buttons), auto-detects running local model servers, lets you configure a default model plus multiple additional models (with `/v1/models` auto-sync), downloads and SHA-256-verifies either the pinned **Qwen Code Desktop `0.30.9`** release or the **latest Desktop release** directly from `QwenLM/qwen-code` GitHub Releases (never executing the `.exe`), dynamically calculates patch offsets with fail-closed staging self-testing for newer compatible versions, stages and validates every file atomically, and creates a Desktop shortcut.
- **Multi-Engine & Multi-Model Support (`engine.json`):** Works out of the box with **Basalt (`:8080`)**, **Basalt-Ada (`:18082`)**, **Strata (`:8080`)**, **LM Studio (`:1234`)**, **llama.cpp / llama-server (`:8080`)**, **Ollama (`:11434`)**, **vLLM (`:8000`)**, or any custom local/LAN OpenAI-compatible endpoint. Add multiple models during setup or anytime via `[M] Models` in the Veil console, and optionally auto-sync newly loaded models from `/v1/models` on startup and in Temporary Chat.
- **Temporary Chat (`temp`):** Runs Qwen Code Desktop's **exact native Normal Chat UI and ACP engine** inside an isolated disposable sub-daemon (`%TEMP%` volatile home with zero history or memory writes), giving Temporary Chat full parity with Normal Chat (tool call cards, diffs, thinking blocks, context window ring & token breakdown, native permission cards, `AskUserQuestion`, `@` mentions, `/` slash commands, attachments, right panel, and live model/reasoning-effort switching) under a single-row Temporary Chat header bar with `Unpersonalized` / `Personalized` read-only memory mirror, `Temp folder` / workspace switcher, `All tools` / `No tools` / skills selector, one-click full-fidelity **Save to normal chat**, `Clear`, and `End & clear` process-tree cleanup. Unified `acpAgent` permission rules keep `default`, `auto-edit`, `auto`, `yolo`, and `plan` behavior consistent across both Normal Chat and Temporary Chat while enforcing all Temporary Chat privacy exclusions.
- **Strict `anyOf` Tool Proxy (`strict`, `Strict: ON` default):** Standalone loopback OpenAI-compatible proxy (`chat/strict_proxy.py` on `127.0.0.1:18083` -> your configured engine) that works **with or without Brave / `agent-browser`**. Preserves full native tool and parameter documentation (including Windows shell quoting rules and `ask_user_question`), splits `skill` routing cleanly (and excludes already-loaded skills from subsequent `anyOf` turns), batches up to 4 parallel read/search/write calls, keeps prompts KV-cache-stable (~99.6% Step-2 KV reuse on Basalt-Ada/llama.cpp), cancels upstream generation immediately on Stop/disconnect, guards post-thinking replies against reasoning echoes or empty stops, and supports live mid-run **Strict: ON / OFF** switching. Measured at **`194/209 (92.8%)`** across the isolated tool-calling matrix (`100%` on skill routing and file ops) and **`4/4`** unseen multi-turn real-work workflows on **Qwen4-35B-A3B (`Q4_K_XL`)**. See [BENCHMARKS.md](BENCHMARKS.md).
- **Offline Interactive Widgets & Publication-Style LaTeX Math (`client.inc.js` + `chat/veil-libs/`):** Normalizes `\[...\]`, `\(...\)`, single-line `$$...$$`, and bare `\begin{aligned}`/`\begin{equation}` environments into centered KaTeX display/inline math (preserving code blocks and currency), forwards trusted `http:`/`https:`/`mailto:` links from Temporary Chat to the OS browser while keeping the offline lock intact, and renders inline fenced widgets 100% offline under `default-src 'none'` CSP: ```` ```simulation ```` (with auto-injected offline **Three.js + OrbitControls**, **D3**, **Chart.js**, **Matter.js**, and **Lucide**, off-screen/hidden-tab auto-pause + manual Pause/Resume, resize-loop guard, and inline error banner), ```` ```quiz ```` (with single-backslash LaTeX-in-JSON auto-repair, hints, and scoring), ```` ```flashcards ````, and script-disabled ```` ```svg ```` vector diagrams (missing `viewBox` auto-synthesis, zoom, backdrop toggle, and Save `.svg`). All 5 offline libraries are bundled in `chat/veil-libs/` and installed automatically whenever the optional `interactive-widgets` skill is selected (no internet needed during setup).
- **13 Tuned Optional Skills (`skills/`):** 11 offline `local-*` workflows for documents, OCR, LaTeX, data, math, charts, and ML, 1 optional `interactive-widgets` skill (with 5 bundled offline JS libraries), plus 1 isolated web-browsing skill (`agent-browser`). Every skill is individually toggleable in Setup.
- **Isolated Brave Browser (`browser`):** Dedicated `BraveProfile` separate from your daily browser, per-action permission controls (`Ask to download`, `Auto-save OFF`), and a code-level `VEIL_BROWSER_AGENT=1` guard preventing the model from changing browser permissions or launching raw CDP.
  Open Brave’s Downloads page with **Ctrl+J** to watch native downloads during the session. With Auto-save off, approved web downloads open Brave’s Save As dialog. Veil removes the disposable browser profile on close and keeps the files you saved outside it. Downloads generated inside the page can use the separate Veil Save As dialog in approval mode. Check those transfers with `download-status`.
- **Native Permission & Completion Alerts (`alerts`):** Windows notification helper and generated chime tone with live `[A]` toggle and `[T]` preview, using `windowsHide` hook patching (both `0.30.9` and split-chunk `0.31.1+`) so Windows hooks never flash CMD/Terminal windows (including on Python 3.13.0 venvs).
- **Native WebView2 Desktop Window & Offline Lock (default):** Launches the isolated `qwen-code-desktop.exe` (SHA-256 verified from the official `0.30.9` release, never running the installer) inside its own `Window-WV2\` WebView2 profile with no lingering console window, auto-closing `strict_proxy.py` when the window exits, and blocking non-loopback UI traffic by default (`--proxy-server=http://127.0.0.1:1`, `--disable-quic`). Brave/Edge `--app` mode remains selectable in Setup and as an automatic fallback.

## Included skills (13)

All 12 offline skills (`interactive-widgets` + the 11 `local-*` skills) are optional, individually selectable components in the Setup wizard and CLI (included by default in the `full`, `skills`, and `local` presets, and omitted from `temporary`). When `interactive-widgets` is selected, Setup installs both `skills/interactive-widgets/SKILL.md` and the 5 bundled offline JS libraries (`three.min.js`, `d3.min.js`, `chart.min.js`, `matter.min.js`, `lucide.min.js`) into `App\qwen-code\lib\web-shell\assets\veil-libs\` automatically. The 11 `local-*` skills are portable, offline-first `SKILL.md` workflows designed for local Python/CLI toolchains (no private helper binaries or fonts are bundled; install the underlying libraries in your working environment as needed). `agent-browser` is installed with the `browser` component.

| Skill | Component | What it covers |
|---|---|---|
| `interactive-widgets` | `interactive-widgets` | Optional inline offline `simulation` (bundles & installs Three.js + OrbitControls, D3, Chart.js, Matter.js, Lucide), `quiz`, `flashcards`, `svg`, `mermaid`, and `echarts` widgets directly inside chat |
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

## Tested Qwen Code Desktop versions

| Qwen Code Desktop | Patch Mode | Status | Details |
|---|---|---|---|
| **`0.35.0`** (`908bb6258c10`) | Dynamic (`patch_engine.py`) | **Verified** | `37 edits / 11 files` (full identifier-minified backend chunks via `keepNames` export/import resolution + isolated lexical server binding wrapper + updated sidebar New Session component anchor); verified with live staging self-test, unified permission/memory/refusal/alert Node tests, live Unpersonalized/Personalized Temporary Chat + `Save to normal chat`, live `--update` carry-forward, and headless Edge E2E |
| **`0.33.1`** (`ea451e9a4d78`) | Dynamic (`patch_engine.py`) | **Verified** | `37 edits / 11 files` (split hook chunks + updated toolbar/session anchors); verified with live staging self-test, headless Edge E2E (Normal Chat, Temporary Chat, LaTeX math, offline widgets + off-screen auto-pause, external links), and live Desktop upgrade |
| **`0.31.1`** (`c14970955123`) | Dynamic (`patch_engine.py`) | **Verified** | `37 edits / 11 files` (split hook launcher/supervisor chunks); verified against clean official installer via `patch_engine` + staging/smoke tests |
| **`0.30.9`** (`07cb75e1f5f8`) | Pinned baseline (`patches/*.json`) | **Verified** | `37 edits / 10 files`, SHA-256-verified official installer & manifest; pinned `patches/*.json` synced to include offline interactive widgets, LaTeX math, unified `acpAgent` permissions, and deduplicated alerts |
| **`0.29.10`** (`86ea6cbe6eae`) and older | — | **Not supported** | Predates the `0.30.9` web-shell UI and ACP architecture; fails closed cleanly during preflight (`7` anchor errors) without modifying any files |
| **Newer (`> 0.35.0`)** | Dynamic (`--download-latest`) | **Auto-patch / fail-closed** | Dynamically resolves minified & unminified chunk offsets, exports, and bindings and runs a live headless staging server self-test before promoting; aborts cleanly if any upstream anchor changed |

## Requirements

- **OS:** Windows x64 (regular user account, no admin rights needed)
- **Python:** Python `3.11+` (`3.13` recommended) with `Tk` and `venv`
- **UI Window:** **Microsoft Edge WebView2 Runtime** (pre-installed on Windows 11 and most Windows 10 PCs) for the default Native Desktop window. **Brave** is required only if you enable Isolated Brave (`agent-browser`) or choose the Brave Browser App UI mode (the Setup wizard checks both upfront and offers 1-click `winget install Brave.Brave`).
- **7-Zip (`7z.exe`):** Required only when extracting `Qwen-Code-Desktop_0.30.9_x64-setup.exe` safely without running it (Setup wizard checks and offers 1-click `winget install 7zip.7zip`)
- **Model server:** Any OpenAI-compatible local server (**Basalt**, **Basalt-Ada**, **Strata**, **LM Studio**, **llama.cpp**, **Ollama**, **vLLM**, or custom URL; vision-capable model recommended)

No model weights or upstream Qwen binaries are bundled in this repository. During setup, Veil can use an existing clean Qwen Code Desktop runtime (`0.30.9` verified pinned, or any newer compatible Desktop release via dynamic offset calculation + live staging self-test) or download directly from `QwenLM/qwen-code` with SHA-256 verification.

## Install

1. Clone this repository or extract the source ZIP into a folder separate from Qwen.
2. Double-click **`Qwen-Veil-Setup.cmd`** to open the native Windows Setup wizard:
   - Check the **Environment Checks** bar (install **Brave** / **7-Zip** in one click if missing).
   - Pick your **Qwen Code Desktop runtime source** (existing clean install, 1-click GitHub download of pinned `0.30.9` or latest Desktop release, or browse a local `.exe`/folder).
   - Select your **Inference Engine** (or click **Auto-Detect Running**), fetch models from `/v1/models`, and choose your default model plus any additional models to include in the model switcher.
   - Check which features and local skills to include (or pick a quick preset: **Full Veil**, **Temporary Chat**, **All Skills**, **Local Only**). **Strict Tools Proxy (`strict`)** is independent and works even if you skip Isolated Brave / `agent-browser`.
   - Click **Install Qwen Veil** (or **Update Qwen Veil** if already installed).
3. Start your local model server, then launch **Qwen Veil** from your Desktop shortcut (or `%LOCALAPPDATA%\Qwen Veil\Start Qwen Veil.cmd`).
   - In the default **Native Desktop (WebView2)** mode, Qwen Veil opens directly as a native desktop app with no console window to keep open, and automatically closes `strict_proxy.py` when you exit the window. Run `Start Qwen Veil.cmd --models` anytime to manage models from the terminal, or `Start Qwen Veil.cmd --console` for the interactive console.
   - In **Browser App (Brave / Edge)** mode, keep the console window open: **`O`** reopens the UI window, **`M`** manages/syncs configured models, **`S`** toggles strict `anyOf` tool mode (when `strict` is installed), **`T`** previews alerts / **`A`** toggles alerts (when `alerts` is installed), and **`Q`** (or closing the window) stops Veil and its background daemons cleanly.

<p align="center">
  <img src="docs/screenshots/setup-wizard.png" alt="Qwen Veil Setup Wizard" width="760">
</p>

| Preset | What it installs |
|---|---|
| `full` | Temporary Chat, Isolated Brave (`agent-browser`), all 12 optional offline skills (`interactive-widgets` + 11 `local-*` skills, plus the 5 bundled offline JS libraries), Strict Tools Proxy, and alerts |
| `temporary` | Temporary Chat, attachment readers, and Strict Tools Proxy (no Brave or optional skills required) |
| `skills` | All 12 optional offline skills (`interactive-widgets` + 11 `local-*`), `agent-browser` with Brave controls, and Strict Tools Proxy |
| `local` | All 12 optional offline skills (`interactive-widgets` + 11 `local-*`) and Strict Tools Proxy without browser integration |
| *(custom)* | Any combination of the 16 components (`temp`, `browser`, `alerts`, `strict`, `interactive-widgets`, and each `local-*` skill) |

### Command line

`Qwen-Veil-Setup.cmd` also supports full CLI usage when arguments are passed:

```powershell
.\Qwen-Veil-Setup.cmd --preset full --engine basalt --model my-model --download-runtime --shortcut
.\Qwen-Veil-Setup.cmd --preset full --engine lmstudio --model model-a --models model-b,model-c
.\Qwen-Veil-Setup.cmd --preset local --engine strata --model my-model
.\Qwen-Veil-Setup.cmd --components temp,strict,local-pdf,alerts --engine ollama --model qwen3:32b --models qwen3:14b --dest "C:\Qwen-Veil-Test"
.\Qwen-Veil-Setup.cmd update --installer "$env:USERPROFILE\Downloads\Qwen-Code-Desktop_0.30.9_x64-setup.exe"
.\Qwen-Veil-Setup.cmd check --runtime "$env:USERPROFILE\Downloads\Qwen-Code-Desktop_0.30.9_x64-setup.exe"
.\Qwen-Veil-Setup.cmd rewind --dest "C:\Qwen-Veil-Test"
```

Useful CLI flags:
- `--engine {basalt,basalt-ada,strata,lmstudio,llama-cpp,ollama,vllm,custom}` and `--upstream <url>`: choose any OpenAI-compatible endpoint (`--api-key <key>` defaults to `"local"`).
- `--model <id>` and `--models <id1,id2>`: set your default model and include additional models in the model switcher (`--no-auto-sync-models` disables automatic `/v1/models` syncing on startup and in Temporary Chat).
- `--download-runtime`: downloads pinned official `Qwen-Code-Desktop_0.30.9_x64-setup.exe` from `QwenLM/qwen-code` GitHub Releases, verifies SHA-256, and extracts `qwen-code-desktop.exe` and `runtime\qwen-code\*` via 7-Zip without running the `.exe`.
- `--download-latest`: queries `QwenLM/qwen-code` GitHub Releases for the latest stable Windows x64 Desktop installer, verifies GitHub's published SHA-256 digest, dynamically calculates patch offsets (`patch_engine.py`), and runs a live headless staging server self-test before promoting (aborting cleanly without touching your existing install if any upstream hook changed).
- `--runtime <dir-or-exe>`: use a clean runtime folder or local NSIS `.exe` directly (works for pinned `0.30.9` and compatible newer Desktop releases).
- `--smoke-test-server`: force the live headless staging server self-test even on pinned releases (runs automatically on every dynamically patched version).
- `--ui-browser {webview2,auto,brave,edge}` and `--no-offline-ui-lock`: configure the isolated UI window (default `webview2` native desktop; stored in `ui.json`).
- Isolated Brave allows cookies for `challenges.cloudflare.com` by default and clears cookies on exit. Uncheck the exception in Setup or pass `--no-cloudflare-cookie-exception` to skip it.
- `--shortcut` / `--no-shortcut`: control Desktop shortcut (`Qwen Veil.lnk`) creation.

**Disposable staging & atomic updates:** Every install and `--update` stages, verifies all stock SHA-256 hashes, applies patches, re-compresses matching `.gz` web-shell sidecars (removing stale `.br`/`.zst` sidecars), syntax-checks JS/Python, validates feature invariants, and runs a live `Accept-Encoding: br, gzip` staging self-test inside a temporary folder on the same volume first. If any check fails, staging is discarded and your existing install is untouched. On `--update`, any lingering background processes inside the target Veil folder are stopped automatically, your previous folder moves to a timestamped `.backup-*` directory (keeping only the latest backup by default and automatically pruning older `.backup-*` folders so backups do not accumulate; configure via `--keep-backups N` or `--no-keep-backup`), while carrying forward all chats (`Profile\.qwen\projects`, `conversations`, `sessions`, `Conversations`), saved memories (`Profile\.qwen\memories`), `QWEN.md`, file history, artifacts, custom user skills, custom `Profile\.qwen\settings.json` keys (such as `mcpServers`), Desktop workspace state (`com.alibaba.qwen-code`), `Workspace`, `Window-WV2`/`Window`/`Window-UI`, `BraveProfile` (when `browser` is enabled), `ui.json`, `engine.json`, `STRICT_TOOLS`, `Notifications.enabled`, and your configured models.

### Optional Windows Firewall helper (opt-in, Admin)

Veil runs without admin rights and sets `QWEN_DESKTOP_DISABLE_UPDATES=1`, `QWEN_TELEMETRY_ENABLED=false`, and an offline WebView2/Browser proxy lock by default. If you also want an OS-level outbound firewall block strictly on `qwen-code-desktop.exe` (never touching `msedgewebview2.exe`, other apps, or Brave `agent-browser`), run **`optional\Block-Qwen-Desktop-Firewall.cmd`** (`add`, `remove`, or `status`). Run **`optional\Rewind-Qwen-Desktop-Firewall.cmd`** to remove the rule anytime.

## Strict tool mode (`anyOf`, default ON)

When `strict` is installed (included by default in all presets, with or without Brave / `agent-browser`), Veil runs `chat/strict_proxy.py` on `127.0.0.1:18083` (forwarding to your configured engine in `engine.json`) with **`Strict: ON` by default**:
- Dynamically converts incoming OpenAI `tools` (including native tools, `ask_user_question`, custom skills, and MCP tools) into constrained `anyOf` JSON schemas while preserving full tool and parameter documentation (including active Windows `cmd.exe`/PowerShell syntax and quoting rules).
- Splits `skill` into mutually exclusive modes (`query_skills`, `load_skill`, gated `run_skill_args`), batches up to 4 independent read/search/write calls (`read_file`, `write_file`, `grep_search`, `glob`, `list_directory`), caps `skill` and shell calls at 1 per turn, retries without `chat_template_kwargs` if an engine returns HTTP `400`, preserves live model thinking, emits concise post-call progress updates (`status` placed after `calls` with `minItems: 0` rescue to prevent unwanted tool calls), keeps prompts KV-cache-stable (~99.6% Step-2 cache reuse on Basalt-Ada/llama.cpp), aborts upstream generation immediately when the client cancels, guards post-thinking replies against reasoning echoes and empty stops, and streams plain chat unconstrained on `{"mode": "chat"}` / empty `calls`.
- Click **Strict: ON / OFF** in the chat bar or press **`S`** in the console anytime, even mid-run (takes effect on the next model call for both Normal Chat and Temporary Chat). State is saved in `Profile\Qwen4-Local\STRICT_TOOLS`.
- When **OFF**, requests pass straight through to your configured engine untouched.

## Rewind or change selections

Close temporary chats, the dedicated Brave window, and the Veil window (`Window-UI` or `Window`), then press **`Q`** in the console. Click **Rewind / Archive** in **`Qwen-Veil-Setup.cmd`** (or run `.\Qwen-Veil-Setup.cmd rewind --dest <folder>`). Rewind renames only the marked Veil folder with a timestamp and never deletes conversations, external downloads, or package caches. To restore an archived setup, move it back to its original path while that path is free. Keep only one Veil instance running at a time (uses port `4187` and a fixed browser approval pipe).

## Repository layout

- `Qwen-Veil-Setup.cmd`, `veil_setup_gui.py`: unified Windows Setup wizard (GUI + CLI dispatcher, Brave/7-Zip preflight, engine auto-detection, official `0.30.9` verified downloader)
- `setup_veil.py`, `patch_engine.py`, `check_runtime.py`: disposable-staging atomic installer, dynamic anchor-based offset calculator & fail-closed compatibility engine, SHA-256 verifier, live staging self-tester, and rewind engine
- `Veil.py`: isolated Veil server, strict-proxy supervisor, and offline-locked Brave/Edge UI launcher
- `patches/`: 8 feature-tagged patch specs pinned to Qwen Code Desktop `0.30.9` (synced with `patch_engine.py`, including offline widgets, LaTeX math, unified permissions, and `windowsHide` fix)
- `chat/`: Temporary Chat client/server fragments, attachment extractor, `strict_proxy.py`, `download_veil_libs.py`, and `veil-libs/` (5 bundled offline MIT/ISC JS libraries)
- `browser/`: isolated Brave wrapper (`agent-browser`), download/approval pipe, and DuckDuckGo helper
- `skills/`: 13 tuned `SKILL.md` skill definitions (`agent-browser`, `interactive-widgets`, + 11 `local-*` skills)
- `alerts/`: Windows notification hook helper and audio tone generator
- `optional/`: opt-in Admin Windows Firewall rule and rewind scripts for native `qwen-code-desktop.exe`
- `tests/`: installer/component (`components.py`), SSE streaming (`test_streaming.py`), tool rejection (`approval_rejection.py`), desktop alerts (`desktop_alerts.py`), and browser download/approval (`downloads.py`) checks

## Documentation & License

- [BENCHMARKS.md](BENCHMARKS.md): 209-case tool-calling matrix, live smoke suite, real-world skill tests, and known limits
- [INTEGRATION.md](INTEGRATION.md): component architecture and upstream version-porting guide
- [PRIVACY.md](PRIVACY.md): privacy boundaries, verification commands, and test scope
- [THIRD_PARTY.md](THIRD_PARTY.md): upstream credits, licenses, and notices

Qwen Veil's original contributions are licensed under the [Apache License, Version 2.0](LICENSE). See [THIRD_PARTY.md](THIRD_PARTY.md) for upstream terms and attribution.
