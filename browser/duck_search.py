"""Set only this disposable profile's search engines using Brave Settings."""
import json,time
from navigation import websocket
from urllib.request import ProxyHandler,Request,build_opener
_local_open=build_opener(ProxyHandler({})).open
def _configure_once(port):
    base='http://127.0.0.1:'+str(int(port))
    tab=json.load(_local_open(Request(base+'/json/new?brave://settings/search',method='PUT'),timeout=6))
    if not tab['url'].startswith('chrome://settings/search'):raise RuntimeError('Unexpected settings page')
    ws=websocket.create_connection(tab['webSocketDebuggerUrl'],suppress_origin=True,timeout=25,http_no_proxy=['127.0.0.1'])
    try:
        ws.send(json.dumps(dict(id=99,method='Page.bringToFront')))
        script="""(async()=>{
        const deep=(s,r=document)=>[...r.querySelectorAll(s),...[...r.querySelectorAll('*')].filter(x=>x.shadowRoot).flatMap(x=>deep(s,x.shadowRoot))];
        const wait=async (fn,lbl)=>{for(let i=0;i<110;i++){let v=fn();if(v)return v;await new Promise(r=>setTimeout(r,100))}throw Error("Timeout: "+lbl)};
        const visible=x=>x.getBoundingClientRect().width>0;
        for(const id of ['#openDialogButton','#openPrivateDialogButton']){
            const get=()=>deep(id).find(visible);
            const button=await wait(get,'button '+id);
            if(button.parentElement.innerText.includes('DuckDuckGo'))continue;
            button.click();
            const radio=await wait(()=>deep('cr-radio-button').find(x=>visible(x)&&x.innerText.trim().includes('DuckDuckGo')),'radio '+id);
            radio.click();
            await wait(()=>radio.checked,'checked '+id);
            (await wait(()=>deep('#setAsDefaultButton').find(x=>visible(x)&&!x.disabled),'confirm '+id)).click();
            await wait(()=>get()?.parentElement.innerText.includes('DuckDuckGo')&&!deep('#setAsDefaultButton').some(visible),'saved '+id);
        }
        return true})()"""
        ws.send(json.dumps(dict(id=1,method='Runtime.evaluate',params=dict(expression=script,awaitPromise=True,returnByValue=True))))
        while True:
            msg=json.loads(ws.recv())
            if msg.get('id')==1:
                res=msg.get('result',{})
                if res.get('result',{}).get('value') is not True:
                    detail=res.get('exceptionDetails',{}).get('exception',{}).get('description') or res.get('exceptionDetails',{}).get('text') or ''
                    raise RuntimeError('Brave could not confirm DuckDuckGo' + (': ' + str(detail)[:160] if detail else ''))
                return
    finally:
        ws.close()
        try:_local_open(base+'/json/close/'+tab['id'],timeout=3).close()
        except Exception:pass
def configure(port):
    last=None
    for attempt in range(2):
        try:
            _configure_once(port)
            return
        except Exception as exc:
            last=exc
            if attempt==0:time.sleep(0.8)
    raise last
