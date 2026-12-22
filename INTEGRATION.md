# Component guide

The launcher always creates a separate Windows profile, workspace and conversations directory. It connects to any OpenAI-compatible engine configured in `engine.json` (Basalt `:8080`, Basalt-Ada `:18082`, Strata `:8080`, LM Studio `:1234`, llama.cpp `:8080`, Ollama `:11434`, vLLM `:8000`, or a custom local/LAN URL) and can configure multiple models plus automatic `/v1/models` syncing (`autoSyncModels: true`). When the standalone `strict` component is installed (included by default across all presets, even without Brave/`agent-browser`), `Veil.py` runs `chat/strict_proxy.py` on 127.0.0.1 port 18083 forwarding to your configured engine (default `Strict: ON`, toggleable anytime via the chat bar in both Normal Chat and Temporary Chat or `[S]` in the console, saved in `Profile/Qwen4-Local/STRICT_TOOLS`). The placeholder key "local" is used by default for local engines. No account or production key is supplied.

| Component | What gets installed |
|---|---|
| temp | Temporary Chat entry, approval and session changes, native attachments, live model refresh, and document reader with pypdf, openpyxl, et-xmlfile and defusedxml |
| browser | agent-browser skill, isolated Brave launcher with `VEIL_BROWSER_AGENT=1` guard blocking agent-invoked `enable`/`disable`/`test`, permission controls, websocket-client and locked npm dependencies |
| strict | Standalone `strict_proxy.py` toggleable `anyOf` tool-calling proxy on `127.0.0.1:18083` plus in-chat `Strict: ON / OFF` and console `[S]` toggles (works independently with or without Brave or Temporary Chat) |
| alerts | Native notification helper, generated tone, hook registration and permission popup patch |
| local-docx, local-pptx, local-spreadsheets | Office file guidance for python-docx, python-pptx and openpyxl |
| local-pdf, local-svg | PDF and SVG guidance for pypdf, ReportLab and defusedxml |
| local-ocr, local-latex | Workflows for local Tesseract and TeX installations |
| local-data-analysis, local-visualization | pandas and matplotlib workflows |
| local-mathematics, local-machine-learning | SymPy and scikit-learn examples |

Local skills are portable instructions, without the author's private helper programs, Python environments or fonts. Install any required tools separately in the environment used for a task. Check installed selections in features.json. Changes require rebuilding the setup.

## Maintenance

The installer pins the SHA-256 of the stock Qwen Code Desktop `0.30.9` release manifest (plus the official GitHub Releases NSIS `.exe` and stock `qwen-code-desktop.exe`) and verifies each of the 4,231 listed files in a disposable staging copy on the same volume as `--dest`. It applies 8 feature-tagged byte edits in reverse order (including `patches/chunk-2YUZS2JD.js.json` adding `windowsHide: true` to `0.30.9` hook spawns), checks JavaScript syntax with the copied Node runtime (`v22.20.0`), compiles copied Python files in memory, verifies all feature invariants inside staging, stops any lingering processes scoped inside `--dest` on updates, and promotes atomically (moving any prior Veil install to a timestamped `.backup-*` folder and carrying forward `Conversations`, `Workspace`, `Window-WV2`/`Window`/`Window-UI`, `ui.json`, `engine.json`, `STRICT_TOOLS`, and `Notifications.enabled`). When given an NSIS `.exe` installer (local or downloaded via `--download-runtime`), it extracts `qwen-code-desktop.exe` and `runtime\qwen-code\*` via `7z.exe` into a temporary directory without executing the installer. The copied `checksums.json` preserves the exact upstream bytes. A patched runtime cannot serve as a clean installer input.

The Temporary Chat and Brave controls share client and server fragments. When either is selected the other feature may still have code in the bundle. The installer omits unselected UI entry points and the server checks the selected flags before processing those requests. Skills-only mode includes browser controls. For no Brave integration choose local or custom.

For a newer Qwen build beyond `0.30.9`, run `Qwen-Veil-Setup.cmd check --runtime <clean-dir-or-exe>` to verify cleanliness and scan candidate target bundles, then regenerate and review all eight patches, verify the `VEIL_REACT`/`VEIL_DOM`/`VEIL_ROOT`/`VEIL_JSX`/`VEIL_MD`/`VEIL_GFM` aliases in the web-shell patch tail and the two dynamic chunk imports in `chat/server.inc.js` (`chunk-IW5BJHCG.js` for `estimateContextTextTokens`/`estimateContentTokens` and `chunk-XNBD7FBL.js` for `computeThresholds`), and recheck the UI offsets, server bindings, authentication checks and permissions. Never just replace the expected digest. The 12 `SKILL.md` files, standalone `browser/` wrapper, `chat/client.inc.js` (via `VEIL_*` aliases), and `chat/strict_proxy.py` remain decoupled from upstream minifier names.
