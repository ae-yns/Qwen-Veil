# Component guide

The launcher always creates a separate Windows profile, workspace and conversations directory. It uses a local Basalt-compatible endpoint at 127.0.0.1 on port 18082. When `temp` or `browser` is installed, `Veil.py` also runs `chat/strict_proxy.py` on 127.0.0.1 port 18083 (default `Strict: ON`, toggleable anytime via the chat bar or `[S]` in the console, saved in `Profile/Qwen4-Local/STRICT_TOOLS`). The placeholder key "local" is for this local integration. No account or production key is supplied.

| Component | What gets installed |
|---|---|
| temp | Temporary Chat entry, approval and session changes, native attachments, `strict_proxy.py` toggleable `anyOf` proxy, and document reader with pypdf, openpyxl, et-xmlfile and defusedxml |
| browser | agent-browser skill, isolated Brave launcher with `VEIL_BROWSER_AGENT=1` guard blocking agent-invoked `enable`/`disable`/`test`, permission controls, `strict_proxy.py` toggleable `anyOf` proxy, websocket-client and locked npm dependencies |
| alerts | Native notification helper, generated tone, hook registration and permission popup patch |
| local-docx, local-pptx, local-spreadsheets | Office file guidance for python-docx, python-pptx and openpyxl |
| local-pdf, local-svg | PDF and SVG guidance for pypdf, ReportLab and defusedxml |
| local-ocr, local-latex | Workflows for local Tesseract and TeX installations |
| local-data-analysis, local-visualization | pandas and matplotlib workflows |
| local-mathematics, local-machine-learning | SymPy and scikit-learn examples |

Local skills are portable instructions, without the author's private helper programs, Python environments or fonts. Install any required tools separately in the environment used for a task. Check installed selections in features.json. Changes require rebuilding the setup.

## Maintenance

The installer pins the SHA-256 of the stock Qwen Code Desktop `0.30.9` release manifest and verifies each of the 4,231 listed files in a disposable staging copy on the same volume as `--dest`. It applies feature-tagged byte edits in reverse order, checks JavaScript syntax with the copied Node runtime (`v22.20.0`), compiles copied Python files in memory, verifies all feature invariants inside staging, and only then promotes atomically into `--dest` (moving any prior Veil install to a timestamped `.backup-*` folder and carrying forward `Conversations`, `Workspace`, `Window`/`Window-UI`, `ui.json`, `STRICT_TOOLS`, and `Notifications.enabled`). When given an NSIS `.exe` installer, it extracts only `runtime\qwen-code\*` via `7z.exe` into a temporary directory without executing the installer. The copied `checksums.json` preserves the exact upstream bytes. A patched runtime cannot serve as a clean installer input.

The Temporary Chat and Brave controls share client and server fragments. When either is selected the other feature may still have code in the bundle. The installer omits unselected UI entry points and the server checks the selected flags before processing those requests. Skills-only mode includes browser controls. For no Brave integration choose local or custom.

For a newer Qwen build beyond `0.30.9`, run `Update-Veil.cmd` (`check_runtime.py --mode check --runtime <clean-dir-or-exe>`) to verify cleanliness and scan candidate target bundles, then regenerate and review all seven patches, verify the `VEIL_REACT`/`VEIL_DOM`/`VEIL_ROOT`/`VEIL_JSX`/`VEIL_MD`/`VEIL_GFM` aliases in the web-shell patch tail and the two dynamic chunk imports in `chat/server.inc.js` (`chunk-IW5BJHCG.js` for `estimateContextTextTokens`/`estimateContentTokens` and `chunk-XNBD7FBL.js` for `computeThresholds`), and recheck the UI offsets, server bindings, authentication checks and permissions. Never just replace the expected digest. The 12 `SKILL.md` files, standalone `browser/` wrapper, `chat/client.inc.js` (via `VEIL_*` aliases), and `chat/strict_proxy.py` remain decoupled from upstream minifier names.
