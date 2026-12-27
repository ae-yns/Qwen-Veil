import site_guard
import os,sys,subprocess as sp,json,time,ctypes,re,urllib.request as req
from pathlib import Path
from urllib.parse import urlsplit
root=Path(__file__).resolve().parent
os.chdir(root)
profile=root/'BraveProfile'
flag=root/'DISABLED'
exe=root/'node_modules/@agent-browser/cli-win32-x64-msvc/bin/agent-browser.exe'
_real_home=Path(os.environ.get('VEIL_WINDOWS_HOME',Path.home()))
_search_roots=[Path(p) for p in (os.environ.get('ProgramFiles',''),os.environ.get('ProgramFiles(x86)','')) if p]
brave=next((p/'BraveSoftware/Brave-Browser/Application/brave.exe' for p in [*_search_roots,_real_home/'AppData/Local',Path.home()/'AppData/Local'] if (p/'BraveSoftware/Brave-Browser/Application/brave.exe').exists()),None)
env={k:v for k,v in os.environ.items() if not k.upper().startswith('AGENT_BROWSER_')}
env['NO_PROXY']='localhost,127.0.0.1'
env['USERPROFILE']=env['HOME']=str(profile)
env['AGENT_BROWSER_SOCKET_DIR']=str(profile/'agent-runtime')
env['AGENT_BROWSER_SCREENSHOT_DIR']=str(profile/'agent-images')
def check():
    if flag.exists():raise RuntimeError('Disabled')
def endpoint(p=None):
    target=p or profile
    try:
        port,path=(target/'DevToolsActivePort').read_text().splitlines()[:2]
        url=f'http://127.0.0.1:{int(port)}'
        with req.build_opener(req.ProxyHandler({})).open(url+'/json/version',timeout=2) as r:
            if json.load(r)['webSocketDebuggerUrl']==url.replace('http:','ws:')+path:return port
    except Exception:pass
def run(port,*args):
    (profile/'agent-runtime').mkdir(exist_ok=True)
    result=sp.run([exe,'--session','qwenbrave'+port,'--cdp',port,*args],env=env,capture_output=True,encoding='utf8',errors='replace',timeout=55)
    if result.returncode:raise RuntimeError(result.stderr or result.stdout)
    return result.stdout
def wipe():
    import shutil
    if profile.exists():
        if profile.resolve()!=root/'BraveProfile' or site_guard.is_junction(profile) or endpoint():
            raise RuntimeError('Profile still open or redirected')
        shutil.rmtree(profile)
def close():
    port=endpoint()
    if port:
        path=(profile/'DevToolsActivePort').read_text().splitlines()[1]
        if not re.fullmatch('/devtools/browser/[a-f0-9-]+',path):raise RuntimeError('Invalid browser ID')
        try:run(port,'close')
        except Exception:pass
        if endpoint()==port:
            sp.run([root.parents[2]/'App/qwen-code/node/node.exe','--no-warnings','--experimental-websocket',root/'close.js','ws://127.0.0.1:'+port+path],timeout=10)
        for i in range(30):
            time.sleep(.5)
            if not endpoint():break
        if endpoint():raise RuntimeError('Close the dedicated Brave window manually.')
        time.sleep(2)
    site_guard.stop(profile)
    wipe()
    for f in ('watch-status.txt','last-test.txt'):(root/f).unlink(missing_ok=True)
def command(*args):
    check()
    port=endpoint()
    if not port:raise RuntimeError('Start the dedicated window first')
    return run(port,*args)
