"""Check menu choices, update carry-forward, and inspect a fixture installation without starting Qwen."""
from pathlib import Path
import json, re, shutil, sys, tempfile
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from setup_veil import PRESETS, LOCAL, MARK, select, _carry_forward_user_data, _prune_old_backups

for i, expected in enumerate(PRESETS.values(),1):
    with patch('builtins.input',return_value=str(i)):
        assert select(None,None)==set(expected)
with patch('builtins.input',side_effect=['5','1,3,4']):
    assert select(None,None)=={'temp','alerts','strict'}
assert len(LOCAL)==12
assert 'interactive-widgets' in LOCAL
assert 'interactive-widgets' in PRESETS['full']
assert 'interactive-widgets' in PRESETS['skills']
assert 'interactive-widgets' in PRESETS['local']
assert 'interactive-widgets' not in PRESETS['temporary']

# Verify _carry_forward_user_data preserves all chats, memories, QWEN.md, custom skills, MCP settings, and BraveProfile
with tempfile.TemporaryDirectory(prefix='veil-carry-test-') as td:
    root=Path(td); bak=root/'bak'; dst=root/'dst'
    (bak/'Conversations').mkdir(parents=True); (bak/'Conversations/s1.jsonl').write_text('{"id":1}\n','utf8')
    (bak/'Workspace').mkdir(parents=True); (bak/'Workspace/todo.md').write_text('keep\n','utf8')
    (bak/'Window-WV2/Default').mkdir(parents=True); (bak/'Window-WV2/Default/Prefs').write_text('wv2','utf8'); (bak/'Window-WV2/LOCK').write_text('x','utf8')
    (bak/'Profile/AppData/Roaming/com.alibaba.qwen-code').mkdir(parents=True)
    (bak/'Profile/AppData/Roaming/com.alibaba.qwen-code/desktop-state.json').write_text('{"open":true}','utf8')
    bq=bak/'Profile/.qwen'
    for rel, txt in (
        ('projects/p1/chats/c1.jsonl', '{"role":"user","text":"hello"}\n'),
        ('conversations/standalone.jsonl', '{"role":"user","text":"hi"}\n'),
        ('sessions/idx.json', '{"sessions":1}'),
        ('memories/m1.md', '# Remember this\n'),
        ('user-memory-meta.json', '{"v":1}'),
        ('QWEN.md', '# My custom rules\n'),
        ('output-language.md', 'English\n'),
        ('file-history/h1.diff', 'diff'),
        ('artifacts/a1.txt', 'art'),
        ('tasks/t1.json', '{}'),
        ('teams/tm1.json', '{}'),
        ('extensions/e1/ext.js', '//ext'),
        ('future-data/f1.json', '{"ok":true}'),
        ('skills/my-custom-skill/SKILL.md', 'custom skill'),
        ('skills/local-pdf/SKILL.md', 'OLD managed skill'),
        ('cache/stale.bin', 'drop'),
        ('debug/d.txt', 'drop'),
        ('serve/owner.pid', '1234'),
        ('.daemon-cleanup-abc', 'drop'),
        ('qwen-alert-events.log', 'drop'),
    ):
        p=bq/rel; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(txt,'utf8')
    (bq/'settings.json').write_text(json.dumps({
        '$version': 4,
        'mcpServers': {'demo': {'command': 'node'}},
        'ui': {'theme': 'dark'},
        'hooks': {'Stop': [{'hooks': [{'command': 'OLD'}]}]},
        'model': {'name': 'old-model'},
    }), 'utf8')
    (bak/'Profile/Qwen4-Local/Browser/BraveProfile/Default').mkdir(parents=True)
    (bak/'Profile/Qwen4-Local/Browser/BraveProfile/Default/Bookmarks').write_text('bm','utf8')
    (bak/'Profile/Qwen4-Local/Browser/BraveProfile/SingletonLock').write_text('lock','utf8')
    (bak/'Profile/Qwen4-Local/Browser/AUTO_SAVE').write_text('on\n','utf8')
    (bak/'Profile/Qwen4-Local/STRICT_TOOLS').write_text('off\n','utf8')

    dq=dst/'Profile/.qwen'
    (dq/'skills/local-pdf').mkdir(parents=True)
    (dq/'skills/local-pdf/SKILL.md').write_text('NEW managed skill','utf8')
    (dq/'settings.json').write_text(json.dumps({
        '$version': 4,
        'hooks': {'Stop': [{'hooks': [{'command': 'NEW'}]}]},
        'model': {'name': 'new-model'},
    }), 'utf8')
    (dst/'Profile/Qwen4-Local/Browser').mkdir(parents=True)
    (dst/'Profile/Qwen4-Local/STRICT_TOOLS').write_text('on\n','utf8')

    _carry_forward_user_data(bak, dst)

    assert (dst/'Conversations/s1.jsonl').read_text('utf8')=='{"id":1}\n'
    assert (dst/'Workspace/todo.md').read_text('utf8')=='keep\n'
    assert (dst/'Window-WV2/Default/Prefs').read_text('utf8')=='wv2'
    assert not (dst/'Window-WV2/LOCK').exists()
    assert (dst/'Profile/AppData/Roaming/com.alibaba.qwen-code/desktop-state.json').read_text('utf8')=='{"open":true}'
    assert (dq/'projects/p1/chats/c1.jsonl').read_text('utf8')=='{"role":"user","text":"hello"}\n'
    assert (dq/'conversations/standalone.jsonl').read_text('utf8')=='{"role":"user","text":"hi"}\n'
    assert (dq/'sessions/idx.json').read_text('utf8')=='{"sessions":1}'
    assert (dq/'memories/m1.md').read_text('utf8')=='# Remember this\n'
    assert (dq/'user-memory-meta.json').read_text('utf8')=='{"v":1}'
    assert (dq/'QWEN.md').read_text('utf8')=='# My custom rules\n'
    assert (dq/'output-language.md').read_text('utf8')=='English\n'
    assert (dq/'file-history/h1.diff').read_text('utf8')=='diff'
    assert (dq/'artifacts/a1.txt').read_text('utf8')=='art'
    assert (dq/'extensions/e1/ext.js').read_text('utf8')=='//ext'
    assert (dq/'future-data/f1.json').read_text('utf8')=='{"ok":true}'
    assert (dq/'skills/my-custom-skill/SKILL.md').read_text('utf8')=='custom skill'
    assert (dq/'skills/local-pdf/SKILL.md').read_text('utf8')=='NEW managed skill'
    for drop in ('cache', 'debug', 'serve', '.daemon-cleanup-abc', 'qwen-alert-events.log'):
        assert not (dq/drop).exists(), f'Unexpected ephemeral carry-forward: {drop}'
    merged=json.loads((dq/'settings.json').read_text('utf8'))
    assert merged['mcpServers']=={'demo': {'command': 'node'}}
    assert merged['ui']=={'theme': 'dark'}
    assert merged['hooks']=={'Stop': [{'hooks': [{'command': 'NEW'}]}]}
    assert merged['model']=={'name': 'new-model'}
    assert (dst/'Profile/Qwen4-Local/STRICT_TOOLS').read_text('utf8')=='off\n'
    assert (dst/'Profile/Qwen4-Local/Browser/BraveProfile/Default/Bookmarks').read_text('utf8')=='bm'
    assert not (dst/'Profile/Qwen4-Local/Browser/BraveProfile/SingletonLock').exists()
    assert (dst/'Profile/Qwen4-Local/Browser/AUTO_SAVE').read_text('utf8')=='on\n'

    # Also verify BraveProfile is skipped when Browser is deselected in dst
    dst_nob=root/'dst_nob'
    (dst_nob/'Profile/.qwen').mkdir(parents=True)
    _carry_forward_user_data(bak, dst_nob)
    assert not (dst_nob/'Profile/Qwen4-Local/Browser').exists()

    # Verify _prune_old_backups retains only the newest verified backup and never touches unrelated or .rewound-* dirs
    target=root/'Qwen Veil'
    target.mkdir()
    for ts in ('20261220-100000-000001', '20261221-100000-000002', '20261222-100000-000003'):
        b=root/f'Qwen Veil.backup-{ts}'; b.mkdir()
        (b/MARK).write_text(json.dumps({'veil': 1, 'root': str(target)}), 'utf8')
    unmarked=root/'Qwen Veil.backup-20261219-000000-000000'; unmarked.mkdir()
    rewound=root/'Qwen Veil.rewound-20261219-000000-000000'; rewound.mkdir()
    (rewound/MARK).write_text(json.dumps({'veil': 1, 'root': str(target)}), 'utf8')
    pruned=_prune_old_backups(target, keep=1)
    assert len(pruned)==2
    assert (root/'Qwen Veil.backup-20261222-100000-000003').is_dir()
    assert not (root/'Qwen Veil.backup-20261221-100000-000002').exists()
    assert not (root/'Qwen Veil.backup-20261220-100000-000001').exists()
    assert unmarked.is_dir() and rewound.is_dir()
    print('PASS carry-forward user data and backup pruning')
