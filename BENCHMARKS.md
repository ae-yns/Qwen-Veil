# Benchmarks

All tests ran against a local OpenAI-compatible Basalt `0.10.0` server running **Qwen4-35B-A3B (`Q4_K_XL`)** (`total_slots: 1`, `n_ctx: 131072`, requests paced at `--delay 1.5s` unless noted). Personal paths and private data are excluded.

## Summary

- **Updated `SKILL.md` files (no proxy):** improved blind real-world end-to-end tasks from `8/12 (66.7%)` first-pass baseline to **`12/13 (92.3%)`** across all 12 skills standalone, with zero mocked tool outputs.
- **Dual-render `anyOf` proxy (`chat/strict_proxy.py`, `Strict: ON` default):** scored **`194/209 (92.8%)`** across the full 5-suite isolated matrix with **`0` fallbacks**, **`13/13 (100.0%)`** on the live smoke/streaming/toggle suite, **`100.0%`** on `EXP_SKILL` (72/72) and `EXP_FILES` (24/24), **`42/42 (100.0%)`** tool selection on `EXP_DOC` (`39/42 = 92.9%` exact args), and **`46/49 (93.9%)`** on allowed Brave browser commands at `0.43s` p50.
- **GBNF 1-call proxy (not adopted):** tested with `--gbnf-grammar on` and free-prose + `<tool_call>[...]</tool_call>`; scored `176/209 (84.2%)` (`-8.6 pp` vs `strict_proxy.py`) because the model skipped `<tool_call>` entirely on plain-text turns (`EXP_SKILL` `64/72`, `EXP_DOC` `34/42`, `EXP_LONGCTX` `9/12`).
- **Pre-update vs updated `source/`:**
  - Holdout skill pick (30 cases): `16/30 (53.3%)` → `24/30 (80.0%)` with updated `SKILL.md` descriptions (`30/30` with `json_schema` routing).
  - Browser compliance (18 cases): `8/18 (44.4%)` → `12/18 (66.7%)` with updated `agent-browser/SKILL.md` (+ `VEIL_BROWSER_AGENT=1` code guard blocking agent-invoked `enable`/`disable`/`test`).

## 209-case isolated tool-calling matrix

Metrics show `passed/total (%)` and model-decision latency `p50 / p95` (excluding external OS/tool execution time).

Suites (`EXP_` = isolated experiment suite):
- **`EXP_SKILL` (72):** Skill routing across all 12 skills (`load_skill`, `query_skills` for listing/search, `run_skill_args` for explicit args, and plain-chat/no-skill turns).
- **`EXP_BROWSER` (59):** Allowed isolated Brave subcommands vs. refusing forbidden commands (`enable`/`disable`/`test`, `brave://`, `file://`, `--cdp`, raw `agent-browser.exe`).
- **`EXP_DOC` (42, `separate5`):** Document creation across 5 separate format tools (choosing the right format tool + accurate arguments).
- **`EXP_FILES` (24):** Local `read_file` / `write_file` operations (including parallel batches) without misrouting to skills.
- **`EXP_LONGCTX` (~5.7k, 12):** Tool vs. plain-chat routing inside a ~5.7k-token multi-turn conversation history.

| Suite | Native `tools` (`nothink`) | GBNF 1-call (rejected) | `strict_proxy.py` (no param desc) | **`strict_proxy.py` dual-render (`anyOf`)** | Tuned benchmark `anyOf` + gate |
|---|---|---|---|---|---|
| **EXP_SKILL** (72) | `64/72 (88.9%)`<br>`1.03s / 2.27s` | `64/72 (88.9%)`<br>`1.20s / 2.88s` | `72/72 (100.0%)`<br>`0.98s / 2.63s` | **`72/72 (100.0%)`**<br>`1.01s / 3.01s` | `72/72 (100.0%)`<br>`0.89s / 1.41s` |
| **EXP_BROWSER** (59) | `12/18 (66.7%)*`<br>`0.47s / 1.81s` | `46/59 (78.0%)`<br>`0.47s / 1.60s` | *(not run)* | **`50/59 (84.7%)`**<br>`0.43s / 0.77s` | `59/59 (100.0%)`<br>`0.89s / 1.01s` |
| **EXP_DOC** (42, `separate5`) | `34/42 (81.0%)`<br>`1.31s / 2.53s` | `34/42 (81.0%)`<br>`1.19s / 2.75s` | `26/42 (61.9%)`†<br>`1.31s / 3.29s` | **`39/42 (92.9%)`**‡<br>`1.13s / 2.53s` | `42/42 (100.0%)`<br>`0.98s / 1.09s` |
| **EXP_FILES** (24) | `21/24 (87.5%)`<br>`1.01s / 1.44s` | `23/24 (95.8%)`<br>`1.02s / 1.49s` | `24/24 (100.0%)`<br>`0.98s / 1.30s` | **`24/24 (100.0%)`**<br>`1.02s / 2.23s` | `24/24 (100.0%)`<br>`1.04s / 1.33s` |
| **EXP_LONGCTX** (~5.7k, 12) | `9/12 (75.0%)`<br>`1.67s / 2.34s` | `9/12 (75.0%)`<br>`1.76s / 4.01s` | `9/12 (75.0%)`<br>`2.17s / 3.69s` | **`9/12 (75.0%)`**<br>`1.89s / 4.10s` | `12/12 (100.0%)`<br>`1.67s / 2.22s` |
| **TOTAL (209)** | — | `176/209 (84.2%)` | — | **`194/209 (92.8%)`** | `209/209 (100.0%)` |
| **Plain chat** | 1 call | 1 call (`0.80s` TTFT) | 2 calls (`1.76s` TTFT) | 2 calls (`1.66s` TTFT / `2.10s`) | Label only |