def start():
    check()
    if endpoint():
        site_guard.require(profile)
        if not (profile/'session-port').exists():raise RuntimeError('Close incomplete session first')
        return
    if not brave:raise RuntimeError('Brave not found')
    wipe()
    (profile/'Default').mkdir(parents=True)
    next_full=root/'FULL_ACCESS_NEXT_SESSION'
    if next_full.is_file():
        (profile/'FULL_ACCESS').write_text('session\n',encoding='utf8')
        next_full.unlink(missing_ok=True)
    (profile/'Default/Preferences').write_bytes((root/'privacy.json').read_bytes())
    (profile/'Local State').write_text(json.dumps({'brave':{'p3a':{'enabled':False},'stats':{'reporting_enabled':False}},'user_experience_metrics':{'reporting_enabled':False}}))
    sp.Popen([brave,'--user-data-dir='+str(profile),'--disable-blink-features=AutomationControlled','--disable-quic','--force-webrtc-ip-handling-policy=disable_non_proxied_udp','--disable-backgrounding-occluded-windows','--disable-renderer-backgrounding','--remote-debugging-port=0','--no-first-run','--no-default-browser-check','about:blank'],stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    for i in range(60):
        time.sleep(.25)
        if endpoint():break
    else:raise RuntimeError('Brave startup failed')
    try:
        check()
        import duck_search
        duck_search.configure(endpoint())
        print('DuckDuckGo confirmed')
        site_guard.start(profile)
        (profile/'session-port').write_text(endpoint())
        print('Dedicated Brave session ready')
    except Exception:
        close()
        raise
def main(action='status',*values):
    if action.lower() in ('enable','disable','test') and (os.environ.get('VEIL_BROWSER_AGENT')=='1' or os.environ.get('VEIL_BROWSER')=='1'):
        raise PermissionError('Management actions (enable, disable, test) are blocked in agent sessions.')
    if action=='disable':flag.touch()
    if action in ('disable','close'):return close()
    if action=='enable':
        flag.unlink(missing_ok=True)
        return
    if action=='status':
        import navigation
        mode=navigation.full_access_mode(profile)
        print('Auto-save:', 'ON' if site_guard.auto() else 'OFF')
        if site_guard.auto() and site_guard.active(profile):print('Destination:',site_guard.destination(profile))
        print('Brave:',brave,' Active:',bool(endpoint()),' Disabled:',flag.exists())
        print('Full permission:',('ON ('+mode+')' if mode else 'OFF')+' (browser settings always locked)')
        check()
        print('Using system network settings. No VPN enforcement.')
        return
    if action=='start':return start()
    if action=='test':
        if endpoint():raise RuntimeError('Close the dedicated window before testing')
        start()
        try:
            print('Approve https://example.com and https://example.org when prompted...')
            command('open','https://example.com/')
            for attempt in range(4):
                snap=command('snapshot','-i')
                if 'Learn more' in snap or 'iana.org' in snap:break
                time.sleep(1)
            else:raise RuntimeError('Example page snapshot failed '+repr(snap[:100]))
            print(snap)
            command('open','https://example.org/')
            if not ('example.org' in command('get','url')):raise RuntimeError("'example.org' in command('get','url') check failed")
            command('back')
            if not ('example.com' in command('get','url')):raise RuntimeError("'example.com' in command('get','url') check failed")
            print('Navigation and snapshot passed')
            time.sleep(5)
            prefs=json.loads((profile/'Default/Preferences').read_text(encoding='utf8'))
            state=json.loads((profile/'Local State').read_text(encoding='utf8'))
            if not (prefs['credentials_enable_service']==False and prefs['browser']['clear_data']['cookies_on_exit']):raise RuntimeError("prefs['credentials_enable_service'] check failed")
            if not (prefs['profile']['content_settings']['exceptions']['shieldsAds']['*,*']['setting']==2):raise RuntimeError("prefs['profile']['content_settings']['exceptions']['shieldsAds']['*,*']['setting'] check failed")
            if not (not state['brave']['p3a']['enabled'] and not state['brave']['stats']['reporting_enabled']):raise RuntimeError("not state['brave']['p3a']['enabled'] and not state['brave']['stats']['reporting_enabled'] check failed")
            print('Privacy preferences passed')
        finally:close()
        return
    check()
    if not endpoint() or not (profile/'session-port').exists() or (profile/'session-port').read_text()!=endpoint():raise RuntimeError('Start the dedicated session first')
    site_guard.require(profile)
    if action=='download-status' and not values:
        print(site_guard.outcome(profile) or 'No result yet.')
        return
    if action=='destination' and len(values)<=1:
        if not site_guard.auto():raise PermissionError('Auto-save is off')
        print(site_guard.destination(profile,*values))
        return
    if action in ('view','view-again') and len(values)==1:
        import vision
        return vision.view(sys.modules[__name__],values[0],action=='view-again')
    if action in ('snapshot','links','title','url'):
        print(command(*{'snapshot':['snapshot'],'links':['snapshot','-i'],'title':['get','title'],'url':['get','url']}[action]))
        return
    import navigation
    navigation.navigate(sys.modules[__name__],action,values)
if __name__=='__main__':
    sys.stdout.reconfigure(errors='replace')
    try:
        main(*sys.argv[1:])
        if sys.argv[1:]==['test'] and not profile.exists():
            print('Cleanup passed')
    except Exception as e:
        import traceback
        message=type(e).__name__+' line '+str(traceback.extract_tb(e.__traceback__)[-1].lineno)+': '+str(e)
        sys.exit('Blocked: '+message)

