"""Unified native Windows Setup Wizard for Qwen Veil (Tkinter GUI with CLI fallback)."""
from __future__ import annotations

import ctypes
import io
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import traceback
import webbrowser
from pathlib import Path

SRC = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC))

import check_runtime  # noqa: E402
import setup_veil  # noqa: E402

_tcl_root = Path(sys.base_prefix) / 'tcl'
if (_tcl_root / 'tcl8.6').is_dir() and 'TCL_LIBRARY' not in os.environ:
    os.environ['TCL_LIBRARY'] = str(_tcl_root / 'tcl8.6')
if (_tcl_root / 'tk8.6').is_dir() and 'TK_LIBRARY' not in os.environ:
    os.environ['TK_LIBRARY'] = str(_tcl_root / 'tk8.6')

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except Exception:
    tk = None  # type: ignore[assignment]


BG = '#141418'
CARD = '#1d1d24'
FIELD = '#272731'
BORDER = '#343442'
FG = '#f4f4f6'
MUTED = '#a6a6b6'
ACCENT = '#6845cc'
ACCENT_HOVER = '#7b58de'
OK = '#4ade80'
WARN = '#fbbf24'
ERR = '#f87171'

SKILL_LABELS: dict[str, str] = {
    'interactive-widgets': 'Interactive widgets (3D/Quiz/SVG + offline libs)',
    'local-pdf': 'PDF (read, merge, split)',
    'local-ocr': 'OCR (images & scans)',
    'local-docx': 'Word (.docx)',
    'local-pptx': 'PowerPoint (.pptx)',
    'local-spreadsheets': 'Excel (.xlsx)',
    'local-svg': 'SVG vector art',
    'local-latex': 'LaTeX & Beamer',
    'local-data-analysis': 'Data analysis (pandas)',
    'local-visualization': 'Charts (matplotlib)',
    'local-mathematics': 'Math (SymPy / SciPy)',
    'local-machine-learning': 'ML (scikit-learn)',
}


class _QueueWriter(io.TextIOBase):
    def __init__(self, q: queue.Queue, tag: str = 'log') -> None:
        self._q = q
        self._tag = tag

    def write(self, s: str) -> int:
        if s:
            self._q.put((self._tag, s))
        return len(s)

    def flush(self) -> None:
        return None