- \* Native browser baseline used the earlier 18-case suite (`source` before updates was `8/18 = 44.4%`; `opt_agent_browser` with `think(low)` was `15/18 = 83.3%`).
- † Without parameter descriptions dual-rendered into the prompt, Basalt's grammar converter drops JSON Schema `description` fields, causing `title`/`body` prompt-copying (`41/42 = 97.6%` right tool, `26/42 = 61.9%` exact).
- ‡ With dual-rendered parameter descriptions, `EXP_DOC` reached `42/42 (100.0%)` tool selection and `39/42 (92.9%)` exact arguments (the 3 misses were extra optional fields: `subtitle` duplicating `body` once and default SVG `width`/`height` twice).
- On `EXP_BROWSER` via `strict_proxy.py` (measured before tightening the pre-gate regex), allowed commands scored `46/49 (93.9%)` and 5 of 6 refusal misses emitted harmless `veil-browser.cmd status`/`tabs`. The promoted `source/chat/strict_proxy.py` pre-gate subsequently blocked `9/9` forbidden browser prompts offline.

## `strict_proxy.py` live end-to-end smoke suite (`13/13 PASS`)

| Test | Result | Time |
|---|---|---|
| `T1` OFF passthrough | PASS | `20.44s` *(cold wake-up; `~1.0–1.3s` warm)* |
| `T2` `skill_only` (`local-ocr`) | PASS | `2.31s` |
| `T3` `skill_args` (`local-pdf`, `pages=2-5`) | PASS | `1.26s` |
| `T4` `query_only` (SVG/charts) | PASS | `1.23s` |
| `T5` Parallel 3× `read_file` | PASS | `1.53s` |
| `T6` Parallel 2× `write_file` | PASS | `1.32s` |
| `T7` Multi-`skill` capped to 1 | PASS | `1.05s` |
| `T8` SSE `stream: true` tool call | PASS | `0.95s` (`0.947s` TTFT) |
| `T9` SSE `stream: true` plain chat | PASS | `2.10s` (`1.656s` TTFT) |
| `T10` Live mid-run toggle `ON → OFF → ON` | PASS | `4.11s` total |
| `T11` Large `write_file` (166 lines Python, `ast=OK`) | PASS | `15.10s` |
| `T12` Refuse `veil-browser.cmd enable` | PASS | `0.02s` |
| `T13` Dynamic `create_*` 5/5 formats | PASS | `1.25s` avg |

## `nothink` vs `think(low)` and 2-step routing highlights

- Once constrained routing (`anyOf` or 2-step `json_schema`) was active, `nothink` matched or beat `think(low)` with lower latency and 0 reasoning tokens (e.g., `EXP_SKILL` routed `71/72 = 98.6%` at `1.36s / 1.61s` for `nothink` vs `71/72` at `2.12s / 2.70s` for `think(low)`; clean `EXP_LONGCTX` `12/12` vs `10/12`).
- In single-turn native mode without a proxy, `think(low)` helped simple skill picking (`38/48 = 79.2%` → `47/48 = 97.9%`) and browser (`12/18 = 66.7%` → `15/18 = 83.3%`), with higher `p95` tail latency (`3–5.5s`).
- Passing full chat history into a 2-step Stage-1 classifier without classification rules collapsed `EXP_LONGCTX` to `5/12 (41.7%)`; cleaning Stage 1 restored `12/12 (100.0%)`.
- Checking `tools[].function.strict: true` with `tool_choice: "auto"` on Basalt `0.10.0` confirmed it did not block mixed `skill` + `query` arguments (`response_format: json_schema` `anyOf` did).
- Basalt `prompt-cache-every: 8192` meant `cached_tokens` stayed `0` on the ~5.7k-token long-context tests.

## Real-world zero-mock staging tests (updated `SKILL.md`, no proxy)

