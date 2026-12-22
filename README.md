# Qwen Veil for Windows

Qwen Veil is an independent customization suite for [Qwen Code](https://github.com/QwenLM/qwen-code), featuring a customized browser integration powered by [Vercel’s Agent Browser](https://github.com/vercel-labs/agent-browser).

Choose Temporary Chat, local skills, a dedicated Brave session and permission alerts. Veil builds its own working copy and leaves Qwen Desktop in place.

## Install

Use Windows x64 with a clean **Qwen Code Desktop 0.30.9** runtime (or the `Qwen-Code-Desktop_0.30.9_x64-setup.exe` NSIS installer — Veil extracts `runtime\qwen-code\*` via 7-Zip without running the installer), Python 3.13 with Tk and venv, Brave (preferred offline-locked UI host; falls back to offline-locked Microsoft Edge if Brave is absent) and a vision-capable local Basalt model on port 18082. The browser option requires Brave. Python and npm dependencies are downloaded as needed. No model weights or upstream runtime are bundled.

1. Extract the source ZIP into a folder separate from Qwen. Double-click **Install-Veil.cmd** (or **Update-Veil.cmd** to inspect a runtime or stage a newer Qwen Code copy safely). Use a regular Windows account.
2. Select a number and enter the exact model ID from your Basalt server. For custom installs, enter component numbers separated by commas.
3. Start Basalt and open **%LOCALAPPDATA%\Qwen Veil\Start Qwen Veil.cmd**. Keep the console open. O reopens the window, S toggles strict `anyOf` tool mode (when `temp` or `browser` is installed), and Q stops the Veil server. With alerts installed, T previews and A toggles alerts.

| Choice | What it adds |
|---|---|
| 1 Full | Temporary Chat, Brave, all 11 local skills and alerts |
| 2 Temporary Chat | Temporary Chat and attachment readers only |
| 3 All skills | 11 local skills and agent-browser with its Brave controls |
| 4 Local skills | 11 local skills without browser integration |
| 5 Custom | Any combination of the 14 components |

All choices use the same separate Veil shell, local model settings and private profile. Local skills install instructions. They use separately available libraries and renderers. See [component details](INTEGRATION.md).

### Command line

Run from the extracted folder. Replace the example ID with your actual local model ID.

```powershell
.\Install-Veil.cmd --preset temporary --model example-model
.\Install-Veil.cmd --components temp,local-pdf,alerts --model example-model --dest "D:\Veil Test"
.\Rewind-Veil.cmd --dest "D:\Veil Test"
```

Presets are `full`, `temporary`, `skills` and `local`. The installer reads the runtime in `%LOCALAPPDATA%\Qwen Code Desktop\runtime\qwen-code` (or pass `--runtime` / `--installer` with a clean runtime folder or `Qwen-Code-Desktop_*_x64-setup.exe`). Optional UI flags: `--ui-browser {auto,brave,edge}` (default `auto` = Brave if installed, else Edge) and `--no-offline-ui-lock` (default keeps the UI window strictly loopback-only with sync, telemetry, crash reporting, and non-loopback DNS/HTTP blocked; `agent-browser` browsing is unaffected). **Every install and `--update` stages, patches, installs dependencies, and validates inside a disposable temporary folder on the same volume first** — if any check fails, the staging folder is discarded and your existing installation is left untouched. On `--update`, your existing Veil folder is moved aside to a timestamped `.backup-*` folder, the verified staged build swaps in atomically, and `Conversations`, `Workspace`, `Window`/`Window-UI`, `ui.json`, `STRICT_TOOLS`, `Notifications.enabled`, and your configured model ID are carried forward. Modified files and unpinned builds are rejected safely; use **Update-Veil.cmd** (`check_runtime.py --mode check`) to inspect a newer runtime and scan candidate patch targets.

### Optional Windows Firewall helper (opt-in, admin required)

Standalone `Veil.py` runs without administrator privileges and already locks its Brave/Edge UI window to loopback by default. If you also run native `qwen-code-desktop.exe` (WebView2) and want OS-level outbound blocking strictly on that executable (never touching `msedgewebview2.exe`, other apps, or Brave `agent-browser`), run **optional\Block-Qwen-Desktop-Firewall.cmd** (supports `add`, `remove`, and `status`) — and **optional\Rewind-Qwen-Desktop-Firewall.cmd** removes that rule anytime.

## Strict tool mode (`anyOf`, default ON)

When `temp` or `browser` is installed, Veil runs a loopback proxy (`chat/strict_proxy.py` on `127.0.0.1:18083` forwarding to Basalt on `127.0.0.1:18082`) with **`Strict: ON` by default**:
- Enforces dynamic `anyOf` tool schemas with dual-rendered parameter descriptions on every action turn, splits `skill` into mutually exclusive modes (`query_skills`, `load_skill`, gated `run_skill_args`), batches up to 4 independent file calls, and caps `skill` and shell commands at 1 per turn.
- Click **Strict: ON / OFF** in the chat bar (Normal Chat when `browser` is installed, and Temporary Chat) or press **S** in the console at any time — including during an active run (takes effect on the next model call; applies to both Normal Chat and Temporary Chat tools turns). State is stored in `Profile\Qwen4-Local\STRICT_TOOLS`.
- When **OFF**, requests pass straight through to Basalt untouched. See [benchmarks](BENCHMARKS.md) for measured accuracy and latency.

## Rewind or change choices

Close temporary chats, the dedicated Brave window and the Veil window (`Window-UI` or `Window`). Press Q in the console. Double-click **Rewind-Veil.cmd** or pass the same custom destination used during installation. Rewind renames only the marked Veil folder with a timestamp. It also works for a marked partial install. It never deletes conversations, external downloads or package caches. The archive still contains private data and takes disk space.

Reinstall for different choices. To restore an archived setup, close Veil and move the archive back to its exact original path while that path is free. Keep only one instance running. The launcher uses port 4187 and a fixed browser approval pipe.

Read [benchmarks](BENCHMARKS.md), [privacy and testing](PRIVACY.md) and [credits and licensing](THIRD_PARTY.md) before distributing anything.

## License

Qwen Veil’s original contributions are licensed under the [Apache License, Version 2.0](LICENSE). See [third-party credits and notices](THIRD_PARTY.md) for upstream terms and attribution.
