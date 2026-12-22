"""Build a private side-by-side copy in disposable staging first. Never patch the input runtime."""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

SRC = Path(__file__).resolve().parent
QWEN_VERSION = '0.30.9'
MANIFEST = '35eb0c420e41420f6f4eaff7a3ffd458821787d7eaffc9143f50d5dc25a4d722'
MARK = '.veil-install.json'
LOCAL = sorted(f.parent.name for f in (SRC / 'skills').glob('local-*/SKILL.md'))
CHOICES = ['temp', 'browser', 'alerts'] + LOCAL
PRESETS = {'full': CHOICES, 'temporary': ['temp'], 'skills': ['browser'] + LOCAL, 'local': LOCAL}


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf8')


def config(path: Path, data: object) -> None:
    write(path, json.dumps(data, indent=2))


def copy(path: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, target)


def run(*args, **kwargs) -> None:
    subprocess.run(args, check=True, **kwargs)


def find_7zip() -> Path | None:
    found = shutil.which('7z') or shutil.which('7z.exe')
    if found:
        return Path(found)
    for cand in (
        Path(r'C:\Program Files\7-Zip\7z.exe'),
        Path(r'C:\Program Files (x86)\7-Zip\7z.exe'),
    ):
        if cand.is_file():
            return cand
    return None


