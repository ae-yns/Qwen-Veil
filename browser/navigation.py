import session_memory
"""Per-window approval for the isolated Qwen browser."""
import ctypes,json,re,sys,time
from pathlib import Path
from urllib.parse import urlsplit,urljoin,unquote
sys.path.insert(0,str(Path(__file__).parent/'lib'))
import websocket

def origin(url):
    u=urlsplit(url)
    if u.scheme!='https' or not u.hostname or u.username is not None or '\\' in url or not url.isascii() or not url.isprintable() or len(url)>4096 or not re.fullmatch('[a-zA-Z0-9.-]+',u.hostname):
        raise ValueError('Use a public HTTPS link')
    return 'https://'+u.hostname+(':'+str(u.port) if u.port not in (None,443) else '')

from brave_panel import request

def approve(title,details,session=False):
    if not request(title,details,session=session):
        raise PermissionError('Permission was not granted. Do not retry unless the user asks again.')

FULL_FLAG=Path(__file__).resolve().parent/'FULL_ACCESS'
NEXT_SESSION_FULL_FLAG=Path(__file__).resolve().parent/'FULL_ACCESS_NEXT_SESSION'

def full_access_mode(profile=None):
    if FULL_FLAG.is_file():
        return {'enabled':'persistent','downloads':'downloads'}.get(FULL_FLAG.read_text().strip())
    if profile is not None and (Path(profile)/'FULL_ACCESS').is_file():return 'session'
    if NEXT_SESSION_FULL_FLAG.is_file():return 'session-next'
    return None

def is_full_access(profile=None):
    m=full_access_mode(profile)
    return m in ('persistent','session','downloads')

class Policy:
    def __init__(self,profile):
        self.profile=Path(profile)
        self.marker=self.profile/'DevToolsActivePort'
        self.key=self.marker.read_text()
        self.sites=set()
    def site(self,url):
        if url=='about:blank':return
        site=origin(url)
        if is_full_access(self.profile):return
        if site not in self.sites:
            approve('Allow browsing on this site?', 'Site: '+site+'\n\nPage: '+url+'\n\nAllow ordinary browsing and searches until this Brave session ends. Downloads and sensitive actions need separate approval.',session=True)
            if self.key!=self.marker.read_text():raise RuntimeError('Session changed')
            session_memory.grant(self,site)
            self.sites.add(site)
    def sensitive(self,url):
        if is_full_access(self.profile):return
        if re.search(r'(?i)(?:^|[^a-z])(logout|signout|delete|remove|unsubscribe|purchase|checkout|payment|submit|upload|confirm|login|signin|authorize|transfer|send|subscribe|cancel|reset|revoke)(?:[^a-z]|$)',unquote(urlsplit(url).path+'?'+urlsplit(url).query)):
            approve('Allow a potentially sensitive visit?', 'Page: '+url+'\n\nOnly this navigation. Review the full address before approving.')
    def submit(self,url,method):
        site=origin(url)
        if is_full_access(self.profile):return
        approve('Allow this form submission ('+method+')?', 'Site: '+site+'\n\nPage: '+url+'\n\nMethod: '+method+'\n\nOne submission only. Approve only if you intentionally triggered this form or verification check.')
    def response(self,url,headers,status=200):
        h={x['name'].lower():x['value'].lower() for x in headers}
        mime=h.get('content-type','').split(';')[0].strip()
        if status<200 or status in (204,205,304):return False
        if 'attachment' in h.get('content-disposition',''):return True
        if not mime:return False
        return not mime.startswith(('text/','image/','audio/','video/','application/xhtml+xml','application/json','application/xml','application/pdf','application/javascript','application/wasm','application/rss+xml','application/atom+xml'))

MAX_TABS=8

def list_tabs(b):
    raw=b.command('tab','list','--json')
    data=json.loads(raw)
    if not data.get('success'):raise RuntimeError(data.get('error') or 'Could not list tabs')
    return [t for t in data.get('data',{}).get('tabs',[]) if t.get('type')=='page']

