"""Exercise the guarded download state machine with simulated CDP and real local files."""
import json
import os
import sys
import tempfile
import winreg
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'browser'))
import navigation as nav
import site_guard as guard
import session_memory as memory

for name in ('NUL.txt', 'com1.log', 'LPT².csv', 'CONOUT$', 'bad.', 'bad ', 'a:b', 'a?b'):
    assert guard.reserved_filename(name), name
for name in ('fixture.bin', 'console.txt', 'com10.csv'):
    assert not guard.reserved_filename(name), name


class Socket:
    def send(self, data):
        self.sent = json.loads(data)

    def recv(self):
        return json.dumps(dict(id=self.sent['id'], result={}))

    def gettimeout(self):
        return 10

    def settimeout(self, timeout):
        pass


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    profile = root / 'brave'
    profile.mkdir()
    (profile / 'DevToolsActivePort').write_text(root.name)
    guard.AUTO = root / 'AUTO_SAVE'
    nav.FULL_FLAG = root / 'FULL_ACCESS'
    nav.FULL_FLAG.write_text('downloads')
    policy = nav.Policy(profile)
    policy.dest = memory._region(policy.key, 'destination')
    policy.dest[:32] = memory._digest(policy.key, 'destination')
    policy.outcome = memory._region(policy.key, 'outcome')
    policy.outcome[:32] = memory._digest(policy.key, 'outcome')
    ws = Socket()
    watch = guard.Watch(ws, policy, lambda: None, lambda: None)
    watch.begin()
    watch.frames['tab'] = 'frame'
    url = 'https://example.org/file'
    response = dict(
        requestId='request', frameId='frame', request=dict(url=url, method='GET'),
        responseStatusCode=200,
        responseHeaders=[dict(name='Content-Disposition', value='attachment; filename="fixture.bin"')],
    )

    def event(method, **params):
        watch.process(dict(method=method, sessionId='tab', params=params))

    with patch.object(nav, 'approve') as approve:
        event('Fetch.requestPaused', **{**response, 'frameId': 'subframe',
              'responseHeaders': [dict(name='Content-Type', value='application/octet-stream')]})
        approve.assert_not_called()
        assert ws.sent['method'] == 'Fetch.continueResponse'

        event('Fetch.requestPaused', requestId='webui', frameId='frame',
              request=dict(method='GET', url='brave://downloads/'))
        assert ws.sent['method'] == 'Fetch.continueRequest'

        approve.side_effect = PermissionError()
        event('Fetch.requestPaused', **response)
        assert ws.sent['method'] == 'Fetch.failRequest' and watch.behavior == ('deny', None)

        approve.side_effect = None
        event('Fetch.requestPaused', **response)
        assert ws.sent['method'] == 'Fetch.continueResponse' and watch.behavior == ('default', None)
        event('Browser.downloadWillBegin', frameId='other', url=url, guid='wrong-frame')
        assert ws.sent['method'] == 'Browser.cancelDownload'
        event('Browser.downloadWillBegin', frameId='frame', url=url + '-other', guid='wrong-file')
        assert ws.sent['method'] == 'Browser.cancelDownload'
        event('Browser.downloadWillBegin', frameId='frame', url=url, guid='ok', suggestedFilename='fixture.bin')
        watch.sync()
        assert watch.behavior == ('default', None)
        event('Browser.downloadProgress', guid='ok', state='inProgress', receivedBytes=60, totalBytes=100)
        assert 'fixture.bin: 60 / 100 bytes (40 bytes left)' in guard.outcome(profile)
        event('Browser.downloadProgress', guid='ok', state='completed', receivedBytes=100, totalBytes=100)
        assert 'Download saved: fixture.bin' in guard.outcome(profile)
        assert not watch.approved_pending and not watch.downloads
        watch.sync()
        assert watch.behavior == ('deny', None)

        guard.AUTO.write_bytes(b'on\n')
        windows_home = root / 'windows-home'
        downloads = windows_home / 'Downloads'
        downloads.mkdir(parents=True)
        with patch.dict(os.environ, {'USERPROFILE': str(profile), 'HOME': str(profile),
                                     'VEIL_WINDOWS_HOME': str(windows_home), 'QWEN_REAL_USERPROFILE': str(profile)}), \
             patch.object(winreg, 'OpenKey'), \
             patch.object(winreg, 'QueryValueEx', return_value=(r'%USERPROFILE%\Downloads', winreg.REG_EXPAND_SZ)):
            assert Path(guard.default_folder()) == downloads
            assert guard.folder('~/Downloads') == downloads.resolve()
        chosen = guard.destination(profile, str(root))
        watch.sync()
        event('Fetch.requestPaused', **response)
        assert watch.behavior == ('allow', str(chosen)), (watch.behavior, chosen)
        assert ws.sent['method'] == 'Fetch.continueResponse' and approve.call_count == 2
        guard.AUTO.unlink()

        watch.contexts[('tab', 12)] = ('frame', 'https://example.org')
        def rpc(method, sid, **params):
            if method == 'Page.getFrameTree':
                return dict(frameTree=dict(frame=dict(id='frame', url='https://example.org/')))
            assert method == 'Runtime.evaluate'
            return dict(result=dict(value=dict(data='YWJj', base64Encoded=True, eof=True)))

        target = root / 'generated.txt'
        with patch.object(watch, 'rpc', side_effect=rpc), patch.object(guard, 'choose', return_value=target):
            event('Runtime.bindingCalled', name='__qwenGenerated', executionContextId=12,
                  payload=json.dumps(dict(id=5, size=3, name=target.name)))
        assert target.read_bytes() == b'abc'
        assert b'ZoneId=3' in Path(str(target) + ':Zone.Identifier').read_bytes()

    policy.outcome.close()
    policy.dest.close()

print('PASS download approvals, matching, status, Auto-save routing, and generated file save')
