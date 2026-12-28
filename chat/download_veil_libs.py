"""Download and verify pinned MIT/ISC offline JavaScript libraries for Qwen Veil interactive widgets."""
from __future__ import annotations

import argparse
import io
import shutil
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
DEFAULT_DEST = SRC_DIR / 'veil-libs'

USER_AGENT = 'QwenVeil-OfflineLibFetcher/1.0'

# Pinned MIT / ISC browser bundles.
# Each entry lists one or more parts concatenated in order (Three.js bundles core + OrbitControls).
LIBRARIES: list[dict[str, object]] = [
    {
        'file': 'three.min.js',
        'name': 'Three.js + OrbitControls',
        'version': '0.147.0',
        'license': 'MIT',
        'min_bytes': 500_000,
        'markers': ('OrbitControls', 'WebGLRenderer'),
        'tarball': 'https://registry.npmjs.org/three/-/three-0.147.0.tgz',
        'parts': [
            {
                'urls': [
                    'https://cdn.jsdelivr.net/npm/three@0.147.0/build/three.min.js',
                    'https://unpkg.com/three@0.147.0/build/three.min.js',
                    'https://cdnjs.cloudflare.com/ajax/libs/three.js/0.147.0/three.min.js',
                ],
                'tar_member': 'package/build/three.min.js',
            },
            {
                'urls': [
                    'https://cdn.jsdelivr.net/npm/three@0.147.0/examples/js/controls/OrbitControls.js',
                    'https://unpkg.com/three@0.147.0/examples/js/controls/OrbitControls.js',
                ],
                'tar_member': 'package/examples/js/controls/OrbitControls.js',
            },
        ],
    },
    {
        'file': 'd3.min.js',
        'name': 'D3.js',
        'version': '7.9.0',
        'license': 'ISC',
        'min_bytes': 200_000,
        'markers': ('selectAll', 'scaleLinear'),
        'tarball': 'https://registry.npmjs.org/d3/-/d3-7.9.0.tgz',
        'parts': [
            {
                'urls': [
                    'https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js',
                    'https://unpkg.com/d3@7.9.0/dist/d3.min.js',
                    'https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js',
                ],
                'tar_member': 'package/dist/d3.min.js',
            },
        ],
    },
    {
        'file': 'chart.min.js',
        'name': 'Chart.js',
        'version': '4.4.7',
        'license': 'MIT',
        'min_bytes': 150_000,
        'markers': ('Chart', 'register'),
        'tarball': 'https://registry.npmjs.org/chart.js/-/chart.js-4.4.7.tgz',
        'parts': [
            {
                'urls': [
                    'https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js',
                    'https://unpkg.com/chart.js@4.4.7/dist/chart.umd.min.js',
                    'https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.7/chart.umd.min.js',
                ],
                'tar_member': 'package/dist/chart.umd.min.js',
            },
        ],
    },
    {
        'file': 'matter.min.js',
        'name': 'Matter.js',
        'version': '0.20.0',
        'license': 'MIT',
        'min_bytes': 70_000,
        'markers': ('Matter', 'Bodies'),
        'tarball': 'https://registry.npmjs.org/matter-js/-/matter-js-0.20.0.tgz',
        'parts': [
            {
                'urls': [
                    'https://cdn.jsdelivr.net/npm/matter-js@0.20.0/build/matter.min.js',
                    'https://unpkg.com/matter-js@0.20.0/build/matter.min.js',
                    'https://cdnjs.cloudflare.com/ajax/libs/matter-js/0.20.0/matter.min.js',
                ],
                'tar_member': 'package/build/matter.min.js',
            },
        ],
    },
    {
        'file': 'lucide.min.js',
        'name': 'Lucide Icons',
        'version': '0.468.0',
        'license': 'ISC',
        'min_bytes': 200_000,
        'markers': ('createIcons', 'lucide'),
        'tarball': 'https://registry.npmjs.org/lucide/-/lucide-0.468.0.tgz',
        'parts': [
            {
                'urls': [
                    'https://cdn.jsdelivr.net/npm/lucide@0.468.0/dist/umd/lucide.min.js',
                    'https://unpkg.com/lucide@0.468.0/dist/umd/lucide.min.js',
                    'https://cdnjs.cloudflare.com/ajax/libs/lucide/0.468.0/umd/lucide.min.js',
                ],
                'tar_member': 'package/dist/umd/lucide.min.js',
            },
        ],
    },
]