def _local_open(b,url,timeout=3):
    return b.req.build_opener(b.req.ProxyHandler({})).open(url,timeout=timeout)

def activate_target(b,port,target_id):
    if not target_id:return
    try:_local_open(b,'http://127.0.0.1:'+port+'/json/activate/'+target_id,timeout=3).close()
    except Exception:pass

def active_page(b,port=None):
    port=port or b.endpoint()
    pages=[x for x in json.load(_local_open(b,'http://127.0.0.1:'+port+'/json/list',timeout=3)) if x['type']=='page']
    if not pages:raise RuntimeError('No open tab in the dedicated window')
    if len(pages)==1:return pages[0]
    try:
        tabs=list_tabs(b)
        cur=next((t for t in tabs if t.get('active')),None)
        if cur:
            match=next((p for p in pages if p['id']==cur.get('targetId')),None)
            if match:return match
    except Exception:pass
    return pages[0]

def navigate(b,action,values):
    b.check()
    port=b.endpoint()
    import site_guard
    site_guard.require(b.profile)
    if action=='tabs' and not values:
        print(b.command('tab','list').strip())
        return
    if action=='tab' and len(values)==1:
        if not re.fullmatch(r't[1-9][0-9]*',values[0]):raise ValueError('Use a tab id from tabs, e.g. t1 or t2')
        out=b.command('tab',values[0]).strip()
        tabs=list_tabs(b)
        cur=next((t for t in tabs if t.get('active')),None)
        if cur:activate_target(b,port,cur.get('targetId'))
        print(out)
        return
    if action=='close-tab' and len(values)<=1:
        tabs=list_tabs(b)
        if len(tabs)<=1:raise RuntimeError('Only one tab is open. Use close to end the browser session.')
        if len(values)==1:
            if not re.fullmatch(r't[1-9][0-9]*',values[0]):raise ValueError('Use a tab id from tabs, e.g. t1 or t2')
            out=b.command('tab','close',values[0]).strip()
        else:
            out=b.command('tab','close').strip()
        rem=list_tabs(b)
        cur=next((t for t in rem if t.get('active')),None)
        if cur:activate_target(b,port,cur.get('targetId'))
        print(out)
        return
    if action=='new-tab' and len(values)<=1:
        if len(values)==1:origin(values[0])
        tabs=list_tabs(b)
        if len(tabs)>=MAX_TABS:raise RuntimeError(f'Tab limit reached ({MAX_TABS}). Close a tab before opening another.')
        prev_tab=next((t.get('tabId') for t in tabs if t.get('active')),None)
        b.command('tab','new')
        new_tabs=list_tabs(b)
        cur=next((t for t in new_tabs if t.get('active')),None)
        new_id=cur.get('tabId') if cur else None
        if cur:activate_target(b,port,cur.get('targetId'))
        if not values:
            print(f'[{new_id}] about:blank' if new_id else 'about:blank')
            return
        try:
            navigate(b,'open',(values[0],))
        except Exception:
            try:
                cur_tabs=list_tabs(b)
                if new_id and len(cur_tabs)>1 and any(t.get('tabId')==new_id for t in cur_tabs):
                    b.command('tab','close',new_id)
                if prev_tab and any(t.get('tabId')==prev_tab for t in list_tabs(b)):
                    b.command('tab',prev_tab)
                    after=next((t for t in list_tabs(b) if t.get('active')),None)
                    if after:activate_target(b,port,after.get('targetId'))
            except Exception:pass
            raise
        return
    page=active_page(b,port)
    current=page['url']
    if action in ('type','fill','enter') and len(values)==1 and re.fullmatch('@e[0-9]+',values[0]):
        ref=values[0]
        def field():
            return next((l for l in b.command('snapshot','-i').splitlines() if '[ref='+ref[1:]+']' in l and re.match(r'^\s*-\s*(textbox|searchbox|combobox|spinbutton)\b',l,re.I)),None)
        label=field()
        if not label:raise ValueError('Choose a text field from links.')
        site=origin(current)
        if not is_full_access(b.profile):
            if not session_memory.query(b.profile,'approved',site):raise RuntimeError('Current site is not approved')
            approve('Allow field action?',site+'\nAction: '+action+' '+ref+' (once)')
        value=''
        if action in ('type','fill'):
            if sys.stdin.isatty():raise ValueError('Pipe text via UTF-8 stdin.')
            value=sys.stdin.buffer.read(65537).decode('utf-8-sig').removesuffix('\n').removesuffix('\r')
            if not value or len(value)>16000 or '\0' in value:raise ValueError('Provide 1-16000 characters.')
        site_guard.require(b.profile)
        if b.endpoint()!=port or active_page(b,port)['id']!=page['id'] or b.command('get','url').strip()!=current or field()!=label:raise RuntimeError('Page changed. Refresh links.')
        b.command('click',ref)
    if action=='click' and len(values)==1 and re.fullmatch('@e[0-9]+',values[0]):
        href=b.command('get','attr',values[0],'href').strip()
        if href in ('','null','undefined','None') or href.startswith('javascript:'):
            if href.startswith('javascript:'):raise RuntimeError('Script links are blocked.')
            site=origin(current)
            full=is_full_access(b.profile)
            if not full:
                if not session_memory.query(b.profile,'approved',site):raise RuntimeError('Current site is not approved')
                ref=values[0][1:]
                snap=b.command('snapshot','-i')
                role_re=r'^\s*-\s*(button|tab|checkbox|radio|switch|menuitem|menuitemcheckbox|menuitemradio|option|treeitem|slider|link|textbox|searchbox|combobox|spinbutton)\b'
                label=next((line for line in snap.splitlines() if '[ref='+ref+']' in line and re.match(role_re,line,re.I)),None)
                if not label:raise RuntimeError('Control no longer matches ref '+values[0]+'. Run links/snapshot to refresh refs.')
                approve('Allow this click?', 'Site: '+site+'\n\n'+label[:350]+'\n\nOne click only. Other sites still require site approval.')
                if b.command('get','url').strip()!=current:raise RuntimeError('Page changed. Refresh and retry.')
                new_snap=b.command('snapshot','-i')
                new_label=next((line for line in new_snap.splitlines() if '[ref='+ref+']' in line),None)
                if new_label!=label:raise RuntimeError('Page changed. Refresh and retry.')
                new_href=b.command('get','attr',values[0],'href').strip()
                if new_href not in ('','null','undefined','None'):raise RuntimeError('Control changed. Refresh and retry.')
            site_guard.require(b.profile)
            print(b.command('click',values[0]))
            return
        if href.lower().startswith(('blob:','data:')):
            site=origin(current)
            if not is_full_access(b.profile) and not session_memory.query(b.profile,'approved',site):raise RuntimeError('Current site is not approved')
            if b.command('get','attr',values[0],'download').strip() in ('null','undefined','None'):raise ValueError('Only generated download links are supported')
            if b.command('get','url').strip()!=current:raise RuntimeError('Page changed. Refresh links.')
            site_guard.require(b.profile)
            b.command('click',values[0])
            print('Generated link clicked. Check download-status before reporting success.')
            return
        values=(urljoin(current,href),)
        action='open'
    ws=websocket.create_connection('ws://127.0.0.1:'+port+'/devtools/page/'+page['id'],suppress_origin=True,timeout=65,http_no_proxy=['127.0.0.1'])
    seq=0
    def send(method,**params):
        nonlocal seq
        seq+=1
        ws.send(json.dumps(dict(id=seq,method=method,params=params)))
        return seq
    def receive():
        return json.loads(ws.recv())
    def call(method,**params):
        ident=send(method,**params)
        while True:
            e=receive()
            if e.get('id')==ident:
                if 'error' in e:raise RuntimeError(e['error'])
                return e['result']
    try:
        frame=call('Page.getFrameTree')['frameTree']['frame']['id']
        if action in ('type','fill','enter') and len(values)==1 and re.fullmatch('@e[0-9]+',values[0]):
            try:
                site_guard.require(b.profile)
                check="(()=>{const e=document.activeElement;if(location.href!=="+json.dumps(current)+"||!document.hasFocus()||!e||e.disabled||e.readOnly)return 'unavailable';if(e.tagName==='INPUT'&&e.type==='password')return 'password';if(e.isContentEditable||e.tagName==='TEXTAREA'||(e.tagName==='INPUT'&&/^(search|text|email|url|tel|number)$/.test(e.type)))return 'ok';return 'unavailable'})()"
                def field_state():
                    return call('Runtime.evaluate',expression=check,returnByValue=True)['result'].get('value')
                st=field_state()
                if st=='password':raise PermissionError('Password fields are blocked for safety. Ask the user to type passwords directly in Brave.')
                if st!='ok':raise ValueError()
                if action=='enter':
                    for kind in ('keyDown','keyUp'):
                        call('Input.dispatchKeyEvent',type=kind,key='Enter',code='Enter',windowsVirtualKeyCode=13,**({'text':'\r'} if kind=='keyDown' else {}))
                else:
                    if action=='fill':
                        call('Input.dispatchKeyEvent',type='rawKeyDown',key='a',code='KeyA',modifiers=2,windowsVirtualKeyCode=65,commands=['selectAll'])
                        call('Input.dispatchKeyEvent',type='keyUp',key='a',code='KeyA',windowsVirtualKeyCode=65)
                    if field_state()!='ok':raise ValueError()
                    call('Input.insertText',text=value)
                print('Field action completed')
                return
            except PermissionError:raise
            except Exception:raise RuntimeError('Field unavailable or not editable. Refresh links.') from None
        if action=='open' and len(values)==1:
            target=values[0]
            origin(target)
            method,params='Page.navigate',{'url':target}
        elif action in ('back','forward') and not values:
            h=call('Page.getNavigationHistory')
            i=h['currentIndex']+(-1 if action=='back' else 1)
            if not 0<=i<len(h['entries']):raise ValueError('No history entry')
            entry=h['entries'][i]
            target=entry['url']
            method,params='Page.navigateToHistoryEntry',{'entryId':entry['id']}
        elif action=='reload' and not values:
            target=current
            method,params='Page.reload',{}
        else:raise ValueError('Unsupported action')
        if target!='about:blank':origin(target)
        site_guard.require(b.profile)
        b.check()
        if b.endpoint()!=port:raise RuntimeError('Session changed')
        call('Page.enable')

        previous=site_guard.marker(b.profile)
        result=call(method,**params)
        if result.get('isDownload'):
            print('Download handed to Brave (Auto-save). Check download-status or Brave Ctrl+J for progress.' if site_guard.auto() else 'Download handed to Brave. Verify the Save As dialog and check download-status.')
            return
        if result.get('errorText')=='net::ERR_ABORTED':
            print(site_guard.outcome(b.profile) if site_guard.marker(b.profile)!=previous else 'Navigation interrupted. No new download confirmed.')
            return
        if result.get('errorText'):raise RuntimeError(result['errorText'])
        until=time.monotonic()+65
        while time.monotonic()<until:
            e=receive()
            if e.get('method')=='Page.navigatedWithinDocument' and e['params']['frameId']==frame:break
            if e.get('method')=='Page.frameStoppedLoading' and e['params']['frameId']==frame:break
        else:raise TimeoutError('Navigation timeout')
        final=call('Page.getFrameTree')['frameTree']['frame']['url']
        site_guard.require(b.profile)
        if final!='about:blank':
            final_site=origin(final)
            if not is_full_access(b.profile) and not session_memory.query(b.profile,'approved',final_site):
                raise RuntimeError('Navigation did not reach an approved site')
        print(final)
    finally:
        ws.close()