for arg in sys.argv[1:]:
    dst=Path(arg)
    selected=set(json.loads((dst/'features.json').read_text()))
    q=dst/'Profile/.qwen'
    browser='browser' in selected
    temp='temp' in selected
    strict='strict' in selected
    alerts='alerts' in selected
    widgets='interactive-widgets' in selected
    assert {f.parent.name for f in q.glob('skills/*/SKILL.md')} == (set(LOCAL)&selected) | ({'agent-browser'} if browser else set())
    assert (dst/'App/qwen-code/lib/web-shell/assets/veil-libs/three.min.js').is_file()==widgets
    assert (dst/'Profile/Qwen4-Local/Browser').exists()==browser
    assert (dst/'Profile/Qwen4-Local/DocumentTools/temporary_extract.py').exists()==temp
    assert (q/'qwen-review-v4.py').exists()==alerts
    assert bool(json.loads((q/'settings.json').read_text())['hooks'])==alerts
    html=(dst/'App/qwen-code/lib/web-shell/index.html').read_text('utf8')
    assert '<title>Qwen Veil</title>' in html and '?veil=1' in html
    m_js=re.search(r'assets/(index-[A-Za-z0-9_-]+\.js)',html)
    assert m_js, 'Missing main web-shell index bundle ref in index.html'
    js=(dst/'App/qwen-code/lib/web-shell/assets'/m_js.group(1)).read_text('utf8')
    assert ('onClick:showLocalTemporaryChat' in js)==temp
    assert ('.jsx(LocalBrowserPermControl,' in js)==(browser or strict)
    if temp or browser or strict or widgets:
        assert ('VEIL_BROWSER_ENABLED=true' in js)==browser
        assert ('VEIL_STRICT_ENABLED=true' in js)==strict
        assert 'veilNormalizeMath(' in js and 'veilRenderInteractiveBlock(' in js
    assert (dst/'Profile/Qwen4-Local/strict_proxy.py').is_file()==strict
    bset=json.loads((dst/'Profile/Qwen4-Local/Basalt-Ada/settings.json').read_text('utf8'))
    provs=bset['modelProviders']['openai']
    assert len(provs)>=1
    if strict:
        assert 'data-qwen-strict-tools-btn' in js
        assert all(p['baseUrl']=='http://127.0.0.1:18083/v1' for p in provs)
    assert (dst/'Conversations/test.txt').read_text().strip()=='fixture'
    ui_path=dst/'ui.json'
    if ui_path.is_file():
        ui_cfg=json.loads(ui_path.read_text('utf8'))
        assert ui_cfg.get('browser') in ('webview2','auto','brave','edge')
        assert isinstance(ui_cfg.get('offlineLock'),bool)
        if ui_cfg.get('browser')=='webview2':
            assert (dst/'App/qwen-code-desktop.exe').is_file()
    eng_path=dst/'engine.json'
    if eng_path.is_file():
        eng_cfg=json.loads(eng_path.read_text('utf8'))
        assert isinstance(eng_cfg.get('engine'),str) and eng_cfg['engine']
        assert str(eng_cfg.get('upstream','')).startswith(('http://','https://'))
        assert isinstance(eng_cfg.get('autoSyncModels',True),bool)
        if not strict:
            assert all(p['baseUrl']==eng_cfg['upstream'].rstrip('/')+'/v1' for p in provs)
    print('PASS',dst.name)