class VeilSetupApp:
    def __init__(self, root: tk.Tk, *, smoke_test: bool = False) -> None:
        self.root = root
        self.smoke_test = smoke_test
        self.q: queue.Queue = queue.Queue()
        self.busy = False
        self.brave_path: Path | None = None
        self.edge_path: Path | None = None
        self.webview2_ok: bool = False
        self.seven_zip_path: Path | None = None
        self.winget_path: Path | None = None
        self.detected_engines: list[dict] = []
        self.fetched_models: list[str] = []
        self.configured_models: list[str] = []
        self._models_edited_manually: bool = False
        self._last_prefilled_dst: str = ''

        self.root.title(f'Qwen Veil Setup — Qwen Code Desktop {setup_veil.QWEN_VERSION}')
        self.root.configure(bg=BG)
        scale = max(1.0, self.root.winfo_fpixels('1i') / 96.0)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        w = min(sw - 60, max(int(880 * scale), 880))
        h = min(sh - 80, max(int(820 * scale), 760))
        self.root.minsize(min(w, int(740 * scale)), min(h, int(600 * scale)))
        self.root.geometry(f'{w}x{h}+{max(20, (sw - w) // 2)}+{max(12, (sh - h) // 2)}')
        self._apply_dark_titlebar()

        self._configure_styles()
        self._init_vars()
        self._build_ui()
        self._refresh_preflight()
        self._refresh_destination_state()
        if not smoke_test:
            self._detect_engines_async(initial=True)
            self.root.after(60, self._poll_queue)

    def _apply_dark_titlebar(self) -> None:
        try:
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            val = ctypes.c_int(1)
            for attr in (20, 19):
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:
            pass

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use('clam')
        except Exception:
            pass
        style.configure('TFrame', background=BG)
        style.configure('Card.TFrame', background=CARD)
        style.configure('TLabel', background=BG, foreground=FG, font=('Segoe UI', 10))
        style.configure('Card.TLabel', background=CARD, foreground=FG, font=('Segoe UI', 10))
        style.configure('Muted.TLabel', background=CARD, foreground=MUTED, font=('Segoe UI', 9))
        style.configure('Title.TLabel', background=BG, foreground=FG, font=('Segoe UI', 16, 'bold'))
        style.configure('Sub.TLabel', background=BG, foreground=MUTED, font=('Segoe UI', 9))
        style.configure('Sec.TLabel', background=CARD, foreground='#c4b5fd', font=('Segoe UI', 10, 'bold'))
        style.configure(
            'Dark.TCombobox',
            fieldbackground=FIELD,
            background=FIELD,
            foreground=FG,
            arrowcolor=FG,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
        )
        style.map(
            'Dark.TCombobox',
            fieldbackground=[('readonly', FIELD), ('disabled', '#1c1c22')],
            foreground=[('readonly', FG), ('disabled', MUTED)],
            selectbackground=[('readonly', ACCENT)],
            selectforeground=[('readonly', FG)],
        )
        style.configure(
            'Veil.Horizontal.TProgressbar',
            troughcolor=FIELD,
            background=ACCENT,
            bordercolor=BORDER,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=8,
        )
        self.root.option_add('*TCombobox*Listbox.background', FIELD)
        self.root.option_add('*TCombobox*Listbox.foreground', FG)
        self.root.option_add('*TCombobox*Listbox.selectBackground', ACCENT)
        self.root.option_add('*TCombobox*Listbox.selectForeground', FG)

    def _init_vars(self) -> None:
        base = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local')))
        self.default_runtime = base / 'Qwen Code Desktop/runtime/qwen-code'
        self.dest_var = tk.StringVar(value=str(base / 'Qwen Veil'))

        self.runtime_mode = tk.StringVar(value='download')
        self.download_channels = [
            f'Pinned {setup_veil.QWEN_VERSION} (verified)',
            'Latest Desktop release (auto-patch)',
        ]
        self.download_channel_var = tk.StringVar(value=self.download_channels[0])
        self.runtime_path_var = tk.StringVar(value='')

        self.engine_keys = list(setup_veil.ENGINE_PRESETS.keys())
        self.engine_labels = [setup_veil.ENGINE_PRESETS[k][0] for k in self.engine_keys]
        self.engine_label_var = tk.StringVar(value=self.engine_labels[0])
        self.upstream_var = tk.StringVar(value=setup_veil.ENGINE_PRESETS[self.engine_keys[0]][1])
        self.model_var = tk.StringVar(value='')
        self.api_key_var = tk.StringVar(value='local')
        self.auto_sync_models_var = tk.BooleanVar(value=True)

        self.feat_vars: dict[str, tk.BooleanVar] = {}
        for k in setup_veil.CHOICES:
            self.feat_vars[k] = tk.BooleanVar(value=True)

        self.ui_browser_var = tk.StringVar(value='Native Desktop (WebView2 — default)')
        self.offline_lock_var = tk.BooleanVar(value=True)
        self.cloudflare_cookie_exception_var = tk.BooleanVar(value=True)
        self.shortcut_var = tk.BooleanVar(value=True)
        self.keep_backup_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value='Ready')

        # Auto-select best initial runtime source
        if setup_veil.is_clean_pinned_runtime_dir(self.default_runtime) or setup_veil.is_clean_runtime_dir(self.default_runtime):
            self.runtime_mode.set('installed')
        else:
            local_exe = setup_veil.find_local_installer()
            if local_exe:
                self.runtime_mode.set('local')
                self.runtime_path_var.set(str(local_exe))
            else:
                self.runtime_mode.set('download')

    def _mk_btn(
        self,
        parent: tk.Widget,
        text: str,
        cmd,
        *,
        primary: bool = False,
        small: bool = False,
        danger: bool = False,
    ) -> tk.Button:
        bg = ACCENT if primary else ('#45212a' if danger else '#2d2d38')
        abg = ACCENT_HOVER if primary else ('#5e2b37' if danger else '#3b3b49')
        pad = (12, 5) if small else (16, 7)
        font = ('Segoe UI', 9, 'bold' if primary else 'normal') if small else ('Segoe UI', 10, 'bold' if primary else 'normal')
        return tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=bg,
            fg=FG,
            activebackground=abg,
            activeforeground=FG,
            disabledforeground='#71717f',
            relief='flat',
            bd=0,
            cursor='hand2',
            padx=pad[0],
            pady=pad[1],
            font=font,
        )

    def _mk_entry(self, parent: tk.Widget, var: tk.StringVar, *, show: str = '', width: int = 44) -> tk.Entry:
        return tk.Entry(
            parent,
            textvariable=var,
            show=show,
            width=width,
            bg=FIELD,
            fg=FG,
            insertbackground=FG,
            relief='flat',
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            font=('Segoe UI', 10),
        )

    def _mk_card(self, parent: tk.Widget, title: str) -> tk.Frame:
        outer = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=10)
        outer.pack(fill='x', pady=(0, 10))
        tk.Label(outer, text=title, bg=CARD, fg='#c4b5fd', font=('Segoe UI', 10, 'bold'), anchor='w').pack(fill='x', pady=(0, 6))
        return outer

    def _build_ui(self) -> None:
        # Header
        hdr = tk.Frame(self.root, bg=BG, padx=18, pady=12)
        hdr.pack(fill='x')
        tk.Label(hdr, text='Qwen Veil Setup', bg=BG, fg=FG, font=('Segoe UI', 16, 'bold')).pack(side='left')
        tk.Label(
            hdr,
            text=f'Qwen Code Desktop {setup_veil.QWEN_VERSION}  •  Isolated Local Suite',
            bg=BG,
            fg=MUTED,
            font=('Segoe UI', 9),
        ).pack(side='left', padx=(12, 0), pady=(5, 0))
        self.dest_badge = tk.Label(hdr, text='', bg='#252532', fg='#c4b5fd', font=('Segoe UI', 9, 'bold'), padx=10, pady=3)
        self.dest_badge.pack(side='right')

        # Scrollable middle pane
        mid = tk.Frame(self.root, bg=BG)
        mid.pack(fill='both', expand=True, padx=14)
        self.canvas = tk.Canvas(mid, bg=BG, highlightthickness=0)
        vsb = tk.Scrollbar(mid, orient='vertical', command=self.canvas.yview)
        self.body = tk.Frame(self.canvas, bg=BG)
        self.body.bind('<Configure>', lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self._win_id = self.canvas.create_window((0, 0), window=self.body, anchor='nw')
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self._win_id, width=e.width))
        self.canvas.configure(yscrollcommand=vsb.set)
        self.canvas.pack(side='left', fill='both', expand=True)
        vsb.pack(side='right', fill='y')
        self.canvas.bind_all('<MouseWheel>', self._on_mousewheel)

        # Card 1: Preflight Environment Checks
        c1 = self._mk_card(self.body, '1. Environment Checks')
        pf_row = tk.Frame(c1, bg=CARD)
        pf_row.pack(fill='x')
        self.py_lbl = tk.Label(pf_row, text='', bg=CARD, fg=OK, font=('Segoe UI', 9, 'bold'))
        self.py_lbl.pack(side='left', padx=(0, 12))
        self.wv_lbl = tk.Label(pf_row, text='', bg=CARD, fg=MUTED, font=('Segoe UI', 9, 'bold'))
        self.wv_lbl.pack(side='left', padx=(0, 12))
        self.brave_lbl = tk.Label(pf_row, text='', bg=CARD, fg=MUTED, font=('Segoe UI', 9, 'bold'))
        self.brave_lbl.pack(side='left', padx=(0, 8))
        self.btn_install_brave = self._mk_btn(pf_row, 'Install Brave', self._install_brave, small=True)
        self.sz_lbl = tk.Label(pf_row, text='', bg=CARD, fg=MUTED, font=('Segoe UI', 9, 'bold'))
        self.sz_lbl.pack(side='left', padx=(12, 8))
        self.btn_install_7z = self._mk_btn(pf_row, 'Install 7-Zip', self._install_7zip, small=True)
        self.btn_refresh = self._mk_btn(pf_row, 'Refresh', self._refresh_preflight, small=True)
        self.btn_refresh.pack(side='right')
        self.brave_warn = tk.Label(c1, text='', bg=CARD, fg=WARN, font=('Segoe UI', 9), anchor='w', wraplength=780, justify='left')

        # Card 2: Qwen Code Desktop Runtime Source
        c2 = self._mk_card(self.body, '2. Qwen Code Desktop Runtime')
        self.rb_installed = tk.Radiobutton(
            c2,
            text='Use existing clean Qwen Code Desktop runtime (auto-patches compatible versions)',
            variable=self.runtime_mode,
            value='installed',
            bg=CARD,
            fg=FG,
            selectcolor=FIELD,
            activebackground=CARD,
            activeforeground=FG,
            font=('Segoe UI', 9),
            anchor='w',
            command=self._update_runtime_hint,
        )
        self.rb_installed.pack(fill='x')
        dl_row = tk.Frame(c2, bg=CARD)
        dl_row.pack(fill='x', pady=(2, 0))
        self.rb_download = tk.Radiobutton(
            dl_row,
            text='Download official installer from GitHub (SHA-256 verified, never executed):',
            variable=self.runtime_mode,
            value='download',
            bg=CARD,
            fg=FG,
            selectcolor=FIELD,
            activebackground=CARD,
            activeforeground=FG,
            font=('Segoe UI', 9),
            anchor='w',
            command=self._update_runtime_hint,
        )
        self.rb_download.pack(side='left')
        self.download_channel_combo = ttk.Combobox(
            dl_row,
            textvariable=self.download_channel_var,
            values=self.download_channels,
            state='readonly',
            style='Dark.TCombobox',
            width=30,
        )
        self.download_channel_combo.pack(side='left', padx=(8, 0))
        self.download_channel_combo.bind('<<ComboboxSelected>>', lambda _e: (self.runtime_mode.set('download'), self._update_runtime_hint()))
        self.rb_local = tk.Radiobutton(
            c2,
            text='Use local setup .exe or clean runtime folder (any compatible Desktop version):',
            variable=self.runtime_mode,
            value='local',
            bg=CARD,
            fg=FG,
            selectcolor=FIELD,
            activebackground=CARD,
            activeforeground=FG,
            font=('Segoe UI', 9),
            anchor='w',
            command=self._update_runtime_hint,
        )
        self.rb_local.pack(fill='x', pady=(2, 0))
        r_row = tk.Frame(c2, bg=CARD)
        r_row.pack(fill='x', padx=(22, 0), pady=(4, 0))
        self.runtime_entry = self._mk_entry(r_row, self.runtime_path_var, width=36)
        self.runtime_entry.pack(side='left', fill='x', expand=True, ipady=4)
        self._mk_btn(r_row, 'Browse .exe', self._browse_exe, small=True).pack(side='left', padx=(6, 0))
        self._mk_btn(r_row, 'Browse Folder', self._browse_runtime_dir, small=True).pack(side='left', padx=(6, 0))
        self.runtime_hint = tk.Label(c2, text='', bg=CARD, fg=MUTED, font=('Segoe UI', 8), anchor='w')
        self.runtime_hint.pack(fill='x', pady=(4, 0))

        # Card 3: Inference Engine & Models
        c3 = self._mk_card(self.body, '3. Inference Engine & Models (OpenAI-Compatible)')
        g3 = tk.Frame(c3, bg=CARD)
        g3.pack(fill='x')
        g3.columnconfigure(1, weight=1)

        tk.Label(g3, text='Engine:', bg=CARD, fg=FG, font=('Segoe UI', 9)).grid(row=0, column=0, sticky='w', pady=3, padx=(0, 8))
        e_row = tk.Frame(g3, bg=CARD)
        e_row.grid(row=0, column=1, sticky='ew', pady=3)
        self.engine_combo = ttk.Combobox(e_row, textvariable=self.engine_label_var, values=self.engine_labels, state='readonly', style='Dark.TCombobox', width=32)
        self.engine_combo.pack(side='left')
        self.engine_combo.bind('<<ComboboxSelected>>', self._on_engine_selected)
        self.btn_detect = self._mk_btn(e_row, 'Auto-Detect Running', lambda: self._detect_engines_async(initial=False), small=True)
        self.btn_detect.pack(side='left', padx=(8, 0))

        tk.Label(g3, text='Server URL:', bg=CARD, fg=FG, font=('Segoe UI', 9)).grid(row=1, column=0, sticky='w', pady=3, padx=(0, 8))
        u_row = tk.Frame(g3, bg=CARD)
        u_row.grid(row=1, column=1, sticky='ew', pady=3)
        self.upstream_entry = self._mk_entry(u_row, self.upstream_var, width=32)
        self.upstream_entry.pack(side='left', fill='x', expand=True, ipady=4)
        self.upstream_var.trace_add('write', lambda *_: self._check_loopback_warn())
        self.btn_fetch = self._mk_btn(u_row, 'Fetch Models', self._fetch_models_async, small=True)
        self.btn_fetch.pack(side='left', padx=(8, 0))

        tk.Label(g3, text='Default Model:', bg=CARD, fg=FG, font=('Segoe UI', 9)).grid(row=2, column=0, sticky='w', pady=3, padx=(0, 8))
        m_row = tk.Frame(g3, bg=CARD)
        m_row.grid(row=2, column=1, sticky='ew', pady=3)
        self.model_combo = ttk.Combobox(m_row, textvariable=self.model_var, values=[], style='Dark.TCombobox')
        self.model_combo.pack(side='left', fill='x', expand=True)
        self.model_combo.bind('<Return>', lambda _e: self._add_model_from_input())
        self.model_combo.bind('<<ComboboxSelected>>', lambda _e: self._on_default_model_picked())
        self.btn_add_model = self._mk_btn(m_row, '+ Add', self._add_model_from_input, small=True)
        self.btn_add_model.pack(side='left', padx=(8, 0))

        tk.Label(g3, text='Model List:', bg=CARD, fg=FG, font=('Segoe UI', 9)).grid(row=3, column=0, sticky='nw', pady=3, padx=(0, 8))
        ml_row = tk.Frame(g3, bg=CARD)
        ml_row.grid(row=3, column=1, sticky='ew', pady=3)
        lb_wrap = tk.Frame(ml_row, bg=FIELD, highlightbackground=BORDER, highlightthickness=1)
        lb_wrap.pack(side='left', fill='both', expand=True)
        self.models_listbox = tk.Listbox(
            lb_wrap,
            height=3,
            bg=FIELD,
            fg=FG,
            selectbackground=ACCENT,
            selectforeground=FG,
            highlightthickness=0,
            bd=0,
            activestyle='none',
            font=('Segoe UI', 9),
        )
        ml_sb = tk.Scrollbar(lb_wrap, orient='vertical', command=self.models_listbox.yview)
        self.models_listbox.configure(yscrollcommand=ml_sb.set)
        self.models_listbox.pack(side='left', fill='both', expand=True, padx=4, pady=2)
        ml_sb.pack(side='right', fill='y')
        self.models_listbox.bind('<Double-Button-1>', lambda _e: self._set_selected_as_default())

        ml_btns = tk.Frame(ml_row, bg=CARD)
        ml_btns.pack(side='left', padx=(8, 0), anchor='n')
        self._mk_btn(ml_btns, 'Set Default', self._set_selected_as_default, small=True).pack(fill='x', pady=(0, 3))
        self._mk_btn(ml_btns, 'Remove', self._remove_selected_model, small=True).pack(fill='x', pady=(0, 3))
        self._mk_btn(ml_btns, 'Add Detected', self._add_all_detected_models, small=True).pack(fill='x')

        tk.Label(g3, text='API Key:', bg=CARD, fg=FG, font=('Segoe UI', 9)).grid(row=4, column=0, sticky='w', pady=3, padx=(0, 8))
        k_row = tk.Frame(g3, bg=CARD)
        k_row.grid(row=4, column=1, sticky='ew', pady=3)
        self.api_key_entry = self._mk_entry(k_row, self.api_key_var, width=22)
        self.api_key_entry.pack(side='left', ipady=3)
        tk.Label(k_row, text='Leave "local" for local servers; enter key for LAN/auth', bg=CARD, fg=MUTED, font=('Segoe UI', 8)).pack(side='left', padx=(8, 0))

        tk.Checkbutton(
            c3,
            text='Auto-sync models from server (/v1/models) when Qwen Veil starts & in Temporary Chat',
            variable=self.auto_sync_models_var,
            bg=CARD,
            fg=FG,
            selectcolor=FIELD,
            activebackground=CARD,
            activeforeground=FG,
            font=('Segoe UI', 8),
        ).pack(anchor='w', pady=(4, 0))
        self.engine_status = tk.Label(c3, text='', bg=CARD, fg=MUTED, font=('Segoe UI', 8), anchor='w')
        self.engine_status.pack(fill='x', pady=(4, 0))
        self.remote_warn = tk.Label(c3, text='', bg=CARD, fg=WARN, font=('Segoe UI', 8), anchor='w')

        # Card 4: What to Include
        c4 = self._mk_card(self.body, '4. Features & Local Skills')
        p_row = tk.Frame(c4, bg=CARD)
        p_row.pack(fill='x', pady=(0, 8))
        tk.Label(p_row, text='Presets:', bg=CARD, fg=MUTED, font=('Segoe UI', 9)).pack(side='left', padx=(0, 6))
        for label, key in [('Full Veil', 'full'), ('Temporary Chat', 'temporary'), ('All Skills', 'skills'), ('Local Only', 'local')]:
            self._mk_btn(p_row, label, lambda k=key: self._apply_preset(k), small=True).pack(side='left', padx=(0, 6))
        self._mk_btn(p_row, 'All Offline Skills', lambda: self._set_local_skills(True), small=True).pack(side='right')
        self._mk_btn(p_row, 'Clear Offline Skills', lambda: self._set_local_skills(False), small=True).pack(side='right', padx=(0, 6))

        core_row = tk.Frame(c4, bg=CARD)
        core_row.pack(fill='x', pady=(0, 6))
        for key, label in [
            ('temp', 'Temporary Chat (ephemeral, no history or memory writes)'),
            ('browser', 'Isolated Brave Browser (agent-browser web skill)'),
            ('strict', 'Strict Tools Proxy (anyOf skill optimization — works without Brave)'),
            ('alerts', 'Permission & Completion Alerts'),
        ]:
            cb = tk.Checkbutton(
                core_row,
                text=label,
                variable=self.feat_vars[key],
                bg=CARD,
                fg=FG,
                selectcolor=FIELD,
                activebackground=CARD,
                activeforeground=FG,
                font=('Segoe UI', 9, 'bold'),
                command=self._update_brave_warning,
            )
            cb.pack(anchor='w')

        sk_frame = tk.Frame(c4, bg=CARD)
        sk_frame.pack(fill='x', pady=(2, 0))
        for idx, skill in enumerate(setup_veil.LOCAL):
            r_i, c_i = divmod(idx, 3)
            sk_frame.columnconfigure(c_i, weight=1)
            txt = f'{skill} — {SKILL_LABELS.get(skill, "")}' if skill in SKILL_LABELS else skill
            cb = tk.Checkbutton(
                sk_frame,
                text=txt,
                variable=self.feat_vars[skill],
                bg=CARD,
                fg=FG,
                selectcolor=FIELD,
                activebackground=CARD,
                activeforeground=FG,
                font=('Segoe UI', 8),
                anchor='w',
            )
            cb.grid(row=r_i, column=c_i, sticky='w', padx=(0, 6), pady=1)

        # Card 5: Destination & Privacy Options
        c5 = self._mk_card(self.body, '5. Install Location & Privacy Options')
        d_row = tk.Frame(c5, bg=CARD)
        d_row.pack(fill='x', pady=(0, 6))
        tk.Label(d_row, text='Install folder:', bg=CARD, fg=FG, font=('Segoe UI', 9)).pack(side='left', padx=(0, 8))
        self.dest_entry = self._mk_entry(d_row, self.dest_var, width=48)
        self.dest_entry.pack(side='left', fill='x', expand=True, ipady=4)
        self.dest_var.trace_add('write', lambda *_: self._refresh_destination_state())
        self._mk_btn(d_row, 'Browse', self._browse_dest, small=True).pack(side='left', padx=(8, 0))

        opt_row = tk.Frame(c5, bg=CARD)
        opt_row.pack(fill='x', pady=(2, 4))
        tk.Label(opt_row, text='UI Window:', bg=CARD, fg=FG, font=('Segoe UI', 9)).pack(side='left', padx=(0, 8))
        self.ui_combo = ttk.Combobox(
            opt_row,
            textvariable=self.ui_browser_var,
            values=[
                'Native Desktop (WebView2 — default)',
                'Browser App (Auto: Brave / Edge)',
                'Browser App (Brave)',
                'Browser App (Edge)',
            ],
            state='readonly',
            style='Dark.TCombobox',
            width=34,
        )
        self.ui_combo.pack(side='left')
        self.ui_combo.bind('<<ComboboxSelected>>', lambda _e: self._update_brave_warning())

        tk.Checkbutton(
            c5,
            text='Keep UI window strictly offline / loopback-only (blocks sync, telemetry, and non-loopback traffic; Brave agent-browser unaffected)',
            variable=self.offline_lock_var,
            bg=CARD,
            fg=FG,
            selectcolor=FIELD,
            activebackground=CARD,
            activeforeground=FG,
            font=('Segoe UI', 9),
        ).pack(anchor='w', pady=(2, 0))
        tk.Checkbutton(
            c5,
            text='Allow cookies for challenges.cloudflare.com in Isolated Brave',
            variable=self.cloudflare_cookie_exception_var,
            bg=CARD,
            fg=FG,
            selectcolor=FIELD,
            activebackground=CARD,
            activeforeground=FG,
            font=('Segoe UI', 9),
        ).pack(anchor='w')
        tk.Checkbutton(
            c5,
            text='Create Desktop shortcut (Qwen Veil)',
            variable=self.shortcut_var,
            bg=CARD,
            fg=FG,
            selectcolor=FIELD,
            activebackground=CARD,
            activeforeground=FG,
            font=('Segoe UI', 9),
        ).pack(anchor='w')
        tk.Checkbutton(
            c5,
            text='Keep latest .backup folder when updating (older backups are pruned automatically)',
            variable=self.keep_backup_var,
            bg=CARD,
            fg=FG,
            selectcolor=FIELD,
            activebackground=CARD,
            activeforeground=FG,
            font=('Segoe UI', 9),
        ).pack(anchor='w')

        # Bottom Dock: Progress + Live Log + Action Buttons
        dock = tk.Frame(self.root, bg=BG, padx=16, pady=10)
        dock.pack(fill='x')

        st_row = tk.Frame(dock, bg=BG)
        st_row.pack(fill='x', pady=(0, 4))
        tk.Label(st_row, textvariable=self.status_var, bg=BG, fg=MUTED, font=('Segoe UI', 9), anchor='w').pack(side='left', fill='x', expand=True)
        self.progress = ttk.Progressbar(dock, mode='determinate', maximum=100, style='Veil.Horizontal.TProgressbar')
        self.progress.pack(fill='x', pady=(0, 6))

        log_frame = tk.Frame(dock, bg=FIELD, highlightbackground=BORDER, highlightthickness=1)
        log_frame.pack(fill='x', pady=(0, 8))
        self.log_text = tk.Text(
            log_frame,
            height=3,
            bg=FIELD,
            fg='#d4d4dc',
            relief='flat',
            font=('Consolas', 9),
            wrap='word',
            state='disabled',
        )
        log_sb = tk.Scrollbar(log_frame, orient='vertical', command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_sb.set)
        self.log_text.pack(side='left', fill='both', expand=True, padx=6, pady=4)
        log_sb.pack(side='right', fill='y')

        btn_row = tk.Frame(dock, bg=BG)
        btn_row.pack(fill='x')
        self.btn_install = self._mk_btn(btn_row, 'Install Qwen Veil', self._start_install, primary=True)
        self.btn_install.pack(side='right')
        self.btn_launch = self._mk_btn(btn_row, 'Launch Qwen Veil', self._launch_veil)
        self.btn_launch.pack(side='right', padx=(0, 8))
        self.btn_check = self._mk_btn(btn_row, 'Check Runtime', self._start_check)
        self.btn_check.pack(side='left')
        self.btn_rewind = self._mk_btn(btn_row, 'Rewind / Archive', self._start_rewind, danger=True)
        self.btn_rewind.pack(side='left', padx=(8, 0))

    def _on_mousewheel(self, event) -> None:
        if event.widget in (self.log_text, self.models_listbox):
            return
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')

    def _render_models_list(self) -> None:
        self.models_listbox.delete(0, 'end')
        default_m = self.model_var.get().strip()
        for idx, mid in enumerate(self.configured_models):
            tag = '  (default)' if (mid == default_m or (not default_m and idx == 0)) else ''
            self.models_listbox.insert('end', f'{mid}{tag}')

    def _set_configured_models(self, models: list[str], *, preferred_default: str = '') -> None:
        clean: list[str] = []
        for m in models:
            s = str(m or '').strip()
            if s and setup_veil.MODEL_ID_RE.fullmatch(s) and s not in clean:
                clean.append(s)
        if preferred_default and preferred_default in clean:
            clean.remove(preferred_default)
            clean.insert(0, preferred_default)
        self.configured_models = clean
        if clean:
            self.model_var.set(clean[0])
        self._render_models_list()

    def _on_default_model_picked(self) -> None:
        picked = self.model_var.get().strip()
        if not picked or not setup_veil.MODEL_ID_RE.fullmatch(picked):
            return
        if picked in self.configured_models:
            self.configured_models.remove(picked)
        self.configured_models.insert(0, picked)
        self._models_edited_manually = True
        self._render_models_list()

    def _add_model_from_input(self) -> None:
        raw = self.model_var.get().strip()
        if not raw:
            return
        parts = [p.strip() for p in raw.split(',') if p.strip()]
        invalid = [p for p in parts if not setup_veil.MODEL_ID_RE.fullmatch(p)]
        if invalid:
            messagebox.showerror('Invalid Model ID', f'Invalid model ID: {invalid[0]}')
            return
        added_any = False
        for mid in parts:
            if mid not in self.configured_models:
                self.configured_models.append(mid)
                added_any = True
        self._models_edited_manually = True
        if len(parts) == 1:
            self.model_var.set(parts[0])
        elif self.configured_models:
            self.model_var.set(self.configured_models[0])
        all_vals = list(dict.fromkeys([*self.fetched_models, *self.configured_models]))
        self.model_combo.configure(values=all_vals)
        self._render_models_list()
        if added_any:
            self.engine_status.configure(text=f'Model list updated ({len(self.configured_models)} model{"s" if len(self.configured_models) != 1 else ""})', fg=OK)

    def _set_selected_as_default(self) -> None:
        sel = self.models_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(self.configured_models):
            chosen = self.configured_models.pop(idx)
            self.configured_models.insert(0, chosen)
            self.model_var.set(chosen)
            self._models_edited_manually = True
            self._render_models_list()
            self.models_listbox.selection_set(0)

    def _remove_selected_model(self) -> None:
        sel = self.models_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(self.configured_models):
            removed = self.configured_models.pop(idx)
            self._models_edited_manually = True
            if self.model_var.get().strip() == removed:
                self.model_var.set(self.configured_models[0] if self.configured_models else '')
            self._render_models_list()

    def _add_all_detected_models(self) -> None:
        if not self.fetched_models:
            self._fetch_models_async()
            return
        for mid in self.fetched_models:
            if mid not in self.configured_models:
                self.configured_models.append(mid)
        if not self.model_var.get().strip() and self.configured_models:
            self.model_var.set(self.configured_models[0])
        self._models_edited_manually = True
        self._render_models_list()
        self.engine_status.configure(text=f'Added all {len(self.fetched_models)} detected model(s)', fg=OK)

    def _collect_models(self) -> list[str]:
        typed = self.model_var.get().strip()
        return setup_veil.normalize_models(typed or None, self.configured_models)

    def _append_log(self, msg: str) -> None:
        self.log_text.configure(state='normal')
        self.log_text.insert('end', msg)
        self.log_text.see('end')
        self.log_text.configure(state='disabled')

    def _refresh_preflight(self) -> None:
        py_ver = f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}'
        self.py_lbl.configure(text=f'Python {py_ver}: OK', fg=OK)

        self.brave_path = setup_veil.find_brave()
        self.edge_path = setup_veil.find_edge()
        self.webview2_ok = setup_veil.find_webview2()
        self.seven_zip_path = setup_veil.find_7zip()
        self.winget_path = setup_veil.find_winget()

        if self.webview2_ok:
            self.wv_lbl.configure(text='WebView2: Found', fg=OK)
        else:
            self.wv_lbl.configure(text='WebView2: Missing', fg=WARN)

        if self.brave_path:
            self.brave_lbl.configure(text='Brave: Found', fg=OK)
            self.btn_install_brave.pack_forget()
        else:
            self.brave_lbl.configure(text='Brave: Not installed', fg=WARN)
            self.btn_install_brave.pack(side='left', padx=(0, 8), after=self.brave_lbl)

        if self.seven_zip_path:
            self.sz_lbl.configure(text='7-Zip: Found', fg=OK)
            self.btn_install_7z.pack_forget()
        else:
            self.sz_lbl.configure(text='7-Zip: Missing (needed for .exe)', fg=WARN)
            self.btn_install_7z.pack(side='left', padx=(0, 8), after=self.sz_lbl)

        installed_pinned = setup_veil.is_clean_pinned_runtime_dir(self.default_runtime)
        installed_ok = installed_pinned or setup_veil.is_clean_runtime_dir(self.default_runtime)
        self.rb_installed.configure(state='normal' if installed_ok else 'disabled')
        if not installed_ok and self.runtime_mode.get() == 'installed':
            self.runtime_mode.set('download')
        self._update_brave_warning()
        self._update_runtime_hint()

    def _update_brave_warning(self) -> None:
        ui_mode = self._selected_ui_browser()
        needs_brave = self.feat_vars['browser'].get() or ui_mode == 'brave'
        if needs_brave and not self.brave_path:
            self.brave_warn.configure(
                text='Brave Browser is required for Isolated Brave (agent-browser) / Brave Browser App UI. '
                'Click "Install Brave" above (or uncheck Isolated Brave and use Native Desktop WebView2 / Edge).'
            )
            self.brave_warn.pack(fill='x', pady=(6, 0))
        elif ui_mode == 'webview2' and not self.webview2_ok:
            self.brave_warn.configure(
                text='Microsoft Edge WebView2 Runtime was not detected. Choose Browser App (Auto / Brave / Edge) in section 5 or install WebView2.'
            )
            self.brave_warn.pack(fill='x', pady=(6, 0))
        else:
            self.brave_warn.pack_forget()

    def _update_runtime_hint(self) -> None:
        mode = self.runtime_mode.get()
        if mode == 'installed':
            if setup_veil.is_clean_pinned_runtime_dir(self.default_runtime):
                self.runtime_hint.configure(
                    text=f'Verified pinned local {setup_veil.QWEN_VERSION} runtime found. No download or 7-Zip needed.',
                    fg=OK,
                )
            else:
                meta = setup_veil.patch_engine.detect_runtime_meta(self.default_runtime)
                ver = meta.get('version') or 'custom'
                self.runtime_hint.configure(
                    text=f'Local Qwen Code {ver} runtime found — Veil will calculate offsets dynamically and self-test in staging.',
                    fg=OK,
                )
        elif mode == 'download':
            use_latest = self.download_channel_var.get().startswith('Latest')
            if self.seven_zip_path:
                if use_latest:
                    self.runtime_hint.configure(
                        text='Downloads the latest Qwen Code Desktop release from GitHub, verifies SHA-256, calculates offsets, and self-tests in staging.',
                        fg=MUTED,
                    )
                else:
                    self.runtime_hint.configure(
                        text=f'Downloads pinned {setup_veil.QWEN_VERSION} installer from QwenLM/qwen-code, verifies SHA-256, and extracts safely via 7-Zip.',
                        fg=MUTED,
                    )
            else:
                self.runtime_hint.configure(text='7-Zip is needed to safely extract the downloaded .exe without executing it — click "Install 7-Zip" above.', fg=WARN)
        else:
            p = Path(self.runtime_path_var.get().strip()) if self.runtime_path_var.get().strip() else None
            if p and p.suffix.lower() == '.exe' and not self.seven_zip_path:
                self.runtime_hint.configure(text='7-Zip is required to safely extract an .exe installer without running it — click "Install 7-Zip" above.', fg=WARN)
            else:
                self.runtime_hint.configure(
                    text=f'Provide a clean Qwen Code Desktop runtime folder or setup .exe (pinned {setup_veil.QWEN_VERSION} or newer compatible release).',
                    fg=MUTED,
                )

    def _refresh_destination_state(self) -> None:
        raw = self.dest_var.get().strip()
        dst = Path(raw) if raw else None
        is_existing_veil = False
        if dst and dst.exists():
            try:
                setup_veil.validate_veil_dir(dst)
                is_existing_veil = True
            except Exception:
                is_existing_veil = False

        if is_existing_veil and dst:
            self.dest_badge.configure(text='Existing Veil -> Atomic Update', fg='#93c5fd')
            self.btn_install.configure(text='Update Qwen Veil')
            self.btn_rewind.configure(state='normal' if not self.busy else 'disabled')
            self.btn_launch.configure(state='normal' if (dst / 'Start Qwen Veil.cmd').is_file() and not self.busy else 'disabled')
            # Prefill saved engine/models/features once per existing destination folder
            dst_key = str(dst).lower()
            if self._last_prefilled_dst != dst_key:
                self._last_prefilled_dst = dst_key
                old_models = setup_veil._read_existing_models(dst)
                if old_models and not self._models_edited_manually:
                    self._set_configured_models(old_models, preferred_default=old_models[0])
                    self.model_combo.configure(values=old_models)
                old_key = setup_veil._read_existing_api_key(dst)
                if old_key:
                    self.api_key_var.set(old_key)
                old_eng = setup_veil._read_existing_engine_cfg(dst)
                if old_eng and old_eng['engine'] in setup_veil.ENGINE_PRESETS:
                    idx = self.engine_keys.index(old_eng['engine'])
                    self.engine_label_var.set(self.engine_labels[idx])
                    self.upstream_var.set(old_eng['upstream'])
                    self.auto_sync_models_var.set(bool(old_eng.get('autoSyncModels', True)))
                old_feats = setup_veil._read_existing_features(dst)
                if old_feats:
                    for k, var in self.feat_vars.items():
                        var.set(k in old_feats)
                    self._update_brave_warning()
        else:
            self.dest_badge.configure(text='Fresh Install', fg=OK)
            self.btn_install.configure(text='Install Qwen Veil')
            self.btn_rewind.configure(state='disabled')
            self.btn_launch.configure(state='disabled')

    def _current_engine_key(self) -> str:
        lbl = self.engine_label_var.get()
        if lbl in self.engine_labels:
            return self.engine_keys[self.engine_labels.index(lbl)]
        return 'custom'

    def _on_engine_selected(self, _event=None) -> None:
        key = self._current_engine_key()
        if key != 'custom':
            self.upstream_var.set(setup_veil.ENGINE_PRESETS[key][1])
            if not self.smoke_test:
                self._fetch_models_async()

    def _check_loopback_warn(self) -> None:
        raw = self.upstream_var.get().strip()
        if not raw:
            self.remote_warn.pack_forget()
            return
        url = raw if '://' in raw else 'http://' + raw
        if setup_veil.is_private_lan_url(url):
            self.remote_warn.configure(text='LAN address detected — prompts stay on your local network (enter your LAN API key if required).', fg='#93c5fd')
            self.remote_warn.pack(fill='x', pady=(4, 0))
        elif not setup_veil.is_loopback_url(url):
            self.remote_warn.configure(text='Note: External URL detected — prompts will leave your local network to that endpoint.', fg=WARN)
            self.remote_warn.pack(fill='x', pady=(4, 0))
        else:
            self.remote_warn.pack_forget()

    def _apply_preset(self, key: str) -> None:
        wanted = set(setup_veil.PRESETS[key])
        for k, var in self.feat_vars.items():
            var.set(k in wanted)
        self._update_brave_warning()

    def _set_local_skills(self, val: bool) -> None:
        for k in setup_veil.LOCAL:
            self.feat_vars[k].set(val)

    def _browse_exe(self) -> None:
        path = filedialog.askopenfilename(
            title='Select Qwen Code Desktop setup .exe',
            initialdir=str(Path.home() / 'Downloads'),
            filetypes=[('Installer (.exe)', '*.exe'), ('All files', '*.*')],
        )
        if path:
            self.runtime_mode.set('local')
            self.runtime_path_var.set(path)
            self._update_runtime_hint()

    def _browse_runtime_dir(self) -> None:
        path = filedialog.askdirectory(title='Select clean Qwen Code runtime folder')
        if path:
            self.runtime_mode.set('local')
            self.runtime_path_var.set(path)
            self._update_runtime_hint()

    def _browse_dest(self) -> None:
        path = filedialog.askdirectory(title='Choose Qwen Veil install folder')
        if path:
            self.dest_var.set(path)

    def _detect_engines_async(self, *, initial: bool = False) -> None:
        self.engine_status.configure(text='Scanning local engines...', fg=MUTED)

        def worker() -> None:
            found = setup_veil.probe_local_engines(timeout=0.5)
            self.q.put(('engines_detected', (found, initial)))

        threading.Thread(target=worker, daemon=True).start()

    def _fetch_models_async(self) -> None:
        url = self.upstream_var.get().strip()
        key = self.api_key_var.get().strip()
        self.engine_status.configure(text='Querying /v1/models...', fg=MUTED)

        def worker() -> None:
            ok, models, msg = setup_veil.fetch_models(url, api_key=key, timeout=1.5)
            self.q.put(('models_fetched', (ok, models, msg)))

        threading.Thread(target=worker, daemon=True).start()

    def _set_busy(self, busy: bool, status: str = '') -> None:
        self.busy = busy
        state = 'disabled' if busy else 'normal'
        for btn in (self.btn_install, self.btn_check, self.btn_refresh, self.btn_install_brave, self.btn_install_7z):
            btn.configure(state=state)
        if busy:
            self.btn_rewind.configure(state='disabled')
            self.btn_launch.configure(state='disabled')
        else:
            self._refresh_destination_state()
        if status:
            self.status_var.set(status)

    def _install_via_winget(self, pkg_id: str, label: str, fallback_url: str) -> None:
        if not self.winget_path:
            if messagebox.askyesno(f'Install {label}', f'winget was not found. Open the official {label} download page?'):
                webbrowser.open(fallback_url)
            return
        if self.busy:
            return
        self._set_busy(True, f'Installing {label} via winget...')
        self.progress.configure(mode='indeterminate')
        self.progress.start(12)
        self._append_log(f'\n--- Installing {label} via winget ({pkg_id}) ---\n')

        def worker() -> None:
            try:
                proc = subprocess.Popen(
                    [
                        str(self.winget_path),
                        'install',
                        '--id',
                        pkg_id,
                        '-e',
                        '--source',
                        'winget',
                        '--accept-package-agreements',
                        '--accept-source-agreements',
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    errors='replace',
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                )
                assert proc.stdout is not None
                for line in proc.stdout:
                    self.q.put(('log', line))
                rc = proc.wait()
                self.q.put(('winget_done', (label, rc)))
            except Exception as exc:
                self.q.put(('log', f'Error installing {label}: {exc}\n'))
                self.q.put(('winget_done', (label, 1)))

        threading.Thread(target=worker, daemon=True).start()

    def _install_brave(self) -> None:
        self._install_via_winget('Brave.Brave', 'Brave Browser', 'https://brave.com/download/')

    def _install_7zip(self) -> None:
        self._install_via_winget('7zip.7zip', '7-Zip', 'https://www.7-zip.org/download.html')

    def _selected_features(self) -> set[str]:
        return {k for k, v in self.feat_vars.items() if v.get()}

    def _selected_ui_browser(self) -> str:
        val = self.ui_browser_var.get()
        if 'WebView2' in val:
            return 'webview2'
        if val.endswith('(Brave)') or val == 'Brave':
            return 'brave'
        if val.endswith('(Edge)') or val == 'Edge':
            return 'edge'
        return 'auto'

    def _start_install(self) -> None:
        if self.busy:
            return
        features = self._selected_features()
        if not features:
            messagebox.showwarning('No features selected', 'Select at least one feature or local skill to install.')
            return

        ui_br = self._selected_ui_browser()
        if ('browser' in features or ui_br == 'brave') and not self.brave_path:
            messagebox.showerror(
                'Brave Browser Required',
                'Isolated Brave (agent-browser) or Brave UI is selected, but Brave Browser is not installed.\n\n'
                'Click "Install Brave" in section 1, or uncheck Isolated Brave and switch UI Browser to Auto/Edge.',
            )
            return

        mode = self.runtime_mode.get()
        local_src = Path(self.runtime_path_var.get().strip()) if self.runtime_path_var.get().strip() else None
        if mode == 'local' and (not local_src or not local_src.exists()):
            messagebox.showerror('Runtime Missing', 'Select a valid clean runtime folder or setup .exe in section 2.')
            return
        needs_7z = (mode == 'download') or (mode == 'local' and local_src is not None and local_src.suffix.lower() == '.exe')
        if needs_7z and not self.seven_zip_path:
            messagebox.showerror(
                '7-Zip Required',
                '7-Zip is required to safely extract runtime\\qwen-code\\* from the .exe without executing it.\n\n'
                'Click "Install 7-Zip" in section 1 (or point section 2 at an already-extracted clean runtime folder).',
            )
            return

        try:
            upstream = setup_veil.normalize_upstream(self.upstream_var.get())
        except ValueError as exc:
            messagebox.showerror('Invalid Engine URL', str(exc))
            return

        try:
            all_models = self._collect_models()
        except ValueError as exc:
            messagebox.showerror('Invalid Model ID', str(exc))
            return
        if not all_models:
            messagebox.showerror('Model ID Required', 'Enter or fetch at least one Model ID served by your inference engine.')
            return
        model = all_models[0]
        extra_models = all_models[1:]
        auto_sync = self.auto_sync_models_var.get()

        dst = Path(self.dest_var.get().strip()).expanduser().resolve()
        engine_key = self._current_engine_key()
        api_key = self.api_key_var.get().strip() or 'local'
        allow_update = dst.exists()
        keep_backup = self.keep_backup_var.get()
        offline_lock = self.offline_lock_var.get()
        cloudflare_cookie_exception = self.cloudflare_cookie_exception_var.get()
        create_sc = self.shortcut_var.get()

        self._set_busy(True, 'Starting installation...')
        self.progress.configure(mode='indeterminate')
        self.progress.start(12)
        self._append_log(f'\n=== Qwen Veil {"Update" if allow_update else "Install"} ({engine_key} @ {upstream}, {len(all_models)} model{"s" if len(all_models) != 1 else ""}) ===\n')

        def worker() -> None:
            old_out, old_err = sys.stdout, sys.stderr
            sys.stdout = _QueueWriter(self.q, 'log')
            sys.stderr = _QueueWriter(self.q, 'log')
            try:
                if mode == 'installed':
                    runtime_input = self.default_runtime
                elif mode == 'download':
                    use_latest = self.download_channel_var.get().startswith('Latest')
                    lbl = 'latest Qwen Code Desktop' if use_latest else f'official {setup_veil.QWEN_VERSION}'
                    self.q.put(('status', f'Downloading {lbl} from GitHub Releases...'))
                    def _prog(dl: int, tot: int) -> None:
                        pct = int(min(100, (dl / max(1, tot)) * 100))
                        self.q.put(('progress', (pct, f'Downloading {lbl}... {dl / 1e6:.1f} / {tot / 1e6:.1f} MB ({pct}%)')))
                    runtime_input = setup_veil.download_official_installer(progress_cb=_prog, latest=use_latest)
                else:
                    assert local_src is not None
                    runtime_input = local_src.expanduser().resolve()

                self.q.put(('indeterminate', 'Staging, verifying stock files, calculating/applying patches, and self-testing...'))
                if runtime_input.is_file() and runtime_input.suffix.lower() == '.exe':
                    with tempfile.TemporaryDirectory(prefix='veil-extract-') as td:
                        extracted = setup_veil.extract_installer_runtime(runtime_input, Path(td))
                        setup_veil.build(
                            extracted,
                            dst,
                            model,
                            features,
                            allow_update=allow_update,
                            keep_backup=keep_backup,
                            ui_browser=ui_br,
                            offline_ui_lock=offline_lock,
                            cloudflare_cookie_exception=cloudflare_cookie_exception,
                            engine=engine_key,
                            upstream=upstream,
                            api_key=api_key,
                            extra_models=extra_models,
                            auto_sync_models=auto_sync,
                            create_shortcut=create_sc,
                        )
                else:
                    setup_veil.build(
                        runtime_input,
                        dst,
                        model,
                        features,
                        allow_update=allow_update,
                        keep_backup=keep_backup,
                        ui_browser=ui_br,
                        offline_ui_lock=offline_lock,
                        cloudflare_cookie_exception=cloudflare_cookie_exception,
                        engine=engine_key,
                        upstream=upstream,
                        api_key=api_key,
                        extra_models=extra_models,
                        auto_sync_models=auto_sync,
                        create_shortcut=create_sc,
                    )
                self.q.put(('install_done', (True, str(dst))))
            except Exception as exc:
                self.q.put(('log', f'\nERROR: {exc}\n'))
                self.q.put(('install_done', (False, str(exc))))
            finally:
                sys.stdout, sys.stderr = old_out, old_err

        threading.Thread(target=worker, daemon=True).start()

    def _start_check(self) -> None:
        if self.busy:
            return
        mode = self.runtime_mode.get()
        if mode == 'installed':
            target = self.default_runtime
        elif mode == 'local':
            raw = self.runtime_path_var.get().strip()
            if not raw or not Path(raw).exists():
                messagebox.showerror('Runtime Missing', 'Select a runtime folder or .exe to check.')
                return
            target = Path(raw).expanduser().resolve()
        else:
            local_exe = setup_veil.find_local_installer()
            if local_exe:
                target = local_exe
            elif self.default_runtime.exists():
                target = self.default_runtime
            else:
                messagebox.showinfo('Check Runtime', 'No local runtime or cached .exe found yet. Choose Download or Browse first.')
                return

        self._set_busy(True, 'Checking runtime...')
        self.progress.configure(mode='indeterminate')
        self.progress.start(12)
        self._append_log(f'\n=== Checking runtime: {target} ===\n')

        def worker() -> None:
            old_out, old_err = sys.stdout, sys.stderr
            sys.stdout = _QueueWriter(self.q, 'log')
            sys.stderr = _QueueWriter(self.q, 'log')
            try:
                if target.is_file() and target.suffix.lower() == '.exe':
                    with tempfile.TemporaryDirectory(prefix='veil-check-') as td:
                        extracted = setup_veil.extract_installer_runtime(target, Path(td))
                        pinned, clean, report = check_runtime.inspect_runtime(extracted)
                        print(report)
                        compat = check_runtime.scan_future_targets(extracted) if clean else False
                else:
                    pinned, clean, report = check_runtime.inspect_runtime(target)
                    print(report)
                    compat = check_runtime.scan_future_targets(target) if clean else False
                if pinned and clean:
                    self.q.put(('check_done', (True, f'Runtime matches clean pinned {setup_veil.QWEN_VERSION}.')))
                elif clean and compat:
                    self.q.put(('check_done', (True, 'Clean runtime is compatible via dynamic offset calculation.')))
                else:
                    self.q.put(('check_done', (False, 'Runtime is modified or incompatible (see log).')))
            except Exception as exc:
                self.q.put(('log', f'Check error: {exc}\n'))
                self.q.put(('check_done', (False, 'Runtime check failed (see log).')))
            finally:
                sys.stdout, sys.stderr = old_out, old_err

        threading.Thread(target=worker, daemon=True).start()

    def _start_rewind(self) -> None:
        if self.busy:
            return
        dst = Path(self.dest_var.get().strip()).expanduser().resolve()
        if not messagebox.askyesno(
            'Rewind Qwen Veil',
            f'Archive the existing Veil folder at:\n{dst}\n\n'
            'Nothing is deleted — the folder is renamed with a timestamp so your conversations and workspace stay safe.\n'
            'Make sure Qwen Veil is closed first. Continue?',
        ):
            return
        try:
            out = setup_veil.archive(dst)
            self._append_log(f'\nRewound safely to: {out}\n')
            self.status_var.set('Rewound safely')
            self._refresh_destination_state()
        except Exception as exc:
            messagebox.showerror('Rewind Failed', str(exc))

    def _launch_veil(self) -> None:
        dst = Path(self.dest_var.get().strip()).expanduser().resolve()
        launcher = dst / 'Start Qwen Veil.cmd'
        if not launcher.is_file():
            messagebox.showerror('Not Found', f'Launcher not found: {launcher}')
            return
        ui_cfg = setup_veil._read_existing_ui_cfg(dst) or {}
        if ui_cfg.get('browser') == 'webview2' and (dst / 'App/qwen-code-desktop.exe').is_file():
            veil_py = dst / 'Veil.py'
            base_pyw = setup_veil.find_base_pythonw(dst)
            py_exe = dst / 'Profile/Qwen4-Local/venv/Scripts/python.exe'
            if veil_py.is_file() and base_pyw:
                subprocess.Popen(
                    [str(base_pyw), '-B', str(veil_py), '--supervise-native'],
                    cwd=str(dst),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    close_fds=True,
                    creationflags=getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0),
                )
                return
            if py_exe.is_file() and veil_py.is_file():
                subprocess.Popen(
                    [str(py_exe), '-B', str(veil_py), '--supervise-native'],
                    cwd=str(dst),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    close_fds=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                return
        subprocess.Popen(['cmd', '/c', 'start', '""', str(launcher)], cwd=str(dst))

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == 'log':
                    self._append_log(payload)
                elif kind == 'status':
                    self.status_var.set(payload)
                elif kind == 'progress':
                    pct, msg = payload
                    self.progress.stop()
                    self.progress.configure(mode='determinate', value=pct)
                    self.status_var.set(msg)
                elif kind == 'indeterminate':
                    self.progress.configure(mode='indeterminate')
                    self.progress.start(12)
                    self.status_var.set(payload)
                elif kind == 'engines_detected':
                    found, initial = payload
                    self.detected_engines = found
                    if found:
                        best = found[0]
                        if not initial or (not self.model_var.get().strip() and not self.configured_models):
                            idx = self.engine_keys.index(best['engine']) if best['engine'] in self.engine_keys else 0
                            self.engine_label_var.set(self.engine_labels[idx])
                            self.upstream_var.set(best['upstream'])
                            if best['models']:
                                self.fetched_models = list(best['models'])
                                self.model_combo.configure(values=self.fetched_models)
                                if not self._models_edited_manually:
                                    self._set_configured_models(self.fetched_models, preferred_default=self.fetched_models[0])
                        self.engine_status.configure(text=f"Detected: {best['label']} ({best['detail']})", fg=OK)
                    else:
                        self.engine_status.configure(text='No running local server detected (pick engine & add model ID)', fg=WARN)
                elif kind == 'models_fetched':
                    ok, models, msg = payload
                    if ok:
                        self.engine_status.configure(text=msg, fg=OK)
                        if models:
                            self.fetched_models = list(models)
                            merged_combo = list(dict.fromkeys([*models, *self.configured_models]))
                            self.model_combo.configure(values=merged_combo)
                            if not self._models_edited_manually or not self.configured_models:
                                pref = self.model_var.get().strip() if self.model_var.get().strip() in models else models[0]
                                self._set_configured_models(models, preferred_default=pref)
                            else:
                                for mid in models:
                                    if mid not in self.configured_models:
                                        self.configured_models.append(mid)
                                if not self.model_var.get().strip():
                                    self.model_var.set(models[0])
                                self._render_models_list()
                    else:
                        self.engine_status.configure(text=f'Offline ({msg}) — you can still type & Add Model ID(s)', fg=WARN)
                elif kind == 'winget_done':
                    label, rc = payload
                    self.progress.stop()
                    self.progress.configure(mode='determinate', value=100 if rc == 0 else 0)
                    self._set_busy(False, f'{label} installation finished.' if rc == 0 else f'{label} installation failed (exit {rc}).')
                    self._refresh_preflight()
                elif kind == 'check_done':
                    ok, msg = payload
                    self.progress.stop()
                    self.progress.configure(mode='determinate', value=100 if ok else 0)
                    self._set_busy(False, msg)
                elif kind == 'install_done':
                    ok, info = payload
                    self.progress.stop()
                    self.progress.configure(mode='determinate', value=100 if ok else 0)
                    self._set_busy(False, 'Qwen Veil is ready!' if ok else 'Installation stopped — existing install untouched.')
                    self._refresh_preflight()
                    if ok:
                        messagebox.showinfo('Qwen Veil Ready', f'Qwen Veil was installed successfully at:\n{info}\n\nClick "Launch Qwen Veil" (or use your Desktop shortcut) to start.')
                    else:
                        messagebox.showerror('Installation Stopped', f'{info}\n\nStaging files were discarded and any existing installation was left untouched.')
        except queue.Empty:
            pass
        if not self.smoke_test:
            self.root.after(60, self._poll_queue)


def _dispatch_cli(argv: list[str]) -> bool:
    """Handle subcommands forwarded from Qwen-Veil-Setup.cmd without batch shift/%* pitfalls."""
    if not argv or argv[0] != '--dispatch':
        return False
    rest = argv[1:]
    if not rest:
        return False
    cmd = rest[0].lower()
    if cmd in ('gui', '--smoke-test'):
        if cmd == '--smoke-test' or '--smoke-test' in rest:
            sys.argv = [sys.argv[0], '--smoke-test']
        return False
    if cmd == 'check':
        sys.argv = [str(SRC / 'check_runtime.py'), '--mode', 'check', *rest[1:]]
        check_runtime.main()
        return True
    if cmd == 'update':
        sys.argv = [str(SRC / 'check_runtime.py'), '--mode', 'update', *rest[1:]]
        check_runtime.main()
        return True
    if cmd == 'rewind':
        sys.argv = [str(SRC / 'setup_veil.py'), 'rewind', *rest[1:]]
        setup_veil.main()
        return True
    if cmd in ('cli', 'install'):
        sys.argv = [str(SRC / 'setup_veil.py'), 'install', *rest[1:]]
        setup_veil.main()
        return True
    sys.argv = [str(SRC / 'setup_veil.py'), 'install', *rest]
    setup_veil.main()
    return True


def main() -> None:
    if _dispatch_cli(sys.argv[1:]):
        return
    smoke = '--smoke-test' in sys.argv
    if tk is None:
        if smoke:
            raise RuntimeError('tkinter is not available')
        print('Tkinter GUI is unavailable in this Python install — falling back to interactive CLI...', flush=True)
        sys.argv = [str(SRC / 'setup_veil.py'), 'install']
        setup_veil.main()
        return

    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

    root = tk.Tk()
    if smoke:
        root.withdraw()
    app = VeilSetupApp(root, smoke_test=smoke)
    if smoke:
        app._apply_preset('full')
        assert app.feat_vars['strict'].get() and app.feat_vars['browser'].get() and app.feat_vars['interactive-widgets'].get()
        app._apply_preset('local')
        assert app.feat_vars['strict'].get() and app.feat_vars['interactive-widgets'].get() and not app.feat_vars['browser'].get() and not app.feat_vars['temp'].get()
        app._apply_preset('temporary')
        assert app.feat_vars['temp'].get() and app.feat_vars['strict'].get() and not app.feat_vars['browser'].get() and not app.feat_vars['interactive-widgets'].get()
        app._apply_preset('skills')
        assert app.feat_vars['browser'].get() and app.feat_vars['strict'].get() and app.feat_vars['interactive-widgets'].get()
        app._apply_preset('full')
        app.model_var.set('model-a, model-b')
        app._add_model_from_input()
        assert app._collect_models() == ['model-a', 'model-b']
        app.models_listbox.selection_set(1)
        app._set_selected_as_default()
        assert app._collect_models() == ['model-b', 'model-a']
        app.models_listbox.selection_clear(0, 'end')
        app.models_listbox.selection_set(1)
        app._remove_selected_model()
        assert app._collect_models() == ['model-b']
        app.engine_label_var.set(app.engine_labels[app.engine_keys.index('lmstudio')])
        app._on_engine_selected()
        assert app.upstream_var.get() == 'http://127.0.0.1:1234'
        app.engine_label_var.set(app.engine_labels[app.engine_keys.index('strata')])
        app._on_engine_selected()
        assert app.upstream_var.get() == 'http://127.0.0.1:8080'
        app.engine_label_var.set(app.engine_labels[app.engine_keys.index('basalt-ada')])
        app._on_engine_selected()
        assert app.upstream_var.get() == 'http://127.0.0.1:18082'
        root.update_idletasks()
        root.destroy()
        print('GUI_SMOKE_TEST_OK')
        return
    root.mainloop()


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        tb = traceback.format_exc()
        log_path = Path(tempfile.gettempdir()) / 'qwen-veil-setup-error.log'
        try:
            log_path.write_text(tb, encoding='utf8')
        except OSError:
            pass
        if '--smoke-test' in sys.argv or '--dispatch' in sys.argv:
            print(tb, file=sys.stderr)
            raise SystemExit(1)
        try:
            ctypes.windll.user32.MessageBoxW(
                None,
                f'Qwen Veil Setup encountered an error:\n\n{tb[-1200:]}\n\nFull log: {log_path}',
                'Qwen Veil Setup Error',
                0x10,
            )
        except Exception:
            print(tb, file=sys.stderr)
        raise SystemExit(1)
