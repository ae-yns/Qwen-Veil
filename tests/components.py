"""Check menu choices and inspect a fixture installation without starting Qwen."""
from pathlib import Path
import json, re, sys
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from setup_veil import PRESETS, LOCAL, select

for i, expected in enumerate(PRESETS.values(),1):
    with patch('builtins.input',return_value=str(i)):
        assert select(None,None)==set(expected)
with patch('builtins.input',side_effect=['5','1,3']):
    assert select(None,None)=={'temp','alerts'}
assert len(LOCAL)==11
for arg in sys.argv[1:]:
    dst=Path(arg)
    selected=set(json.loads((dst/'features.json').read_text()))
    q=dst/'Profile/.qwen'
    browser='browser' in selected
    temp='temp' in selected
    alerts='alerts' in selected
    assert {f.parent.name for f in q.glob('skills/*/SKILL.md')} == (set(LOCAL)&selected) | ({'agent-browser'} if browser else set())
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
    assert ('.jsx(LocalBrowserPermControl,' in js)==browser
    assert (dst/'Profile/Qwen4-Local/strict_proxy.py').is_file()==(temp or browser)
    if temp or browser:
        assert 'data-qwen-strict-tools-btn' in js
        bset=json.loads((dst/'Profile/Qwen4-Local/Basalt-Ada/settings.json').read_text('utf8'))
        assert bset['modelProviders']['openai'][0]['baseUrl']=='http://127.0.0.1:18083/v1'
    assert (dst/'Conversations/test.txt').read_text().strip()=='fixture'
    ui_path=dst/'ui.json'
    if ui_path.is_file():
        ui_cfg=json.loads(ui_path.read_text('utf8'))
        assert ui_cfg.get('browser') in ('auto','brave','edge')
        assert isinstance(ui_cfg.get('offlineLock'),bool)
    eng_path=dst/'engine.json'
    if eng_path.is_file():
        eng_cfg=json.loads(eng_path.read_text('utf8'))
        assert isinstance(eng_cfg.get('engine'),str) and eng_cfg['engine']
        assert str(eng_cfg.get('upstream','')).startswith(('http://','https://'))
        if not (temp or browser):
            bset=json.loads((dst/'Profile/Qwen4-Local/Basalt-Ada/settings.json').read_text('utf8'))
            assert bset['modelProviders']['openai'][0]['baseUrl']==eng_cfg['upstream'].rstrip('/')+'/v1'
    print('PASS',dst.name)
