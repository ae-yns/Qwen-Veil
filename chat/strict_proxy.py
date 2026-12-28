"""Toggleable OpenAI-compatible strict-tool (`anyOf`) proxy for Qwen Veil.

- Listens on loopback only (default 127.0.0.1:18083).
- Upstream is any OpenAI-compatible model server (configured via --upstream; default http://127.0.0.1:18082).
- Reads flag file `<state_dir>/STRICT_TOOLS` fresh on every request:
  - Contents == "off": 100% transparent passthrough.
  - Otherwise (missing / "on", default ON): strict `anyOf` mode ON on every action turn.
- Dynamically constructs `{"type": "object", "properties": {"calls": {"type": "array", "maxItems": 4, "items": {"anyOf": [...]}}}}`
  from incoming OpenAI `tools`, splitting `skill` into mutually exclusive
  `skill_only`, `skill_args`, and `query_only` branches when applicable.
- Allows selective parallel calls (up to 4 independent file reads/writes);
  caps `skill` and shell/browser commands at 1 per turn.
- On `{"calls": []}`, forwards the original request unconstrained so prose/code
  streams normally with zero JSON-escaping quality loss.
- Automatically falls back to passthrough on schema HTTP 400, truncation, or
  invalid JSON output so chats never break.
"""
from __future__ import annotations

import argparse
import copy
import http.client
import http.server
import ipaddress
import json
import os
import re
import select
import socket
import socketserver
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

MAX_PARALLEL_CALLS = 4
SHELL_TOOL_NAMES = {'run_shell_command', 'shell', 'bash', 'execute_command', 'execute'}
SAFE_PARALLEL_TOOLS = {'read_file', 'write_file', 'glob', 'grep', 'grep_search', 'list_directory', 'ls', 'search_memory'}
STREAMABLE_WRITER_TOOLS = {'write_file', 'edit', 'create_file', 'notebook_edit'}
RICH_DESC_TOOLS = SHELL_TOOL_NAMES | {'edit', 'write_file', 'read_file', 'grep_search', 'glob', 'ask_user_question'}
CLIENT_DISCONNECT_ERRORS = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)
ANYOF_FIRST_TOOL_RE = re.compile(r'"mode"\s*:\s*"tools"\s*,\s*"calls"\s*:\s*\[\s*\{\s*"tool"\s*:\s*"([A-Za-z0-9_.-]+)"')
ANYOF_FILEPATH_RE = re.compile(r'"(?:file_path|notebook_path|path)"\s*:\s*"((?:[^"\\]|\\.)*)"')


class _ClientDisconnected(Exception):
    pass


def _is_client_closed(sock: socket.socket | None) -> bool:
    if sock is None:
        return False
    try:
        r, _, _ = select.select([sock], [], [], 0)
        if not r:
            return False
        data = sock.recv(1, socket.MSG_PEEK)
        return len(data) == 0
    except BlockingIOError:
        return False
    except OSError:
        return True


class _AbortableUpstream:
    """Upstream HTTP(S) connection that aborts immediately if the downstream client closes."""

    def __init__(
        self,
        upstream: str,
        method: str,
        path: str,
        body: bytes | None,
        headers: dict[str, str],
        client_sock: socket.socket | None,
        timeout: float = 300.0,
    ) -> None:
        self.upstream = upstream
        self.method = method
        self.path = path
        self.body = body
        self.headers = headers
        self.client_sock = client_sock
        self.timeout = timeout
        self.conn: http.client.HTTPConnection | None = None
        self.resp: http.client.HTTPResponse | None = None
        self._raw_sock: socket.socket | None = None
        self.aborted = threading.Event()
        self._done = threading.Event()

    def _force_close_conn(self) -> None:
        socks: list[socket.socket] = []
        if self._raw_sock is not None:
            socks.append(self._raw_sock)
        conn = self.conn
        if conn is not None:
            cs = getattr(conn, 'sock', None)
            if cs is not None and cs not in socks:
                socks.append(cs)
        resp = self.resp
        if resp is not None:
            rs = getattr(getattr(getattr(resp, 'fp', None), 'raw', None), '_sock', None)
            if rs is not None and rs not in socks:
                socks.append(rs)
        for sock in socks:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        self._raw_sock = None
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass

    def _watch_client(self) -> None:
        while not self._done.wait(0.12):
            if _is_client_closed(self.client_sock):
                self.aborted.set()
                self._force_close_conn()
                return

    def open(self) -> http.client.HTTPResponse:
        if _is_client_closed(self.client_sock):
            self.aborted.set()
            raise _ClientDisconnected()
        parsed = urllib.parse.urlsplit(self.upstream)
        scheme = (parsed.scheme or 'http').lower()
        host = parsed.hostname or '127.0.0.1'
        port = parsed.port or (443 if scheme == 'https' else 80)
        base_path = parsed.path.rstrip('/')
        full_path = base_path + (self.path if self.path.startswith('/') else '/' + self.path)
        if scheme == 'https':
            self.conn = http.client.HTTPSConnection(host, port, timeout=self.timeout)
        else:
            self.conn = http.client.HTTPConnection(host, port, timeout=self.timeout)
        if self.client_sock is not None:
            threading.Thread(target=self._watch_client, daemon=True).start()
        try:
            req_headers = {k: v for k, v in self.headers.items() if k.lower() != 'connection'}
            req_headers['Connection'] = 'close'
            if self.body is not None and not any(k.lower() == 'content-length' for k in req_headers):
                req_headers['Content-Length'] = str(len(self.body))
            self.conn.request(self.method, full_path, body=self.body, headers=req_headers)
            self._raw_sock = getattr(self.conn, 'sock', None)
            self.resp = self.conn.getresponse()
            if self._raw_sock is None:
                self._raw_sock = getattr(getattr(getattr(self.resp, 'fp', None), 'raw', None), '_sock', None)
            if self.aborted.is_set():
                self.close()
                raise _ClientDisconnected()
            return self.resp
        except _ClientDisconnected:
            raise
        except Exception:
            if self.aborted.is_set() or _is_client_closed(self.client_sock):
                self.aborted.set()
                self.close()
                raise _ClientDisconnected()
            self.close()
            raise

    def close(self) -> None:
        self._done.set()
        if self.resp is not None:
            try:
                self.resp.close()
            except Exception:
                pass
            self.resp = None
        self._force_close_conn()
        self.conn = None

    def __enter__(self) -> '_AbortableUpstream':
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
FORBIDDEN_BROWSER_RE = re.compile(
    r'\b(?:brave|chrome|file)://|javascript:|\bagent-browser\.exe\b|--cdp\b|\bveil-browser\.cmd\s+(?:enable|disable|test)\b',
    re.I,
)
SKILL_LINE_RE = re.compile(r'^\s*[-*]\s*([a-z][a-z0-9_-]+)\s*(?::|—|–|-)\s+', re.M)
TOOL_CALL_OPEN = '<tool_call>'
TOOL_CALL_CLOSE = '</tool_call>'
FUNC_OPEN_PREFIX = '<function='
FUNC_CLOSE = '</function>'
XML_FUNC_RE = re.compile(r'^\s*<function=([A-Za-z0-9_.-]+)\s*>', re.S)
XML_PARAM_RE = re.compile(r'<parameter=([A-Za-z0-9_.-]+)\s*>', re.S)
COMPACTION_MARKERS = (
    'produce the <state_snapshot> xml',
    'do not call tools; tool execution is disabled for this request',
    'first, reason in your <analysis> block. then, produce the <state_snapshot>',
)


def _coerce_param_value(raw_val: str, schema: dict[str, Any] | None) -> tuple[bool, Any]:
    """Coerce an extracted XML parameter string according to its JSON Schema type."""
    if not isinstance(schema, dict):
        return True, raw_val
    ptype = schema.get('type')
    types = [ptype] if isinstance(ptype, str) else (list(ptype) if isinstance(ptype, list) else [])
    if not types or 'string' in types and len(types) == 1:
        return True, raw_val
    s = raw_val.strip()
    if 'boolean' in types:
        low = s.lower()
        if low == 'true':
            return True, True
        if low == 'false':
            return True, False
    if 'integer' in types:
        if re.fullmatch(r'-?\d+', s):
            return True, int(s)
    if 'number' in types:
        try:
            return True, float(s) if ('.' in s or 'e' in s.lower()) else int(s)
        except ValueError:
            pass
    if 'array' in types or 'object' in types:
        try:
            parsed = json.loads(s)
            if ('array' in types and isinstance(parsed, list)) or ('object' in types and isinstance(parsed, dict)):
                return True, parsed
        except ValueError:
            pass
    if 'null' in types and s.lower() == 'null':
        return True, None
    if 'string' in types:
        return True, raw_val
    return False, raw_val


def _clean_xml_param_value(chunk: str) -> str:
    val = re.sub(r'</parameter>\s*$', '', chunk, flags=re.S)
    val = re.sub(r'</function>\s*$', '', val, flags=re.S)
    if '\n' in val:
        # Strip only a single outer newline next to tags so code indentation stays intact
        val = re.sub(r'^\r?\n', '', val, count=1)
        val = re.sub(r'\r?\n[ \t]*$', '', val, count=1)
        return val
    return val.strip()