def _fetch_bytes(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, 'status', 200)
        if status < 200 or status >= 300:
            raise urllib.error.HTTPError(url, status, 'HTTP error', resp.headers, None)
        return resp.read()


def _validate_js(raw: bytes, min_bytes: int, markers: tuple[str, ...], label: str) -> str:
    if len(raw) < min_bytes:
        raise ValueError(f'{label}: unexpectedly small ({len(raw)} bytes < {min_bytes})')
    text = raw.decode('utf-8', errors='strict')
    if text.lstrip().startswith('<'):
        raise ValueError(f'{label}: received HTML/XML instead of JavaScript')
    for marker in markers:
        if marker not in text:
            raise ValueError(f'{label}: missing expected symbol {marker!r}')
    return text


def _fetch_library(spec: dict[str, object], timeout: float) -> bytes:
    parts: list[dict[str, object]] = spec['parts']  # type: ignore[assignment]
    fetched_parts: list[bytes] = []
    errors: list[str] = []

    for part in parts:
        part_bytes: bytes | None = None
        for url in part['urls']:  # type: ignore[index]
            try:
                data = _fetch_bytes(url, timeout)
                if data.lstrip().startswith(b'<'):
                    raise ValueError('HTML response')
                part_bytes = data
                break
            except Exception as exc:
                errors.append(f'{url}: {exc}')
        if part_bytes is None:
            fetched_parts = []
            break
        fetched_parts.append(part_bytes)

    if not fetched_parts and spec.get('tarball'):
        tar_url = str(spec['tarball'])
        try:
            tgz = _fetch_bytes(tar_url, max(timeout, 30.0))
            with tarfile.open(fileobj=io.BytesIO(tgz), mode='r:gz') as tf:
                for part in parts:
                    member_name = str(part['tar_member'])
                    member = tf.extractfile(member_name)
                    if member is None:
                        raise KeyError(f'Missing {member_name} in {tar_url}')
                    fetched_parts.append(member.read())
        except Exception as exc:
            errors.append(f'{tar_url}: {exc}')

    if not fetched_parts:
        raise RuntimeError(f"Could not download {spec['file']}:\n  " + '\n  '.join(errors))

    combined = b'\n;\n'.join(fetched_parts)
    _validate_js(combined, int(spec['min_bytes']), tuple(spec['markers']), str(spec['file']))  # type: ignore[arg-type]
    return combined


def _syntax_check(node_exe: str | None, js_path: Path) -> None:
    if not node_exe:
        return
    proc = subprocess.run([node_exe, '--check', str(js_path)], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f'node --check failed for {js_path.name}: {proc.stderr.strip() or proc.stdout.strip()}')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dest', type=Path, default=DEFAULT_DEST, help='Primary destination directory (default: chat/veil-libs)')
    parser.add_argument('--also', type=Path, action='append', default=[], help='Additional directory to mirror the downloaded JS files into (repeatable)')
    parser.add_argument('--timeout', type=float, default=20.0, help='Per-request HTTP timeout in seconds')
    parser.add_argument('--node', type=str, default=None, help='Path to node.exe for --check syntax validation (auto-detected if omitted)')
    args = parser.parse_args(argv)

    node_exe = args.node or shutil.which('node')
    targets = [args.dest, *args.also]
    for d in targets:
        d.mkdir(parents=True, exist_ok=True)

    failed = 0
    for spec in LIBRARIES:
        fname = str(spec['file'])
        label = f"{spec['name']} {spec['version']} ({spec['license']})"
        print(f'Fetching {fname} — {label}...', flush=True)
        try:
            data = _fetch_library(spec, args.timeout)
            primary = args.dest / fname
            primary.write_bytes(data)
            _syntax_check(node_exe, primary)
            for extra_dir in args.also:
                (extra_dir / fname).write_bytes(data)
            print(f'  OK  {fname} ({len(data) / 1024:.1f} KiB)', flush=True)
        except Exception as exc:
            failed += 1
            print(f'  FAIL {fname}: {exc}', file=sys.stderr, flush=True)

    if failed:
        print(f'\n{failed} library download(s) failed.', file=sys.stderr)
        return 1
    print(f'\nAll {len(LIBRARIES)} offline libraries installed to: ' + ', '.join(str(t) for t in targets))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
