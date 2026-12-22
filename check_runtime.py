"""Check a Qwen Code Desktop runtime or NSIS installer and guide safe staged install/update."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC))
import setup_veil  # noqa: E402
import patch_engine  # noqa: E402


def inspect_runtime(runtime: Path) -> tuple[bool, bool, str]:
    """Return (is_pinned_release, is_clean_manifest, detail_text)."""
    clean, files, mf_sha, missing, modified = patch_engine.verify_runtime_manifest(runtime)
    if not files:
        return False, False, f'Missing or invalid checksums.json in {runtime}'
    is_pinned = mf_sha == setup_veil.MANIFEST
    meta = patch_engine.detect_runtime_meta(runtime)
    ver = meta['version'] or 'unknown'
    lines = [
        f'Runtime: {runtime}',
        f'Detected version: {ver}' + (f' (commit {meta["commit"][:12]})' if meta['commit'] else ''),
        f'Manifest SHA-256: {mf_sha}',
        f'Matches pinned {setup_veil.QWEN_VERSION}: {"YES" if is_pinned else "NO"}',
        f'Clean unmodified files: {len(files) - len(modified) - len(missing)}/{len(files)}',
    ]
    if missing:
        lines.append(f'Missing ({len(missing)}): ' + ', '.join(missing[:8]))
    if modified:
        lines.append(f'Modified ({len(modified)}): ' + ', '.join(modified[:8]))
    return is_pinned, clean, '\n'.join(lines)


def check_patch_compatibility(runtime: Path, features: set[str] | None = None) -> tuple[bool, str]:
    """Run dynamic anchor resolution on a clean runtime and return (compatible, report)."""
    mf = runtime / 'checksums.json'
    if not mf.is_file():
        return False, 'Missing checksums.json'
    raw = mf.read_bytes()
    files = json.loads(raw.decode('utf8'))
    mf_sha = hashlib.sha256(raw).hexdigest()
    plan = patch_engine.plan_patches(
        runtime,
        files,
        features=features,
        pinned_manifest=setup_veil.MANIFEST,
        manifest_sha256=mf_sha,
    )
    return plan.ok, patch_engine.format_plan_summary(plan)


def scan_future_targets(runtime: Path) -> bool:
    """Run full dynamic patch compatibility check and print exact anchor/offset summary."""
    ok, summary = check_patch_compatibility(runtime, features=None)
    print('\n' + summary)
    return ok


def _default_installer() -> Path | None:
    dl = Path.home() / 'Downloads'
    if not dl.is_dir():
        return None
    matches = sorted(dl.glob('Qwen-Code-Desktop_*_x64-setup.exe'), key=lambda p: p.stat().st_mtime, reverse=True)
    return matches[0] if matches else None


def _run_with_runtime(runtime: Path, args: argparse.Namespace) -> int:
    is_pinned, clean, report = inspect_runtime(runtime)
    print('\n' + report)

    if args.mode == 'check':
        if clean:
            compat = scan_future_targets(runtime)
            return 0 if (is_pinned or compat) else 3
        return 2

    if not clean:
        print('\nSTOPPED: Runtime is modified or incomplete. Refusing to patch over modified files.')
        print('Provide an unmodified clean Qwen Code Desktop runtime folder or installer .exe.')
        print('Your existing Veil installation was NOT modified.')
        return 2

    if not is_pinned:
        selected = None
        if args.preset or args.components:
            selected = setup_veil.select(args.preset, args.components)
        compat, summary = check_patch_compatibility(runtime, features=selected)
        print('\n' + summary)
        if not compat:
            print('\nSTOPPED: Dynamic offset calculation failed for this Qwen Code Desktop version.')
            print('One or more upstream hooks changed. Your existing Veil installation was NOT modified.')
            print('Your skills/, browser/, and chat/strict_proxy.py remain compatible once patches are updated.')
            return 3
        print('\nDynamic offset calculation succeeded — proceeding to staged patching + live headless server self-test.')

    cmd = [
        sys.executable,
        '-I',
        '-B',
        str(SRC / 'setup_veil.py'),
        'install',
        '--runtime',
        str(runtime),
        '--dest',
        str(args.dest.absolute()),
    ]
    if args.update or args.dest.exists():
        cmd.append('--update')
    if args.no_keep_backup:
        cmd.append('--no-keep-backup')
    if args.ui_browser:
        cmd += ['--ui-browser', args.ui_browser]
    if args.no_offline_ui_lock:
        cmd.append('--no-offline-ui-lock')
    if args.engine:
        cmd += ['--engine', args.engine]
    if args.upstream:
        cmd += ['--upstream', args.upstream]
    if args.api_key:
        cmd += ['--api-key', args.api_key]
    if args.model:
        cmd += ['--model', args.model]
    if args.models:
        cmd += ['--models', args.models]
    if args.no_auto_sync_models:
        cmd.append('--no-auto-sync-models')
    if args.shortcut:
        cmd.append('--shortcut')
    if args.allow_missing_brave:
        cmd.append('--allow-missing-brave')
    if args.preset:
        cmd += ['--preset', args.preset]
    elif args.components:
        cmd += ['--components', args.components]
    return subprocess.call(cmd)


def main() -> None:
    base = Path(os.environ.get('LOCALAPPDATA', ''))
    ap = argparse.ArgumentParser(
        description=f'Qwen Veil safe staged updater/checker (pinned to Qwen Code Desktop {setup_veil.QWEN_VERSION})'
    )
    ap.add_argument('--mode', choices=['update', 'existing', 'check'], help='Workflow mode')
    ap.add_argument('--runtime', type=Path, help='Clean Qwen Code Desktop runtime directory OR NSIS .exe installer')
    ap.add_argument('--installer', type=Path, help='Alias for passing a Qwen-Code-Desktop_*_x64-setup.exe installer')
    ap.add_argument('--dest', type=Path, default=base / 'Qwen Veil')
    ap.add_argument('--engine', choices=list(setup_veil.ENGINE_PRESETS), help='Inference engine preset')
    ap.add_argument('--upstream', help='OpenAI-compatible server base URL')
    ap.add_argument('--api-key', help='Optional API key (defaults to "local")')
    ap.add_argument('--model', help='Default model ID served by your engine')
    ap.add_argument('--models', help='Comma-separated additional model IDs to include in the model switcher')
    ap.add_argument('--no-auto-sync-models', action='store_true', help='Disable automatic /v1/models sync on launch and in Temporary Chat')
    ap.add_argument('--update', action='store_true', help='Stage in temp dir and atomically replace existing Veil install')
    ap.add_argument('--no-keep-backup', action='store_true', help='Remove timestamped backup after verified swap')
    ap.add_argument('--ui-browser', choices=list(setup_veil.UI_BROWSER_CHOICES), help='UI window host (default: webview2 = native desktop window; fallback auto/brave/edge)')
    ap.add_argument('--no-offline-ui-lock', action='store_true', help='Disable the default non-loopback network/DNS block on the UI window')
    ap.add_argument('--shortcut', action='store_true', help='Create a Desktop shortcut (Qwen Veil.lnk)')
    ap.add_argument('--allow-missing-brave', action='store_true', help='Proceed even if Brave browser is not detected')
    ap.add_argument('--preset', choices=list(setup_veil.PRESETS))
    ap.add_argument('--components', help='Comma-separated custom components')
    args = ap.parse_args()

    if not args.mode:
        print(f'Qwen Veil Updater / Installer Helper (pinned to Qwen Code Desktop {setup_veil.QWEN_VERSION})')
        print('  1  Update Qwen Code (locate installer .exe or clean runtime -> stage & patch safely)')
        print('  2  Existing runtime (check files -> stage & patch safely)')
        print('  3  Check only (read-only runtime or installer inspection)')
        pick = input('Choose 1-3: ').strip()
        args.mode = {'1': 'update', '2': 'existing', '3': 'check'}.get(pick)
        if not args.mode:
            raise SystemExit('Cancelled.')

    target = args.installer or args.runtime
    if args.mode == 'update' and not target:
        sug = _default_installer()
        print('\nAll patching and validation run in a disposable staging folder first.')
        print('Your existing Veil installation is never modified if any check fails.')
        prompt = f'Path to clean runtime folder or setup .exe [{sug}]: ' if sug else 'Path to clean runtime folder or setup .exe: '
        raw = input(prompt).strip().strip('"')
        target = Path(raw) if raw else sug
        if not target:
            raise SystemExit('Cancelled.')
    elif not target:
        target = base / 'Qwen Code Desktop/runtime/qwen-code'

    target = target.expanduser().resolve()
    if target.is_file() and target.suffix.lower() == '.exe':
        # Extract into a disposable temp folder; NEVER execute the installer .exe.
        with tempfile.TemporaryDirectory(prefix='veil-extract-') as td:
            extracted = setup_veil.extract_installer_runtime(target, Path(td))
            raise SystemExit(_run_with_runtime(extracted, args))
    raise SystemExit(_run_with_runtime(target, args))


if __name__ == '__main__':
    main()