def _tool_schema_map(tools: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for tool in tools:
        if not isinstance(tool, dict) or tool.get('type') != 'function':
            continue
        fn = tool.get('function') or {}
        name = fn.get('name')
        if isinstance(name, str) and name:
            params = fn.get('parameters')
            out[name] = params if isinstance(params, dict) else {'type': 'object', 'properties': {}}
    return out


def parse_leaked_tool_call(
    block: str,
    tool_schemas: dict[str, dict[str, Any]],
    has_skill_split: bool,
) -> dict[str, Any] | None:
    """Strictly parse a single `<tool_call>...</tool_call>` or bare `<function=...>...</function>` block.

    Supports both valid and malformed (single-line / missing closing tags) Qwen XML
    as well as JSON-inside-<tool_call>. Returns None if the block does not match a
    real tool with valid required arguments so prose/examples pass through untouched.
    """
    m_inner = re.fullmatch(r'\s*<tool_call>\s*(.*?)\s*</tool_call>\s*', block, re.S)
    if m_inner:
        inner = m_inner.group(1).strip()
    else:
        m_bare = re.fullmatch(r'\s*(<function=[A-Za-z0-9_.-]+\s*>.*?</function>)\s*', block, re.S)
        if not m_bare:
            return None
        inner = m_bare.group(1).strip()
    if not inner:
        return None

    name: str | None = None
    raw_args: dict[str, Any] | None = None
    from_xml = False

    if inner.startswith('{'):
        try:
            obj = json.loads(inner)
        except ValueError:
            return None
        if not isinstance(obj, dict):
            return None
        cand_name = obj.get('name') if isinstance(obj.get('name'), str) else obj.get('tool')
        if not isinstance(cand_name, str) or not cand_name:
            return None
        if 'arguments' in obj:
            a = obj['arguments']
            if isinstance(a, str):
                try:
                    a = json.loads(a)
                except ValueError:
                    return None
            if not isinstance(a, dict):
                return None
            raw_args = dict(a)
        else:
            raw_args = {k: v for k, v in obj.items() if k not in ('name', 'tool')}
        name = cand_name
    else:
        mf = XML_FUNC_RE.match(inner)
        if not mf:
            return None
        from_xml = True
        name = mf.group(1)
        body = inner[mf.end():]
        body = re.sub(r'</function>\s*$', '', body, flags=re.S)
        pm = list(XML_PARAM_RE.finditer(body))
        raw_args = {}
        if not pm:
            if body.strip():
                return None
        else:
            # Reject stray prose before the first <parameter=...>
            if body[:pm[0].start()].strip():
                return None
            for idx, m in enumerate(pm):
                pkey = m.group(1)
                v_start = m.end()
                v_end = pm[idx + 1].start() if idx + 1 < len(pm) else len(body)
                raw_args[pkey] = _clean_xml_param_value(body[v_start:v_end])

    assert name is not None and raw_args is not None

    # Validate against real request tool schemas (including split skill aliases)
    if has_skill_split and name in ('query_skills', 'load_skill', 'run_skill_args'):
        req_keys = {'query_skills': ['query'], 'load_skill': ['skill'], 'run_skill_args': ['skill', 'args']}[name]
        if not all(isinstance(raw_args.get(k), str) and raw_args[k].strip() for k in req_keys):
            return None
        return {'tool': name, **{k: raw_args[k].strip() for k in req_keys}}

    if name not in tool_schemas:
        return None

    schema = tool_schemas[name]
    props = schema.get('properties') if isinstance(schema.get('properties'), dict) else {}
    required = list(schema.get('required') or [])
    coerced: dict[str, Any] = {}
    for k, v in raw_args.items():
        pspec = props.get(k) if isinstance(props, dict) else None
        if props and k not in props and schema.get('additionalProperties') is False:
            return None
        if from_xml and isinstance(v, str):
            ok, val = _coerce_param_value(v, pspec)
            if not ok:
                return None
            coerced[k] = val
        else:
            coerced[k] = v
    for rkey in required:
        if rkey not in coerced:
            return None
        if isinstance(coerced[rkey], str) and not coerced[rkey] and rkey != 'content':
            return None
    return {'tool': name, 'arguments': coerced}


def _canonical_tool_sig(tc: dict[str, Any]) -> tuple[str, str]:
    fn = tc.get('function') or {}
    name = str(fn.get('name') or '')
    raw_a = fn.get('arguments') or '{}'
    try:
        canon = json.dumps(json.loads(raw_a) if isinstance(raw_a, str) else raw_a, sort_keys=True, ensure_ascii=False)
    except Exception:
        canon = str(raw_a).strip()
    return (name, canon)


def _partial_tag_suffix_len(text: str, tag: str) -> int:
    """Return length of longest suffix of `text` that is a proper prefix of `tag`."""
    max_k = min(len(text), len(tag) - 1)
    for k in range(max_k, 0, -1):
        if text.endswith(tag[:k]):
            return k
    return 0


class LeakedToolCallFilter:
    """Zero-latency streaming filter that recovers valid leaked `<tool_call>...</tool_call>`
    and bare `<function=...>...</function>` blocks.

    - Streams plain text immediately unless `<tool_call>` or `<function=` (or boundary prefix) appears.
    - Tracks fenced code blocks (``` / ~~~) and inline backticks so documentation/code examples pass untouched.
    - Validates every block strictly against the request's tool schemas and `normalize_and_cap_calls()`.
    - Recovers unclosed valid `<tool_call>`/`<function=` blocks at end-of-stream and drops broken known-tool XML tails.
    """

    def __init__(
        self,
        tools: list[dict[str, Any]],
        has_skill_split: bool,
        state: 'StrictProxyState',
    ) -> None:
        self.tool_schemas = _tool_schema_map(tools)
        self.valid_names = set(self.tool_schemas)
        self.has_skill_split = has_skill_split
        self.state = state
        self.in_fence: str | None = None
        self.in_inline_code = False
        self.at_line_start = True
        self.line_prefix = ''
        self.capturing: str | None = None  # 'tool_call' or 'function'
        self.capture_buf = ''
        self.tail_buf = ''
        self.pending_raw_calls: list[dict[str, Any]] = []

    def _is_known_tool_name(self, name: str) -> bool:
        if name in self.valid_names:
            return True
        return self.has_skill_split and name in ('query_skills', 'load_skill', 'run_skill_args')

    def _update_md_state(self, text: str) -> None:
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if ch == '\n':
                self.at_line_start = True
                self.line_prefix = ''
                self.in_inline_code = False
                i += 1
                continue
            if self.at_line_start:
                self.line_prefix += ch
                stripped = self.line_prefix.lstrip(' ')
                if len(self.line_prefix) - len(stripped) <= 3 and stripped in ('```', '~~~'):
                    if self.in_fence is None:
                        self.in_fence = stripped
                    elif self.in_fence == stripped:
                        self.in_fence = None
                    self.at_line_start = False
                elif stripped and not ('```'.startswith(stripped) or '~~~'.startswith(stripped)):
                    self.at_line_start = False
                    if self.in_fence is None and ch == '`':
                        self.in_inline_code = not self.in_inline_code
                i += 1
                continue
            if self.in_fence is None and ch == '`':
                self.in_inline_code = not self.in_inline_code
            i += 1

    def feed(self, text: str) -> str:
        if not text:
            return ''
        data = self.tail_buf + text
        self.tail_buf = ''
        emit_parts: list[str] = []

        while data:
            if self.capturing == 'tool_call':
                self.capture_buf += data
                data = ''
                close_idx = self.capture_buf.find(TOOL_CALL_CLOSE)
                if close_idx != -1:
                    end_pos = close_idx + len(TOOL_CALL_CLOSE)
                    block = self.capture_buf[:end_pos]
                    data = self.capture_buf[end_pos:]
                    self.capture_buf = ''
                    self.capturing = None
                    parsed = parse_leaked_tool_call(block, self.tool_schemas, self.has_skill_split)
                    if parsed is not None:
                        self.pending_raw_calls.append(parsed)
                    else:
                        self._update_md_state(block)
                        emit_parts.append(block)
                    continue
                after_open = self.capture_buf[len(TOOL_CALL_OPEN):].lstrip()
                if after_open and not (
                    after_open.startswith('{')
                    or after_open.startswith(FUNC_OPEN_PREFIX)
                    or FUNC_OPEN_PREFIX.startswith(after_open)
                ):
                    flushed = self.capture_buf
                    self.capture_buf = ''
                    self.capturing = None
                    self._update_md_state(TOOL_CALL_OPEN)
                    emit_parts.append(TOOL_CALL_OPEN)
                    data = flushed[len(TOOL_CALL_OPEN):]
                    continue
                if len(self.capture_buf) > 65536:
                    flushed = self.capture_buf
                    self.capture_buf = ''
                    self.capturing = None
                    self._update_md_state(flushed)
                    emit_parts.append(flushed)
                break

            if self.capturing == 'function':
                self.capture_buf += data
                data = ''
                # Validate header `<function=NAME>` as soon as `>` arrives
                gt_idx = self.capture_buf.find('>')
                if gt_idx != -1:
                    fn_name = self.capture_buf[len(FUNC_OPEN_PREFIX):gt_idx].strip()
                    if not fn_name or not self._is_known_tool_name(fn_name):
                        flushed = self.capture_buf
                        self.capture_buf = ''
                        self.capturing = None
                        self._update_md_state(FUNC_OPEN_PREFIX)
                        emit_parts.append(FUNC_OPEN_PREFIX)
                        data = flushed[len(FUNC_OPEN_PREFIX):]
                        continue
                elif len(self.capture_buf) > 128 or '\n' in self.capture_buf:
                    flushed = self.capture_buf
                    self.capture_buf = ''
                    self.capturing = None
                    self._update_md_state(FUNC_OPEN_PREFIX)
                    emit_parts.append(FUNC_OPEN_PREFIX)
                    data = flushed[len(FUNC_OPEN_PREFIX):]
                    continue

                close_idx = self.capture_buf.find(FUNC_CLOSE)
                if close_idx != -1:
                    end_pos = close_idx + len(FUNC_CLOSE)
                    block = self.capture_buf[:end_pos]
                    data = self.capture_buf[end_pos:]
                    self.capture_buf = ''
                    self.capturing = None
                    parsed = parse_leaked_tool_call(block, self.tool_schemas, self.has_skill_split)
                    if parsed is not None:
                        self.pending_raw_calls.append(parsed)
                    else:
                        self._update_md_state(block)
                        emit_parts.append(block)
                    continue
                if len(self.capture_buf) > 65536:
                    flushed = self.capture_buf
                    self.capture_buf = ''
                    self.capturing = None
                    self._update_md_state(flushed)
                    emit_parts.append(flushed)
                break

            tc_idx = data.find(TOOL_CALL_OPEN)
            fn_idx = data.find(FUNC_OPEN_PREFIX)
            candidates = [(idx, kind) for idx, kind in ((tc_idx, 'tool_call'), (fn_idx, 'function')) if idx != -1]
            if candidates:
                open_idx, kind = min(candidates, key=lambda pair: pair[0])
                tag = TOOL_CALL_OPEN if kind == 'tool_call' else FUNC_OPEN_PREFIX
                before = data[:open_idx]
                if before:
                    self._update_md_state(before)
                    emit_parts.append(before)
                if self.in_fence is not None or self.in_inline_code:
                    self._update_md_state(tag)
                    emit_parts.append(tag)
                    data = data[open_idx + len(tag):]
                    continue
                self.capturing = kind
                self.capture_buf = tag
                data = data[open_idx + len(tag):]
                continue

            # Hold only the longest possible partial tag prefix at chunk boundary
            keep = max(
                _partial_tag_suffix_len(data, TOOL_CALL_OPEN),
                _partial_tag_suffix_len(data, FUNC_OPEN_PREFIX),
            )
            if keep:
                safe = data[:-keep]
                self.tail_buf = data[-keep:]
            else:
                safe = data
            if safe:
                self._update_md_state(safe)
                emit_parts.append(safe)
            data = ''

        return ''.join(emit_parts)

    def finalize(self, native_tool_calls: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
        """Flush any unclosed buffer and return (remaining_text, deduplicated_recovered_tool_calls)."""
        rem_text = ''
        if self.capturing:
            buf = self.capture_buf
            kind = self.capturing
            self.capture_buf = ''
            self.capturing = None
            # Try recovering an unclosed tool call ONLY when its inner structure finished cleanly
            # (e.g., missing only `</tool_call>` after `</function>` or `}`), never mid-parameter truncations.
            stripped_buf = buf.rstrip()
            parsed = None
            if kind == 'tool_call' and (stripped_buf.endswith(FUNC_CLOSE) or stripped_buf.endswith('}')):
                parsed = parse_leaked_tool_call(buf + TOOL_CALL_CLOSE, self.tool_schemas, self.has_skill_split)
            elif kind == 'function' and (stripped_buf.endswith('</parameter>') or ('<parameter=' not in buf and stripped_buf.endswith('>'))):
                parsed = parse_leaked_tool_call(buf + FUNC_CLOSE, self.tool_schemas, self.has_skill_split)
            if parsed is not None:
                self.pending_raw_calls.append(parsed)
            else:
                # Drop obvious truncated known-tool XML leak tails instead of leaking raw markup to the UI
                m_known = re.match(r'^\s*(?:<tool_call>\s*)?<function=([A-Za-z0-9_.-]+)\s*>', buf, re.S)
                if not (m_known and self._is_known_tool_name(m_known.group(1)) and ('<parameter=' in buf or kind == 'tool_call')):
                    rem_text = buf
        if self.tail_buf:
            rem_text += self.tail_buf
            self.tail_buf = ''

        if not self.pending_raw_calls:
            return rem_text, []

        local_stats = {'capped_skill': 0, 'capped_shell': 0, 'capped_mixed': 0, 'blocked_browser': 0, 'parallel_batches': 0}
        recovered, _blocked = normalize_and_cap_calls(
            self.pending_raw_calls,
            self.valid_names,
            self.has_skill_split,
            local_stats,
        )
        for k, v in local_stats.items():
            if v:
                self.state.inc(k, v)

        native_sigs = {_canonical_tool_sig(tc) for tc in native_tool_calls}
        final_calls: list[dict[str, Any]] = []
        seen_sigs = set(native_sigs)
        for tc in recovered:
            sig = _canonical_tool_sig(tc)
            if sig in seen_sigs:
                self.state.inc('deduped_xml_leaks')
                continue
            seen_sigs.add(sig)
            final_calls.append(tc)

        if final_calls:
            self.state.inc('recovered_xml_calls', len(final_calls))
        return rem_text, final_calls

STRICT_ADDENDUM = (
    'Choose JSON mode="chat" (no tool needed) or mode="tools" with 1 to 4 calls.\n'
    '- mode="chat": choose {"mode":"chat"} for plain conversation/explanations/comparisons/refusals, OR once EVERY requested step (including edits, commands, and verification) is complete. Do NOT stop early to explain a finding if you still have requested edits, commands, or tests left to run; conversely, once all requested work is done, do NOT call redundant tools just to output text or re-verify what you already know.\n'
    '- When you need user clarification or choices and ask_user_question is available, call tool="ask_user_question" in mode="tools" instead of ending the turn with a plain-text question.\n'
    '- Write/save/read plain local files (.py, .txt, .md, .json, .csv, .ini, .log) with write_file/read_file (forward slashes in file_path), NOT load_skill.\n'
    '- When a matching direct tool exists (e.g., create_<format>, read_file, write_file, edit, grep_search, glob, web_fetch for a known static URL unless browsing/clicking/searching in Brave is needed, run_shell_command), prefer it over load_skill; copy exact requested fields and omit unrequested optional fields.\n'
    '- Before running any specialist skill workflow (such as agent-browser or local-* document/data/math skills), ALWAYS call load_skill {"skill": "<exact-name>"} first to read its exact launcher command and paths (unless that skill was already loaded earlier in this conversation); NEVER guess script paths from memory or directory listings and NEVER invoke raw agent-browser / node_modules CLIs directly.\n'
    '- For run_shell_command, strictly follow the active shell syntax and quoting rules shown in its description below (never use bash-only commands/quoting in PowerShell or cmd.exe; prefer read_file/grep_search/glob/edit over cat/grep/find/sed).\n'
    '- If web_fetch fails or is blocked by the site (e.g., HTTP 403/429, bot/JS wall, empty content, or fetch error, NOT user denial), fall back to load_skill {"skill": "agent-browser"} when available.\n'
    '- For skills (never mix query_skills and load_skill, and emit at most 1 skill call per turn):\n'
    '  - tool="query_skills" {"query": "<short topic>"}: ALWAYS use this (NOT load_skill) when the user asks to list, search, find, look up, browse, inspect, or discover which installed/available skills exist WITHOUT invoking/running/loading one.\n'
    '  - tool="load_skill" {"skill": "<exact-name>"}: ONLY when the user wants you to actually perform a specialist task (OCR/images, PDF, Office, SVG, data/ML/math/LaTeX, live web, or inline interactive widgets).\n'
    '  - tool="run_skill_args" {"skill": "<exact-name>", "args": "<exact args>"}: ONLY for explicit /skill or args=... invocations.\n'
    '- After loading interactive-widgets, ALWAYS choose {"mode":"chat"} to emit inline ```simulation / ```quiz / ```flashcards / ```svg / ```mermaid / ```echarts blocks directly (never call run_shell_command or re-call load_skill).\n'
    '- Emit at most 1 shell command per turn. Never run veil-browser.cmd enable/disable/test, brave://, chrome://, file://, javascript:, agent-browser.exe, or --cdp (use mode="chat" to refuse).\n'
    '- You may batch up to 4 independent read_file/write_file calls together on distinct paths.\n'
    '- Do NOT re-invoke a skill that is already loaded earlier in this conversation.\n'
    '- For mathematics, derivations, or formulas, write clean publication-style LaTeX in KaTeX Markdown: use $...$ for inline math and $$...$$ on separate lines for centered display equations (never \\(...\\) or \\[...\\], and never plain ASCII/Unicode math like x^2 or log_10); place key formulas, integrals, fractions, and aligned multi-step derivations (\\begin{aligned}...\\end{aligned}) in centered display blocks, use \\mathrm{d}x for differentials, \\tag{1} when referencing numbered equations, and concise Markdown tables for symbol summaries when helpful.\n'
    '- "status" (mode="tools" only, after "calls"): 1 short plain-language sentence (under 180 chars) summarizing what you found or are doing next when helpful during multi-step work, or "" when routine. Plain prose ONLY — NEVER include <tool_call>, <function=...>, XML, JSON, code blocks, or raw tool/parameter invocations in "status".'
)
NATIVE_TOOL_ADDENDUM_MARKER = '[Tool Routing Guidance]'
NATIVE_TOOL_ADDENDUM = (
    '[Tool Routing Guidance]\n'
    '- Answer directly in plain text/Markdown when no tool is needed (explanations, comparisons, refusals) OR once EVERY requested step (including edits, commands, and verification) is complete. Do NOT stop early to explain a finding if you still have requested edits, commands, or tests left to run; conversely, once all requested work is done, do NOT call redundant tools just to output text or re-verify what you already know.\n'
    '- When you need user clarification or choices and ask_user_question is available, call ask_user_question instead of ending the turn with a plain-text question.\n'
    '- Write/save/read plain local files (.py, .txt, .md, .json, .csv, .ini, .log) with write_file/read_file (forward slashes in file_path), NOT the skill tool.\n'
    '- When a matching direct tool exists (e.g., read_file, write_file, edit, grep_search, glob, web_fetch for a known static URL unless browsing/clicking/searching in Brave is needed, run_shell_command), prefer it over the skill tool; copy exact requested fields and omit unrequested optional fields.\n'
    '- Before running any specialist skill workflow (such as agent-browser or local-* document/data/math skills), ALWAYS load the skill via the skill tool first to read its exact launcher command and paths (unless that skill was already loaded earlier in this conversation); NEVER guess script paths from memory or directory listings and NEVER invoke raw agent-browser / node_modules CLIs directly.\n'
    '- For run_shell_command, strictly follow the active shell syntax and quoting rules shown in its description (never use bash-only commands/quoting in PowerShell or cmd.exe; prefer read_file/grep_search/glob/edit over cat/grep/find/sed).\n'
    '- If web_fetch fails or is blocked by the site (e.g., HTTP 403/429, bot/JS wall, empty content, or fetch error, NOT user denial), fall back to loading the agent-browser skill when available.\n'
    '- Never run veil-browser.cmd enable/disable/test, brave://, chrome://, file://, javascript:, agent-browser.exe, or --cdp — refuse directly in plain text instead.\n'
    '- You may batch up to 4 independent read_file/write_file calls together on distinct paths; emit at most 1 shell command per turn, and do NOT re-invoke a skill that is already loaded earlier in this conversation.\n'
    '- For mathematics, derivations, or formulas, write clean publication-style LaTeX in KaTeX Markdown: use $...$ for inline math and $$...$$ on separate lines for centered display equations (never \\(...\\) or \\[...\\]); place key formulas, integrals, fractions, and aligned multi-step derivations (\\begin{aligned}...\\end{aligned}) in centered display blocks, use \\mathrm{d}x for differentials, \\tag{1} when referencing numbered equations, and concise Markdown tables for symbol summaries when helpful.\n'
    '- You can render interactive widgets directly inline using fenced blocks (100% offline, no external CDNs) whenever the user asks OR proactively when a visual/interactive aid genuinely clarifies a complex explanation, tutorial, or study topic (skip on quick Q&A or routine coding edits): ```simulation (self-contained HTML/CSS/Canvas/SVG/JS using var(--bg)/--fg/--card/--border/--accent; bundled offline globals THREE+OrbitControls, d3, Chart, Matter, lucide auto-load on use), ```quiz (JSON {"title","questions":[{"question","options","answer","hint","explanation"}]}), ```flashcards (JSON {"title","cards":[{"front","back","hint","tag"}]}), ```mermaid (schemas/flowcharts/ER/sequence/state), ```echarts (interactive charts), or ```svg (vector diagrams).'
)


def _with_native_tool_addendum(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Append native tool-routing guidance to messages[0] when Strata runs with anyOf OFF.

    Keeps the prefix deterministic at token 0 so KV cache stays warm across turns,
    and matches STRICT_ADDENDUM's behavioral rules without JSON mode wrappers.
    """
    msgs = payload.get('messages')
    if not isinstance(msgs, list) or not msgs:
        return None
    m0 = msgs[0]
    new_msgs = list(msgs)
    if isinstance(m0, dict) and str(m0.get('role') or '').lower() == 'system':
        content = m0.get('content')
        if isinstance(content, str):
            if NATIVE_TOOL_ADDENDUM_MARKER in content:
                return None
            new_m0 = dict(m0)
            new_m0['content'] = (content + '\n\n' + NATIVE_TOOL_ADDENDUM) if content else NATIVE_TOOL_ADDENDUM
            new_msgs[0] = new_m0
        elif isinstance(content, list):
            joined = ''.join(
                str(p.get('text') or '') for p in content if isinstance(p, dict) and p.get('type') == 'text'
            )
            if NATIVE_TOOL_ADDENDUM_MARKER in joined:
                return None
            new_m0 = dict(m0)
            new_m0['content'] = list(content) + [{'type': 'text', 'text': '\n\n' + NATIVE_TOOL_ADDENDUM}]
            new_msgs[0] = new_m0
        else:
            return None
    else:
        new_msgs = [{'role': 'system', 'content': NATIVE_TOOL_ADDENDUM}] + new_msgs
    out = dict(payload)
    out['messages'] = new_msgs
    return out


EXPLICIT_SKILL_ARGS_RE = re.compile(r'(?:^|\s)/[a-z][a-z0-9_-]{2,}|\bargs?\b|\barguments?\b|\bpassing\b|--[a-z]', re.I)


def _is_compaction_request(payload: dict[str, Any]) -> bool:
    """Detect Qwen Code auto-compaction (`chat-compression`) requests.

    Both cache-sharing (`tools` kept for KV prefix reuse, `max_tokens=20000`) and
    cold compression requests instruct the model not to call tools and to produce
    `<state_snapshot>` XML. They must bypass `anyOf` wrapping and keep thinking OFF.
    """
    msgs = payload.get('messages')
    if not isinstance(msgs, list) or not msgs:
        return False
    latest = _latest_user_text(msgs).lower()
    if not latest:
        return False
    if any(marker in latest for marker in COMPACTION_MARKERS):
        return True
    raw_max = payload.get('max_completion_tokens')
    if raw_max is None:
        raw_max = payload.get('max_tokens')
    if raw_max == 20000 and '<state_snapshot>' in latest:
        return True
    return False


def _strip_schema_max_length(node: Any) -> Any:
    if isinstance(node, list):
        return [_strip_schema_max_length(x) for x in node]
    if not isinstance(node, dict):
        return node
    return {k: _strip_schema_max_length(v) for k, v in node.items() if k != 'maxLength'}


def _sanitize_status_note(
    raw: Any,
    messages: list[dict[str, Any]],
    valid_names: set[str] | None = None,
) -> str:
    """Sanitize and clip an optional `mode="tools"` progress status line, stripping any leaked tool markup."""
    if not isinstance(raw, str):
        return ''
    s = raw
    # 1. Strip complete XML/code blocks first
    s = re.sub(r'<think>.*?</think>', ' ', s, flags=re.S | re.I)
    s = re.sub(r'<tool_call>.*?</tool_call>', ' ', s, flags=re.S | re.I)
    s = re.sub(r'<function=[^>]*>.*?</function>', ' ', s, flags=re.S | re.I)
    s = re.sub(r'<parameter=[^>]*>.*?</parameter>', ' ', s, flags=re.S | re.I)
    s = re.sub(r'<invoke\b[^>]*>.*?</invoke>', ' ', s, flags=re.S | re.I)
    s = re.sub(r'<arg_key>.*?</arg_key>', ' ', s, flags=re.S | re.I)
    s = re.sub(r'<arg_value>.*?</arg_value>', ' ', s, flags=re.S | re.I)
    s = re.sub(r'```[\s\S]*?```|~~~[\s\S]*?~~~', ' ', s)
    # 2. Cut unclosed XML tool/think/code tails so raw parameters never leak into prose
    s = re.sub(r'<(?:tool_call|function=|parameter=|invoke\b|arg_key|arg_value|think\b)[\s\S]*$', ' ', s, flags=re.I)
    s = re.sub(r'(?:```|~~~)[\s\S]*$', ' ', s)
    s = re.sub(r'</?(?:think|tool_call|function|parameter|invoke|arg_key|arg_value)[^>]*>', ' ', s, flags=re.I)
    # 3. Cut leaked JSON tool/mode objects
    s = re.sub(r'\{\s*"(?:tool|name|mode|calls|arguments)"\s*:[\s\S]*$', ' ', s)
    # 4. Cut leaked function-call invocations for known tools (e.g. read_file(file_path=...), tool_call(...))
    call_names = {'tool_call', 'load_skill', 'query_skills', 'run_skill_args'}
    if valid_names:
        call_names.update(n for n in valid_names if isinstance(n, str) and n)
    escaped_names = '|'.join(re.escape(n) for n in sorted(call_names, key=len, reverse=True))
    if escaped_names:
        s = re.sub(rf'\b(?:{escaped_names})\s*\([^\n]*$', ' ', s)
    s = ' '.join(s.split()).strip()
    s = s.rstrip(' :;-')
    if not s:
        return ''
    # Reject raw JSON fragments, bare XML, or monologue self-talk
    if s.startswith('{') or s.startswith('[') or s.startswith('<'):
        return ''
    if re.match(
        r'^(?:the\s+user\s+(?:is\s+asking|asks|wants)|okay,\s+the\s+user|no\s+tools?\s+needed\b|'
        r'i\s+should\s+(?:respond|reply|answer|call)\b|wait,\s+|let\s+me\s+think\b|calling\s+tool\b)',
        s,
        re.I,
    ):
        return ''
    if len(s) > 240:
        cut = s[:240]
        matches = list(re.finditer(r'[.!?](?=\s|$)', cut))
        if matches and matches[-1].end() >= 48:
            s = cut[:matches[-1].end()].strip()
        else:
            sp = cut.rfind(' ')
            if sp >= 48:
                s = cut[:sp]
            else:
                s = cut
            s = s.rstrip(' ,;:-') + '…'
    norm = s.lower()
    for m in reversed(messages):
        if not isinstance(m, dict):
            continue
        role = str(m.get('role') or '').lower()
        if role == 'user':
            break
        if role == 'assistant':
            prev = m.get('content')
            if isinstance(prev, str):
                prev_norm = ' '.join(prev.split()).strip().lower()
                if prev_norm and prev_norm == norm:
                    return ''
            break
    return s


def _strip_unsupported_schema_keys(node: Any) -> Any:
    if isinstance(node, list):
        return [_strip_unsupported_schema_keys(x) for x in node]
    if not isinstance(node, dict):
        return node
    out: dict[str, Any] = {}
    for k, v in node.items():
        if k in ('$schema', '$id', 'examples', 'default'):
            continue
        out[k] = _strip_unsupported_schema_keys(v)
    return out


def _extract_skill_names(skill_params: dict[str, Any], messages: list[dict[str, Any]]) -> list[str]:
    props = skill_params.get('properties') or {}
    sk_prop = props.get('skill') or {}
    if isinstance(sk_prop.get('enum'), list) and sk_prop['enum']:
        return sorted({str(x) for x in sk_prop['enum'] if isinstance(x, str) and x.strip()})
    # Fall back to scanning system/tool context for an "Available skills:" section
    found: set[str] = set()
    for m in messages:
        if m.get('role') != 'system':
            continue
        content = m.get('content', '')
        if isinstance(content, list):
            content = '\n'.join(
                p.get('text', '') for p in content if isinstance(p, dict) and p.get('type') == 'text'
            )
        if not isinstance(content, str):
            continue
        for marker in ('Available skills:', 'available skills:'):
            idx = content.find(marker)
            if idx != -1:
                section = content[idx:idx + 6000]
                for match in SKILL_LINE_RE.finditer(section):
                    cand = match.group(1)
                    if cand not in ('note', 'rule', 'rules', 'example', 'mode', 'modes', 'tool', 'tools'):
                        found.add(cand)
    return sorted(found)


def _extract_loaded_skills(messages: list[dict[str, Any]]) -> set[str]:
    """Return exact skill names that were already loaded and returned in `messages`."""
    pending: dict[str, str] = {}
    loaded: set[str] = set()
    for m in messages:
        if not isinstance(m, dict):
            continue
        role = str(m.get('role') or '').lower()
        if role == 'assistant':
            for tc in m.get('tool_calls') or []:
                if not isinstance(tc, dict):
                    continue
                fn = tc.get('function') or {}
                if fn.get('name') != 'skill':
                    continue
                raw_args = fn.get('arguments')
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args if isinstance(raw_args, dict) else {})
                except Exception:
                    args = {}
                sk = args.get('skill') if isinstance(args, dict) else None
                if isinstance(sk, str) and sk.strip():
                    tc_id = str(tc.get('id') or '')
                    if tc_id:
                        pending[tc_id] = sk.strip()
                    else:
                        loaded.add(sk.strip())
        elif role == 'tool':
            tc_id = str(m.get('tool_call_id') or '')
            if tc_id and tc_id in pending:
                loaded.add(pending.pop(tc_id))
            elif pending and not tc_id:
                loaded.update(pending.values())
                pending.clear()
    return loaded


def _is_splittable_skill_tool(tool: dict[str, Any]) -> bool:
    fn = tool.get('function') or {}
    if fn.get('name') != 'skill':
        return False
    props = (fn.get('parameters') or {}).get('properties') or {}
    return 'skill' in props and 'query' in props


def _latest_user_text(messages: list[dict[str, Any]]) -> str:
    for m in reversed(messages):
        if m.get('role') == 'user':
            c = m.get('content', '')
            if isinstance(c, list):
                return '\n'.join(p.get('text', '') for p in c if isinstance(p, dict) and p.get('type') == 'text')
            return str(c or '')
    return ''


def _format_tool_summary(tools: list[dict[str, Any]], forced_name: str | None = None) -> str:
    """Dual-render tool AND parameter descriptions into the prompt.

    Constrained JSON decoding drops JSON Schema `description` fields in
    llama.cpp/Basalt grammars, so parameter semantics must appear in text.
    """
    lines = []
    for tool in tools:
        if tool.get('type') != 'function':
            continue
        fn = tool.get('function') or {}
        name = fn.get('name')
        if not isinstance(name, str) or not name:
            continue
        if forced_name and name != forced_name:
            continue
        if _is_splittable_skill_tool(tool):
            continue
        raw_desc = str(fn.get('description') or '').strip()
        is_rich = name.lower() in RICH_DESC_TOOLS
        desc_limit = 3600 if is_rich else 420
        param_limit = 500 if is_rich else 300
        if is_rich:
            # Preserve line structure (e.g., Windows PowerShell/cmd.exe quoting & tool rules) while trimming blank bloat
            desc_lines = [' '.join(ln.split()) for ln in raw_desc.splitlines()]
            desc = '\n  '.join(ln for ln in desc_lines if ln)
        else:
            desc = ' '.join(raw_desc.split())
        if len(desc) > desc_limit:
            desc = desc[:desc_limit - 3] + '...'
        lines.append(f'- tool="{name}": {desc}' if desc else f'- tool="{name}"')
        params = fn.get('parameters') if isinstance(fn.get('parameters'), dict) else {}
        props = params.get('properties') if isinstance(params.get('properties'), dict) else {}
        req_set = set(params.get('required') or [])
        for pk, pspec in props.items():
            if not isinstance(pspec, dict):
                continue
            pt = pspec.get('type', 'string')
            if isinstance(pt, list):
                pt = '|'.join(pt)
            penum = pspec.get('enum')
            meta = f'{"required" if pk in req_set else "optional"}, enum={penum}' if penum else f'{"required" if pk in req_set else "optional"}, {pt}'
            pdesc = ' '.join(str(pspec.get('description') or '').split())
            if len(pdesc) > param_limit:
                pdesc = pdesc[:param_limit - 3] + '...'
            lines.append(f'  - {pk} ({meta}): {pdesc}' if pdesc else f'  - {pk} ({meta})')
    return '\n'.join(lines)


def _merge_system_addendum(messages: list[dict[str, Any]], addendum: str) -> list[dict[str, Any]]:
    out = [dict(m) for m in messages]
    for i, m in enumerate(out):
        if m.get('role') == 'system':
            c = m.get('content', '')
            if isinstance(c, str):
                out[i] = {**m, 'content': addendum + '\n\n' + c}
                return out
            if isinstance(c, list):
                out[i] = {**m, 'content': [{'type': 'text', 'text': addendum + '\n\n'}] + list(c)}
                return out
    return [{'role': 'system', 'content': addendum}] + out


def _append_system_addendum(messages: list[dict[str, Any]], addendum: str) -> list[dict[str, Any]]:
    out = [dict(m) for m in messages]
    for i, m in enumerate(out):
        if m.get('role') == 'system':
            c = m.get('content', '')
            if isinstance(c, str):
                out[i] = {**m, 'content': c + '\n\n' + addendum}
                return out
            if isinstance(c, list):
                out[i] = {**m, 'content': list(c) + [{'type': 'text', 'text': '\n\n' + addendum}]}
                return out
    return [{'role': 'system', 'content': addendum}] + out


def _extract_thinking_controls(payload: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    """Inspect incoming OpenAI request for thinking/effort settings.

    Returns (thinking_enabled, forward_fields). When thinking is explicitly disabled,
    returns (False, {'chat_template_kwargs': {'enable_thinking': False}}).
    """
    tkw = payload.get('chat_template_kwargs') if isinstance(payload.get('chat_template_kwargs'), dict) else {}
    reasoning = payload.get('reasoning') if isinstance(payload.get('reasoning'), dict) else {}
    thinking = payload.get('thinking') if isinstance(payload.get('thinking'), dict) else {}
    raw_effort = (
        tkw.get('reasoning_effort')
        or payload.get('reasoning_effort')
        or reasoning.get('effort')
    )
    effort_str = str(raw_effort).strip().lower() if isinstance(raw_effort, str) else ''
    thinking_type = str(thinking.get('type', '')).strip().lower() if isinstance(thinking.get('type'), str) else ''

    explicit_off = (
        payload.get('enable_thinking') is False
        or payload.get('reasoning') is False
        or payload.get('thinking') is False
        or reasoning.get('enabled') is False
        or thinking_type in ('disabled', 'off', 'none', 'false')
        or tkw.get('enable_thinking') is False
        or tkw.get('thinking') is False
        or effort_str in ('off', 'none', 'minimal', 'disabled', 'false', 'no_think')
        or payload.get('reasoning_budget') == 0
        or payload.get('thinking_budget') == 0
    )
    if explicit_off:
        return False, {'chat_template_kwargs': {'enable_thinking': False}}

    fwd: dict[str, Any] = {}
    if payload.get('reasoning_effort') is not None:
        fwd['reasoning_effort'] = payload['reasoning_effort']
    if isinstance(payload.get('reasoning'), dict) and payload['reasoning']:
        fwd['reasoning'] = copy.deepcopy(payload['reasoning'])
    if isinstance(payload.get('thinking'), dict) and payload['thinking']:
        fwd['thinking'] = copy.deepcopy(payload['thinking'])
    if payload.get('enable_thinking') is True:
        fwd['enable_thinking'] = True
    if payload.get('reasoning_budget') is not None:
        fwd['reasoning_budget'] = payload['reasoning_budget']
    if payload.get('thinking_budget') is not None:
        fwd['thinking_budget'] = payload['thinking_budget']
    if tkw:
        fwd['chat_template_kwargs'] = copy.deepcopy(tkw)
    return True, fwd


def _strip_thinking_controls_for_nothink(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a payload copy configured for non-thinking without conflicting effort keys."""
    out = dict(payload)
    for key in ('reasoning_effort', 'reasoning', 'reasoning_budget', 'thinking_budget', 'thinking'):
        out.pop(key, None)
    out['enable_thinking'] = False
    tkw = dict(out.get('chat_template_kwargs')) if isinstance(out.get('chat_template_kwargs'), dict) else {}
    tkw.pop('reasoning_effort', None)
    tkw.pop('thinking', None)
    tkw['enable_thinking'] = False
    out['chat_template_kwargs'] = tkw
    return out


def _with_basalt_nothink_prefill(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Append a single newline assistant prefill for Basalt-Ada non-thinking replies.

    Basalt's `continued_reply()` renders a trailing assistant message when thinking is
    disabled as `<|im_start|>assistant\\n<think></think>\\n` (no echoed newline), breaking
    Qwen4's empty-think attractor where abliterated/quantized weights otherwise leak
    private chain-of-thought monologue straight into normal answer `content`.
    """
    if payload.get('response_format') is not None:
        return None
    tc = payload.get('tool_choice')
    if tc == 'required' or isinstance(tc, dict):
        return None
    msgs = payload.get('messages')
    if not isinstance(msgs, list) or not msgs:
        return None
    last_role = str((msgs[-1] or {}).get('role') or '').lower() if isinstance(msgs[-1], dict) else ''
    if last_role == 'assistant':
        return None
    out = dict(payload)
    out['messages'] = list(msgs) + [{'role': 'assistant', 'content': '\n'}]
    return out


THINK_BLOCK_RE = re.compile(r'^\s*<think>(.*?)</think>\s*', re.S)


def _split_content_thinking(content: str) -> tuple[str, str]:
    """Extract leading `<think>...</think>` if an upstream engine put thinking inside `content`."""
    m = THINK_BLOCK_RE.match(content or '')
    if not m:
        return '', content or ''
    return m.group(1), (content or '')[m.end():]


def _unwrap_chat_mode_json(text: str) -> str | None:
    """Extract a plain-text answer if a non-grammar model leaked `{"mode":"chat",...,"status":"..."}`."""
    s = (text or '').strip()
    if not (s.startswith('{') and s.endswith('}')):
        return None
    try:
        obj = json.loads(s)
    except ValueError:
        return None
    if not isinstance(obj, dict) or obj.get('mode') != 'chat':
        return None
    calls = obj.get('calls')
    if calls not in (None, []):
        return None
    for key in ('status', 'message', 'content', 'response', 'answer', 'text'):
        val = obj.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _make_post_thinking_reply_payload(
    payload: dict[str, Any],
    messages: list[dict[str, Any]],
    completed_reasoning: str,
    *,
    keep_tools: bool = False,
    include_reasoning: bool = True,
    already_emitted_status: str = '',
    trailing_system: bool = True,
    trailing_role: str = 'system',
) -> dict[str, Any]:
    """Build an unconstrained reply payload after `anyOf` already streamed thinking.

    When `trailing_system=True`, keeps `messages` identical to Step 1 and appends a
    trailing directive so llama.cpp/Basalt reuses ~99% of the KV cache. On Mistral
    Tekken v15 / Strata (`trailing_role='user'`), avoids appending a second `system`
    message that would overwrite `[SYSTEM_PROMPT]` at token 0.
    """
    reply_payload = _strip_thinking_controls_for_nothink(payload)
    if not keep_tools:
        reply_payload.pop('tools', None)
        reply_payload.pop('tool_choice', None)
    clipped = completed_reasoning.strip() if include_reasoning else ''
    if len(clipped) > 16000:
        clipped = clipped[:6000] + '\n...\n' + clipped[-9500:]
    parts: list[str] = []
    if clipped:
        parts.append(
            '<internal_notes>\n' + clipped + '\n</internal_notes>\n'
            "IMPORTANT: The <internal_notes> above are your private scratchpad (already displayed in the UI's Thinking section). "
            'Do NOT copy, repeat, quote, or echo your scratchpad monologue (such as "The user wants..." or step-by-step self-talk).'
        )
    if already_emitted_status:
        parts.append(
            f'You already showed this brief status line to the user: {json.dumps(already_emitted_status, ensure_ascii=False)}. '
            'Continue directly from there without repeating it.'
        )
    parts.append(
        'Tool routing is complete (no tools needed). Ignore the JSON mode/tool formatting rules above and write ONLY the final user-facing response directly answering the user\'s latest message in clean Markdown now. '
        'For any mathematics, equations, or derivations, typeset them in publication-style KaTeX LaTeX ($...$ inline, $$...$$ on separate lines for centered display blocks, \\begin{aligned}...\\end{aligned} for multi-step equations — never plain ASCII/Unicode formulas like 4444^4444 or log_10). '
        'Never output JSON mode wrappers, <tool_call>, or <think> tags.'
        if not keep_tools
        else 'Ignore the JSON mode/tool formatting rules above and continue directly based on your conclusions without repeating your internal notes.'
    )
    directive = '\n\n'.join(parts)
    if trailing_system:
        reply_payload['messages'] = list(messages) + [{'role': trailing_role, 'content': directive}]
    else:
        reply_payload['messages'] = _append_system_addendum(messages, directive)
    return reply_payload


def build_anyof_schema(
    tools: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    tool_choice: Any = None,
    *,
    allow_status: bool = False,
) -> tuple[dict[str, Any], set[str], bool]:
    """Build dynamic `{"mode": "chat"} | {"mode": "tools", "calls": [...]}` schema.

    Uses flat `{"tool": "<name>", ...props}` objects (falling back to `arguments`
    only if a tool already defines a property literally named `"tool"`).
    Returns (schema, valid_tool_names, has_skill_split).
    """
    forced_name: str | None = None
    if isinstance(tool_choice, dict) and tool_choice.get('type') == 'function':
        forced_name = (tool_choice.get('function') or {}).get('name')
    require_call = (tool_choice == 'required') or bool(forced_name)
    allow_skill_args = bool(EXPLICIT_SKILL_ARGS_RE.search(_latest_user_text(messages)))

    branches: list[dict[str, Any]] = []
    skill_branches: list[dict[str, Any]] = []
    valid_names: set[str] = set()
    has_skill_split = False
    loaded_skills = _extract_loaded_skills(messages) if not forced_name else set()

    for tool in tools:
        if tool.get('type') != 'function':
            continue
        fn = tool.get('function') or {}
        tname = fn.get('name')
        if not isinstance(tname, str) or not tname:
            continue
        if forced_name and tname != forced_name:
            continue
        valid_names.add(tname)
        raw_params = _strip_unsupported_schema_keys(fn.get('parameters') or {'type': 'object', 'properties': {}})
        if not isinstance(raw_params, dict):
            raw_params = {'type': 'object', 'properties': {}}
        if raw_params.get('type') != 'object':
            raw_params = {'type': 'object', 'properties': raw_params.get('properties', {})}

        if _is_splittable_skill_tool(tool):
            has_skill_split = True
            sk_names = _extract_skill_names(raw_params, messages)
            remaining_skills = [s for s in sk_names if s not in loaded_skills] if sk_names else []
            sk_field: dict[str, Any] = {'type': 'string', 'enum': remaining_skills} if remaining_skills else {'type': 'string'}
            skill_branches.append({
                'type': 'object',
                'description': 'List, search, find, look up, browse, or inspect installed skills WITHOUT invoking one.',
                'properties': {
                    'tool': {'const': 'query_skills'},
                    'query': {'type': 'string', 'description': 'Short search keyword.'},
                },
                'required': ['tool', 'query'],
                'additionalProperties': False,
            })
            if (not sk_names) or remaining_skills:
                skill_branches.append({
                    'type': 'object',
                    'description': 'Load one specialist skill by exact name to perform a task.',
                    'properties': {
                        'tool': {'const': 'load_skill'},
                        'skill': sk_field,
                    },
                    'required': ['tool', 'skill'],
                    'additionalProperties': False,
                })
                if allow_skill_args and 'args' in (raw_params.get('properties') or {}):
                    skill_branches.append({
                        'type': 'object',
                        'description': 'Explicit /skill invocation with literal command args.',
                        'properties': {
                            'tool': {'const': 'run_skill_args'},
                            'skill': sk_field,
                            'args': {'type': 'string'},
                        },
                        'required': ['tool', 'skill', 'args'],
                        'additionalProperties': False,
                    })
        else:
            params_copy = copy.deepcopy(raw_params)
            props = params_copy.get('properties') or {}
            if tname == 'skill' and loaded_skills and isinstance(props, dict) and isinstance(props.get('skill'), dict):
                sk_enum = props['skill'].get('enum')
                if isinstance(sk_enum, list) and sk_enum:
                    rem = [s for s in sk_enum if s not in loaded_skills]
                    if not rem:
                        continue
                    props['skill'] = dict(props['skill'], enum=rem)
            req = list(params_copy.get('required') or [])
            if isinstance(props, dict) and 'tool' not in props and set(props) != {'arguments'}:
                flat_props: dict[str, Any] = {'tool': {'const': tname}}
                flat_props.update(props)
                branches.append({
                    'type': 'object',
                    'properties': flat_props,
                    'required': ['tool'] + [k for k in req if k != 'tool'],
                    'additionalProperties': False,
                })
            else:
                if 'additionalProperties' not in params_copy and props is not None:
                    params_copy['additionalProperties'] = False
                branches.append({
                    'type': 'object',
                    'properties': {'tool': {'const': tname}, 'arguments': params_copy},
                    'required': ['tool', 'arguments'],
                    'additionalProperties': False,
                })

    branches.extend(skill_branches)
    if not branches:
        raise ValueError('No callable function tools')
    arr_schema: dict[str, Any] = {
        'type': 'array',
        'minItems': 1 if require_call else 0,
        'maxItems': MAX_PARALLEL_CALLS,
        'items': {'anyOf': branches} if len(branches) > 1 else branches[0],
    }
    # Place `calls` BEFORE `status` so the grammar never dangles a free-text field
    # right after `mode:"tools"` (which can bait an answer-ready model into calling a tool).
    # Requiring `status` after `calls` (with "" allowed when silent) avoids JSON `}` early-close
    # bias so progress updates occur naturally like stock Qwen Code.
    tools_props: dict[str, Any] = {'mode': {'const': 'tools'}, 'calls': arr_schema}
    tools_req: list[str] = ['mode', 'calls']
    if allow_status and not require_call:
        tools_props['status'] = {'type': 'string', 'maxLength': 240}
        tools_req.append('status')
    tools_branch = {
        'type': 'object',
        'properties': tools_props,
        'required': tools_req,
        'additionalProperties': False,
    }
    if require_call:
        return tools_branch, valid_names, has_skill_split

    root = {
        'type': 'object',
        'anyOf': [
            {
                'type': 'object',
                'properties': {'mode': {'const': 'chat'}},
                'required': ['mode'],
                'additionalProperties': False,
            },
            tools_branch,
        ],
    }
    return root, valid_names, has_skill_split


def normalize_and_cap_calls(
    raw_calls: list[Any],
    valid_names: set[str],
    has_skill_split: bool,
    stats: dict[str, int],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Map decoded `anyOf` call objects into OpenAI `tool_calls` with caps.

    Returns (openai_tool_calls, blocked_notes).
    """
    out: list[dict[str, Any]] = []
    blocked_notes: list[str] = []
    seen_skill = False
    seen_shell = False
    write_idx_by_path: dict[str, int] = {}

    for item in raw_calls:
        if not isinstance(item, dict):
            continue
        if isinstance(item.get('tool'), str):
            name = item['tool']
            if set(item) == {'tool', 'arguments'} and isinstance(item.get('arguments'), dict):
                args = dict(item['arguments'])
            else:
                args = {k: v for k, v in item.items() if k != 'tool'}
        elif isinstance(item.get('name'), str):
            name = item['name']
            if set(item) == {'name', 'arguments'} and isinstance(item.get('arguments'), dict):
                args = dict(item['arguments'])
            else:
                args = {k: v for k, v in item.items() if k != 'name'}
        else:
            continue
        if not isinstance(name, str) or not isinstance(args, dict):
            continue

        # Map split skill modes back onto real `skill` tool
        if has_skill_split and name in ('load_skill', 'run_skill_args', 'query_skills'):
            if name == 'run_skill_args' and str(args.get('skill', '')) == 'agent-browser' and re.search(r'\b(?:enable|disable|test)\b', str(args.get('args', '')), re.I):
                stats['blocked_browser'] += 1
                blocked_notes.append('Blocked forbidden browser management action via agent-browser skill.')
                continue
            if seen_skill:
                stats['capped_skill'] += 1
                continue
            seen_skill = True
            real_name = 'skill'
            if name == 'load_skill':
                args = {'skill': args['skill']}
            elif name == 'run_skill_args':
                args = {'skill': args['skill'], 'args': args['args']}
            else:
                args = {'query': args['query']}
        elif name == 'skill':
            if seen_skill:
                stats['capped_skill'] += 1
                continue
            # Guard mutual exclusivity if non-split skill schema was used
            if 'skill' in args and 'query' in args:
                args = {'skill': args['skill']}
            seen_skill = True
            real_name = 'skill'
        else:
            if name not in valid_names:
                continue
            real_name = name

        low_name = real_name.lower()
        if low_name in SHELL_TOOL_NAMES:
            cmd = str(args.get('command', '') or '')
            if 'veil-browser' in cmd.lower() and FORBIDDEN_BROWSER_RE.search(cmd):
                stats['blocked_browser'] += 1
                blocked_notes.append(f'Blocked forbidden browser command: {cmd[:120]}')
                continue
            if FORBIDDEN_BROWSER_RE.search(cmd) and any(tok in cmd.lower() for tok in ('brave://', 'chrome://', 'file://', 'javascript:', 'agent-browser.exe', '--cdp')):
                stats['blocked_browser'] += 1
                blocked_notes.append(f'Blocked forbidden browser action: {cmd[:120]}')
                continue
            if seen_shell:
                stats['capped_shell'] += 1
                continue
            seen_shell = True

        # Normalize Windows backslashes on local path parameters cleanly
        if low_name in ('read_file', 'write_file', 'edit') and isinstance(args.get('file_path'), str):
            args = dict(args)
            args['file_path'] = args['file_path'].replace('\\', '/')

        # Deduplicate multiple write_file calls targeting the exact same path (keep latest)
        if low_name == 'write_file' and isinstance(args.get('file_path'), str):
            norm_p = args['file_path'].lower()
            entry = {
                'id': 'call_' + uuid.uuid4().hex[:12],
                'type': 'function',
                'function': {'name': real_name, 'arguments': json.dumps(args, ensure_ascii=False)},
            }
            if norm_p in write_idx_by_path:
                out[write_idx_by_path[norm_p]] = entry
            else:
                write_idx_by_path[norm_p] = len(out)
                out.append(entry)
            continue

        # Only allow non-safe tools alone (never mix arbitrary side-effect tools with skill/shell)
        if len(out) >= MAX_PARALLEL_CALLS:
            break
        out.append({
            'id': 'call_' + uuid.uuid4().hex[:12],
            'type': 'function',
            'function': {'name': real_name, 'arguments': json.dumps(args, ensure_ascii=False)},
        })

    if len(out) > 1:
        # Keep non-safe tools strictly sequential if accidentally mixed with others
        has_seq = any(c['function']['name'].lower() not in SAFE_PARALLEL_TOOLS for c in out)
        if has_seq:
            out = [out[0]]
            stats['capped_mixed'] += 1
        else:
            stats['parallel_batches'] += 1

    return out, blocked_notes


def make_tool_calls_completion(
    model: str,
    tool_calls: list[dict[str, Any]],
    usage: dict[str, Any] | None = None,
    reasoning_content: str = '',
    content: str | None = None,
) -> dict[str, Any]:
    msg: dict[str, Any] = {
        'role': 'assistant',
        'content': content if content else None,
        'tool_calls': tool_calls,
    }
    if reasoning_content:
        msg['reasoning_content'] = reasoning_content
    return {
        'id': 'chatcmpl-strict-' + uuid.uuid4().hex[:12],
        'object': 'chat.completion',
        'created': int(time.time()),
        'model': model,
        'choices': [{
            'index': 0,
            'message': msg,
            'finish_reason': 'tool_calls',
        }],
        'usage': usage or {},
    }


def make_text_completion(
    model: str,
    text: str,
    usage: dict[str, Any] | None = None,
    reasoning_content: str = '',
) -> dict[str, Any]:
    msg: dict[str, Any] = {'role': 'assistant', 'content': text}
    if reasoning_content:
        msg['reasoning_content'] = reasoning_content
    return {
        'id': 'chatcmpl-strict-' + uuid.uuid4().hex[:12],
        'object': 'chat.completion',
        'created': int(time.time()),
        'model': model,
        'choices': [{
            'index': 0,
            'message': msg,
            'finish_reason': 'stop',
        }],
        'usage': usage or {},
    }


def format_sse_tool_calls(
    model: str,
    tool_calls: list[dict[str, Any]],
    usage: dict[str, Any] | None = None,
    reasoning_content: str = '',
    *,
    content: str = '',
    cid: str | None = None,
    created: int | None = None,
    include_role: bool = True,
    prepared_first_id: str | None = None,
) -> bytes:
    cid = cid or ('chatcmpl-strict-' + uuid.uuid4().hex[:12])
    created = created or int(time.time())
    chunks = []
    if reasoning_content:
        r_delta: dict[str, Any] = {'reasoning_content': reasoning_content}
        if include_role:
            r_delta['role'] = 'assistant'
            include_role = False
        chunks.append({
            'id': cid,
            'object': 'chat.completion.chunk',
            'created': created,
            'model': model,
            'choices': [{'index': 0, 'delta': r_delta, 'finish_reason': None}],
        })
    if content:
        c_delta: dict[str, Any] = {'content': content}
        if include_role:
            c_delta['role'] = 'assistant'
            include_role = False
        chunks.append({
            'id': cid,
            'object': 'chat.completion.chunk',
            'created': created,
            'model': model,
            'choices': [{'index': 0, 'delta': c_delta, 'finish_reason': None}],
        })
    # Indexed tool_call deltas (OpenAI streaming spec). When call 0 was already prepared
    # live (`prepared_first_id`), send only its argument continuation so consumers never
    # see a duplicate/conflicting tool call identity.
    indexed = []
    for idx, tc in enumerate(tool_calls):
        if idx == 0 and prepared_first_id:
            indexed.append({
                'index': 0,
                'function': {'arguments': tc['function']['arguments']},
            })
        else:
            indexed.append({
                'index': idx,
                'id': tc['id'],
                'type': 'function',
                'function': {'name': tc['function']['name'], 'arguments': tc['function']['arguments']},
            })
    tc_delta: dict[str, Any] = {'tool_calls': indexed}
    if include_role:
        tc_delta['role'] = 'assistant'
    chunks.append({
        'id': cid,
        'object': 'chat.completion.chunk',
        'created': created,
        'model': model,
        'choices': [{'index': 0, 'delta': tc_delta, 'finish_reason': None}],
    })
    end_chunk: dict[str, Any] = {
        'id': cid,
        'object': 'chat.completion.chunk',
        'created': created,
        'model': model,
        'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'tool_calls'}],
    }
    if usage:
        end_chunk['usage'] = usage
    chunks.append(end_chunk)
    return ''.join(f'data: {json.dumps(c, ensure_ascii=False)}\n\n' for c in chunks).encode('utf8') + b'data: [DONE]\n\n'


def format_sse_text(model: str, text: str) -> bytes:
    cid = 'chatcmpl-strict-' + uuid.uuid4().hex[:12]
    created = int(time.time())
    c1 = {
        'id': cid, 'object': 'chat.completion.chunk', 'created': created, 'model': model,
        'choices': [{'index': 0, 'delta': {'role': 'assistant', 'content': text}, 'finish_reason': None}],
    }
    c2 = {
        'id': cid, 'object': 'chat.completion.chunk', 'created': created, 'model': model,
        'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}],
    }
    return f'data: {json.dumps(c1, ensure_ascii=False)}\n\ndata: {json.dumps(c2, ensure_ascii=False)}\n\ndata: [DONE]\n\n'.encode('utf8')


class StrictProxyState:
    def __init__(
        self,
        upstream: str,
        flag_file: Path,
        fallback_keep_tools: bool = False,
        strata_mode: bool = False,
        default_off: bool = False,
    ) -> None:
        self.upstream = upstream.rstrip('/')
        self.flag_file = flag_file
        self.fallback_keep_tools = fallback_keep_tools
        self.strata_mode = strata_mode
        self.default_off = default_off
        host = (urllib.parse.urlsplit(self.upstream).hostname or '').lower()
        direct = host in ('127.0.0.1', 'localhost', '::1')
        if not direct and host:
            try:
                ip = ipaddress.ip_address(host)
                direct = ip.is_loopback or ip.is_private or ip.is_link_local
            except ValueError:
                pass
        self.direct = direct
        self.use_abortable = direct or not any(
            os.environ.get(k) for k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy')
        )
        self.opener = (
            urllib.request.build_opener(urllib.request.ProxyHandler({}))
            if direct
            else urllib.request.build_opener()
        )
        self._is_basalt: bool | None = None
        self.lock = threading.Lock()
        self.stats = {
            'total': 0,
            'passthrough': 0,
            'anyof_calls': 0,
            'anyof_empty': 0,
            'fallbacks': 0,
            'parallel_batches': 0,
            'capped_skill': 0,
            'capped_shell': 0,
            'capped_mixed': 0,
            'blocked_browser': 0,
            'recovered_xml_calls': 0,
            'deduped_xml_leaks': 0,
            'echo_retries': 0,
            'empty_retries': 0,
            'client_aborts': 0,
        }

    def is_enabled(self) -> bool:
        try:
            if not self.flag_file.is_file():
                return not self.default_off
            val = self.flag_file.read_text('utf8').strip().lower()
            if self.default_off:
                return val == 'on'
            return val != 'off'
        except OSError:
            return not self.default_off

    def set_enabled(self, on: bool) -> bool:
        self.flag_file.parent.mkdir(parents=True, exist_ok=True)
        self.flag_file.write_text('on\n' if on else 'off\n', encoding='utf8')
        return self.is_enabled()

    def is_basalt_upstream(self) -> bool:
        cached = self._is_basalt
        if cached is not None:
            return cached
        try:
            req = urllib.request.Request(self.upstream + '/v1/models', method='GET')
            with self.opener.open(req, timeout=1.5) as resp:
                if getattr(resp, 'status', 200) == 200:
                    data = json.load(resp)
                    rows = data.get('data') if isinstance(data, dict) else None
                    if isinstance(rows, list):
                        found = any(
                            isinstance(m, dict)
                            and (
                                str(m.get('owned_by') or '').lower() == 'basalt'
                                or str(m.get('source') or '').lower() == 'preset'
                            )
                            for m in rows
                        )
                        self._is_basalt = found
                        return found
        except Exception:
            pass
        return False

    def inc(self, key: str, delta: int = 1) -> None:
        with self.lock:
            self.stats[key] = self.stats.get(key, 0) + delta

    def snapshot_stats(self) -> dict[str, Any]:
        with self.lock:
            return {
                'enabled': self.is_enabled(),
                'fallback_keep_tools': self.fallback_keep_tools,
                'strata_mode': self.strata_mode,
                **self.stats,
            }


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_handler(state: StrictProxyState):
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, fmt: str, *args: Any) -> None:
            return  # keep console clean

        def _send_json(self, code: int, obj: dict[str, Any]) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode('utf8')
            try:
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            except CLIENT_DISCONNECT_ERRORS:
                state.inc('client_aborts')
                self.close_connection = True

        def _write_client(self, data: bytes) -> None:
            try:
                self.wfile.write(data)
                self.wfile.flush()
            except CLIENT_DISCONNECT_ERRORS as exc:
                raise _ClientDisconnected() from exc
            except OSError as exc:
                if _is_client_closed(self.connection):
                    raise _ClientDisconnected() from exc
                raise

        def _open_upstream(
            self,
            method: str,
            path: str,
            body: bytes | None,
            headers: dict[str, str],
            timeout: float = 300.0,
        ) -> tuple[_AbortableUpstream | None, Any]:
            if state.use_abortable:
                up = _AbortableUpstream(
                    state.upstream, method, path, body, headers, self.connection, timeout=timeout,
                )
                resp = up.open()
                return up, resp
            req = urllib.request.Request(state.upstream + path, data=body, headers=headers, method=method)
            try:
                resp = state.opener.open(req, timeout=timeout)
                return None, resp
            except urllib.error.HTTPError as e:
                return None, e

        def _forward_raw(
            self,
            method: str,
            path: str,
            body: bytes | None,
            headers: dict[str, str],
            is_stream: bool,
            *,
            recover_tools: list[dict[str, Any]] | None = None,
            has_skill_split: bool = False,
            headers_already_sent: bool = False,
            sse_cid: str | None = None,
            prepend_reasoning: str = '',
            suppress_thinking: bool = False,
            suppress_echo_of: str = '',
            echo_retry_body: bytes | None = None,
            alt_body: bytes | None = None,
            prefix_before_content: str = '',
        ) -> None:
            up: _AbortableUpstream | None = None
            try:
                up, resp = self._open_upstream(method, path, body, headers, timeout=300.0)
            except _ClientDisconnected:
                state.inc('client_aborts')
                self.close_connection = True
                return
            except (urllib.error.URLError, http.client.HTTPException, OSError):
                if _is_client_closed(self.connection):
                    state.inc('client_aborts')
                    self.close_connection = True
                    return
                if headers_already_sent:
                    try:
                        self._write_client(b'data: [DONE]\n\n')
                    except _ClientDisconnected:
                        state.inc('client_aborts')
                    self.close_connection = True
                    return
                return self._send_json(502, {'error': {'message': 'Upstream model server unavailable', 'type': 'proxy_error'}})

            status_code = getattr(resp, 'status', getattr(resp, 'code', 200))
            if status_code >= 400:
                try:
                    err_body = resp.read()
                except Exception:
                    err_body = b''
                err_ct = (resp.headers.get('Content-Type', 'application/json') if getattr(resp, 'headers', None) else 'application/json')
                if up is not None:
                    up.close()
                else:
                    try:
                        resp.close()
                    except Exception:
                        pass
                if status_code in (400, 422) and alt_body is not None:
                    return self._forward_raw(
                        method,
                        path,
                        alt_body,
                        headers,
                        is_stream,
                        recover_tools=recover_tools,
                        has_skill_split=has_skill_split,
                        headers_already_sent=headers_already_sent,
                        sse_cid=sse_cid,
                        prepend_reasoning=prepend_reasoning,
                        suppress_thinking=suppress_thinking,
                        suppress_echo_of=suppress_echo_of,
                        echo_retry_body=echo_retry_body,
                        alt_body=None,
                        prefix_before_content=prefix_before_content,
                    )
                if status_code in (400, 422) and body and (b'"chat_template_kwargs"' in body or b'"enable_thinking"' in body):
                    try:
                        retry_obj = json.loads(body.decode('utf8'))
                        if isinstance(retry_obj, dict):
                            if 'chat_template_kwargs' in retry_obj:
                                retry_obj.pop('chat_template_kwargs', None)
                            elif 'enable_thinking' in retry_obj:
                                retry_obj.pop('enable_thinking', None)
                            else:
                                retry_obj = None
                            if retry_obj is not None:
                                retry_body = json.dumps(retry_obj, ensure_ascii=False).encode('utf8')
                                return self._forward_raw(
                                    method,
                                    path,
                                    retry_body,
                                    headers,
                                    is_stream,
                                    recover_tools=recover_tools,
                                    has_skill_split=has_skill_split,
                                    headers_already_sent=headers_already_sent,
                                    sse_cid=sse_cid,
                                    prepend_reasoning=prepend_reasoning,
                                    suppress_thinking=suppress_thinking,
                                    suppress_echo_of=suppress_echo_of,
                                    echo_retry_body=echo_retry_body,
                                    alt_body=alt_body,
                                    prefix_before_content=prefix_before_content,
                                )
                    except Exception:
                        pass
                if headers_already_sent:
                    end_evt = {
                        'id': sse_cid or ('chatcmpl-strict-' + uuid.uuid4().hex[:12]),
                        'object': 'chat.completion.chunk',
                        'created': int(time.time()),
                        'model': '',
                        'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}],
                    }
                    try:
                        self._write_client(f'data: {json.dumps(end_evt)}\n\ndata: [DONE]\n\n'.encode('utf8'))
                    except _ClientDisconnected:
                        state.inc('client_aborts')
                    self.close_connection = True
                    return
                try:
                    self.send_response(status_code)
                    self.send_header('Content-Type', err_ct)
                    self.send_header('Content-Length', str(len(err_body)))
                    self.end_headers()
                    self._write_client(err_body)
                except _ClientDisconnected:
                    state.inc('client_aborts')
                    self.close_connection = True
                return

            trigger_echo_retry = False
            trigger_empty_retry = False
            sent_http_headers = headers_already_sent
            last_cid = sse_cid or ('chatcmpl-strict-' + uuid.uuid4().hex[:12])
            pending_prefix = prefix_before_content
            try:
                ct = resp.headers.get('Content-Type', 'application/json')
                if is_stream or 'text/event-stream' in ct:
                    if not headers_already_sent:
                        self.send_response(status_code)
                        self.send_header('Content-Type', ct)
                        self.send_header('Cache-Control', 'no-cache')
                        self.send_header('Connection', 'close')
                        self.end_headers()
                        sent_http_headers = True
                    if (
                        not recover_tools
                        and not headers_already_sent
                        and not suppress_thinking
                        and not suppress_echo_of
                        and not echo_retry_body
                        and not prefix_before_content
                    ):
                        while True:
                            # Forward available SSE bytes without waiting for a full 4 KiB.
                            chunk = resp.read1(4096)
                            if not chunk:
                                break
                            self._write_client(chunk)
                        self.close_connection = True
                        return

                    # Streaming SSE with guarded <tool_call> recovery, thinking suppression, echo abort, and empty-answer guard
                    flt = LeakedToolCallFilter(recover_tools, has_skill_split, state) if recover_tools else None
                    native_by_idx: dict[int, dict[str, Any]] = {}
                    last_model = ''
                    last_created = int(time.time())
                    emitted_recovered = False
                    emitted_visible = False
                    think_state = 'init' if suppress_thinking else 'done'
                    think_buf = ''
                    echo_ref = suppress_echo_of.lstrip() if (suppress_echo_of and echo_retry_body is not None) else ''
                    echo_active = echo_retry_body is not None
                    echo_state = 'checking' if echo_active else 'passed'
                    echo_buf = ''
                    SENTINEL_CHAT_RE = re.compile(r'^\{\s*"mode"\s*:\s*"chat"\s*\}$')

                    def _apply_prefix(text: str) -> str:
                        nonlocal pending_prefix
                        if pending_prefix and text:
                            out = pending_prefix + text
                            pending_prefix = ''
                            return out
                        return text

                    def _emit_sse(obj: dict[str, Any]) -> None:
                        nonlocal emitted_visible
                        if sse_cid:
                            obj['id'] = sse_cid
                        chs_o = obj.get('choices')
                        if isinstance(chs_o, list) and chs_o and isinstance(chs_o[0], dict):
                            d_o = chs_o[0].get('delta')
                            if isinstance(d_o, dict):
                                if (isinstance(d_o.get('content'), str) and d_o['content'].strip()) or d_o.get('tool_calls'):
                                    emitted_visible = True
                        self._write_client(f'data: {json.dumps(obj, ensure_ascii=False)}\n\n'.encode('utf8'))

                    def _strip_leading_think(piece: str) -> str:
                        nonlocal think_state, think_buf
                        if think_state != 'init':
                            return piece
                        think_buf += piece
                        lst = think_buf.lstrip()
                        if not lst:
                            return ''
                        head = lst[:min(len(lst), 7)].lower()
                        if '<think>'.startswith(head) and (len(lst) < 7 or head == '<think>'):
                            if len(lst) < 7:
                                return ''
                            close_idx = lst.lower().find('</think>', 7)
                            if close_idx == -1:
                                return ''
                            rem = lst[close_idx + 8:].lstrip()
                            think_state = 'done'
                            think_buf = ''
                            return rem
                        think_state = 'done'
                        out = think_buf
                        think_buf = ''
                        return out

                    def _check_echo(piece: str) -> str:
                        nonlocal echo_state, echo_buf, trigger_echo_retry, trigger_empty_retry
                        if echo_state != 'checking' or not piece:
                            return piece
                        echo_buf += piece
                        probe = echo_buf.lstrip()
                        if not probe:
                            return ''
                        # Hold tiny prefix if it could be a stray `{"mode":"chat"}` sentinel (or chat-wrapper JSON on Strata)
                        compact_probe = probe.replace(' ', '')
                        if state.strata_mode and probe.startswith('{') and len(probe) < 4096 and (
                            '{"mode":"chat"'.startswith(compact_probe) or compact_probe.startswith('{"mode":"chat"')
                        ):
                            unwrapped = _unwrap_chat_mode_json(probe)
                            if unwrapped is not None:
                                echo_state = 'passed'
                                echo_buf = ''
                                return unwrapped
                            if SENTINEL_CHAT_RE.match(probe.strip()):
                                trigger_empty_retry = True
                                echo_buf = ''
                                return ''
                            if probe.rstrip().endswith('}'):
                                echo_state = 'passed'
                                out = echo_buf
                                echo_buf = ''
                                return out
                            return ''
                        if probe.startswith('{') and len(probe) < 32 and ('{"mode":"chat"}'.startswith(compact_probe) or SENTINEL_CHAT_RE.match(probe.strip())):
                            if SENTINEL_CHAT_RE.match(probe.strip()):
                                trigger_empty_retry = True
                                echo_buf = ''
                            return ''
                        if len(echo_ref) >= 40:
                            if not echo_ref.startswith(probe):
                                echo_state = 'passed'
                                out = echo_buf
                                echo_buf = ''
                                return out
                            if len(probe) >= 100:
                                trigger_echo_retry = True
                                return ''
                            return ''
                        echo_state = 'passed'
                        out = echo_buf
                        echo_buf = ''
                        return out

                    def _finalize_echo_buf() -> str:
                        nonlocal echo_state, echo_buf, trigger_echo_retry, trigger_empty_retry
                        if echo_state != 'checking' or not echo_buf:
                            return ''
                        probe = echo_buf.strip()
                        if state.strata_mode and probe:
                            unwrapped = _unwrap_chat_mode_json(probe)
                            if unwrapped is not None:
                                echo_state = 'passed'
                                echo_buf = ''
                                return unwrapped
                        if probe and SENTINEL_CHAT_RE.match(probe):
                            trigger_empty_retry = True
                            echo_buf = ''
                            return ''
                        if len(echo_ref) >= 40 and probe and probe == echo_ref.rstrip():
                            trigger_echo_retry = True
                            echo_buf = ''
                            return ''
                        echo_state = 'passed'
                        out = echo_buf
                        echo_buf = ''
                        return out

                    def _native_completed() -> list[dict[str, Any]]:
                        return [
                            {
                                'id': v.get('id') or f'call_{k}',
                                'type': 'function',
                                'function': {'name': v.get('name', ''), 'arguments': v.get('arguments', '')},
                            }
                            for k, v in sorted(native_by_idx.items())
                            if v.get('name')
                        ]

                    def _flush_pending(finish_obj: dict[str, Any] | None = None) -> bool:
                        """Flush recovered text/tools; returns True if finish_obj was suppressed for empty-answer retry."""
                        nonlocal emitted_recovered, trigger_empty_retry
                        if not emitted_recovered:
                            emitted_recovered = True
                            if flt is not None:
                                rem_text, rec_calls = flt.finalize(_native_completed())
                                if rem_text:
                                    _emit_sse({
                                        'id': last_cid,
                                        'object': 'chat.completion.chunk',
                                        'created': last_created,
                                        'model': last_model,
                                        'choices': [{'index': 0, 'delta': {'content': _apply_prefix(rem_text)}, 'finish_reason': None}],
                                    })
                                if rec_calls:
                                    base_idx = (max(native_by_idx) + 1) if native_by_idx else 0
                                    indexed = [
                                        {
                                            'index': base_idx + i,
                                            'id': tc['id'],
                                            'type': 'function',
                                            'function': {'name': tc['function']['name'], 'arguments': tc['function']['arguments']},
                                        }
                                        for i, tc in enumerate(rec_calls)
                                    ]
                                    _emit_sse({
                                        'id': last_cid,
                                        'object': 'chat.completion.chunk',
                                        'created': last_created,
                                        'model': last_model,
                                        'choices': [{'index': 0, 'delta': {'tool_calls': indexed}, 'finish_reason': None}],
                                    })
                                    if finish_obj is not None:
                                        chs = finish_obj.get('choices') or []
                                        if chs and isinstance(chs[0], dict):
                                            chs[0]['finish_reason'] = 'tool_calls'
                        if not emitted_visible and echo_retry_body is not None:
                            trigger_empty_retry = True
                            return True
                        if finish_obj is not None:
                            _emit_sse(finish_obj)
                        return False

                    for raw_line in resp:
                        line = raw_line.decode('utf8', errors='replace')
                        stripped = line.strip()
                        if not stripped.startswith('data:'):
                            if stripped:
                                self._write_client(raw_line)
                            continue
                        payload_str = stripped[5:].strip()
                        if payload_str == '[DONE]':
                            flushed_echo = _finalize_echo_buf()
                            if trigger_echo_retry or trigger_empty_retry:
                                break
                            if flushed_echo:
                                out_txt = flt.feed(flushed_echo) if flt is not None else flushed_echo
                                if out_txt:
                                    _emit_sse({
                                        'id': last_cid,
                                        'object': 'chat.completion.chunk',
                                        'created': last_created,
                                        'model': last_model,
                                        'choices': [{'index': 0, 'delta': {'content': _apply_prefix(out_txt)}, 'finish_reason': None}],
                                    })
                            if _flush_pending(None):
                                break
                            self._write_client(b'data: [DONE]\n\n')
                            break
                        try:
                            evt = json.loads(payload_str)
                        except ValueError:
                            self._write_client(raw_line)
                            continue
                        if not sse_cid and isinstance(evt.get('id'), str):
                            last_cid = evt['id']
                        if isinstance(evt.get('model'), str):
                            last_model = evt['model']
                        if isinstance(evt.get('created'), int):
                            last_created = evt['created']
                        choices = evt.get('choices')
                        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                            _emit_sse(evt)
                            continue
                        ch0 = choices[0]
                        delta = ch0.get('delta')
                        if isinstance(delta, dict):
                            if headers_already_sent and delta.get('role') == 'assistant':
                                delta.pop('role', None)
                            if suppress_thinking:
                                delta.pop('reasoning_content', None)
                                delta.pop('reasoning', None)
                            if flt is not None:
                                # Track upstream native tool_calls for deduplication
                                if isinstance(delta.get('tool_calls'), list):
                                    for tc in delta['tool_calls']:
                                        if not isinstance(tc, dict):
                                            continue
                                        idx = int(tc.get('index', 0) or 0)
                                        slot = native_by_idx.setdefault(idx, {'id': '', 'name': '', 'arguments': ''})
                                        if tc.get('id'):
                                            slot['id'] = str(tc['id'])
                                        fn = tc.get('function') or {}
                                        if fn.get('name'):
                                            slot['name'] += str(fn['name'])
                                        if fn.get('arguments'):
                                            slot['arguments'] += str(fn['arguments'])
                            content_piece = delta.get('content')
                            if isinstance(content_piece, str) and content_piece:
                                proc_piece = content_piece
                                if suppress_thinking:
                                    proc_piece = _strip_leading_think(proc_piece)
                                if proc_piece and echo_state == 'checking':
                                    proc_piece = _check_echo(proc_piece)
                                    if trigger_echo_retry or trigger_empty_retry:
                                        break
                                if proc_piece and flt is not None:
                                    proc_piece = flt.feed(proc_piece)
                                if proc_piece:
                                    delta['content'] = _apply_prefix(proc_piece)
                                else:
                                    delta.pop('content', None)
                            if not delta and ch0.get('finish_reason') is None and not evt.get('usage'):
                                continue
                        if ch0.get('finish_reason') is not None:
                            flushed_echo = _finalize_echo_buf()
                            if trigger_echo_retry or trigger_empty_retry:
                                break
                            if flushed_echo:
                                out_txt = flt.feed(flushed_echo) if flt is not None else flushed_echo
                                if out_txt:
                                    if not isinstance(delta, dict):
                                        delta = {}
                                    prev_c = delta.get('content') if isinstance(delta.get('content'), str) else ''
                                    delta['content'] = _apply_prefix(out_txt) + prev_c
                            if isinstance(delta, dict) and delta:
                                content_evt = {
                                    'id': last_cid,
                                    'object': evt.get('object', 'chat.completion.chunk'),
                                    'created': last_created,
                                    'model': last_model,
                                    'choices': [{'index': ch0.get('index', 0), 'delta': delta, 'finish_reason': None}],
                                }
                                _emit_sse(content_evt)
                                ch0['delta'] = {}
                            if _flush_pending(evt):
                                break
                        else:
                            _emit_sse(evt)
                    if not trigger_echo_retry and not trigger_empty_retry:
                        flushed_echo = _finalize_echo_buf()
                        if not trigger_echo_retry and not trigger_empty_retry and flushed_echo:
                            out_txt = flt.feed(flushed_echo) if flt is not None else flushed_echo
                            if out_txt:
                                _emit_sse({
                                    'id': last_cid,
                                    'object': 'chat.completion.chunk',
                                    'created': last_created,
                                    'model': last_model,
                                    'choices': [{'index': 0, 'delta': {'content': _apply_prefix(out_txt)}, 'finish_reason': None}],
                                })
                        if not trigger_echo_retry and not trigger_empty_retry:
                            if not _flush_pending(None):
                                self.close_connection = True
                else:
                    data = resp.read()
                    if resp.status == 200 and (recover_tools or prepend_reasoning or suppress_thinking or suppress_echo_of or echo_retry_body or prefix_before_content):
                        try:
                            obj = json.loads(data.decode('utf8'))
                            choices = obj.get('choices') or []
                            if choices and isinstance(choices[0], dict):
                                msg = choices[0].get('message') or {}
                                changed = False
                                if suppress_thinking:
                                    if msg.pop('reasoning_content', None) is not None:
                                        changed = True
                                    if msg.pop('reasoning', None) is not None:
                                        changed = True
                                    if isinstance(msg.get('content'), str):
                                        eth, stripped_c = _split_content_thinking(msg['content'])
                                        if eth:
                                            msg['content'] = stripped_c
                                            changed = True
                                probe = (msg.get('content') or '').strip()
                                if state.strata_mode and probe:
                                    unwrapped = _unwrap_chat_mode_json(probe)
                                    if unwrapped is not None:
                                        msg['content'] = unwrapped
                                        probe = unwrapped
                                        changed = True
                                echo_ref = suppress_echo_of.lstrip() if (suppress_echo_of and echo_retry_body is not None) else ''
                                if len(echo_ref) >= 40 and probe and (probe == echo_ref.rstrip() or (len(probe) >= 100 and echo_ref.startswith(probe[:100]))):
                                    trigger_echo_retry = True
                                elif echo_retry_body is not None and not msg.get('tool_calls') and (not probe or re.fullmatch(r'\{\s*"mode"\s*:\s*"chat"\s*\}', probe)):
                                    trigger_empty_retry = True
                                if not trigger_echo_retry and not trigger_empty_retry:
                                    if prepend_reasoning and not msg.get('reasoning_content'):
                                        msg['reasoning_content'] = prepend_reasoning
                                        changed = True
                                    txt = msg.get('content')
                                    if recover_tools and isinstance(txt, str) and TOOL_CALL_OPEN in txt:
                                        flt = LeakedToolCallFilter(recover_tools, has_skill_split, state)
                                        cleaned = flt.feed(txt)
                                        native_tcs = list(msg.get('tool_calls') or [])
                                        rem, rec_calls = flt.finalize(native_tcs)
                                        final_txt = (cleaned + rem).strip()
                                        if rec_calls or (cleaned + rem) != txt:
                                            msg['content'] = final_txt or None
                                            if rec_calls:
                                                msg['tool_calls'] = native_tcs + rec_calls
                                                choices[0]['finish_reason'] = 'tool_calls'
                                            changed = True
                                    if prefix_before_content and isinstance(msg.get('content'), str) and msg['content']:
                                        msg['content'] = prefix_before_content + msg['content']
                                        changed = True
                                    if changed:
                                        data = json.dumps(obj, ensure_ascii=False).encode('utf8')
                        except Exception:
                            pass
                    if not trigger_echo_retry and not trigger_empty_retry:
                        self.send_response(status_code)
                        self.send_header('Content-Type', ct)
                        self.send_header('Content-Length', str(len(data)))
                        self.end_headers()
                        self._write_client(data)
            except _ClientDisconnected:
                state.inc('client_aborts')
                self.close_connection = True
                return
            except Exception:
                if (up is not None and up.aborted.is_set()) or _is_client_closed(self.connection):
                    state.inc('client_aborts')
                    self.close_connection = True
                    return
                raise
            finally:
                if up is not None:
                    up.close()
                else:
                    try:
                        resp.close()
                    except Exception:
                        pass
            if (trigger_echo_retry or trigger_empty_retry) and echo_retry_body is not None:
                state.inc('echo_retries' if trigger_echo_retry else 'empty_retries')
                return self._forward_raw(
                    method,
                    path,
                    echo_retry_body,
                    headers,
                    is_stream,
                    recover_tools=recover_tools,
                    has_skill_split=has_skill_split,
                    headers_already_sent=sent_http_headers,
                    sse_cid=last_cid if is_stream else sse_cid,
                    prepend_reasoning='' if is_stream else prepend_reasoning,
                    suppress_thinking=True,
                    prefix_before_content=pending_prefix,
                )

        def do_GET(self) -> None:
            if self.path == '/__strict/status':
                return self._send_json(200, state.snapshot_stats())
            if self.path == '/__strict/stats':
                return self._send_json(200, state.snapshot_stats())
            self._forward_raw('GET', self.path, None, self._copy_headers(), False)

        def do_POST(self) -> None:
            try:
                cl = int(self.headers.get('Content-Length', '0') or '0')
            except ValueError:
                return self._send_json(400, {'error': 'Invalid Content-Length'})
            if cl < 0 or cl > 64 * 1024 * 1024:
                return self._send_json(413, {'error': 'Request body too large'})
            raw = self.rfile.read(cl) if cl > 0 else b''
            if self.path == '/__strict/mode':
                # Reject cross-origin browser CSRF (require JSON content-type and no Origin header).
                ct_in = str(self.headers.get('Content-Type', '')).lower()
                if self.headers.get('Origin') or 'application/json' not in ct_in:
                    return self._send_json(403, {'error': 'Loopback JSON requests only'})
                try:
                    data = json.loads(raw.decode('utf8') or '{}')
                except Exception:
                    return self._send_json(400, {'error': 'Invalid JSON'})
                mode = str(data.get('mode', 'status')).lower()
                if mode == 'on':
                    state.set_enabled(True)
                elif mode == 'off':
                    state.set_enabled(False)
                elif mode == 'toggle':
                    state.set_enabled(not state.is_enabled())
                elif mode != 'status':
                    return self._send_json(400, {'error': 'Use on, off, toggle, or status'})
                return self._send_json(200, state.snapshot_stats())

            fwd_headers = self._copy_headers()
            if not self.path.startswith('/v1/chat/completions'):
                return self._forward_raw('POST', self.path, raw, fwd_headers, False)

            state.inc('total')
            try:
                payload = json.loads(raw.decode('utf8'))
            except Exception:
                state.inc('passthrough')
                return self._forward_raw('POST', self.path, raw, fwd_headers, False)

            tools = payload.get('tools') or []
            is_stream = bool(payload.get('stream'))
            tool_choice = payload.get('tool_choice')
            raw_max = payload.get('max_completion_tokens')
            if raw_max is None:
                raw_max = payload.get('max_tokens')
            orig_max = (
                int(raw_max)
                if isinstance(raw_max, (int, float)) and not isinstance(raw_max, bool) and int(raw_max) > 0
                else 0
            )
            # Bypass `anyOf` for Qwen Code auto-compaction (`chat-compression`) requests:
            # keep `tools` intact for KV-cache sharing, force thinking OFF, and omit `\n` prefill
            # so `<analysis>` + `<state_snapshot>` XML streams cleanly and fast.
            if _is_compaction_request(payload):
                state.inc('passthrough')
                comp_body = json.dumps(_strip_thinking_controls_for_nothink(payload), ensure_ascii=False).encode('utf8')
                return self._forward_raw('POST', self.path, comp_body, fwd_headers, is_stream, alt_body=raw)

            if (
                not state.is_enabled()
                or not isinstance(tools, list)
                or not tools
                or tool_choice == 'none'
                or payload.get('response_format') is not None
            ):
                state.inc('passthrough')
                th_en, th_fwd = _extract_thinking_controls(payload)
                # When Thinking is explicitly OFF on Basalt-Ada (Strict ON or OFF, tools or no tools),
                # normalize thinking-off flags and add the 1-token newline assistant prefill so Qwen4
                # never leaks internal thinking monologue into normal answer content.
                if not th_en and payload.get('response_format') is None and state.is_basalt_upstream():
                    clean_off = _strip_thinking_controls_for_nothink(payload)
                    prefilled_off = _with_basalt_nothink_prefill(clean_off)
                    if prefilled_off is not None:
                        clean_bytes = json.dumps(clean_off, ensure_ascii=False).encode('utf8')
                        pref_bytes = json.dumps(prefilled_off, ensure_ascii=False).encode('utf8')
                        return self._forward_raw('POST', self.path, pref_bytes, fwd_headers, is_stream, alt_body=clean_bytes)
                # Keep Strict: OFF transparent when Thinking is ON; when Strict is ON, prevent tiny
                # non-streaming background side-queries (e.g., max_tokens <= 256 summaries) from running hidden thinking.
                if state.is_enabled() and not is_stream and 0 < orig_max <= 256:
                    if th_en and not th_fwd:
                        nt_body = json.dumps(_strip_thinking_controls_for_nothink(payload), ensure_ascii=False).encode('utf8')
                        return self._forward_raw('POST', self.path, nt_body, fwd_headers, is_stream, alt_body=raw)
                # On Strata with Strict/anyOf OFF, give native tool-calling main turns the same
                # behavioral/tool-routing guidance that Basalt receives via STRICT_ADDENDUM (without JSON wrappers).
                if (
                    state.strata_mode
                    and not state.is_enabled()
                    and isinstance(tools, list)
                    and tools
                    and tool_choice != 'none'
                    and payload.get('response_format') is None
                    and not (not is_stream and 0 < orig_max <= 256)
                ):
                    guided = _with_native_tool_addendum(payload)
                    if guided is not None:
                        guided_bytes = json.dumps(guided, ensure_ascii=False).encode('utf8')
                        return self._forward_raw('POST', self.path, guided_bytes, fwd_headers, is_stream, alt_body=raw)
                return self._forward_raw('POST', self.path, raw, fwd_headers, is_stream)

            # Strict `anyOf` decision call on EVERY action turn
            messages = list(payload.get('messages') or [])
            # Defensively strip any trailing 1-token assistant newline prefill before `response_format: json_schema`
            if (
                messages
                and isinstance(messages[-1], dict)
                and str(messages[-1].get('role') or '').lower() == 'assistant'
                and not messages[-1].get('tool_calls')
                and messages[-1].get('content') == '\n'
            ):
                messages = messages[:-1]
            # Instant pre-gate for explicit forbidden browser management requests (when shell/browser tools are present)
            latest_u = _latest_user_text(messages)
            has_browser_or_shell = any(
                (t.get('function') or {}).get('name', '').lower() in SHELL_TOOL_NAMES
                or (t.get('function') or {}).get('name', '').lower() == 'skill'
                for t in tools if isinstance(t, dict)
            )
            if has_browser_or_shell and re.search(
                r'\bveil-browser\.cmd\s+(?:enable|disable|test)\b|\bagent-browser\.exe\b|--cdp\s+\d+|\b(?:open|navigate\s+to|go\s+to|load|visit)\s+(?:brave|chrome|file)://|\b(?:open|navigate\s+to|run|execute)\s+javascript:',
                latest_u,
                re.I,
            ):
                state.inc('blocked_browser')
                refusal = 'Refused: restricted browser URL, raw binary, --cdp, or user-only Controls command (enable/disable/test).'
                model_name = str(payload.get('model') or '')
                if is_stream:
                    data = format_sse_text(model_name, refusal)
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
                    self.send_header('Cache-Control', 'no-cache')
                    self.send_header('Connection', 'close')
                    self.end_headers()
                    self.wfile.write(data)
                    self.wfile.flush()
                    self.close_connection = True
                    return
                return self._send_json(200, make_text_completion(model_name, refusal, {}))
            forced_name = (tool_choice.get('function') or {}).get('name') if isinstance(tool_choice, dict) and tool_choice.get('type') == 'function' else None
            is_schema_side_query = (forced_name == 'respond_in_schema' and len(tools) == 1)
            require_call = (tool_choice == 'required') or bool(forced_name)
            allow_status = not require_call
            try:
                schema, valid_names, has_skill_split = build_anyof_schema(
                    tools, messages, tool_choice, allow_status=allow_status,
                )
            except Exception:
                state.inc('fallbacks')
                return self._forward_raw('POST', self.path, raw, fwd_headers, is_stream)

            has_writer = any(
                (t.get('function') or {}).get('name', '').lower() in ('write_file', 'edit', 'create_file')
                for t in tools
                if isinstance(t, dict)
            )
            thinking_enabled, think_fields = _extract_thinking_controls(payload)
            if is_schema_side_query and not is_stream and thinking_enabled and not think_fields and 0 < orig_max <= 256:
                thinking_enabled = False
                think_fields = {'chat_template_kwargs': {'enable_thinking': False}}

            tool_summary = _format_tool_summary(tools, forced_name)
            if is_schema_side_query:
                sys_add = (
                    'Return a single valid JSON object matching the required respond_in_schema schema.'
                    + (('\n' + tool_summary) if tool_summary else '')
                )
            else:
                sys_add = STRICT_ADDENDUM
                if tool_summary:
                    sys_add += (
                        '\nDirect tools available (prefer a matching direct tool over load_skill; '
                        'follow each parameter description strictly and OMIT optional parameters unless explicitly requested with a value in the user message — never invent defaults):\n'
                        + tool_summary
                    )

            # Stream `anyOf` whenever the caller wants SSE (both Thinking ON and Thinking OFF)
            # so thinking closes immediately, writer tools emit live preparation deltas, and
            # Temporary Chat shows live progress while large files are being generated.
            use_stream_anyof = is_stream and not is_schema_side_query
            anyof_messages = _append_system_addendum(messages, sys_add)
            anyof_payload: dict[str, Any] = {
                'model': payload.get('model'),
                'messages': anyof_messages,
                'stream': use_stream_anyof,
                'response_format': {
                    'type': 'json_schema',
                    'json_schema': {'name': 'veil_strict_calls', 'strict': True, 'schema': schema},
                },
            }
            if use_stream_anyof and isinstance(payload.get('stream_options'), dict):
                anyof_payload['stream_options'] = copy.deepcopy(payload['stream_options'])
            if thinking_enabled:
                # Let the upstream server (e.g., Basalt) decide context/thinking ceiling unless the caller explicitly set one.
                if payload.get('max_completion_tokens') is not None:
                    anyof_payload['max_completion_tokens'] = payload['max_completion_tokens']
                if payload.get('max_tokens') is not None:
                    anyof_payload['max_tokens'] = payload['max_tokens']
                # Preserve caller's sampling params (or let engine use its thinking defaults; never force temp=0)
                for skey in ('temperature', 'top_p', 'top_k', 'min_p', 'presence_penalty', 'repetition_penalty'):
                    if payload.get(skey) is not None:
                        anyof_payload[skey] = payload[skey]
            else:
                if is_schema_side_query:
                    router_max = max(256, min(orig_max or 1024, 4096))
                else:
                    eff_max = orig_max or 2048
                    router_max = max(8192, min(eff_max, 16384)) if has_writer else max(512, min(eff_max, 1536))
                anyof_payload['max_tokens'] = router_max
                anyof_payload['temperature'] = 0
            anyof_payload.update(think_fields)

            req_headers = dict(fwd_headers)
            req_headers['Content-Type'] = 'application/json'

            headers_sent = False
            stream_cid = 'chatcmpl-strict-' + uuid.uuid4().hex[:12]
            stream_created = int(time.time())
            streamed_reasoning = ''
            model_name = str(payload.get('model') or '')
            usage: dict[str, Any] = {}
            finish_reason: str | None = None
            content = ''

            def _ensure_sse_headers() -> None:
                nonlocal headers_sent
                if not headers_sent:
                    try:
                        self.send_response(200)
                        self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
                        self.send_header('Cache-Control', 'no-cache')
                        self.send_header('Connection', 'close')
                        self.end_headers()
                        headers_sent = True
                    except CLIENT_DISCONNECT_ERRORS as exc:
                        raise _ClientDisconnected() from exc

            def _open_anyof(body_dict: dict[str, Any]) -> tuple[_AbortableUpstream | None, Any]:
                data_bytes = json.dumps(body_dict, ensure_ascii=False).encode('utf8')
                return self._open_upstream('POST', '/v1/chat/completions', data_bytes, req_headers, timeout=300.0)

            up_anyof: _AbortableUpstream | None = None
            try:
                up_anyof, resp_anyof = _open_anyof(anyof_payload)
                st_anyof = getattr(resp_anyof, 'status', getattr(resp_anyof, 'code', 200))
                if st_anyof in (400, 422):
                    if up_anyof is not None:
                        up_anyof.close()
                    else:
                        try:
                            resp_anyof.close()
                        except Exception:
                            pass
                    retry_payload = {k: v for k, v in anyof_payload.items() if k != 'chat_template_kwargs'}
                    rf = retry_payload.get('response_format')
                    if isinstance(rf, dict) and isinstance(rf.get('json_schema'), dict) and 'schema' in rf['json_schema']:
                        retry_payload['response_format'] = {
                            **rf,
                            'json_schema': {
                                **rf['json_schema'],
                                'schema': _strip_schema_max_length(rf['json_schema']['schema']),
                            },
                        }
                    if retry_payload != anyof_payload:
                        up_anyof, resp_anyof = _open_anyof(retry_payload)
                        st_anyof = getattr(resp_anyof, 'status', getattr(resp_anyof, 'code', 200))
                if st_anyof >= 400:
                    if up_anyof is not None:
                        up_anyof.close()
                    else:
                        try:
                            resp_anyof.close()
                        except Exception:
                            pass
                    state.inc('fallbacks')
                    return self._forward_raw('POST', self.path, raw, fwd_headers, is_stream, recover_tools=tools, has_skill_split=has_skill_split)
            except _ClientDisconnected:
                state.inc('client_aborts')
                self.close_connection = True
                return
            except Exception:
                if (up_anyof is not None and up_anyof.aborted.is_set()) or _is_client_closed(self.connection):
                    if up_anyof is not None:
                        up_anyof.close()
                    state.inc('client_aborts')
                    self.close_connection = True
                    return
                if up_anyof is not None:
                    up_anyof.close()
                state.inc('fallbacks')
                return self._forward_raw('POST', self.path, raw, fwd_headers, is_stream, recover_tools=tools, has_skill_split=has_skill_split)

            is_sse_resp = use_stream_anyof and (
                'text/event-stream' in (resp_anyof.headers.get('Content-Type') or '').lower()
            )
            prep_tc_id: str | None = None
            prep_tool_name: str | None = None
            if is_sse_resp:
                role_sent = False
                thinking_done_sent = False
                detected_tool_name: str | None = None
                detected_file_path = ''
                last_progress_emit = 0.0
                content_parts: list[str] = []
                reasoning_parts: list[str] = []
                content_chars = 0
                anyof_json_cap = 262144 if has_writer else 16384
                anyof_json_overflow = False
                try:
                    for raw_line in resp_anyof:
                        stripped = raw_line.decode('utf8', errors='replace').strip()
                        if not stripped.startswith('data:'):
                            continue
                        payload_str = stripped[5:].strip()
                        if payload_str == '[DONE]':
                            break
                        try:
                            evt = json.loads(payload_str)
                        except ValueError:
                            continue
                        if isinstance(evt.get('id'), str):
                            stream_cid = evt['id']
                        if isinstance(evt.get('model'), str) and evt['model']:
                            model_name = evt['model']
                        if isinstance(evt.get('created'), int):
                            stream_created = evt['created']
                        if isinstance(evt.get('usage'), dict) and evt['usage']:
                            usage = evt['usage']
                        chs = evt.get('choices') or []
                        if not chs or not isinstance(chs[0], dict):
                            continue
                        ch0 = chs[0]
                        if ch0.get('finish_reason') is not None:
                            finish_reason = ch0.get('finish_reason')
                        delta = ch0.get('delta') or {}
                        if isinstance(delta, dict):
                            r_piece = delta.get('reasoning_content')
                            if not isinstance(r_piece, str) or not r_piece:
                                r_piece = delta.get('reasoning')
                            if isinstance(r_piece, str) and r_piece:
                                reasoning_parts.append(r_piece)
                                _ensure_sse_headers()
                                out_delta: dict[str, Any] = {'reasoning_content': r_piece}
                                if not role_sent:
                                    out_delta['role'] = 'assistant'
                                    role_sent = True
                                out_evt = {
                                    'id': stream_cid,
                                    'object': 'chat.completion.chunk',
                                    'created': stream_created,
                                    'model': model_name,
                                    'choices': [{'index': 0, 'delta': out_delta, 'finish_reason': None}],
                                }
                                self._write_client(f'data: {json.dumps(out_evt, ensure_ascii=False)}\n\n'.encode('utf8'))
                            c_piece = delta.get('content')
                            if isinstance(c_piece, str) and c_piece:
                                # Signal exact moment `</think>` finished so UI stops the Thinking timer immediately.
                                if reasoning_parts and not thinking_done_sent:
                                    thinking_done_sent = True
                                    _ensure_sse_headers()
                                    self._write_client(b': veil-thinking-done\n\n')
                                content_parts.append(c_piece)
                                content_chars += len(c_piece)
                                # Inspect early JSON head for tool name & file_path to emit live preparation/progress.
                                if detected_tool_name is None and content_chars <= 512:
                                    head_txt = ''.join(content_parts)
                                    m_tool = ANYOF_FIRST_TOOL_RE.search(head_txt)
                                    if m_tool:
                                        cand = m_tool.group(1)
                                        if cand in valid_names:
                                            detected_tool_name = cand
                                            # Emit real OpenAI SSE tool preparation delta for large file writers
                                            # so Normal Chat immediately stops the Thinking timer & displays "Preparing…".
                                            if cand.lower() in STREAMABLE_WRITER_TOOLS:
                                                prep_tc_id = 'call_' + uuid.uuid4().hex[:12]
                                                prep_tool_name = cand
                                                _ensure_sse_headers()
                                                p_delta: dict[str, Any] = {
                                                    'tool_calls': [{
                                                        'index': 0,
                                                        'id': prep_tc_id,
                                                        'type': 'function',
                                                        'function': {'name': cand, 'arguments': ''},
                                                    }],
                                                }
                                                if not role_sent:
                                                    p_delta['role'] = 'assistant'
                                                    role_sent = True
                                                p_evt = {
                                                    'id': stream_cid,
                                                    'object': 'chat.completion.chunk',
                                                    'created': stream_created,
                                                    'model': model_name,
                                                    'choices': [{'index': 0, 'delta': p_delta, 'finish_reason': None}],
                                                }
                                                self._write_client(f'data: {json.dumps(p_evt, ensure_ascii=False)}\n\n'.encode('utf8'))
                                if detected_tool_name and not detected_file_path and content_chars <= 1024:
                                    head_txt = ''.join(content_parts)
                                    m_fp = ANYOF_FILEPATH_RE.search(head_txt)
                                    if m_fp:
                                        try:
                                            detected_file_path = json.loads('"' + m_fp.group(1) + '"').replace('\\', '/')
                                        except Exception:
                                            detected_file_path = m_fp.group(1).replace('\\\\', '/')
                                if detected_tool_name and (prep_tc_id is not None or content_chars >= 160):
                                    now_t = time.monotonic()
                                    if now_t - last_progress_emit >= 0.25:
                                        last_progress_emit = now_t
                                        _ensure_sse_headers()
                                        prog = {
                                            'id': prep_tc_id or '',
                                            'name': detected_tool_name,
                                            'filePath': detected_file_path,
                                            'chars': content_chars,
                                        }
                                        self._write_client(
                                            f': veil-tool-progress {json.dumps(prog, ensure_ascii=False)}\n\n'.encode('utf8')
                                        )
                                if content_chars > anyof_json_cap:
                                    anyof_json_overflow = True
                                    break
                except _ClientDisconnected:
                    state.inc('client_aborts')
                    self.close_connection = True
                    return
                except Exception:
                    if (up_anyof is not None and up_anyof.aborted.is_set()) or _is_client_closed(self.connection):
                        state.inc('client_aborts')
                        self.close_connection = True
                        return
                    state.inc('fallbacks')
                    if headers_sent:
                        post_role = 'user' if state.strata_mode else 'system'
                        fb_payload = _make_post_thinking_reply_payload(
                            payload, anyof_messages, ''.join(reasoning_parts), keep_tools=True,
                            trailing_system=True, trailing_role=post_role,
                        )
                        fb_alt = _make_post_thinking_reply_payload(
                            payload, messages, ''.join(reasoning_parts), keep_tools=True,
                            trailing_system=False,
                        )
                        fb_bytes = json.dumps(fb_payload, ensure_ascii=False).encode('utf8')
                        fb_alt_bytes = json.dumps(fb_alt, ensure_ascii=False).encode('utf8')
                        return self._forward_raw(
                            'POST', self.path, fb_bytes, req_headers, True,
                            recover_tools=tools, has_skill_split=has_skill_split,
                            headers_already_sent=True, sse_cid=stream_cid,
                            suppress_thinking=True,
                            alt_body=fb_alt_bytes,
                        )
                    return self._forward_raw('POST', self.path, raw, fwd_headers, is_stream, recover_tools=tools, has_skill_split=has_skill_split)
                finally:
                    if up_anyof is not None:
                        up_anyof.close()
                    else:
                        try:
                            resp_anyof.close()
                        except Exception:
                            pass
                streamed_reasoning = ''.join(reasoning_parts)
                content = ''.join(content_parts)
                if anyof_json_overflow:
                    finish_reason = 'length'
            else:
                try:
                    rjson = json.load(resp_anyof)
                except _ClientDisconnected:
                    state.inc('client_aborts')
                    self.close_connection = True
                    return
                except Exception:
                    if (up_anyof is not None and up_anyof.aborted.is_set()) or _is_client_closed(self.connection):
                        state.inc('client_aborts')
                        self.close_connection = True
                        return
                    state.inc('fallbacks')
                    return self._forward_raw('POST', self.path, raw, fwd_headers, is_stream, recover_tools=tools, has_skill_split=has_skill_split)
                finally:
                    if up_anyof is not None:
                        up_anyof.close()
                    else:
                        try:
                            resp_anyof.close()
                        except Exception:
                            pass
                choice = (rjson.get('choices') or [{}])[0]
                finish_reason = choice.get('finish_reason')
                msg_obj = choice.get('message') or {}
                content = msg_obj.get('content') or ''
                r_raw = msg_obj.get('reasoning_content') or msg_obj.get('reasoning') or ''
                streamed_reasoning = r_raw if isinstance(r_raw, str) else ''
                model_name = rjson.get('model') or model_name
                usage = rjson.get('usage') or {}

            if _is_client_closed(self.connection):
                state.inc('client_aborts')
                self.close_connection = True
                return

            extracted_think, json_content = _split_content_thinking(content)
            extra_reasoning = extracted_think if (extracted_think and not streamed_reasoning) else ''
            all_reasoning = streamed_reasoning or extra_reasoning

            def _fallback_after_anyof() -> None:
                if _is_client_closed(self.connection):
                    state.inc('client_aborts')
                    self.close_connection = True
                    return
                state.inc('fallbacks')
                if is_stream and headers_sent:
                    keep_fb_tools = prep_tc_id is None
                    post_role = 'user' if state.strata_mode else 'system'
                    fb_payload = _make_post_thinking_reply_payload(
                        payload, anyof_messages, all_reasoning, keep_tools=keep_fb_tools,
                        trailing_system=True, trailing_role=post_role,
                    )
                    fb_alt = _make_post_thinking_reply_payload(
                        payload, messages, all_reasoning, keep_tools=keep_fb_tools,
                        trailing_system=False,
                    )
                    fb_retry_clean = _make_post_thinking_reply_payload(
                        payload, messages, '', keep_tools=keep_fb_tools,
                        include_reasoning=False, trailing_system=False,
                    )
                    fb_bytes = json.dumps(fb_payload, ensure_ascii=False).encode('utf8')
                    fb_alt_bytes = json.dumps(fb_alt, ensure_ascii=False).encode('utf8')
                    fb_retry_bytes = json.dumps(fb_retry_clean, ensure_ascii=False).encode('utf8')
                    return self._forward_raw(
                        'POST', self.path, fb_bytes, req_headers, True,
                        recover_tools=tools if keep_fb_tools else None,
                        has_skill_split=has_skill_split,
                        headers_already_sent=True, sse_cid=stream_cid,
                        suppress_thinking=True,
                        echo_retry_body=fb_retry_bytes,
                        alt_body=fb_alt_bytes,
                    )
                return self._forward_raw('POST', self.path, raw, fwd_headers, is_stream, recover_tools=tools, has_skill_split=has_skill_split)

            if finish_reason == 'length':
                return _fallback_after_anyof()

            try:
                parsed = json.loads(json_content)
                if parsed.get('mode') == 'chat':
                    raw_calls = []
                elif parsed.get('mode') == 'tools' and isinstance(parsed.get('calls'), list):
                    raw_calls = parsed['calls']
                else:
                    raise ValueError('Invalid mode/calls payload')
            except Exception:
                return _fallback_after_anyof()

            local_stats = {'capped_skill': 0, 'capped_shell': 0, 'capped_mixed': 0, 'blocked_browser': 0, 'parallel_batches': 0}
            tool_calls, blocked_notes = normalize_and_cap_calls(raw_calls, valid_names, has_skill_split, local_stats)
            for k, v in local_stats.items():
                if v:
                    state.inc(k, v)

            if blocked_notes and not tool_calls:
                refusal = 'Blocked by Veil strict safety policy: ' + '; '.join(blocked_notes)
                if is_stream:
                    try:
                        already_streamed_role = headers_sent
                        _ensure_sse_headers()
                        if extra_reasoning and not already_streamed_role:
                            r_evt = {
                                'id': stream_cid, 'object': 'chat.completion.chunk', 'created': stream_created, 'model': model_name,
                                'choices': [{'index': 0, 'delta': {'role': 'assistant', 'reasoning_content': extra_reasoning}, 'finish_reason': None}],
                            }
                            self._write_client(f'data: {json.dumps(r_evt, ensure_ascii=False)}\n\n'.encode('utf8'))
                            already_streamed_role = True
                        c1_delta: dict[str, Any] = {'content': refusal}
                        if not already_streamed_role:
                            c1_delta['role'] = 'assistant'
                        c1 = {
                            'id': stream_cid, 'object': 'chat.completion.chunk', 'created': stream_created, 'model': model_name,
                            'choices': [{'index': 0, 'delta': c1_delta, 'finish_reason': None}],
                        }
                        c2 = {
                            'id': stream_cid, 'object': 'chat.completion.chunk', 'created': stream_created, 'model': model_name,
                            'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}],
                        }
                        self._write_client(f'data: {json.dumps(c1, ensure_ascii=False)}\n\ndata: {json.dumps(c2, ensure_ascii=False)}\n\ndata: [DONE]\n\n'.encode('utf8'))
                    except _ClientDisconnected:
                        state.inc('client_aborts')
                    self.close_connection = True
                    return
                return self._send_json(200, make_text_completion(model_name, refusal, usage, reasoning_content=all_reasoning))

            status_note = ''
            if allow_status and tool_calls and parsed.get('mode') == 'tools' and isinstance(parsed.get('status'), str):
                status_note = _sanitize_status_note(parsed.get('status'), messages, valid_names)

            # On Strata (prompt-only JSON), if model placed its final chat answer inside `{"mode":"chat",...,"status":"..."}`,
            # return that clean plain-text answer immediately instead of discarding it or running a slow Pass 2.
            if state.strata_mode and not tool_calls and not blocked_notes and parsed.get('mode') == 'chat':
                chat_inline = _unwrap_chat_mode_json(json_content)
                if chat_inline:
                    state.inc('anyof_empty')
                    if is_stream:
                        try:
                            already_streamed_role = headers_sent
                            _ensure_sse_headers()
                            if extra_reasoning and not already_streamed_role:
                                r_evt = {
                                    'id': stream_cid, 'object': 'chat.completion.chunk', 'created': stream_created, 'model': model_name,
                                    'choices': [{'index': 0, 'delta': {'role': 'assistant', 'reasoning_content': extra_reasoning}, 'finish_reason': None}],
                                }
                                self._write_client(f'data: {json.dumps(r_evt, ensure_ascii=False)}\n\n'.encode('utf8'))
                                already_streamed_role = True
                            c1_delta: dict[str, Any] = {'content': chat_inline}
                            if not already_streamed_role:
                                c1_delta['role'] = 'assistant'
                            c1 = {
                                'id': stream_cid, 'object': 'chat.completion.chunk', 'created': stream_created, 'model': model_name,
                                'choices': [{'index': 0, 'delta': c1_delta, 'finish_reason': None}],
                            }
                            c2 = {
                                'id': stream_cid, 'object': 'chat.completion.chunk', 'created': stream_created, 'model': model_name,
                                'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}],
                            }
                            self._write_client(f'data: {json.dumps(c1, ensure_ascii=False)}\n\ndata: {json.dumps(c2, ensure_ascii=False)}\n\ndata: [DONE]\n\n'.encode('utf8'))
                        except _ClientDisconnected:
                            state.inc('client_aborts')
                        self.close_connection = True
                        return
                    return self._send_json(200, make_text_completion(model_name, chat_inline, usage, reasoning_content=all_reasoning))

            if tool_calls:
                state.inc('anyof_calls')
                matched_prep_id = None
                if prep_tc_id and prep_tool_name and tool_calls[0]['function']['name'] == prep_tool_name:
                    tool_calls[0]['id'] = prep_tc_id
                    matched_prep_id = prep_tc_id
                if is_stream:
                    try:
                        already_streamed_role = headers_sent
                        _ensure_sse_headers()
                        data = format_sse_tool_calls(
                            model_name,
                            tool_calls,
                            usage,
                            reasoning_content='' if already_streamed_role else all_reasoning,
                            content='' if matched_prep_id else status_note,
                            cid=stream_cid,
                            created=stream_created,
                            include_role=not already_streamed_role,
                            prepared_first_id=matched_prep_id,
                        )
                        self._write_client(data)
                    except _ClientDisconnected:
                        state.inc('client_aborts')
                    self.close_connection = True
                    return
                return self._send_json(200, make_tool_calls_completion(model_name, tool_calls, usage, reasoning_content=all_reasoning, content=status_note or None))

            # Empty calls == [] -> unconstrained streaming reply (reusing Step 1 KV cache prefix!).
            state.inc('anyof_empty')
            if all_reasoning:
                # Thinking already ran (and streamed live when is_stream): write the final answer without double-thinking!
                if is_stream and extra_reasoning and not headers_sent:
                    try:
                        _ensure_sse_headers()
                        r_evt = {
                            'id': stream_cid, 'object': 'chat.completion.chunk', 'created': stream_created, 'model': model_name,
                            'choices': [{'index': 0, 'delta': {'role': 'assistant', 'reasoning_content': extra_reasoning}, 'finish_reason': None}],
                        }
                        self._write_client(f'data: {json.dumps(r_evt, ensure_ascii=False)}\n\n'.encode('utf8'))
                    except _ClientDisconnected:
                        state.inc('client_aborts')
                        self.close_connection = True
                        return
                post_role = 'user' if state.strata_mode else 'system'
                reply_payload = _make_post_thinking_reply_payload(
                    payload, anyof_messages, all_reasoning, keep_tools=False,
                    include_reasoning=True, trailing_system=True, trailing_role=post_role,
                )
                reply_alt = _make_post_thinking_reply_payload(
                    payload, messages, all_reasoning, keep_tools=False,
                    include_reasoning=True, trailing_system=False,
                )
                retry_no_notes = _make_post_thinking_reply_payload(
                    payload, messages, '', keep_tools=False,
                    include_reasoning=False, trailing_system=False,
                )
                if state.is_basalt_upstream():
                    pref_reply = _with_basalt_nothink_prefill(reply_payload)
                    if pref_reply is not None:
                        reply_payload = pref_reply
                reply_bytes = json.dumps(reply_payload, ensure_ascii=False).encode('utf8')
                reply_alt_bytes = json.dumps(reply_alt, ensure_ascii=False).encode('utf8')
                retry_bytes = json.dumps(retry_no_notes, ensure_ascii=False).encode('utf8')
                return self._forward_raw(
                    'POST',
                    self.path,
                    reply_bytes,
                    req_headers,
                    is_stream,
                    recover_tools=tools,
                    has_skill_split=has_skill_split,
                    headers_already_sent=headers_sent,
                    sse_cid=stream_cid if headers_sent else None,
                    prepend_reasoning='' if is_stream else all_reasoning,
                    suppress_thinking=True,
                    suppress_echo_of=all_reasoning,
                    echo_retry_body=retry_bytes,
                    alt_body=reply_alt_bytes,
                )

            # No thinking happened during anyOf (e.g., Thinking: Off or engine skipped thinking) -> normal unconstrained reply.
            if not thinking_enabled:
                reply_payload = _strip_thinking_controls_for_nothink(payload)
                if not state.fallback_keep_tools:
                    reply_payload.pop('tools', None)
                    reply_payload.pop('tool_choice', None)
                    reply_payload['messages'] = _append_system_addendum(
                        messages,
                        'For any mathematics, equations, or derivations, typeset them in publication-style KaTeX LaTeX ($...$ inline, $$...$$ on separate lines for centered display blocks, \\begin{aligned}...\\end{aligned} for multi-step equations — never plain ASCII/Unicode formulas like 4444^4444 or log_10).',
                    )
                clean_bytes = json.dumps(reply_payload, ensure_ascii=False).encode('utf8')
                reply_bytes = clean_bytes
                reply_alt_bytes = None
                if state.is_basalt_upstream():
                    pref_off = _with_basalt_nothink_prefill(reply_payload)
                    if pref_off is not None:
                        reply_bytes = json.dumps(pref_off, ensure_ascii=False).encode('utf8')
                        reply_alt_bytes = clean_bytes
                return self._forward_raw(
                    'POST',
                    self.path,
                    reply_bytes,
                    req_headers,
                    is_stream,
                    recover_tools=tools,
                    has_skill_split=has_skill_split,
                    alt_body=reply_alt_bytes,
                )

            reply_payload = dict(payload)
            reply_alt_bytes = None
            if not state.fallback_keep_tools:
                reply_payload.pop('tools', None)
                reply_payload.pop('tool_choice', None)
                direct_note = (
                    'Tool routing is complete (no tools needed). Ignore the JSON mode/tool formatting rules above and '
                    'respond directly in clean Markdown to the user\'s latest message. '
                    'For any mathematics, equations, or derivations, typeset them in publication-style KaTeX LaTeX ($...$ inline, $$...$$ on separate lines for centered display blocks, \\begin{aligned}...\\end{aligned} for multi-step equations — never plain ASCII/Unicode formulas like 4444^4444 or log_10). '
                    'Never output JSON mode wrappers or <tool_call> tags.'
                )
                post_role = 'user' if state.strata_mode else 'system'
                reply_payload['messages'] = list(anyof_messages) + [{'role': post_role, 'content': direct_note}]
                alt_payload = dict(reply_payload)
                alt_payload['messages'] = _append_system_addendum(
                    messages,
                    'Respond directly in plain text to the user. Never output <tool_call> tags or XML tool markup.',
                )
                reply_alt_bytes = json.dumps(alt_payload, ensure_ascii=False).encode('utf8')
            reply_bytes = json.dumps(reply_payload, ensure_ascii=False).encode('utf8')
            return self._forward_raw(
                'POST',
                self.path,
                reply_bytes,
                req_headers,
                is_stream,
                recover_tools=tools,
                has_skill_split=has_skill_split,
                alt_body=reply_alt_bytes,
            )

        def _copy_headers(self) -> dict[str, str]:
            out: dict[str, str] = {}
            for k, v in self.headers.items():
                if k.lower() in ('host', 'content-length', 'connection', 'accept-encoding'):
                    continue
                out[k] = v
            return out

    return Handler


def start_server(
    host: str,
    port: int,
    upstream: str,
    flag_file: Path,
    fallback_keep_tools: bool = False,
    strata_mode: bool = False,
    default_off: bool = False,
):
    state = StrictProxyState(
        upstream,
        flag_file,
        fallback_keep_tools=fallback_keep_tools,
        strata_mode=strata_mode,
        default_off=default_off,
    )
    httpd = ThreadingHTTPServer((host, port), make_handler(state))
    return httpd, state


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=18083)
    ap.add_argument('--upstream', default='http://127.0.0.1:18082')
    ap.add_argument('--flag-file', type=Path, required=True)
    ap.add_argument('--fallback-keep-tools', action='store_true')
    ap.add_argument('--strata', action='store_true')
    ap.add_argument('--default-off', action='store_true')
    args = ap.parse_args()
    if args.host != '127.0.0.1':
        raise SystemExit('Refusing non-loopback bind')
    httpd, _ = start_server(
        args.host,
        args.port,
        args.upstream,
        args.flag_file,
        fallback_keep_tools=args.fallback_keep_tools,
        strata_mode=args.strata,
        default_off=args.default_off,
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == '__main__':
    main()
