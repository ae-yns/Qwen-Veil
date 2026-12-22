# Credits and licensing

Qwen Veil is an independent customization suite for [Qwen Code](https://github.com/QwenLM/qwen-code), featuring a customized browser integration powered by [Vercel’s Agent Browser](https://github.com/vercel-labs/agent-browser).

Veil is independent of the Qwen Team and Vercel. Both upstream projects use the Apache License, Version 2.0.

| Project | Attribution and scope | License materials |
|---|---|---|
| [QwenLM/qwen-code](https://github.com/QwenLM/qwen-code) | Qwen Code Desktop Shell, Copyright 2026 Qwen Team. Desktop 0.30.9 for Windows x64 (bundled Node v22.20.0). The runtime manifest identifies commit `07cb75e1f5f832789a375628bdbe96a836738a66`. | [Apache 2.0](licenses/Qwen-Code-LICENSE) and [original NOTICE](licenses/Qwen-Code-NOTICE) |
| [vercel-labs/agent-browser](https://github.com/vercel-labs/agent-browser) | Copyright 2025 Vercel Inc. The npm packages `agent-browser` and `@agent-browser/cli-win32-x64-msvc` are both pinned to 0.45.1. Veil adapts the skill instructions and adds a separate Brave wrapper, approval UI, download controls and local visual descriptions. The CLI is installed unchanged. | [Apache 2.0](licenses/agent-browser-LICENSE) |

Veil modifies a local copy of the Qwen web shell, authenticated server routes, attachments, session approval handling and optional notification integration. Patch data is in patches/. The installer labels modified HTML and JavaScript and preserves the original runtime notices. Browser instructions are marked as adapted in skills/agent-browser/SKILL.md.

Keep upstream licenses, attribution, relevant notices and change markings when redistributing covered material. See [Apache License 2.0 section 4](https://www.apache.org/licenses/LICENSE-2.0#redistribution). No trademark rights are implied.

The source package excludes Node.js, Qwen binaries, Brave, Edge, Python, Basalt, models and installed dependency trees. The installer uses Qwen's bundled Node.js and npm. It fetches agent-browser with its locked optional native dependency and installs the selected Python dependencies in an isolated environment. Their respective licenses continue to apply. Do not redistribute the assembled installation.

## Veil-specific work

Qwen Veil’s original contributions are licensed under the [Apache License, Version 2.0](LICENSE) (SPDX identifier `Apache-2.0`). Third-party materials retain their respective copyright notices and license terms.