def extract_installer_runtime(installer: Path, extract_root: Path) -> Path:
    """Safely extract only runtime\\qwen-code\\* from an NSIS installer without running it."""
    if not installer.is_file():
        raise FileNotFoundError(f'Installer not found: {installer}')
    seven_zip = find_7zip()
    if not seven_zip:
        raise RuntimeError(
            '7-Zip (7z.exe) is required to extract runtime\\qwen-code\\* safely without running the installer.'
        )
    extract_root.mkdir(parents=True, exist_ok=True)
    print(f'Extracting runtime\\qwen-code\\* from {installer.name} (installer is NOT executed)...', flush=True)
    run(
        str(seven_zip),
        'x',
        '-y',
        f'-o{extract_root}',
        str(installer),
        r'runtime\qwen-code\*',
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    runtime = extract_root / 'runtime' / 'qwen-code'
    if not (runtime / 'checksums.json').is_file():
        raise ValueError(f'Extracted installer did not contain runtime\\qwen-code\\checksums.json: {installer}')
    return runtime


def validate_veil_dir(dst: Path) -> None:
    marker = dst / MARK
    if (
        dst.is_symlink()
        or (hasattr(dst, 'is_junction') and dst.is_junction())
        or not marker.is_file()
        or json.loads(marker.read_text('utf8')) != dict(veil=1, root=str(dst))
    ):
        raise ValueError(f'Unrecognized installation at {dst}. Nothing moved or modified.')


def archive(dst: Path) -> Path:
    validate_veil_dir(dst)
    out = dst.with_name(dst.name + datetime.datetime.now().strftime('.rewound-%Y%m%d-%H%M%S-%f'))
    dst.rename(out)
    print('Preserved private files in', out)
    return out


def select(preset: str | None, custom: str | None) -> set[str]:
    if not preset and not custom:
        print('1  Full Veil (Temporary Chat, all skills, alerts)')
        print('2  Temporary Chat only')
        print('3  All skills including Brave, no Temporary Chat or alerts')
        print('4  Local skills only (no browser)')
        print('5  Custom selection')
        choice = input('Choose 1-5: ').strip()
        if choice in ('1', '2', '3', '4'):
            preset = list(PRESETS)[int(choice) - 1]
        elif choice == '5':
            for i, item in enumerate(CHOICES, 1):
                print(f'{i:2}  {item}')
            nums = input('Enter numbers separated by commas: ').split(',')
            if any(not n.strip().isdigit() or not 1 <= int(n) <= len(CHOICES) for n in nums):
                raise ValueError('Invalid component number')
            custom = ','.join(CHOICES[int(n) - 1] for n in nums)
        else:
            raise ValueError('No installation selected')
    items = PRESETS[preset] if preset else [x.strip() for x in custom.split(',')]
    if not set(items) <= set(CHOICES):
        raise ValueError('Choose from ' + ', '.join(CHOICES))
    print('Selected:', ', '.join(items))
    return set(items)


def _feature_enabled(tag: str, temp: bool, browser: bool, alerts: bool) -> bool:
    if tag == 'always':
        return True
    if tag == 'core':
        return temp or browser
    if tag == 'temp':
        return temp
    if tag == 'browser':
        return browser
    if tag == 'alerts':
        return alerts
    raise ValueError(f'Unknown patch feature tag: {tag!r}')


def _read_existing_model(dst: Path) -> str | None:
    cfg = dst / 'Profile/Qwen4-Local/Basalt-Ada/settings.json'
    if not cfg.is_file():
        return None
    try:
        data = json.loads(cfg.read_text('utf8'))
        return data['modelProviders']['openai'][0]['id']
    except Exception:
        return None


def _patch_runtime_files(
    app: Path,
    files: dict[str, str],
    py_final: Path,
    review_final: Path,
    temp: bool,
    browser: bool,
    alerts: bool,
    node: Path,
) -> list[Path]:
    patches = sorted((SRC / 'patches').glob('*.json'))
    if len(patches) != 7:
        raise ValueError(f'Incomplete patch set (expected 7, found {len(patches)})')
    server_inc = (SRC / 'chat/server.inc.js').read_text('utf8')
    client_inc = 'var VEIL_BROWSER_ENABLED=' + json.dumps(browser) + ';' + (SRC / 'chat/client.inc.js').read_text('utf8')
    patched_js: list[Path] = []
    for patch in patches:
        spec = json.loads(patch.read_text('utf8'))
        key = spec['path']
        if key not in files:
            raise ValueError(f'Patch target missing from release manifest: {key}')
        name = Path(key).name
        if name.startswith('chunk-RHLH') and not alerts:
            continue
        if name.startswith(('session-', 'chunk-I5DM')) and not temp:
            continue
        if name.startswith(('server-', 'acpAgent-')) and not (temp or browser):
            continue
        target = app / key
        data = target.read_bytes()
        edits = spec['edits']
        # Normalize to dicts sorted descending by offset so earlier offsets remain exact.
        norm = []
        for entry in edits:
            if isinstance(entry, dict):
                norm.append((entry['offset'], entry['count'], entry['text'], entry.get('feature', 'always')))
            else:
                off, cnt, txt = entry
                norm.append((off, cnt, txt, 'always'))
        for offset, count, text, tag in sorted(norm, key=lambda e: e[0], reverse=True):
            if not _feature_enabled(tag, temp, browser, alerts):
                continue
            if offset < 0 or count < 0 or offset + count > len(data):
                raise ValueError(f'Patch offset out of bounds in {key}: offset={offset}, count={count}, size={len(data)}')
            for label, path in [('PYTHON', py_final), ('REVIEW', review_final)]:
                text = text.replace('"VEIL_' + label + '"', json.dumps(path.as_posix()))
            text = text.replace('/*VEIL_SERVER*/', server_inc)
            text = text.replace('/*VEIL_CLIENT*/', client_inc)
            data = data[:offset] + text.encode('utf8') + data[offset + count:]
        if key.endswith('.js'):
            data += b'\n/* Modified by Qwen Veil. See THIRD_PARTY.md. */\n'
            run(str(node), '--input-type=module', '--check', input=data)
            patched_js.append(target)
        else:
            data += b'\n<!-- Modified by Qwen Veil -->\n'
        target.write_bytes(data)
    return patched_js


def _verify_staged(stage: Path, final_dst: Path, features: set[str]) -> None:
    """Validate every patched file, Python module, and feature invariant inside staging before swap."""
    temp = 'temp' in features
    browser = 'browser' in features
    alerts = 'alerts' in features
    q = stage / 'Profile/.qwen'
    root = stage / 'Profile/Qwen4-Local'
    marker = json.loads((stage / MARK).read_text('utf8'))
    if marker != dict(veil=1, root=str(final_dst)):
        raise ValueError('Staging marker mismatch')
    ui_cfg = json.loads((stage / 'ui.json').read_text('utf8'))
    if ui_cfg.get('browser') not in ('auto', 'brave', 'edge') or not isinstance(ui_cfg.get('offlineLock'), bool):
        raise ValueError('Invalid ui.json in staging')
    expected_skills = (set(LOCAL) & features) | ({'agent-browser'} if browser else set())
    actual_skills = {f.parent.name for f in q.glob('skills/*/SKILL.md')}
    if actual_skills != expected_skills:
        raise ValueError(f'Skill mismatch in staging: {actual_skills} != {expected_skills}')
    if (root / 'Browser').exists() != browser:
        raise ValueError('Browser folder state mismatch in staging')
    if (root / 'DocumentTools/temporary_extract.py').exists() != temp:
        raise ValueError('temporary_extract.py mismatch in staging')
    if (q / 'qwen-review-v4.py').exists() != alerts:
        raise ValueError('Alert helper mismatch in staging')
    if bool(json.loads((q / 'settings.json').read_text('utf8'))['hooks']) != alerts:
        raise ValueError('Alert hook registration mismatch in staging')
    if alerts:
        hooks = json.loads((q / 'settings.json').read_text('utf8'))['hooks']
        final_py_s = str(final_dst / 'Profile/Qwen4-Local/venv/Scripts/python.exe')
        final_rev_s = str(final_dst / 'Profile/.qwen/qwen-review-v4.py')
        for evt in ('Notification', 'PermissionRequest', 'Stop'):
            entries = hooks.get(evt, [])
            if len(entries) != 1 or len(entries[0].get('hooks', [])) != 1:
                raise ValueError(f'Missing {evt} hook in staging')
            h = entries[0]['hooks'][0]
            if h.get('command') != final_py_s or h.get('args') != ['-x', final_rev_s, 'hook']:
                raise ValueError(f'Unexpected {evt} hook path in staging')
        if not (q / 'qwen-alert-chime.wav').is_file():
            raise ValueError('Missing qwen-alert-chime.wav in staging')
    html = (stage / 'App/qwen-code/lib/web-shell/index.html').read_text('utf8')
    if '<title>Qwen Veil</title>' not in html or '?veil=1' not in html:
        raise ValueError('index.html branding/cache-bust patch check failed in staging')
    m_js = re.search(r'assets/(index-[A-Za-z0-9_-]+\.js)', html)
    if not m_js:
        raise ValueError('Could not determine main web-shell index bundle from index.html')
    js = (stage / 'App/qwen-code/lib/web-shell/assets' / m_js.group(1)).read_text('utf8')
    if ('onClick:showLocalTemporaryChat' in js) != temp:
        raise ValueError('Temporary Chat button patch check failed in staging')
    if ('.jsx(LocalBrowserPermControl,' in js) != browser:
        raise ValueError('Brave permission control patch check failed in staging')
    if (root / 'strict_proxy.py').is_file() != (temp or browser):
        raise ValueError('strict_proxy.py presence mismatch in staging')
    if temp or browser:
        if 'data-qwen-strict-tools-btn' not in js:
            raise ValueError('Strict toggle button missing from staged bundle')
        bset = json.loads((root / 'Basalt-Ada/settings.json').read_text('utf8'))
        if bset['modelProviders']['openai'][0]['baseUrl'] != 'http://127.0.0.1:18083/v1':
            raise ValueError('Basalt proxy baseUrl mismatch in staging')
    py_files = [stage / 'Veil.py']
    if temp or browser:
        py_files.append(root / 'strict_proxy.py')
    if temp:
        py_files.append(root / 'DocumentTools/temporary_extract.py')
    if alerts:
        py_files.append(q / 'qwen-review-v4.py')
    if browser:
        py_files.extend((root / 'Browser').glob('*.py'))
    for pf in py_files:
        src_text = pf.read_text('utf8')
        if pf.name == 'qwen-review-v4.py' and src_text.startswith('@echo off'):
            # Match Python's -x flag: ignore the first batch-launcher line.
            src_text = src_text.split('\n', 1)[1]
        compile(src_text, str(pf), 'exec')


def _rewrite_pyvenv_cfg(stage: Path, final_dst: Path) -> None:
    cfg = stage / 'Profile/Qwen4-Local/venv/pyvenv.cfg'
    if not cfg.is_file():
        return
    txt = cfg.read_text('utf8')
    txt = txt.replace(str(stage), str(final_dst))
    cfg.write_text(txt, encoding='utf8')


def _read_existing_ui_cfg(dst: Path) -> dict | None:
    cfg = dst / 'ui.json'
    if not cfg.is_file():
        return None
    try:
        data = json.loads(cfg.read_text('utf8'))
        if data.get('browser') in ('auto', 'brave', 'edge') and isinstance(data.get('offlineLock'), bool):
            return data
    except Exception:
        pass
    return None


def _carry_forward_user_data(backup: Path, dst: Path) -> None:
    """Copy user private directories and preferences forward after a verified atomic swap."""
    for rel in ('Conversations', 'Workspace', 'Window', 'Window-UI'):
        src_dir = backup / rel
        if src_dir.is_dir():
            dst_dir = dst / rel
            shutil.copytree(src_dir, dst_dir, dirs_exist_ok=True)
    for rel in (
        'Profile/Qwen4-Local/STRICT_TOOLS',
        'Profile/Desktop/qwen/Management/Notifications.enabled',
    ):
        src_file = backup / rel
        if src_file.is_file():
            copy(src_file, dst / rel)


def _remove_tree_quiet(path: Path) -> None:
    if not path.exists():
        return
    try:
        shutil.rmtree(path)
    except OSError as exc:
        print(f'Warning: could not remove temporary folder {path}: {exc}', file=sys.stderr)


def _rename_with_retry(src: Path, dst: Path, retries: int = 8, delay: float = 0.25) -> None:
    """Retry directory rename briefly on transient Windows Defender/indexer locks."""
    for attempt in range(retries):
        try:
            src.rename(dst)
            return
        except PermissionError:
            if attempt + 1 >= retries:
                raise
            time.sleep(delay * (attempt + 1))


def build(
    runtime: Path,
    dst: Path,
    model: str | None,
    features: set[str],
    *,
    allow_update: bool = False,
    keep_backup: bool = True,
    install_deps: bool = True,
    stage_parent: Path | None = None,
    ui_browser: str | None = None,
    offline_ui_lock: bool | None = None,
) -> Path | None:
    """Stage, patch, verify in a disposable temp folder, and atomically promote into dst."""
    temp, browser, alerts = [k in features for k in ('temp', 'browser', 'alerts')]
    if dst.is_symlink() or (hasattr(dst, 'is_junction') and dst.is_junction()):
        raise ValueError('Destination must not be a symlink or junction.')
    if dst.is_relative_to(runtime) or dst.is_relative_to(SRC):
        raise ValueError('Choose a destination outside the source and Qwen runtime.')

    updating = dst.exists()
    existing_ui: dict | None = None
    if updating:
        if not allow_update:
            raise ValueError('Destination already exists. Use --update to replace safely via staging, or choose a new folder.')
        validate_veil_dir(dst)
        if not model:
            model = _read_existing_model(dst)
        existing_ui = _read_existing_ui_cfg(dst)
    final_ui_browser = ui_browser if ui_browser is not None else (existing_ui['browser'] if existing_ui else 'auto')
    final_offline_lock = offline_ui_lock if offline_ui_lock is not None else (existing_ui['offlineLock'] if existing_ui else True)
    if not model or not re.fullmatch(r'[A-Za-z0-9._:/+-]{1,160}', model):
        raise ValueError('Enter the model ID reported by local Basalt.')

    manifest_path = runtime / 'checksums.json'
    if not manifest_path.is_file():
        raise ValueError(f'Missing checksums.json in {runtime}')
    raw = manifest_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST:
        raise ValueError(f'Expected the stock Windows x64 Qwen Code Desktop {QWEN_VERSION} release manifest.')
    files = json.loads(raw)

    # Stage on the same parent volume as dst so the final swap is an atomic rename on NTFS.
    parent = stage_parent if stage_parent is not None else dst.parent
    parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    stage = parent / f'.{dst.name}.staging-{ts}-{secrets.token_hex(3)}'
    print(f'Staging Qwen Veil {QWEN_VERSION} in disposable folder: {stage}', flush=True)

    # Final paths baked into patched files and settings.json so they match dst after atomic rename.
    final_root = dst / 'Profile/Qwen4-Local'
    final_q = dst / 'Profile/.qwen'
    final_py = final_root / 'venv/Scripts/python.exe'
    final_review = final_q / 'qwen-review-v4.py'

    backup: Path | None = None
    try:
        stage.mkdir(parents=True)
        config(stage / MARK, dict(veil=1, root=str(dst)))
        config(stage / 'features.json', sorted(features))
        config(stage / 'ui.json', dict(browser=final_ui_browser, offlineLock=bool(final_offline_lock)))

        app = stage / 'App/qwen-code'
        profile = stage / 'Profile'
        q = profile / '.qwen'
        root = profile / 'Qwen4-Local'
        stage_py = root / 'venv/Scripts/python.exe'
        stage_review = q / 'qwen-review-v4.py'
        br = root / 'Browser'
        node = app / 'node/node.exe'

        for key, digest in files.items():
            target = app / key
            copy(runtime / key, target)
            if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                raise ValueError('Not a clean release file: ' + key)
        (app / 'checksums.json').write_bytes(raw)

        _patch_runtime_files(app, files, final_py, final_review, temp, browser, alerts, node)

        for folder in (stage / 'Workspace', stage / 'Conversations', profile / 'AppData/Local/Temp', profile / 'AppData/Roaming'):
            folder.mkdir(parents=True, exist_ok=True)
        for name in ('Veil.py', 'THIRD_PARTY.md', 'README.md', 'LICENSE'):
            copy(SRC / name, stage / name)
        for name in ('Qwen-Code-LICENSE', 'Qwen-Code-NOTICE', 'agent-browser-LICENSE'):
            copy(SRC / 'licenses' / name, stage / 'licenses' / name)
        if browser:
            for name in (
                'brave_panel.py browser.py close.js duck_search.py navigation.py '
                'package.json package-lock.json privacy.json session_memory.py site_guard.py vision.py'
            ).split():
                copy(SRC / 'browser' / name, br / name)
            copy(SRC / 'skills/agent-browser/SKILL.md', q / 'skills/agent-browser/SKILL.md')
        if alerts:
            copy(SRC / 'alerts' / stage_review.name, stage_review)
        if temp:
            copy(SRC / 'chat/temporary_extract.py', root / 'DocumentTools/temporary_extract.py')
        if browser:
            vb_path = root / 'DocumentTools/qwen-bin/veil-browser.cmd'
            vb_path.parent.mkdir(parents=True, exist_ok=True)
            vb_path.write_bytes(
                b'@echo off\r\n'
                b'setlocal DisableDelayedExpansion\r\n'
                b'set "VEIL_BROWSER_AGENT=1"\r\n'
                b'"%~dp0..\\..\\venv\\Scripts\\python.exe" -B "%~dp0..\\..\\Browser\\browser.py" %*\r\n'
                b'exit /b %errorlevel%\r\n'
            )
        for skill in features.intersection(LOCAL):
            copy(SRC / 'skills' / skill / 'SKILL.md', q / 'skills' / skill / 'SKILL.md')
        hook = dict(type='command', command=str(final_py), args=['-x', str(final_review), 'hook'], timeout=35)
        config(
            q / 'settings.json',
            {
                '$version': 4,
                'hooks': {key: [dict(hooks=[hook])] for key in ('Stop', 'Notification', 'PermissionRequest') if alerts},
                'model': dict(name=model),
            },
        )
        if alerts:
            write(profile / 'Desktop/qwen/Management/Notifications.enabled', '')
            with wave.open(str(q / 'qwen-alert-chime.wav'), 'wb') as sound:
                sound.setparams((1, 2, 22050, 0, 'NONE', 'NONE'))
                sound.writeframes(
                    b''.join(
                        struct.pack('<h', int(6000 * math.sin(i * 2 * math.pi * 660 / 22050) * (1 - i / 5500)))
                        for i in range(5500)
                    )
                )
        if temp or browser:
            copy(SRC / 'chat/strict_proxy.py', root / 'strict_proxy.py')
            write(root / 'STRICT_TOOLS', 'on\n')
        provider = dict(
            id=model,
            name=model,
            baseUrl='http://127.0.0.1:18083/v1' if (temp or browser) else 'http://127.0.0.1:18082/v1',
            envKey='QWEN_LOCAL_API_KEY',
            generationConfig=dict(modalities=dict(image=True)),
        )
        config(
            root / 'Basalt-Ada/settings.json',
            dict(
                modelProviders=dict(openai=[provider]),
                security=dict(auth=dict(selectedType='openai')),
                telemetry=dict(enabled=False),
                privacy=dict(usageStatisticsEnabled=False),
                general=dict(enableAutoUpdate=False),
            ),
        )
        config(root / 'Basalt-Ada/defaults.json', {'$version': 4, 'model': dict(name=model)})

        if install_deps:
            run(sys.executable, '-I', '-m', 'venv', str(root / 'venv'))
            packages = ['websocket-client==1.8.0'] if browser else []
            if temp:
                packages.extend(['pypdf==7.4.2', 'openpyxl==3.1.5', 'et-xmlfile==2.0.0', 'defusedxml==0.7.1'])
            if packages:
                run(str(stage_py), '-I', '-m', 'pip', 'install', '--disable-pip-version-check', '--only-binary=:all:', *packages)
            if browser:
                run(
                    str(node),
                    str(app / 'node/node_modules/npm/bin/npm-cli.js'),
                    'ci',
                    '--ignore-scripts',
                    '--no-audit',
                    '--no-fund',
                    cwd=br,
                )
                if not (br / 'node_modules/@agent-browser/cli-win32-x64-msvc/bin/agent-browser.exe').is_file():
                    raise ValueError('Missing agent-browser Windows binary')
            _rewrite_pyvenv_cfg(stage, dst)

        (stage / 'Start Qwen Veil.cmd').write_bytes(
            b'@echo off\r\n"%~dp0Profile\\Qwen4-Local\\venv\\Scripts\\python.exe" -B "%~dp0Veil.py"\r\nif errorlevel 1 pause\r\n'
        )

        # Full validation BEFORE touching dst!
        _verify_staged(stage, dst, features)
        print('Staging verification passed. Promoting atomically...', flush=True)

        if updating:
            backup = dst.with_name(f'{dst.name}.backup-{ts}')
            try:
                _rename_with_retry(dst, backup, retries=3, delay=0.25)
            except OSError as exc:
                raise RuntimeError(
                    f'Could not move existing installation at {dst} (is Qwen Veil still running?). '
                    'Your current installation was NOT modified.'
                ) from exc
            try:
                _rename_with_retry(stage, dst, retries=8, delay=0.3)
            except BaseException:
                # Roll back immediately so the user never loses their working install.
                try:
                    _rename_with_retry(backup, dst, retries=8, delay=0.3)
                except OSError as rb_exc:
                    raise RuntimeError(
                        f'Promotion failed and automatic rollback could not restore {backup} -> {dst}: {rb_exc}'
                    ) from rb_exc
                raise
            try:
                _carry_forward_user_data(backup, dst)
            except Exception as exc:
                print(
                    f'Warning: Veil {QWEN_VERSION} was installed at {dst}, but copying user data from {backup} reported an error: {exc}\n'
                    f'Your original data remains safely intact inside {backup}.',
                    file=sys.stderr,
                )
            else:
                if keep_backup:
                    print(f'Carried forward Conversations, Workspace, Window/Window-UI, ui.json, and STRICT_TOOLS.\nPrevious install kept at: {backup}')
                else:
                    _remove_tree_quiet(backup)
                    backup = None
        else:
            _rename_with_retry(stage, dst, retries=8, delay=0.3)

        if alerts and install_deps:
            run(str(final_py), '-I', '-B', '-x', str(final_review), 'probe')

        print('Ready:', dst)
        return backup
    except BaseException:
        # Failure during staging, patching, dep install, or verification leaves dst untouched.
        if stage.exists():
            _remove_tree_quiet(stage)
        raise


def main() -> None:
    base = Path(os.environ['LOCALAPPDATA'])
    p = argparse.ArgumentParser(description=f'Qwen Veil installer/updater (pinned to Qwen Code Desktop {QWEN_VERSION})')
    p.add_argument('action', choices=['install', 'rewind'])
    p.add_argument('--runtime', type=Path, default=base / 'Qwen Code Desktop/runtime/qwen-code', help='Clean runtime dir or NSIS .exe installer')
    p.add_argument('--dest', type=Path, default=base / 'Qwen Veil')
    p.add_argument('--model', help='Local Basalt vision model ID (defaults to existing model on --update)')
    p.add_argument('--update', action='store_true', help='Safely update an existing Veil installation via disposable staging + atomic swap')
    p.add_argument('--no-keep-backup', action='store_true', help='Remove the timestamped backup after successful --update and data carry-forward')
    p.add_argument('--ui-browser', choices=['auto', 'brave', 'edge'], help='UI host browser (default: auto = Brave if installed, else Edge)')
    p.add_argument('--no-offline-ui-lock', action='store_true', help='Disable the default non-loopback network/DNS block on the UI window')
    options = p.add_mutually_exclusive_group()
    options.add_argument('--preset', choices=PRESETS)
    options.add_argument('--components', help='Comma-separated features: ' + ', '.join(CHOICES))
    a = p.parse_args()
    dst = a.dest.absolute()
    if a.action == 'rewind':
        archive(dst)
        return
    interactive = not a.preset and not a.components
    features = select(a.preset, a.components)
    ui_browser: str | None = a.ui_browser
    offline_ui_lock: bool | None = False if a.no_offline_ui_lock else None
    if interactive and ui_browser is None:
        pick = input('UI window browser [1=Auto (Brave preferred, offline-locked), 2=Brave, 3=Edge] (Enter=1): ').strip()
        ui_browser = {'2': 'brave', '3': 'edge'}.get(pick, 'auto')
    if interactive and offline_ui_lock is None:
        lock_ans = input('Keep UI window strictly offline / loopback-only? [Y/n] (Enter=Y): ').strip().lower()
        offline_ui_lock = lock_ans != 'n'
    model = a.model
    if not model and not (a.update and dst.exists() and _read_existing_model(dst)):
        model = input('Local Basalt vision model ID: ').strip()
    runtime_input = a.runtime.expanduser().resolve()
    try:
        if runtime_input.is_file() and runtime_input.suffix.lower() == '.exe':
            with tempfile.TemporaryDirectory(prefix='veil-extract-') as td:
                extracted = extract_installer_runtime(runtime_input, Path(td))
                build(
                    extracted,
                    dst,
                    model,
                    features,
                    allow_update=a.update,
                    keep_backup=not a.no_keep_backup,
                    ui_browser=ui_browser,
                    offline_ui_lock=offline_ui_lock,
                )
        else:
            build(
                runtime_input,
                dst,
                model,
                features,
                allow_update=a.update,
                keep_backup=not a.no_keep_backup,
                ui_browser=ui_browser,
                offline_ui_lock=offline_ui_lock,
            )
    except Exception:
        print('Installation stopped. Staging files were discarded and your existing installation was left untouched.')
        raise


if __name__ == '__main__':
    main()