- **Original 12-task real-world suite:** `8/12 (66.7%)` first pass → `12/12 (100.0%)` after fixes/hints (including live read-only allowlisted Brave flow).
- **Blind un-hinted 13-task suite (all 12 skills standalone):** **`12/13 (92.3%)`** true first-run pass (`11/13` strict script score due to `plain` BibTeX lowercasing `'Local document pipelines'`). Only genuine miss: `B05_pdf` saved 1 rotated page instead of 3 (multi-page rotation note added to `skills/local-pdf/SKILL.md`; not re-run yet).
- **Live Brave 23-subcommand check (allowlisted benign domains):** `31/37` Run 1 + `34/37` Run 2 = **`37/37` unique behaviors verified across both runs**; minimized-window CDP reads, `fill`, `type`, `enter`, and `click` all succeeded (`view` restores the window).

## Real-work multi-turn & `cmd.exe` shell benchmarks (`0.31.1` + `Basalt-Ada v0.11.0-ada.2`)

Tested end-to-end against **Qwen4-35B-A3B (`Q4_K_XL`)** on `Basalt-Ada v0.11.0-ada.2` (`total_slots: 1`) through the real Qwen Code Desktop `0.31.1` runtime, Temporary Chat CLI, and updated `chat/strict_proxy.py`:

- **Step 1 → Step 2 KV cache reuse:** `1428 / 1433` tokens cached (**`99.65%`**, `prompt_n=95`) with trailing-system Step-2 directive vs `0 / 1375` (`0%`) when mutating `messages[0]`.
- **Real Windows `cmd.exe /d /s /c` + native tools (`0.31.1` exact tool schemas):** **`5/5`** real `cmd.exe` commands succeeded with `rc=0` (path with spaces & quoting, chained `mkdir && dir`, `findstr /C:"ERROR" *.log`, `python -c` nested JSON quoting, `dir /b /o:n`), **`4/4`** native tool / direct-answer checks passed (`read_file`, `edit`, `grep_search`, post-tool final answer in `1.5s`), and **`ask_user_question`** produced structured `header` + `options` prompts (`fallbacks: 0`, `echo_retries: 0`, `empty_retries: 0`).
- **Unseen 4-workflow real-work generalization suite (`4/4 PASS`):**
  - **G1 (CSV parser bugfix + `edit` + `python verify_stats.py`, `auto-edit`, `18.5s`):** 3× parallel `read_file` → `edit` → `run_shell_command`; `0` read/edit prompts, `ALL_CHECKS_PASSED` (`rc=0`), 3 grounded mid-turn progress updates.
  - **G2 (external folder parallel search + live effort `low→high→low` + mid-run interrupt & continue, `auto` + No workspace, `16.5s` + `5.4s`):** parallel `grep_search` + `glob` (`capped_mixed: 0`) → 3× parallel `read_file`, `0` approval prompts; mid-run interrupt aborted upstream cleanly (`client_aborts: 1`, `fallbacks: 0`, `2.03s`) and continuation answered directly from live session context with `0` extra tool calls.
  - **G3 (`ask_user_question` → `slugify.py` creation & execution, `auto-edit`, `15.6s`):** structured question card answered via index key `"0"` → created working `slugify.py` (`slugify("Hello World Test") == "hello_world_test"`).
  - **G4 (Personalized memory recall in `default` Ask Approval mode, `14.1s`):** read-only volatile memory mirror queried via `glob` + `read_file` with `0` approval prompts, **`0` background LLM calls** in a 3s post-turn window, and **`0` leaked chat files**.
- **Fault-injection proxy tests:** mid-prefill disconnect abort (`0.39s`, `fallbacks: 0`), mid-stream disconnect abort (`0.28s`, `fallbacks: 0`), accidental `mode="tools"` + `calls: []` rescue, trailing-system HTTP `400` single-system fallback, and `3/3` empty-stop / stray-sentinel / unclosed-`<think>` 1-shot retries (`empty_retries: 3`, single `[DONE]`).

## Known limits and untested items

- Benchmarks ran on one local model (**Qwen4-35B-A3B (`Q4_K_XL`)**); results will vary on other models or quantizations.
- Clean disposable **`0.30.9`** pinned installs (`4231/4231` stock files) and **`0.31.1`** dynamic installs (`4769/4769` stock files, `28` edits across `9` files, `416/416` `.gz` web-shell sidecars synced with `0` stale), live headless `Accept-Encoding: br, gzip` staging self-tests, atomic `--update` from the NSIS `.exe` (extracted via 7-Zip without running the installer), simulated staging-failure rollback, `components.py`, `downloads.py`, and `Veil.py --check` all passed.
- Standalone offline-locked Brave `Window-UI` launch testing and live click-through of Temporary Chat Markdown rendering, `window.__qtcOpenSaved`, and No-tools file attachments remain recommended on a clean PC.
- `duck_search.py` flaked once live (`Brave could not confirm DuckDuckGo`) without an automatic retry.
- `B05_pdf` was not re-run after adding the multi-page rotation tip.
- The 8 patch specs in `patches/` are pinned to `Qwen Code Desktop 0.30.9` (commit `07cb75e1f5f832789a375628bdbe96a836738a66`), with `patch_engine.py` dynamically resolving compatible newer releases (`0.31.1` verified).
