"""Build a private side-by-side copy in disposable staging first. Never patch the input runtime."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime
import gzip
import hashlib
import ipaddress
import json
import math
import os
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

SRC = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
import patch_engine  # noqa: E402
QWEN_VERSION = '0.30.9'
MANIFEST = '35eb0c420e41420f6f4eaff7a3ffd458821787d7eaffc9143f50d5dc25a4d722'
OFFICIAL_INSTALLER_NAME = 'Qwen-Code-Desktop_0.30.9_x64-setup.exe'
OFFICIAL_INSTALLER_URL = (
    'https://github.com/QwenLM/qwen-code/releases/download/'
    'desktop-v0.30.9/Qwen-Code-Desktop_0.30.9_x64-setup.exe'
)
OFFICIAL_INSTALLER_SHA256 = '3ca287dbaa0fc6a442f859e228bffc2dd07d0721d7c98bd9e3ba209521ba6b28'
OFFICIAL_INSTALLER_SIZE = 51275351
OFFICIAL_DESKTOP_EXE_SHA256 = '2f53b2a8010f9aa9d8a5c06e6521274a4d915b90b79389f4dd22a21213a71ff2'
UI_BROWSER_CHOICES = ('webview2', 'auto', 'brave', 'edge')

MARK = '.veil-install.json'
LOCAL = sorted(
    f.parent.name
    for f in (SRC / 'skills').glob('*/SKILL.md')
    if f.parent.name != 'agent-browser'
)
CHOICES = ['temp', 'browser', 'alerts', 'strict'] + LOCAL
PRESETS = {
    'full': CHOICES,
    'temporary': ['temp', 'strict'],
    'skills': ['browser', 'strict'] + LOCAL,
    'local': ['strict'] + LOCAL,
}
MODEL_ID_RE = re.compile(r'[A-Za-z0-9._:/+@ -]{1,160}')

ENGINE_PRESETS: dict[str, tuple[str, str]] = {
    'basalt': ('Basalt (default :8080)', 'http://127.0.0.1:8080'),
    'basalt-ada': ('Basalt-Ada (:18082)', 'http://127.0.0.1:18082'),
    'strata': ('Strata (:8080)', 'http://127.0.0.1:8080'),
    'lmstudio': ('LM Studio (:1234)', 'http://127.0.0.1:1234'),
    'llama-cpp': ('llama.cpp / llama-server (:8080)', 'http://127.0.0.1:8080'),
    'ollama': ('Ollama (:11434)', 'http://127.0.0.1:11434'),
    'vllm': ('vLLM (:8000)', 'http://127.0.0.1:8000'),
    'custom': ('Custom OpenAI-compatible URL', 'http://127.0.0.1:8080'),
}

_PROBE_ENDPOINTS: list[tuple[str, str, str]] = [
    ('basalt-ada', 'Basalt-Ada (:18082)', 'http://127.0.0.1:18082'),
    ('basalt', 'Basalt / Strata / llama.cpp (:8080)', 'http://127.0.0.1:8080'),
    ('lmstudio', 'LM Studio (:1234)', 'http://127.0.0.1:1234'),
    ('ollama', 'Ollama (:11434)', 'http://127.0.0.1:11434'),
    ('vllm', 'vLLM (:8000)', 'http://127.0.0.1:8000'),
]


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf8')


def config(path: Path, data: object) -> None:
    write(path, json.dumps(data, indent=2))


def copy(path: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, target)


def _copy_tree_fast(
    src_dir: Path,
    dst_dir: Path,
    *,
    ignore_names: set[str] | frozenset[str] = frozenset(),
    workers: int = 8,
) -> None:
    """Copy a directory tree using pre-created folders and parallel file copies."""
    if not src_dir.is_dir():
        return
    file_pairs: list[tuple[Path, Path]] = []
    dirs_to_make: list[Path] = [dst_dir]
    for cur_root, dirnames, filenames in os.walk(src_dir):
        if ignore_names:
            dirnames[:] = [d for d in dirnames if d not in ignore_names]
        cur_p = Path(cur_root)
        rel = cur_p.relative_to(src_dir)
        out_dir = dst_dir / rel if rel != Path('.') else dst_dir
        dirs_to_make.append(out_dir)
        for fn in filenames:
            if ignore_names and fn in ignore_names:
                continue
            sp = cur_p / fn
            if sp.is_symlink() and not sp.exists():
                continue
            file_pairs.append((sp, out_dir / fn))
    for d in dict.fromkeys(dirs_to_make):
        d.mkdir(parents=True, exist_ok=True)
    if not file_pairs:
        return
    if len(file_pairs) < 16 or workers <= 1:
        for sp, dp in file_pairs:
            shutil.copyfile(sp, dp)
        return
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for _ in pool.map(lambda pair: shutil.copyfile(pair[0], pair[1]), file_pairs):
            pass


def _can_reuse_venv(dst: Path, packages: list[str]) -> bool:
    """Return True if an existing Veil venv uses the same Python and already has every pinned package."""
    venv_dir = dst / 'Profile/Qwen4-Local/venv'
    py_exe = venv_dir / 'Scripts/python.exe'
    if not py_exe.is_file():
        return False
    marker = venv_dir / '.veil-deps.json'
    if marker.is_file():
        try:
            meta = json.loads(marker.read_text('utf8'))
            if (
                meta.get('basePrefix') == sys.base_prefix
                and meta.get('version') == sys.version
                and set(packages) <= set(meta.get('packages') or [])
            ):
                return True
        except (OSError, ValueError):
            pass
    # Fallback for older Veil installs created before .veil-deps.json existed
    cfg = venv_dir / 'pyvenv.cfg'
    if not cfg.is_file():
        return False
    try:
        cfg_txt = cfg.read_text('utf8', errors='ignore')
        home_line = next((ln for ln in cfg_txt.splitlines() if ln.lower().startswith('home') and '=' in ln), '')
        if not home_line or Path(home_line.split('=', 1)[1].strip()).resolve() != Path(sys.base_prefix).resolve():
            return False
    except OSError:
        return False
    if not packages:
        return True
    reqs = [(p.split('==', 1)[0], p.split('==', 1)[1]) for p in packages if '==' in p]
    probe = (
        'import importlib.metadata as m, json, sys; '
        'reqs = json.loads(sys.argv[1]); '
        'ok = all(m.version(n) == v for n, v in reqs); '
        'raise SystemExit(0 if ok else 1)'
    )
    try:
        res = subprocess.run(
            [str(py_exe), '-I', '-c', probe, json.dumps(reqs)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        return res.returncode == 0
    except Exception:
        return False


def _can_reuse_npm(dst: Path) -> bool:
    """Return True if existing Browser/node_modules matches the locked package-lock.json and has agent-browser.exe."""
    old_br = dst / 'Profile/Qwen4-Local/Browser'
    old_lock = old_br / 'package-lock.json'
    cur_lock = SRC / 'browser/package-lock.json'
    exe = old_br / 'node_modules/@agent-browser/cli-win32-x64-msvc/bin/agent-browser.exe'
    if not (old_lock.is_file() and cur_lock.is_file() and exe.is_file()):
        return False
    try:
        return old_lock.read_bytes() == cur_lock.read_bytes()
    except OSError:
        return False


def run(*args, **kwargs) -> None:
    if os.name == 'nt' and 'creationflags' not in kwargs:
        kwargs['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    capture = 'stdout' not in kwargs and 'stderr' not in kwargs
    if capture:
        kwargs['stdout'] = subprocess.PIPE
        kwargs['stderr'] = subprocess.STDOUT
    res = subprocess.run(args, check=False, **kwargs)
    if res.returncode != 0:
        raw = res.stderr if res.stderr else (res.stdout if capture else None)
        detail = ''
        if raw:
            detail = (raw.decode('utf8', errors='replace') if isinstance(raw, (bytes, bytearray)) else str(raw)).strip()
        if detail:
            print(detail[-1200:], file=sys.stderr, flush=True)
            brief = detail if len(detail) <= 500 else detail[:240] + '\n...\n' + detail[-240:]
            raise RuntimeError(f'{Path(str(args[0])).name} exited with code {res.returncode}: {brief}')
        raise subprocess.CalledProcessError(res.returncode, args)


def find_brave() -> Path | None:
    home = Path.home()
    cands = [
        Path(os.environ.get('ProgramFiles', '')) / 'BraveSoftware/Brave-Browser/Application/brave.exe',
        Path(os.environ.get('LOCALAPPDATA', '')) / 'BraveSoftware/Brave-Browser/Application/brave.exe',
        home / 'AppData/Local/BraveSoftware/Brave-Browser/Application/brave.exe',
        Path(os.environ.get('ProgramFiles(x86)', '')) / 'BraveSoftware/Brave-Browser/Application/brave.exe',
    ]
    for cand in cands:
        if cand.is_file():
            return cand
    return None


def find_edge() -> Path | None:
    cands = [
        Path(os.environ.get('ProgramFiles(x86)', '')) / 'Microsoft/Edge/Application/msedge.exe',
        Path(os.environ.get('ProgramFiles', '')) / 'Microsoft/Edge/Application/msedge.exe',
    ]
    for cand in cands:
        if cand.is_file():
            return cand
    return None


def find_webview2() -> bool:
    """Return True if Microsoft Edge WebView2 Runtime is installed on Windows."""
    for base_env in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA'):
        root = Path(os.environ.get(base_env, '')) / 'Microsoft/EdgeWebView/Application'
        if root.is_dir() and any(root.glob('*/msedgewebview2.exe')):
            return True
    try:
        import winreg
        subkey = r'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
        for hive, key in (
            (winreg.HKEY_LOCAL_MACHINE, subkey),
            (winreg.HKEY_CURRENT_USER, r'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'),
        ):
            try:
                with winreg.OpenKey(hive, key) as k:
                    pv, _ = winreg.QueryValueEx(k, 'pv')
                    if pv and str(pv) != '0.0.0.0':
                        return True
            except OSError:
                pass
    except Exception:
        pass
    return False


def find_desktop_exe(runtime: Path, *, require_pinned_sha: bool = True) -> Path | None:
    """Locate stock qwen-code-desktop.exe adjacent to runtime\\qwen-code."""
    cands = [
        runtime.parent.parent / 'qwen-code-desktop.exe',
        runtime.parent / 'qwen-code-desktop.exe',
    ]
    for cand in cands:
        if cand.is_file():
            try:
                if require_pinned_sha:
                    if sha256_file(cand) == OFFICIAL_DESKTOP_EXE_SHA256:
                        return cand
                else:
                    if cand.stat().st_size > 1_000_000:
                        with cand.open('rb') as fh:
                            if fh.read(2) == b'MZ':
                                return cand
            except OSError:
                pass
    return None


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


def find_winget() -> Path | None:
    found = shutil.which('winget') or shutil.which('winget.exe')
    return Path(found) if found else None


def normalize_upstream(raw: str) -> str:
    url = str(raw or '').strip()
    if not url:
        raise ValueError('Engine URL cannot be empty.')
    if not re.match(r'^https?://', url, re.I):
        url = 'http://' + url
    parts = urllib.parse.urlsplit(url)
    if parts.scheme.lower() not in ('http', 'https') or not parts.hostname:
        raise ValueError(f'Invalid engine URL: {raw!r}')
    path = parts.path.rstrip('/')
    if path.endswith('/v1'):
        path = path[:-3]
    netloc = parts.netloc
    return urllib.parse.urlunsplit((parts.scheme.lower(), netloc, path, '', '')).rstrip('/')


def is_loopback_url(url: str) -> bool:
    try:
        host = (urllib.parse.urlsplit(url).hostname or '').lower()
        return host in ('127.0.0.1', 'localhost', '::1')
    except Exception:
        return False


def is_private_lan_url(url: str) -> bool:
    try:
        host = (urllib.parse.urlsplit(url).hostname or '').lower()
        if host in ('127.0.0.1', 'localhost', '::1'):
            return False
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_link_local
    except Exception:
        return False


def _opener_for_url(url: str) -> urllib.request.OpenerDirector:
    if is_loopback_url(url) or is_private_lan_url(url):
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener()


def fetch_models(upstream: str, api_key: str = 'local', timeout: float = 1.5) -> tuple[bool, list[str], str]:
    """Query an OpenAI-compatible engine for loaded model IDs via /v1/models (with /health fallback)."""
    try:
        base = normalize_upstream(upstream)
    except ValueError as exc:
        return False, [], str(exc)
    opener = _opener_for_url(base)
    headers = {'Accept': 'application/json', 'User-Agent': 'Qwen-Veil-Setup'}
    if api_key:
        headers['Authorization'] = f'Bearer {api_key}'
    models: list[str] = []
    online = False
    detail = ''
    try:
        with opener.open(urllib.request.Request(base + '/v1/models', headers=headers), timeout=timeout) as resp:
            online = True
            data = json.loads(resp.read(2_000_000).decode('utf8', errors='replace'))
            for item in data.get('data') or []:
                mid = item.get('id') if isinstance(item, dict) else None
                if isinstance(mid, str) and mid.strip() and mid.strip() not in models:
                    models.append(mid.strip())
    except urllib.error.HTTPError as err:
        if err.code in (401, 403):
            return True, [], f'Server online at {base} (HTTP {err.code} — API key required)'
        detail = f'HTTP {err.code}'
    except Exception as exc:
        detail = str(exc)

    if not models:
        try:
            with opener.open(urllib.request.Request(base + '/health', headers=headers), timeout=timeout) as resp:
                online = True
                raw = resp.read(256_000).decode('utf8', errors='replace')
                try:
                    info = json.loads(raw)
                    m = info.get('model') if isinstance(info, dict) else None
                    if isinstance(m, str) and m.strip():
                        models.append(m.strip())
                except Exception:
                    pass
        except Exception:
            pass

    if online:
        msg = f'Online ({len(models)} model{"s" if len(models) != 1 else ""})' if models else 'Online (no loaded model reported)'
        return True, models, msg
    return False, [], detail or 'Offline'


def probe_local_engines(timeout: float = 0.5) -> list[dict]:
    """Probe standard local engine ports concurrently and return online endpoints."""
    def _check(entry: tuple[str, str, str]) -> dict | None:
        key, label, url = entry
        ok, models, msg = fetch_models(url, timeout=timeout)
        if ok:
            return {'engine': key, 'label': label, 'upstream': url, 'models': models, 'detail': msg}
        return None

    found: list[dict] = []
    with ThreadPoolExecutor(max_workers=len(_PROBE_ENDPOINTS)) as pool:
        for res in pool.map(_check, _PROBE_ENDPOINTS):
            if res:
                found.append(res)
    return found


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def is_clean_pinned_runtime_dir(runtime: Path) -> bool:
    mf = runtime / 'checksums.json'
    if not mf.is_file():
        return False
    try:
        return hashlib.sha256(mf.read_bytes()).hexdigest() == MANIFEST
    except OSError:
        return False


def is_clean_runtime_dir(runtime: Path) -> bool:
    """Fast preflight check that runtime has a valid checksums.json manifest (full SHA-256 check runs during build/check)."""
    mf = runtime / 'checksums.json'
    if not mf.is_file():
        return False
    try:
        data = json.loads(mf.read_text('utf8'))
        return isinstance(data, dict) and len(data) > 100
    except (OSError, ValueError):
        return False


def fetch_latest_desktop_release(timeout: float = 15.0) -> dict[str, object]:
    """Query GitHub Releases for the latest stable Qwen Code Desktop Windows x64 installer."""
    api_url = 'https://api.github.com/repos/QwenLM/qwen-code/releases?per_page=30'
    req = urllib.request.Request(
        api_url,
        headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'Qwen-Veil-Setup'},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        releases = json.loads(resp.read(4_000_000).decode('utf8'))
    for rel in releases:
        if not isinstance(rel, dict) or rel.get('draft') or rel.get('prerelease'):
            continue
        tag = str(rel.get('tag_name') or '')
        if not tag.startswith('desktop-v'):
            continue
        for asset in rel.get('assets') or []:
            name = str(asset.get('name') or '')
            url = str(asset.get('browser_download_url') or '')
            if not (name.startswith('Qwen-Code-Desktop_') and name.endswith('_x64-setup.exe')):
                continue
            if not url.startswith('https://github.com/QwenLM/qwen-code/releases/download/'):
                continue
            raw_digest = str(asset.get('digest') or '').strip()
            sha = raw_digest.split(':', 1)[1].lower() if raw_digest.lower().startswith('sha256:') else ''
            if tag == f'desktop-v{QWEN_VERSION}' and not sha:
                sha = OFFICIAL_INSTALLER_SHA256
            if not re.fullmatch(r'[0-9a-f]{64}', sha):
                raise ValueError(f'Latest GitHub release asset {name} did not include a valid SHA-256 digest.')
            return {
                'tag': tag,
                'version': tag.removeprefix('desktop-v'),
                'name': name,
                'url': url,
                'size': int(asset.get('size') or 0),
                'sha256': sha,
                'is_pinned': tag == f'desktop-v{QWEN_VERSION}',
            }
    raise RuntimeError('No stable Windows x64 Qwen Code Desktop release found on GitHub.')


def default_cache_dir() -> Path:
    base = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local')))
    return base / 'Qwen Veil Cache'


def find_local_installer() -> Path | None:
    """Locate an already-downloaded official 0.30.9 setup .exe without executing it."""
    candidates = [
        Path.home() / 'Downloads' / OFFICIAL_INSTALLER_NAME,
        SRC / OFFICIAL_INSTALLER_NAME,
        default_cache_dir() / OFFICIAL_INSTALLER_NAME,
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def download_official_installer(
    dest_dir: Path | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
    *,
    latest: bool = False,
) -> Path:
    """Download official Qwen Code Desktop NSIS installer (pinned 0.30.9 or latest) and verify SHA-256."""
    if latest:
        info = fetch_latest_desktop_release()
        inst_name = str(info['name'])
        inst_url = str(info['url'])
        inst_sha = str(info['sha256'])
        inst_size = int(info['size'] or OFFICIAL_INSTALLER_SIZE)
        ver_label = str(info['version'])
        if info.get('is_pinned'):
            print(f'Latest GitHub Desktop release matches pinned {QWEN_VERSION}.', flush=True)
        else:
            print(f'Latest GitHub Desktop release found: {ver_label} ({inst_name}, GitHub SHA-256 {inst_sha[:16]}...).', flush=True)
    else:
        inst_name = OFFICIAL_INSTALLER_NAME
        inst_url = OFFICIAL_INSTALLER_URL
        inst_sha = OFFICIAL_INSTALLER_SHA256
        inst_size = OFFICIAL_INSTALLER_SIZE

    target_dir = dest_dir or default_cache_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / inst_name
    if target.is_file() and sha256_file(target) == inst_sha:
        size = target.stat().st_size
        if progress_cb:
            progress_cb(size, size)
        print(f'Using verified cached installer: {target}', flush=True)
        return target

    part = target.with_name(target.name + f'.part-{secrets.token_hex(4)}')
    print(f'Downloading official {inst_name} from GitHub Releases...', flush=True)
    req = urllib.request.Request(inst_url, headers={'User-Agent': 'Qwen-Veil-Setup'})
    h = hashlib.sha256()
    downloaded = 0
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, part.open('wb') as out:
            total = int(resp.headers.get('Content-Length') or inst_size)
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                h.update(chunk)
                downloaded += len(chunk)
                if progress_cb:
                    progress_cb(downloaded, total)
        digest = h.hexdigest()
        if digest != inst_sha:
            raise ValueError(
                f'SHA-256 mismatch on downloaded {inst_name}: '
                f'expected {inst_sha}, got {digest}'
            )
        if target.exists():
            target.unlink()
        part.rename(target)
        print(f'Verified SHA-256 ({digest[:16]}...) for {target.name}.', flush=True)
        return target
    except BaseException:
        if part.exists():
            try:
                part.unlink()
            except OSError:
                pass
        raise


def extract_installer_runtime(installer: Path, extract_root: Path) -> Path:
    """Safely extract qwen-code-desktop.exe and runtime\\qwen-code\\* from an NSIS installer without running it."""
    if not installer.is_file():
        raise FileNotFoundError(f'Installer not found: {installer}')
    seven_zip = find_7zip()
    if not seven_zip:
        raise RuntimeError(
            '7-Zip (7z.exe) is required to extract runtime\\qwen-code\\* safely without running the installer. '
            'Install it via: winget install 7zip.7zip'
        )
    extract_root.mkdir(parents=True, exist_ok=True)
    print(f'Extracting qwen-code-desktop.exe and runtime\\qwen-code\\* from {installer.name} (installer is NOT executed)...', flush=True)
    run(
        str(seven_zip),
        'x',
        '-y',
        f'-o{extract_root}',
        str(installer),
        'qwen-code-desktop.exe',
        r'runtime\qwen-code\*',
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    runtime = extract_root / 'runtime' / 'qwen-code'
    if not (runtime / 'checksums.json').is_file():
        raise ValueError(f'Extracted installer did not contain runtime\\qwen-code\\checksums.json: {installer}')
    return runtime


def find_base_pythonw(dst: Path | None = None) -> Path | None:
    """Locate the real base pythonw.exe (never venv\\Scripts\\pythonw.exe) for zero-console GUI launch."""
    if dst is not None:
        cfg = dst / 'Profile/Qwen4-Local/venv/pyvenv.cfg'
        if cfg.is_file():
            try:
                for line in cfg.read_text('utf8', errors='ignore').splitlines():
                    if line.lower().startswith('home') and '=' in line:
                        cand = Path(line.split('=', 1)[1].strip()) / 'pythonw.exe'
                        if cand.is_file():
                            return cand
            except OSError:
                pass
    cand = Path(sys.base_prefix) / 'pythonw.exe'
    return cand if cand.is_file() else None


def create_desktop_shortcut(dst: Path, name: str = 'Qwen Veil') -> Path | None:
    """Create a Desktop .lnk shortcut (zero-console base pythonw.exe + native icon in WebView2 mode)."""
    target = dst / 'Start Qwen Veil.cmd'
    if not target.is_file():
        return None
    ui_cfg = _read_existing_ui_cfg(dst) or {}
    native_exe = dst / 'App/qwen-code-desktop.exe'
    use_native = ui_cfg.get('browser') == 'webview2' and native_exe.is_file()
    base_pyw = find_base_pythonw(dst) if use_native else None
    lnk_target = str(base_pyw) if (use_native and base_pyw) else str(target)
    lnk_args = f'-B "{dst / "Veil.py"}" --supervise-native' if (use_native and base_pyw) else ''
    ps = (
        "$desk = [Environment]::GetFolderPath('Desktop'); "
        "$lnk = Join-Path $desk ($env:VEIL_LNK_NAME + '.lnk'); "
        "$ws = New-Object -ComObject WScript.Shell; "
        "$s = $ws.CreateShortcut($lnk); "
        "$s.TargetPath = $env:VEIL_LNK_TARGET; "
        "if ($env:VEIL_LNK_ARGS) { $s.Arguments = $env:VEIL_LNK_ARGS }; "
        "$s.WorkingDirectory = $env:VEIL_LNK_WORKDIR; "
        "$s.Description = 'Launch Qwen Veil (isolated local Qwen Code)'; "
        "if ($env:VEIL_LNK_ICON) { $s.IconLocation = $env:VEIL_LNK_ICON }; "
        "$s.Save(); "
        "Write-Output $lnk"
    )
    env = dict(os.environ)
    env['VEIL_LNK_NAME'] = name
    env['VEIL_LNK_TARGET'] = lnk_target
    env['VEIL_LNK_ARGS'] = lnk_args
    env['VEIL_LNK_WORKDIR'] = str(dst)
    env['VEIL_LNK_ICON'] = f'{native_exe},0' if use_native else ''
    try:
        res = subprocess.run(
            ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', ps],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        out = res.stdout.strip().splitlines()
        if out:
            p = Path(out[-1].strip())
            if p.is_file():
                print('Desktop shortcut created:', p, flush=True)
                return p
    except Exception as exc:
        print(f'Warning: could not create Desktop shortcut: {exc}', file=sys.stderr)
    return None


def validate_veil_dir(dst: Path) -> None:
    marker = dst / MARK
    if (
        dst.is_symlink()
        or (hasattr(dst, 'is_junction') and dst.is_junction())
        or not marker.is_file()
    ):
        raise ValueError(f'Unrecognized installation at {dst}. Nothing moved or modified.')
    try:
        data = json.loads(marker.read_text('utf8'))
    except (OSError, ValueError) as exc:
        raise ValueError(f'Unrecognized installation at {dst}. Nothing moved or modified.') from exc
    if not isinstance(data, dict) or data.get('veil') != 1 or data.get('root') != str(dst):
        raise ValueError(f'Unrecognized installation at {dst}. Nothing moved or modified.')


def stop_veil_processes(dst: Path) -> list[str]:
    """Stop any lingering background processes scoped strictly inside a verified Veil folder."""
    prefix = str(dst.resolve()).rstrip('\\/') + '\\'
    skip_pids = {os.getpid(), os.getppid()}
    ps = (
        "$root = $env:VEIL_STOP_ROOT; "
        "$rootSlash = $root.Replace('\\', '/'); "
        "$skip = @($env:VEIL_SKIP_PIDS -split ',' | Where-Object { $_ } | ForEach-Object { [int]$_ }); "
        "$hits = @(); "
        "foreach ($p in (Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) { "
        "  if ($skip -contains [int]$p.ProcessId) { continue } "
        "  $exe = [string]$p.ExecutablePath; "
        "  $cmd = [string]$p.CommandLine; "
        "  if ($cmd -match 'veil_setup_gui\\.py|setup_veil\\.py') { continue } "
        "  $match = ($exe.StartsWith($root, [System.StringComparison]::OrdinalIgnoreCase)) "
        "    -or ($cmd.IndexOf($root, [System.StringComparison]::OrdinalIgnoreCase) -ge 0) "
        "    -or ($cmd.IndexOf($rootSlash, [System.StringComparison]::OrdinalIgnoreCase) -ge 0); "
        "  if ($match) { "
        "    try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop; $hits += ($p.Name + ' (PID ' + $p.ProcessId + ')') } catch {} "
        "  } "
        "} "
        "$hits -join '; '"
    )
    env = dict(os.environ)
    env['VEIL_STOP_ROOT'] = prefix
    env['VEIL_SKIP_PIDS'] = ','.join(str(p) for p in skip_pids if p > 0)
    try:
        res = subprocess.run(
            ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', ps],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        out = res.stdout.strip()
        if out:
            time.sleep(0.8)
            return [x.strip() for x in out.split(';') if x.strip()]
    except Exception:
        pass
    return []


def archive(dst: Path) -> Path:
    validate_veil_dir(dst)
    stopped = stop_veil_processes(dst)
    if stopped:
        print('Stopped lingering Qwen Veil background process(es):', ', '.join(stopped), flush=True)
    out = dst.with_name(dst.name + datetime.datetime.now().strftime('.rewound-%Y%m%d-%H%M%S-%f'))
    _rename_with_retry(dst, out, retries=8, delay=0.3)
    print('Preserved private files in', out)
    return out


def select(preset: str | None, custom: str | None) -> set[str]:
    if not preset and not custom:
        print('1  Full Veil (Temporary Chat, all skills, Brave, Strict proxy, alerts)')
        print('2  Temporary Chat + Strict proxy (no browser)')
        print('3  All skills including Brave + Strict proxy (no Temporary Chat or alerts)')
        print('4  Local skills + Strict proxy (no browser)')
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
    items = PRESETS[preset] if preset else [x.strip() for x in custom.split(',') if x.strip()]
    if not items or not set(items) <= set(CHOICES):
        raise ValueError('Choose from ' + ', '.join(CHOICES))
    print('Selected:', ', '.join(items))
    return set(items)


def _feature_enabled(tag: str, temp: bool, browser: bool, strict: bool, alerts: bool, widgets: bool = False) -> bool:
    if tag == 'always':
        return True
    if tag == 'core':
        return temp or browser or strict or widgets
    if tag == 'toolbar':
        return browser or strict
    if tag == 'temp':
        return temp
    if tag == 'browser':
        return browser
    if tag == 'strict':
        return strict
    if tag == 'alerts':
        return alerts
    raise ValueError(f'Unknown patch feature tag: {tag!r}')


def validate_model_id(mid: str) -> str:
    cleaned = str(mid or '').strip()
    if not cleaned or not MODEL_ID_RE.fullmatch(cleaned):
        raise ValueError(f'Invalid model ID: {mid!r}. Enter a valid model ID served by your inference engine.')
    return cleaned


def normalize_models(primary: str | None, extra: list[str] | None = None) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()
    raw_items: list[str] = []
    if primary:
        raw_items.extend(part.strip() for part in str(primary).split(',') if part.strip())
    if extra:
        for item in extra:
            raw_items.extend(part.strip() for part in str(item).split(',') if part.strip())
    for item in raw_items:
        valid = validate_model_id(item)
        if valid not in seen:
            seen.add(valid)
            ordered.append(valid)
    return ordered


def _read_existing_models(dst: Path) -> list[str]:
    cfg = dst / 'Profile/Qwen4-Local/Basalt-Ada/settings.json'
    defaults_path = dst / 'Profile/Qwen4-Local/Basalt-Ada/defaults.json'
    models: list[str] = []
    default_id = ''
    if defaults_path.is_file():
        try:
            d = json.loads(defaults_path.read_text('utf8'))
            val = (d.get('model') or {}).get('name')
            if isinstance(val, str) and val.strip():
                default_id = val.strip()
        except Exception:
            pass
    if cfg.is_file():
        try:
            data = json.loads(cfg.read_text('utf8'))
            for prov in (data.get('modelProviders') or {}).get('openai') or []:
                mid = prov.get('id') if isinstance(prov, dict) else None
                if isinstance(mid, str) and mid.strip() and mid.strip() not in models:
                    models.append(mid.strip())
        except Exception:
            pass
    if default_id and default_id in models:
        models.remove(default_id)
        models.insert(0, default_id)
    elif default_id and not models:
        models.append(default_id)
    return models


def _read_existing_model(dst: Path) -> str | None:
    models = _read_existing_models(dst)
    return models[0] if models else None


def _read_existing_features(dst: Path) -> set[str] | None:
    cfg = dst / 'features.json'
    if not cfg.is_file():
        return None
    try:
        items = set(json.loads(cfg.read_text('utf8')))
        # Backwards-compat for pre-v1.0.2 installs where strict_proxy was implicit under temp/browser
        if 'strict' not in items and (dst / 'Profile/Qwen4-Local/strict_proxy.py').is_file():
            items.add('strict')
        return items & set(CHOICES)
    except Exception:
        return None


def _read_existing_api_key(dst: Path) -> str | None:
    cfg = dst / 'Profile/Qwen4-Local/Basalt-Ada/settings.json'
    if not cfg.is_file():
        return None
    try:
        data = json.loads(cfg.read_text('utf8'))
        val = (data.get('env') or {}).get('QWEN_LOCAL_API_KEY')
        return str(val) if isinstance(val, str) and val.strip() else None
    except Exception:
        return None


def _read_existing_engine_cfg(dst: Path) -> dict | None:
    cfg = dst / 'engine.json'
    if not cfg.is_file():
        return None
    try:
        data = json.loads(cfg.read_text('utf8'))
        eng = str(data.get('engine', '')).strip()
        up = normalize_upstream(str(data.get('upstream', '')))
        auto_sync = bool(data.get('autoSyncModels', True))
        if eng and up:
            return {'engine': eng, 'upstream': up, 'autoSyncModels': auto_sync}
    except Exception:
        pass
    return None


def _patch_runtime_files(
    app: Path,
    files: dict[str, str],
    py_final: Path,
    review_final: Path,
    temp: bool,
    browser: bool,
    strict: bool,
    alerts: bool,
    node: Path,
    *,
    widgets: bool = False,
    plan: patch_engine.PatchPlan,
) -> list[Path]:
    raw_server_inc = (SRC / 'chat/server.inc.js').read_text('utf8')
    server_inc = raw_server_inc if plan.is_pinned else patch_engine.render_server_inc(raw_server_inc, plan)
    client_inc = (
        'var VEIL_BROWSER_ENABLED=' + json.dumps(browser)
        + ',VEIL_STRICT_ENABLED=' + json.dumps(strict) + ';'
        + (SRC / 'chat/client.inc.js').read_text('utf8')
    )
    patched_js: list[Path] = []

    if plan.is_pinned:
        patches = sorted((SRC / 'patches').glob('*.json'))
        if len(patches) != 8:
            raise ValueError(f'Incomplete patch set (expected 8, found {len(patches)})')
        file_specs: list[tuple[str, list[tuple[int, int, str, str]]]] = []
        for patch in patches:
            spec = json.loads(patch.read_text('utf8'))
            key = spec['path']
            if key not in files:
                raise ValueError(f'Patch target missing from release manifest: {key}')
            name = Path(key).name
            if name.startswith(('chunk-RHLH', 'chunk-2YUZ')) and not alerts:
                continue
            if name.startswith(('session-', 'chunk-I5DM')) and not temp:
                continue
            if name.startswith(('server-', 'acpAgent-')) and not (temp or browser or strict or widgets):
                continue
            norm = []
            for entry in spec['edits']:
                if isinstance(entry, dict):
                    norm.append((entry['offset'], entry['count'], entry['text'], entry.get('feature', 'always')))
                else:
                    off, cnt, txt = entry
                    norm.append((off, cnt, txt, 'always'))
            file_specs.append((key, norm))
        file_specs.extend(
            (fp.path, [(e.offset, e.count, e.text, e.feature) for e in fp.edits])
            for fp in plan.files if fp.role in ('web-fetch', 'turn-alert')
        )
    else:
        if not plan.ok:
            raise ValueError(
                'Incompatible Qwen Code Desktop runtime — dynamic offset calculation failed:\n'
                + patch_engine.format_plan_summary(plan)
            )
        file_specs = [
            (fp.path, [(e.offset, e.count, e.text, e.feature) for e in fp.edits])
            for fp in plan.files
            if fp.edits
        ]

    def _sync_sidecars(tgt: Path, buf: bytes) -> None:
        gz = tgt.with_name(tgt.name + '.gz')
        if gz.is_file():
            gz.write_bytes(gzip.compress(buf, compresslevel=6))
        for ext in ('.br', '.zst'):
            sc = tgt.with_name(tgt.name + ext)
            if sc.is_file():
                sc.unlink()

    js_to_check: list[tuple[Path, bytes]] = []
    for key, norm in file_specs:
        if key not in files:
            raise ValueError(f'Patch target missing from release manifest: {key}')
        target = app / key
        data = target.read_bytes()
        for offset, count, text, tag in sorted(norm, key=lambda e: e[0], reverse=True):
            if not _feature_enabled(tag, temp, browser, strict, alerts, widgets):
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
            js_to_check.append((target, data))
            patched_js.append(target)
        else:
            data += b'\n<!-- Modified by Qwen Veil -->\n'
            target.write_bytes(data)
            _sync_sidecars(target, data)

    def _check_and_write_js(pair: tuple[Path, bytes]) -> None:
        tgt, buf = pair
        run(str(node), '--input-type=module', '--check', input=buf)
        tgt.write_bytes(buf)
        _sync_sidecars(tgt, buf)

    if js_to_check:
        with ThreadPoolExecutor(max_workers=min(4, len(js_to_check))) as pool:
            for _ in pool.map(_check_and_write_js, js_to_check):
                pass

    # Verify dynamically resolved helper chunks actually export callable functions in Node
    if temp and plan.server_chunks.get('tokens') and plan.server_chunks.get('thresholds'):
        tok_url = (app / 'lib/chunks' / plan.server_chunks['tokens']).resolve().as_uri()
        thr_url = (app / 'lib/chunks' / plan.server_chunks['thresholds']).resolve().as_uri()
        tok_text_exp = plan.server_chunks.get('tokens_text_export', 'estimateContextTextTokens')
        tok_content_exp = plan.server_chunks.get('tokens_content_export', 'estimateContentTokens')
        thr_exp = plan.server_chunks.get('thresholds_export', 'computeThresholds')
        check_js = (
            f"const a = await import({json.dumps(tok_url)});"
            f"const b = await import({json.dumps(thr_url)});"
            f"if (typeof a[{json.dumps(tok_text_exp)}] !== 'function' || typeof a[{json.dumps(tok_content_exp)}] !== 'function') "
            "throw new Error('Missing token estimator exports');"
            f"if (typeof b[{json.dumps(thr_exp)}] !== 'function') throw new Error('Missing computeThresholds export');"
            f"const t = b[{json.dumps(thr_exp)}](131072);"
            "if (!t || typeof t.hard !== 'number') throw new Error('Unexpected computeThresholds result');"
        )
        run(str(node), '--input-type=module', '-e', check_js, stdout=subprocess.DEVNULL)

    return patched_js


def _smoke_test_staged_server(
    stage: Path,
    features: set[str],
    expected_models: list[str] | None,
) -> None:
    """Boot the staged Qwen Veil server in an isolated temp profile and verify core endpoints before swap."""
    temp = 'temp' in features
    browser = 'browser' in features
    strict = 'strict' in features
    app = stage / 'App/qwen-code'
    node = app / 'node/node.exe'
    cli_entry = app / 'lib/cli-entry.js'
    if not node.is_file() or not cli_entry.is_file():
        raise ValueError('Missing node.exe or lib/cli-entry.js in staging')

    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    token = secrets.token_urlsafe(24)
    base_url = f'http://127.0.0.1:{port}'
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def req_api(
        path: str,
        payload: object | None = None,
        *,
        auth: bool = True,
        timeout: float = 15.0,
        accept_gzip: bool = False,
    ) -> tuple[int, bytes]:
        headers = {'Origin': base_url, 'Sec-Fetch-Site': 'same-origin', 'X-Temporary-Chat': '1'}
        if auth:
            headers['Authorization'] = 'Bearer ' + token
        if accept_gzip:
            headers['Accept-Encoding'] = 'br, gzip'
        body = None
        if payload is not None:
            headers['Content-Type'] = 'application/json'
            body = json.dumps(payload).encode('utf8')
        r = urllib.request.Request(base_url + path, data=body, headers=headers)
        with opener.open(r, timeout=timeout) as resp:
            raw = resp.read()
            ce = (resp.headers.get('Content-Encoding') or '').lower()
            if ce == 'gzip':
                raw = gzip.decompress(raw)
            elif ce and ce != 'identity':
                raise RuntimeError(f'Unexpected Content-Encoding {ce!r} for {path} (stale compressed sidecar?)')
            return resp.status, raw

    with tempfile.TemporaryDirectory(prefix='veil-stage-smoke-') as td:
        troot = Path(td)
        work = troot / 'Workspace'
        conv = troot / 'Conversations'
        prof = troot / 'Profile'
        (prof / 'Qwen4-Local/Basalt-Ada').mkdir(parents=True)
        (prof / '.qwen').mkdir(parents=True)
        (prof / 'AppData/Local/Temp').mkdir(parents=True)
        (prof / 'AppData/Roaming').mkdir(parents=True)
        work.mkdir()
        conv.mkdir()
        copy(stage / 'Profile/Qwen4-Local/Basalt-Ada/settings.json', prof / 'Qwen4-Local/Basalt-Ada/settings.json')
        copy(stage / 'Profile/Qwen4-Local/Basalt-Ada/defaults.json', prof / 'Qwen4-Local/Basalt-Ada/defaults.json')
        if (stage / 'Profile/Qwen4-Local/STRICT_TOOLS').is_file():
            copy(stage / 'Profile/Qwen4-Local/STRICT_TOOLS', prof / 'Qwen4-Local/STRICT_TOOLS')
        # Empty hooks during smoke test so alerts don't pop up during install
        config(prof / '.qwen/settings.json', {'$version': 4, 'hooks': {}})

        env = {
            k: v for k, v in os.environ.items()
            if not k.upper().startswith(('QWEN_', 'OPENAI_', 'ANTHROPIC_', 'GEMINI_', 'NODE_OPTIONS'))
        }
        env.update(
            USERPROFILE=str(prof),
            HOME=str(prof),
            APPDATA=str(prof / 'AppData/Roaming'),
            LOCALAPPDATA=str(prof / 'AppData/Local'),
            TEMP=str(prof / 'AppData/Local/Temp'),
            TMP=str(prof / 'AppData/Local/Temp'),
            QWEN_CODE_SYSTEM_SETTINGS_PATH=str(prof / 'Qwen4-Local/Basalt-Ada/settings.json'),
            QWEN_CODE_SYSTEM_DEFAULTS_PATH=str(prof / 'Qwen4-Local/Basalt-Ada/defaults.json'),
            QWEN_LOCAL_API_KEY='smoke-local',
            OPENAI_API_KEY='smoke-local',
            VEIL_UPSTREAM='http://127.0.0.1:1',
            QWEN_SERVER_TOKEN=token,
            QWEN_DESKTOP_DISABLE_UPDATES='1',
            QWEN_USAGE_STATISTICS_ENABLED='false',
            QWEN_TELEMETRY_ENABLED='false',
            VEIL_TEMP='1' if temp else '0',
            VEIL_BROWSER='1' if browser else '0',
            VEIL_STRICT='1' if strict else '0',
            BASALT_DESKTOP_DUAL_REVIEW='0',
            NO_PROXY='127.0.0.1,localhost',
            no_proxy='127.0.0.1,localhost',
        )
        proc = subprocess.Popen(
            [
                str(node),
                str(cli_entry),
                'serve',
                '--hostname', '127.0.0.1',
                '--port', str(port),
                '--web',
                '--require-auth',
                '--no-token-qr',
                '--workspace', str(work),
                '--conversations-dir', str(conv),
            ],
            cwd=str(work),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        stderr_tail: list[str] = []

        def _drain_stderr() -> None:
            if not proc.stderr:
                return
            try:
                for raw_line in proc.stderr:
                    line = raw_line.decode('utf8', errors='replace').replace(token, '[hidden]').rstrip()
                    if line:
                        stderr_tail.append(line)
                        if len(stderr_tail) > 40:
                            del stderr_tail[0]
            except Exception:
                pass

        threading.Thread(target=_drain_stderr, daemon=True).start()
        try:
            ready = False
            deadline = time.monotonic() + 30.0
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(
                        f'Staged Qwen server exited early (code {proc.returncode}): ' + ' | '.join(stderr_tail[-6:])
                    )
                try:
                    st, _ = req_api('/health', timeout=3.0)
                    if st == 200:
                        ready = True
                        break
                except OSError:
                    time.sleep(0.2)
            if not ready:
                raise RuntimeError('Staged Qwen server did not become healthy within 30s: ' + ' | '.join(stderr_tail[-6:]))

            # 1. Auth gate must reject unauthenticated requests
            try:
                req_api('/health', auth=False, timeout=5.0)
                raise RuntimeError('Staged server unexpectedly accepted unauthenticated /health request')
            except urllib.error.HTTPError as err:
                if err.code not in (401, 403):
                    raise RuntimeError(f'Unexpected unauthenticated /health HTTP status: {err.code}')

            # 2. Web shell HTML & cache-busted JS bundle (test with Accept-Encoding: gzip just like WebView2/browsers)
            _, html_bytes = req_api('/', timeout=45.0, accept_gzip=True)
            html_s = html_bytes.decode('utf8', errors='replace')
            if '<title>Qwen Veil</title>' not in html_s or '?veil=1' not in html_s:
                raise RuntimeError('Staged server / response missing Qwen Veil HTML patch markers')
            m_js = re.search(r'/assets/(index-[A-Za-z0-9_-]+\.js)\?veil=1', html_s)
            if not m_js:
                raise RuntimeError('Staged server / response missing patched index-*.js?veil=1 script tag')
            _, js_bytes = req_api(f'/assets/{m_js.group(1)}?veil=1', timeout=15.0, accept_gzip=True)
            js_s = js_bytes.decode('utf8', errors='replace')
            if temp and 'onClick:showLocalTemporaryChat' not in js_s:
                raise RuntimeError('Staged server JS bundle missing Temporary Chat hook')
            if (browser or strict) and '.jsx(LocalBrowserPermControl,' not in js_s:
                raise RuntimeError('Staged server JS bundle missing toolbar control hook')

            # 3. Veil server API routes
            if temp:
                _, cat_raw = req_api('/local-temporary-chat', {'catalog': True}, timeout=15.0)
                cat = json.loads(cat_raw.decode('utf8'))
                ids = [m.get('id') for m in (cat.get('models') or []) if isinstance(m, dict)]
                if not ids:
                    raise RuntimeError(f'Staged /local-temporary-chat catalog returned no models: {cat}')
                if expected_models and expected_models[0] not in ids:
                    raise RuntimeError(f'Staged catalog missing configured model {expected_models[0]}: {ids}')
            if browser:
                _, br_raw = req_api('/local-temporary-chat', {'browserFullAccess': 'status'}, timeout=15.0)
                br_data = json.loads(br_raw.decode('utf8'))
                if 'mode' not in br_data:
                    raise RuntimeError(f'Unexpected browserFullAccess response from staged server: {br_data}')
            if strict:
                _, st_raw = req_api('/local-temporary-chat', {'strictTools': 'status'}, timeout=15.0)
                st_data = json.loads(st_raw.decode('utf8'))
                if 'enabled' not in st_data:
                    raise RuntimeError(f'Unexpected strictTools response from staged server: {st_data}')
        finally:
            if proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=5)
                except Exception:
                    try:
                        proc.kill()
                        proc.wait(timeout=3)
                    except Exception:
                        pass
            if proc.stderr:
                try:
                    proc.stderr.close()
                except Exception:
                    pass


def _verify_staged(
    stage: Path,
    final_dst: Path,
    features: set[str],
    expected_upstream: str,
    expected_models: list[str] | None = None,
    plan: patch_engine.PatchPlan | None = None,
) -> None:
    """Validate every patched file, Python module, and feature invariant inside staging before swap."""
    temp = 'temp' in features
    browser = 'browser' in features
    strict = 'strict' in features
    alerts = 'alerts' in features
    widgets = 'interactive-widgets' in features
    q = stage / 'Profile/.qwen'
    root = stage / 'Profile/Qwen4-Local'
    marker = json.loads((stage / MARK).read_text('utf8'))
    if not isinstance(marker, dict) or marker.get('veil') != 1 or marker.get('root') != str(final_dst):
        raise ValueError('Staging marker mismatch')
    ui_cfg = json.loads((stage / 'ui.json').read_text('utf8'))
    if ui_cfg.get('browser') not in UI_BROWSER_CHOICES or not isinstance(ui_cfg.get('offlineLock'), bool):
        raise ValueError('Invalid ui.json in staging')
    if ui_cfg.get('browser') == 'webview2' and not (stage / 'App/qwen-code-desktop.exe').is_file():
        raise ValueError('WebView2 native UI selected but App/qwen-code-desktop.exe missing in staging')
    eng_cfg = json.loads((stage / 'engine.json').read_text('utf8'))
    if eng_cfg.get('upstream') != expected_upstream or not eng_cfg.get('engine') or not isinstance(eng_cfg.get('autoSyncModels'), bool):
        raise ValueError('Invalid engine.json in staging')
    expected_skills = (set(LOCAL) & features) | ({'agent-browser'} if browser else set())
    actual_skills = {f.parent.name for f in q.glob('skills/*/SKILL.md')}
    if actual_skills != expected_skills:
        raise ValueError(f'Skill mismatch in staging: {actual_skills} != {expected_skills}')
    expected_libs = sorted(p.name for p in (SRC / 'chat/veil-libs').glob('*.js'))
    libs_dst = stage / 'App/qwen-code/lib/web-shell/assets/veil-libs'
    if widgets:
        if not expected_libs:
            raise ValueError('No bundled offline widget libraries found in chat/veil-libs')
        actual_libs = sorted(p.name for p in libs_dst.glob('*.js')) if libs_dst.is_dir() else []
        if actual_libs != expected_libs:
            raise ValueError(f'Offline widget libraries mismatch in staging: {actual_libs} != {expected_libs}')
    elif libs_dst.exists():
        raise ValueError('Unexpected veil-libs directory in staging when interactive-widgets is unselected')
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
        hooks_rels = [
            fp.path for fp in (plan.files if plan else [])
            if fp.role in ('chunk-hooks', 'chunk-hooks-launcher', 'chunk-hooks-supervisor')
        ] or ['lib/chunks/chunk-2YUZS2JD.js']
        for hooks_rel in hooks_rels:
            hk_js = (stage / 'App/qwen-code' / hooks_rel).read_text('utf8')
            if 'windowsHide:true' not in hk_js and 'windowsHide: true' not in hk_js:
                raise ValueError(f'Hook windowsHide patch check failed in staging ({hooks_rel})')
    html_path = stage / 'App/qwen-code/lib/web-shell/index.html'
    html_bytes = html_path.read_bytes()
    html = html_bytes.decode('utf8')
    if '<title>Qwen Veil</title>' not in html or '?veil=1' not in html:
        raise ValueError('index.html branding/cache-bust patch check failed in staging')
    html_gz = html_path.with_name(html_path.name + '.gz')
    if html_gz.is_file() and gzip.decompress(html_gz.read_bytes()) != html_bytes:
        raise ValueError('Stale index.html.gz sidecar in staging')
    for ext in ('.br', '.zst'):
        if html_path.with_name(html_path.name + ext).is_file():
            raise ValueError(f'Stale index.html{ext} sidecar in staging')
    m_js = re.search(r'assets/(index-[A-Za-z0-9_-]+\.js)', html)
    if not m_js:
        raise ValueError('Could not determine main web-shell index bundle from index.html')
    js_path = stage / 'App/qwen-code/lib/web-shell/assets' / m_js.group(1)
    js_bytes = js_path.read_bytes()
    js = js_bytes.decode('utf8')
    js_gz = js_path.with_name(js_path.name + '.gz')
    if js_gz.is_file() and gzip.decompress(js_gz.read_bytes()) != js_bytes:
        raise ValueError(f'Stale {js_gz.name} sidecar in staging')
    for ext in ('.br', '.zst'):
        if js_path.with_name(js_path.name + ext).is_file():
            raise ValueError(f'Stale {js_path.name}{ext} sidecar in staging')
    if ('onClick:showLocalTemporaryChat' in js) != temp:
        raise ValueError('Temporary Chat button patch check failed in staging')
    if ('.jsx(LocalBrowserPermControl,' in js) != (browser or strict):
        raise ValueError('Toolbar browser/strict control patch check failed in staging')
    if temp or browser or strict or widgets:
        if ('VEIL_BROWSER_ENABLED=true' in js) != browser:
            raise ValueError('VEIL_BROWSER_ENABLED flag mismatch in staged bundle')
        if ('VEIL_STRICT_ENABLED=true' in js) != strict:
            raise ValueError('VEIL_STRICT_ENABLED flag mismatch in staged bundle')
        if 'veilNormalizeMath(' not in js or 'veilRenderInteractiveBlock(' not in js:
            raise ValueError('Math normalization or interactive widget renderer hook missing in staged bundle')
    if (root / 'strict_proxy.py').is_file() != strict:
        raise ValueError('strict_proxy.py presence mismatch in staging')
    bset = json.loads((root / 'Basalt-Ada/settings.json').read_text('utf8'))
    provs = bset['modelProviders']['openai']
    if not provs:
        raise ValueError('Missing OpenAI model providers in staging')
    expected_base = 'http://127.0.0.1:18083/v1' if strict else f'{expected_upstream}/v1'
    for prov in provs:
        if prov['baseUrl'] != expected_base:
            raise ValueError(f'Model provider baseUrl mismatch in staging: {prov["baseUrl"]} != {expected_base}')
    if expected_models is not None and [p['id'] for p in provs] != expected_models:
        raise ValueError(f'Configured model list mismatch in staging: {[p["id"] for p in provs]} != {expected_models}')
    if strict:
        if 'data-qwen-strict-tools-btn' not in js:
            raise ValueError('Strict toggle button missing from staged bundle')
    py_files = [stage / 'Veil.py']
    if strict:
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
        if data.get('browser') in UI_BROWSER_CHOICES and isinstance(data.get('offlineLock'), bool):
            return data
    except Exception:
        pass
    return None


_MANAGED_SKILLS = set(LOCAL) | {'agent-browser', 'interactive-widgets'}
_QWEN_EPHEMERAL_ITEMS = {
    'cache',
    'debug',
    'tmp',
    'daemon',
    'serve',
    'scratch-workspaces',
    'review-backups',
    'settings.json',
    'skills',
    'qwen-review-v4.py',
    'qwen-alert-chime.wav',
}
_BROWSER_LOCK_NAMES = frozenset({
    'SingletonLock',
    'SingletonSocket',
    'SingletonCookie',
    'lockfile',
    'LOCK',
})


def _carry_forward_user_data(backup: Path, dst: Path) -> None:
    """Copy all user chats, memories, instructions, custom skills, workspaces, and preferences forward after swap."""
    for rel in ('Conversations', 'Workspace'):
        src_dir = backup / rel
        if src_dir.is_dir():
            _copy_tree_fast(src_dir, dst / rel)

    for rel in ('Window', 'Window-UI', 'Window-WV2', 'Profile/AppData/Roaming/com.alibaba.qwen-code'):
        src_dir = backup / rel
        if src_dir.is_dir():
            _copy_tree_fast(src_dir, dst / rel, ignore_names=_BROWSER_LOCK_NAMES)

    # Carry forward all Qwen user data in Profile/.qwen (projects, conversations, sessions,
    # memories, QWEN.md, file-history, artifacts, tasks, teams, extensions, future user dirs)
    # while skipping transient daemon/cache/log items and Veil-managed files.
    old_qwen = backup / 'Profile/.qwen'
    new_qwen = dst / 'Profile/.qwen'
    if old_qwen.is_dir():
        new_qwen.mkdir(parents=True, exist_ok=True)
        for entry in old_qwen.iterdir():
            name = entry.name
            if name.startswith('.') or name in _QWEN_EPHEMERAL_ITEMS:
                continue
            if name.lower().endswith(('.log', '.bak', '.tmp', '.lock')):
                continue
            target = new_qwen / name
            if entry.is_dir():
                _copy_tree_fast(entry, target)
            elif entry.is_file():
                copy(entry, target)

        # Carry forward any custom user-added skills without overwriting Veil's managed skills
        old_skills = old_qwen / 'skills'
        if old_skills.is_dir():
            new_skills = new_qwen / 'skills'
            for entry in old_skills.iterdir():
                if entry.name in _MANAGED_SKILLS:
                    continue
                target_skill = new_skills / entry.name
                if target_skill.exists():
                    continue
                if entry.is_dir():
                    _copy_tree_fast(entry, target_skill)
                elif entry.is_file():
                    copy(entry, target_skill)

        # Merge user preferences in Profile/.qwen/settings.json (e.g. mcpServers, ui, tools)
        # while keeping Veil's newly generated $version, hooks, and model selection.
        old_qset = old_qwen / 'settings.json'
        new_qset = new_qwen / 'settings.json'
        if old_qset.is_file() and new_qset.is_file():
            try:
                prev_cfg = json.loads(old_qset.read_text('utf8'))
                curr_cfg = json.loads(new_qset.read_text('utf8'))
                if isinstance(prev_cfg, dict) and isinstance(curr_cfg, dict):
                    merged = dict(prev_cfg)
                    merged['$version'] = curr_cfg.get('$version', 4)
                    merged['hooks'] = curr_cfg.get('hooks', {})
                    merged['model'] = curr_cfg.get('model', prev_cfg.get('model'))
                    config(new_qset, merged)
            except (OSError, ValueError):
                pass

    for rel in (
        'Profile/Qwen4-Local/STRICT_TOOLS',
        'Profile/Desktop/qwen/Management/Notifications.enabled',
    ):
        src_file = backup / rel
        if src_file.is_file():
            copy(src_file, dst / rel)

    # Preserve Isolated Brave user profile and permission flags when browser component remains enabled
    if (dst / 'Profile/Qwen4-Local/Browser').is_dir():
        old_brave_prof = backup / 'Profile/Qwen4-Local/Browser/BraveProfile'
        if old_brave_prof.is_dir():
            _copy_tree_fast(
                old_brave_prof,
                dst / 'Profile/Qwen4-Local/Browser/BraveProfile',
                ignore_names=_BROWSER_LOCK_NAMES,
            )
        for fname in ('AUTO_SAVE', 'FULL_ACCESS', 'DESTINATION'):
            src_file = backup / 'Profile/Qwen4-Local/Browser' / fname
            if src_file.is_file():
                copy(src_file, dst / 'Profile/Qwen4-Local/Browser' / fname)


def _remove_tree_quiet(path: Path) -> None:
    if not path.exists():
        return
    try:
        shutil.rmtree(path)
    except OSError as exc:
        print(f'Warning: could not remove temporary folder {path}: {exc}', file=sys.stderr)


def _prune_old_backups(dst: Path, keep: int = 1) -> list[Path]:
    """Remove older verified .backup-* siblings of dst so updates never accumulate on disk."""
    keep = max(0, int(keep))
    prefix = f'{dst.name}.backup-'
    verified: list[Path] = []
    if not dst.parent.is_dir():
        return []
    for cand in dst.parent.iterdir():
        if not cand.is_dir() or not cand.name.startswith(prefix):
            continue
        if cand.is_symlink() or (hasattr(cand, 'is_junction') and cand.is_junction()):
            continue
        marker = cand / MARK
        if not marker.is_file():
            continue
        try:
            data = json.loads(marker.read_text('utf8'))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get('veil') == 1 and data.get('root') == str(dst):
            verified.append(cand)
    # Timestamp suffix YYYYMMDD-HHMMSS-ffffff sorts newest-first in reverse lexicographical order
    verified.sort(key=lambda p: p.name, reverse=True)
    removed: list[Path] = []
    for stale in verified[keep:]:
        try:
            shutil.rmtree(stale)
            removed.append(stale)
        except OSError as exc:
            print(f'Warning: could not prune old backup {stale}: {exc}', file=sys.stderr)
    return removed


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
    max_backups: int = 1,
    install_deps: bool = True,
    stage_parent: Path | None = None,
    ui_browser: str | None = None,
    offline_ui_lock: bool | None = None,
    cloudflare_cookie_exception: bool = True,
    engine: str | None = None,
    upstream: str | None = None,
    api_key: str | None = None,
    extra_models: list[str] | None = None,
    auto_sync_models: bool | None = None,
    create_shortcut: bool = False,
    allow_missing_brave: bool = False,
    smoke_test_server: bool | None = None,
) -> Path | None:
    """Stage, patch, verify in a disposable temp folder, and atomically promote into dst."""
    temp, browser, alerts, strict, widgets = [k in features for k in ('temp', 'browser', 'alerts', 'strict', 'interactive-widgets')]
    if dst.is_symlink() or (hasattr(dst, 'is_junction') and dst.is_junction()):
        raise ValueError('Destination must not be a symlink or junction.')
    if dst.is_relative_to(runtime) or dst.is_relative_to(SRC):
        raise ValueError('Choose a destination outside the source and Qwen runtime.')

    updating = dst.exists()
    existing_ui: dict | None = None
    existing_eng: dict | None = None
    existing_key: str | None = None
    existing_models: list[str] = []
    if updating:
        if not allow_update:
            raise ValueError('Destination already exists. Use --update to replace safely via staging, or choose a new folder.')
        validate_veil_dir(dst)
        existing_models = _read_existing_models(dst)
        if not model and existing_models:
            model = existing_models[0]
        existing_ui = _read_existing_ui_cfg(dst)
        existing_eng = _read_existing_engine_cfg(dst)
        existing_key = _read_existing_api_key(dst)

    manifest_path = runtime / 'checksums.json'
    if not manifest_path.is_file():
        raise ValueError(f'Missing checksums.json in {runtime}')
    raw = manifest_path.read_bytes()
    mf_sha = hashlib.sha256(raw).hexdigest()
    is_pinned = mf_sha == MANIFEST
    files = json.loads(raw)
    if not isinstance(files, dict) or not files:
        raise ValueError(f'Invalid or empty checksums.json in {runtime}')

    # Pre-resolve all patch anchors BEFORE copying 4,200+ files so incompatible versions fail fast!
    plan = patch_engine.plan_patches(
        runtime,
        files,
        features=features,
        pinned_manifest=MANIFEST,
        manifest_sha256=mf_sha,
    )
    if not plan.ok:
        raise ValueError(
            'This Qwen Code Desktop version is not compatible with the selected Qwen Veil patches.\n'
            + patch_engine.format_plan_summary(plan)
            + '\nYour existing Veil installation was NOT modified.'
        )
    actual_ver = QWEN_VERSION if is_pinned else (plan.runtime_version or 'custom')
    if not is_pinned:
        print(
            f'Detected unpinned Qwen Code Desktop {actual_ver} — dynamically calculated '
            f'{plan.edit_count()} patch offset(s) across {len(plan.files)} file(s).',
            flush=True,
        )
        for w in plan.warnings:
            print(f'  Note: {w}', flush=True)

    desktop_exe_src = find_desktop_exe(runtime, require_pinned_sha=is_pinned)
    final_ui_browser = ui_browser if ui_browser is not None else (existing_ui['browser'] if existing_ui else 'webview2')
    if final_ui_browser == 'webview2' and not desktop_exe_src:
        print('Note: stock qwen-code-desktop.exe not found next to runtime; falling back to Browser App (Auto).', flush=True)
        final_ui_browser = 'auto'
    final_offline_lock = offline_ui_lock if offline_ui_lock is not None else (existing_ui['offlineLock'] if existing_ui else True)

    if engine:
        if engine not in ENGINE_PRESETS:
            raise ValueError('Unknown engine. Choose from: ' + ', '.join(ENGINE_PRESETS))
        final_engine = engine
    elif existing_eng:
        final_engine = existing_eng['engine']
    else:
        final_engine = 'basalt'

    if upstream:
        final_upstream = normalize_upstream(upstream)
    elif engine and engine in ENGINE_PRESETS:
        final_upstream = ENGINE_PRESETS[engine][1]
    elif existing_eng:
        final_upstream = existing_eng['upstream']
    else:
        final_upstream = ENGINE_PRESETS[final_engine][1]

    final_auto_sync = (
        bool(auto_sync_models)
        if auto_sync_models is not None
        else (bool(existing_eng.get('autoSyncModels', True)) if existing_eng else True)
    )
    final_api_key = (api_key if api_key is not None else (existing_key or 'local')).strip() or 'local'

    carry_extra = extra_models if extra_models is not None else (existing_models if updating else None)
    final_models = normalize_models(model, carry_extra)
    if not final_models:
        raise ValueError('Enter the model ID served by your local inference engine.')
    primary_model = final_models[0]

    if install_deps and not allow_missing_brave:
        if (browser or final_ui_browser == 'brave') and not find_brave():
            raise RuntimeError(
                'Brave browser is not installed, but Isolated Brave / Brave UI was selected. '
                'Install Brave first (winget install Brave.Brave) or deselect the browser component.'
            )

    # Stage on the same parent volume as dst so the final swap is an atomic rename on NTFS.
    parent = stage_parent if stage_parent is not None else dst.parent
    parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    stage = parent / f'.{dst.name}.staging-{ts}-{secrets.token_hex(3)}'
    patch_mode = 'pinned' if is_pinned else 'dynamic'
    print(f'Staging Qwen Veil (Qwen Code {actual_ver}, {patch_mode} patches) in disposable folder: {stage}', flush=True)

    # Final paths baked into patched files and settings.json so they match dst after atomic rename.
    final_root = dst / 'Profile/Qwen4-Local'
    final_q = dst / 'Profile/.qwen'
    final_py = final_root / 'venv/Scripts/python.exe'
    final_review = final_q / 'qwen-review-v4.py'

    backup: Path | None = None
    try:
        stage.mkdir(parents=True)
        config(stage / MARK, dict(veil=1, root=str(dst), qwenVersion=actual_ver, patchMode=patch_mode))
        config(stage / 'features.json', sorted(features))
        config(stage / 'ui.json', dict(browser=final_ui_browser, offlineLock=bool(final_offline_lock)))
        config(stage / 'engine.json', dict(engine=final_engine, upstream=final_upstream, autoSyncModels=final_auto_sync))

        app = stage / 'App/qwen-code'
        profile = stage / 'Profile'
        q = profile / '.qwen'
        root = profile / 'Qwen4-Local'
        stage_py = root / 'venv/Scripts/python.exe'
        stage_review = q / 'qwen-review-v4.py'
        br = root / 'Browser'
        node = app / 'node/node.exe'

        print(f'Verifying and copying {len(files)} stock runtime files...', flush=True)
        for parent_dir in {(app / k).parent for k in files}:
            parent_dir.mkdir(parents=True, exist_ok=True)

        def _copy_verified_file(item: tuple[str, str]) -> None:
            key, digest = item
            src_file = runtime / key
            if not src_file.is_file():
                raise ValueError('Missing release file: ' + key)
            buf = src_file.read_bytes()
            if hashlib.sha256(buf).hexdigest() != digest:
                raise ValueError('Not a clean release file: ' + key)
            (app / key).write_bytes(buf)

        with ThreadPoolExecutor(max_workers=8) as pool:
            for _ in pool.map(_copy_verified_file, files.items()):
                pass
        (app / 'checksums.json').write_bytes(raw)
        if desktop_exe_src:
            copy(desktop_exe_src, stage / 'App/qwen-code-desktop.exe')

        print('Applying Qwen Veil patches and verifying JavaScript syntax...', flush=True)
        _patch_runtime_files(app, files, final_py, final_review, temp, browser, strict, alerts, node, widgets=widgets, plan=plan)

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
            if not cloudflare_cookie_exception:
                privacy_path = br / 'privacy.json'
                privacy = json.loads(privacy_path.read_text(encoding='utf8'))
                exceptions = privacy['profile']['content_settings']['exceptions']
                for category in ('cookies', 'cookie_controls'):
                    exceptions[category].pop('https://challenges.cloudflare.com,*', None)
                config(privacy_path, privacy)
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
        if widgets:
            libs_src = SRC / 'chat/veil-libs'
            if not libs_src.is_dir():
                raise ValueError(f'Missing bundled offline widget libraries directory: {libs_src}')
            libs_dst = app / 'lib/web-shell/assets/veil-libs'
            libs_dst.mkdir(parents=True, exist_ok=True)
            for lib_file in sorted(libs_src.glob('*.js')):
                copy(lib_file, libs_dst / lib_file.name)
        if temp or browser or strict or widgets:
            qwen_md_parts = [
                '<!-- Math typesetting -->\n'
                'When writing mathematics, derivations, or formulas, format them cleanly like publication LaTeX:\n'
                '- Always use `$...$` for inline math and `$$...$$` on its own lines for centered display equations (never plain ASCII/Unicode math like `4444^4444`, `x^2`, or `log_10`, and never `\\(...\\)` or `\\[...\\]`).\n'
                '- Put key formulas, integrals, fractions, and multi-step derivations in centered `$$...$$` display blocks (use `\\begin{aligned}...\\end{aligned}` for aligned steps, `\\mathrm{d}x` for differentials, and `\\tag{1}` when referencing numbered equations).\n'
                '- Use concise Markdown tables when summarizing symbols, variables, or definitions.\n'
            ]
            if widgets:
                qwen_md_parts.append(
                    '<!-- Inline interactive widgets -->\n'
                    'You can render rich interactive widgets directly inline in chat using fenced blocks (no external files needed; 100% offline). Use them whenever the user asks **or** proactively when a visual or interactive aid genuinely makes an explanation, derivation, comparison, or study session clearer (skip them for quick factual Q&A or routine coding edits):\n'
                    '- ```` ```simulation ```` — self-contained offline HTML/CSS/Canvas/SVG/JS for dynamic physics, 3D WebGL, math, circuits, or algorithm demos (bundled offline globals auto-injected on use: `THREE` + `THREE.OrbitControls`, `d3`, `Chart`, `Matter`, `lucide`; use `var(--bg)`, `var(--fg)`, `var(--card)`, `var(--border)`, `var(--accent)`, no external CDN links).\n'
                    '- ```` ```quiz ```` — JSON `{"title":"...","questions":[{"question":"...","options":["..."],"answer":0,"hint":"...","explanation":"..."}]}` for practice tests or active-recall checks (supports KaTeX math in strings; escape backslashes).\n'
                    '- ```` ```flashcards ```` — JSON `{"title":"...","cards":[{"front":"...","back":"...","hint":"...","tag":"..."}]}` for study decks, formulas, or key definitions.\n'
                    '- ```` ```mermaid ```` (flowcharts/ER/sequence/state/class schemas), ```` ```echarts ```` (interactive charts), and ```` ```svg ```` (vector diagrams with `viewBox`).\n'
                )
            write(q / 'QWEN.md', '\n'.join(qwen_md_parts))
        hook = dict(type='command', command=str(final_py), args=['-x', str(final_review), 'hook'], timeout=35)
        config(
            q / 'settings.json',
            {
                '$version': 4,
                'hooks': {key: [dict(hooks=[hook])] for key in ('Stop', 'Notification', 'PermissionRequest') if alerts},
                'model': dict(name=primary_model),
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
        if strict:
            copy(SRC / 'chat/strict_proxy.py', root / 'strict_proxy.py')
            write(root / 'STRICT_TOOLS', 'on\n')
        provider_base_url = 'http://127.0.0.1:18083/v1' if strict else f'{final_upstream}/v1'
        providers = [
            dict(
                id=mid,
                name=mid,
                baseUrl=provider_base_url,
                envKey='QWEN_LOCAL_API_KEY',
                generationConfig=dict(
                    contextWindowSize=131072,
                    timeout=600000,
                    streamIdleTimeoutMs=120000,
                    maxRetries=3,
                    modalities=dict(image=True),
                ),
                capabilities=dict(
                    reasoning=dict(
                        thinking=True,
                        profile='openai-effort',
                        efforts=['low', 'high', 'xhigh'],
                        defaultEffort='xhigh',
                        disableField='enable_thinking',
                    )
                ),
            )
            for mid in final_models
        ]
        has_omni_ffmpeg = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))
        auto_hints = ['Loading installed skills via the skill tool (read-only SKILL.md lookup).']
        if browser:
            auto_hints.append('Running Veil isolated Brave wrapper (veil-browser.cmd or Browser/browser.py) for HTTPS browsing actions; never enable/disable/test.')
        config(
            root / 'Basalt-Ada/settings.json',
            {
                '$version': 4,
                'env': dict(QWEN_LOCAL_API_KEY=final_api_key),
                'modelProviders': dict(openai=providers),
                'model': dict(name=primary_model),
                'security': dict(auth=dict(selectedType='openai')),
                'telemetry': dict(enabled=False),
                'privacy': dict(usageStatisticsEnabled=False),
                'general': dict(enableAutoUpdate=False),
                'tools': dict(approvalMode='default'),
                'permissions': dict(
                    autoMode=dict(
                        classifier=dict(timeouts=dict(stage1Ms=30000, stage2Ms=60000)),
                        hints=dict(allow=auto_hints),
                    )
                ),
                'omni': dict(enabled=has_omni_ffmpeg),
            },
        )
        config(root / 'Basalt-Ada/defaults.json', {'$version': 4, 'model': dict(name=primary_model)})

        if install_deps:
            packages = ['websocket-client==1.8.0'] if browser else []
            if temp:
                packages.extend(['pypdf==7.4.2', 'openpyxl==3.1.5', 'et-xmlfile==2.0.0', 'defusedxml==0.7.1'])
            reuse_venv = updating and _can_reuse_venv(dst, packages)
            reuse_npm = updating and browser and _can_reuse_npm(dst)

            def _setup_python_env() -> None:
                if reuse_venv:
                    print('Reusing verified Python environment from existing install...', flush=True)
                    _copy_tree_fast(dst / 'Profile/Qwen4-Local/venv', root / 'venv')
                else:
                    print('Creating isolated Python environment and installing selected packages...', flush=True)
                    venv_args = [sys.executable, '-I', '-m', 'venv']
                    if not packages:
                        venv_args.append('--without-pip')
                    venv_args.append(str(root / 'venv'))
                    run(*venv_args)
                    if packages:
                        run(
                            str(stage_py),
                            '-I',
                            '-m',
                            'pip',
                            'install',
                            '--no-input',
                            '--disable-pip-version-check',
                            '--only-binary=:all:',
                            *packages,
                        )
                    _rewrite_pyvenv_cfg(stage, dst)
                config(
                    root / 'venv/.veil-deps.json',
                    dict(basePrefix=sys.base_prefix, version=sys.version, packages=sorted(packages)),
                )

            def _setup_browser_npm() -> None:
                if not browser:
                    return
                if reuse_npm:
                    print('Reusing verified agent-browser npm packages from existing install...', flush=True)
                    _copy_tree_fast(dst / 'Profile/Qwen4-Local/Browser/node_modules', br / 'node_modules')
                else:
                    print('Installing locked agent-browser npm package...', flush=True)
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

            if browser:
                with ThreadPoolExecutor(max_workers=2) as dep_pool:
                    f_py = dep_pool.submit(_setup_python_env)
                    f_npm = dep_pool.submit(_setup_browser_npm)
                    f_py.result()
                    f_npm.result()
            else:
                _setup_python_env()

        (stage / 'Start Qwen Veil.cmd').write_bytes(
            b'@echo off\r\n"%~dp0Profile\\Qwen4-Local\\venv\\Scripts\\python.exe" -B "%~dp0Veil.py" %*\r\nif errorlevel 1 pause\r\n'
        )

        # Full validation BEFORE touching dst!
        _verify_staged(stage, dst, features, final_upstream, final_models, plan=plan)
        run_smoke = (not is_pinned) if smoke_test_server is None else bool(smoke_test_server)
        if run_smoke:
            print(f'Running live headless server self-test in staging for Qwen Code {actual_ver}...', flush=True)
            _smoke_test_staged_server(stage, features, final_models)
            print('Live staging server self-test passed.', flush=True)
        print('Staging verification passed. Promoting atomically...', flush=True)

        if updating:
            stopped = stop_veil_processes(dst)
            if stopped:
                print('Stopped lingering Qwen Veil background process(es):', ', '.join(stopped), flush=True)
            backup = dst.with_name(f'{dst.name}.backup-{ts}')
            try:
                _rename_with_retry(dst, backup, retries=6, delay=0.35)
            except OSError as exc:
                raise RuntimeError(
                    f'Could not move existing installation at {dst} (a file or folder inside it is still locked). '
                    'Close any open terminal/Explorer window inside that folder and retry. Your current installation was NOT modified.'
                ) from exc
            try:
                _rename_with_retry(stage, dst, retries=8, delay=0.3)
            except BaseException:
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
                    f'Warning: Veil (Qwen Code {actual_ver}) was installed at {dst}, but copying user data from {backup} reported an error: {exc}\n'
                    f'Your original data remains safely intact inside {backup}.',
                    file=sys.stderr,
                )
            else:
                if keep_backup:
                    pruned = _prune_old_backups(dst, keep=max(1, int(max_backups)))
                    print(f'Carried forward chats, memories, QWEN.md, custom skills, MCP settings, Workspace, Window state, ui.json, engine.json, and STRICT_TOOLS.\nPrevious install kept at: {backup}')
                    if pruned:
                        print(f'Pruned {len(pruned)} older backup folder(s): ' + ', '.join(p.name for p in pruned))
                else:
                    _remove_tree_quiet(backup)
                    pruned = _prune_old_backups(dst, keep=0)
                    if pruned:
                        print(f'Pruned {len(pruned)} older backup folder(s): ' + ', '.join(p.name for p in pruned))
                    backup = None
        else:
            _rename_with_retry(stage, dst, retries=8, delay=0.3)

        if alerts and install_deps:
            run(str(final_py), '-I', '-B', '-x', str(final_review), 'probe')

        if create_shortcut:
            create_desktop_shortcut(dst)

        models_note = f'{primary_model} (+{len(final_models) - 1} more)' if len(final_models) > 1 else primary_model
        print(f'Ready: {dst}  (engine: {final_engine} @ {final_upstream}, models: {models_note})', flush=True)
        return backup
    except BaseException:
        if stage.exists():
            _remove_tree_quiet(stage)
        raise


def _interactive_choose_engine_and_model(
    dst: Path,
    updating: bool,
    engine: str | None,
    upstream: str | None,
    model: str | None,
    extra_models: list[str] | None,
    api_key: str | None,
) -> tuple[str, str, str, list[str], str]:
    detected = probe_local_engines(timeout=0.5)
    existing_eng = _read_existing_engine_cfg(dst) if updating else None
    existing_models = _read_existing_models(dst) if updating else []
    existing_model = existing_models[0] if existing_models else None
    existing_key = _read_existing_api_key(dst) if updating else None

    if not engine and not upstream:
        if detected:
            print('\nDetected running local model server(s):')
            for i, d in enumerate(detected, 1):
                m_preview = ', '.join(d['models'][:3]) if d['models'] else 'no model listed'
                print(f"  {i}  {d['label']} -> {d['upstream']}  [{m_preview}]")
        keys = list(ENGINE_PRESETS)
        print('\nSelect inference engine:')
        for i, key in enumerate(keys, 1):
            label, default_url = ENGINE_PRESETS[key]
            print(f'  {i}  {label:34s} ({default_url})')
        default_hint = detected[0]['engine'] if detected else (existing_eng['engine'] if existing_eng else 'basalt')
        pick = input(f'Choose 1-{len(keys)} or press Enter for {default_hint}: ').strip()
        if not pick:
            engine = default_hint
            upstream = detected[0]['upstream'] if (detected and detected[0]['engine'] == default_hint) else (existing_eng['upstream'] if existing_eng and existing_eng['engine'] == default_hint else ENGINE_PRESETS[engine][1])
        elif pick.isdigit() and 1 <= int(pick) <= len(keys):
            engine = keys[int(pick) - 1]
            if engine == 'custom':
                upstream = normalize_upstream(input('Enter OpenAI-compatible server URL (e.g. http://127.0.0.1:8080): ').strip())
            else:
                upstream = ENGINE_PRESETS[engine][1]
        else:
            raise ValueError('Invalid engine selection.')
    else:
        engine = engine or (existing_eng['engine'] if existing_eng else 'custom')
        upstream = normalize_upstream(upstream or ENGINE_PRESETS[engine][1])

    if api_key is None:
        if not is_loopback_url(upstream):
            api_key = input('API key for non-loopback endpoint (Enter=local): ').strip() or 'local'
        else:
            api_key = existing_key or 'local'

    collected_extra: list[str] = list(extra_models or [])
    if not model:
        ok, models, _ = fetch_models(upstream, api_key=api_key, timeout=1.2)
        if ok and models:
            print(f'\nModels reported by {upstream}:')
            for i, m in enumerate(models[:12], 1):
                print(f'  {i}  {m}')
            ans = input(f'Pick default 1-{min(len(models), 12)}, type a model ID, or press Enter for [{models[0]}]: ').strip()
            if not ans:
                model = models[0]
            elif ans.isdigit() and 1 <= int(ans) <= min(len(models), 12):
                model = models[int(ans) - 1]
            else:
                model = ans
            if len(models) > 1 and not collected_extra:
                add_all = input(f'Include all {len(models)} server models in the model switcher? [Y/n] (Enter=Y): ').strip().lower()
                if add_all != 'n':
                    collected_extra.extend(models)
        elif existing_model:
            ans = input(f'Default model ID (Enter to keep [{existing_model}]): ').strip()
            model = ans or existing_model
            if not collected_extra and len(existing_models) > 1:
                collected_extra.extend(existing_models)
        else:
            model = input(f'Default model ID served by {engine} ({upstream}): ').strip()

    if not extra_models:
        more = input('Additional model IDs (comma-separated, Enter to skip): ').strip()
        if more:
            collected_extra.extend(x.strip() for x in more.split(',') if x.strip())

    return engine, upstream, model, collected_extra, api_key


def main() -> None:
    base = Path(os.environ['LOCALAPPDATA'])
    default_runtime = base / 'Qwen Code Desktop/runtime/qwen-code'
    p = argparse.ArgumentParser(description=f'Qwen Veil installer/updater (pinned to Qwen Code Desktop {QWEN_VERSION})')
    p.add_argument('action', choices=['install', 'rewind'])
    p.add_argument('--runtime', type=Path, help='Clean runtime dir or NSIS .exe installer (auto-detected if omitted)')
    p.add_argument('--download-runtime', action='store_true', help=f'Download pinned official Qwen Code Desktop {QWEN_VERSION} from GitHub Releases (SHA-256 verified)')
    p.add_argument('--download-latest', action='store_true', help='Download the latest official Qwen Code Desktop release from GitHub Releases (GitHub SHA-256 verified + dynamic auto-patching)')
    p.add_argument('--smoke-test-server', action='store_true', help='Run the live headless staging server self-test even on pinned releases (automatic on unpinned releases)')
    p.add_argument('--dest', type=Path, default=base / 'Qwen Veil')
    p.add_argument('--engine', choices=list(ENGINE_PRESETS), help='Inference engine preset')
    p.add_argument('--upstream', help='OpenAI-compatible server base URL (e.g. http://127.0.0.1:8080)')
    p.add_argument('--api-key', help='Optional API key (defaults to "local")')
    p.add_argument('--model', help='Default model ID served by your engine (defaults to existing model on --update)')
    p.add_argument('--models', help='Comma-separated additional model IDs to include in the model switcher')
    p.add_argument('--no-auto-sync-models', action='store_true', help='Disable automatic /v1/models sync on launch and in Temporary Chat')
    p.add_argument('--update', action='store_true', help='Safely update an existing Veil installation via disposable staging + atomic swap')
    p.add_argument('--no-keep-backup', action='store_true', help='Remove timestamped backups after successful --update and data carry-forward')
    p.add_argument('--keep-backups', type=int, default=1, help='Number of recent .backup-* folders to retain after update (default: 1; older backups are pruned automatically)')
    p.add_argument('--ui-browser', choices=list(UI_BROWSER_CHOICES), help='UI window host (default: webview2 = native desktop window; fallback auto/brave/edge)')
    p.add_argument('--no-offline-ui-lock', action='store_true', help='Disable the default non-loopback network/DNS block on the UI window')
    p.add_argument('--no-cloudflare-cookie-exception', action='store_true', help='Skip the Cloudflare challenge cookie exception in Isolated Brave')
    p.add_argument('--shortcut', action='store_true', help='Create a Desktop shortcut (Qwen Veil.lnk)')
    p.add_argument('--no-shortcut', action='store_true', help='Skip creating a Desktop shortcut')
    p.add_argument('--allow-missing-brave', action='store_true', help='Proceed even if Brave browser is not detected')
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

    if 'browser' in features and not a.allow_missing_brave and not find_brave():
        print('\nWARNING: Brave browser was not found on this PC.')
        print('Isolated Brave (agent-browser) requires Brave. Install via: winget install Brave.Brave')
        if interactive:
            ans = input('Continue anyway? [y/N]: ').strip().lower()
            if ans != 'y':
                raise SystemExit('Cancelled — install Brave first or choose Local skills / Temporary Chat.')
            a.allow_missing_brave = True

    ui_browser: str | None = a.ui_browser
    offline_ui_lock: bool | None = False if a.no_offline_ui_lock else None
    cloudflare_cookie_exception = not a.no_cloudflare_cookie_exception
    auto_sync_models: bool | None = False if a.no_auto_sync_models else None
    create_sc = bool(a.shortcut)
    if interactive and ui_browser is None:
        wv_tag = 'WebView2 detected' if find_webview2() else 'WebView2 check skipped'
        pick = input(f'UI window [1=Native WebView2 ({wv_tag}), 2=Auto Browser (Brave/Edge), 3=Brave, 4=Edge] (Enter=1): ').strip()
        ui_browser = {'2': 'auto', '3': 'brave', '4': 'edge'}.get(pick, 'webview2')
    if interactive and offline_ui_lock is None:
        lock_ans = input('Keep UI window strictly offline / loopback-only? [Y/n] (Enter=Y): ').strip().lower()
        offline_ui_lock = lock_ans != 'n'
    if interactive and 'browser' in features and cloudflare_cookie_exception:
        cookie_ans = input('Allow cookies for challenges.cloudflare.com in Isolated Brave? [Y/n] (Enter=Y): ').strip().lower()
        cloudflare_cookie_exception = cookie_ans not in ('n', 'no')
    if interactive and not a.shortcut and not a.no_shortcut:
        sc_ans = input('Create a Desktop shortcut (Qwen Veil)? [Y/n] (Enter=Y): ').strip().lower()
        create_sc = sc_ans != 'n'

    cli_extra_models = [x.strip() for x in a.models.split(',') if x.strip()] if a.models else None
    updating = a.update and dst.exists()
    if interactive:
        engine, upstream, model, extra_models, api_key = _interactive_choose_engine_and_model(
            dst, updating, a.engine, a.upstream, a.model, cli_extra_models, a.api_key
        )
    else:
        engine = a.engine
        upstream = a.upstream
        model = a.model
        extra_models = cli_extra_models
        api_key = a.api_key
        if not model and not (updating and _read_existing_model(dst)):
            model = input('Model ID served by your engine: ').strip()

    runtime_input: Path | None = a.runtime.expanduser().resolve() if a.runtime else None
    download_now = bool(a.download_runtime or a.download_latest)
    download_latest = bool(a.download_latest)
    if not runtime_input and not download_now:
        if is_clean_pinned_runtime_dir(default_runtime) or is_clean_runtime_dir(default_runtime):
            runtime_input = default_runtime
        else:
            local_exe = find_local_installer()
            if local_exe:
                runtime_input = local_exe
                print(f'Auto-detected {local_exe.name} at {local_exe}', flush=True)
            elif interactive:
                print(f'\nClean Qwen Code Desktop {QWEN_VERSION} runtime was not found locally.')
                ans = input(f'Download official {OFFICIAL_INSTALLER_NAME} (51.3 MB, SHA-256 verified) from GitHub? [Y/n] (Enter=Y): ').strip().lower()
                if ans != 'n':
                    download_now = True
                else:
                    manual = input('Drag-and-drop or paste path to clean runtime folder or setup .exe: ').strip().strip('"')
                    if not manual:
                        raise SystemExit('Cancelled.')
                    runtime_input = Path(manual).expanduser().resolve()
            else:
                runtime_input = default_runtime

    smoke_flag: bool | None = True if a.smoke_test_server else None
    try:
        if download_now:
            runtime_input = download_official_installer(latest=download_latest)
        assert runtime_input is not None
        if runtime_input.is_file() and runtime_input.suffix.lower() == '.exe':
            with tempfile.TemporaryDirectory(prefix='veil-extract-') as td:
                extracted = extract_installer_runtime(runtime_input, Path(td))
                build(
                    extracted,
                    dst,
                    model,
                    features,
                    allow_update=a.update,
                    keep_backup=(not a.no_keep_backup and a.keep_backups > 0),
                    max_backups=max(0, a.keep_backups),
                    ui_browser=ui_browser,
                    offline_ui_lock=offline_ui_lock,
                    cloudflare_cookie_exception=cloudflare_cookie_exception,
                    engine=engine,
                    upstream=upstream,
                    api_key=api_key,
                    extra_models=extra_models,
                    auto_sync_models=auto_sync_models,
                    create_shortcut=create_sc,
                    allow_missing_brave=a.allow_missing_brave,
                    smoke_test_server=smoke_flag,
                )
        else:
            build(
                runtime_input,
                dst,
                model,
                features,
                allow_update=a.update,
                keep_backup=(not a.no_keep_backup and a.keep_backups > 0),
                max_backups=max(0, a.keep_backups),
                ui_browser=ui_browser,
                offline_ui_lock=offline_ui_lock,
                cloudflare_cookie_exception=cloudflare_cookie_exception,
                engine=engine,
                upstream=upstream,
                api_key=api_key,
                extra_models=extra_models,
                auto_sync_models=auto_sync_models,
                create_shortcut=create_sc,
                allow_missing_brave=a.allow_missing_brave,
                smoke_test_server=smoke_flag,
            )
    except Exception:
        print('Installation stopped. Staging files were discarded and your existing installation was left untouched.')
        raise


if __name__ == '__main__':
    main()
