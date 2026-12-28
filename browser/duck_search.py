"""Set only this disposable profile's search engines using Brave Settings."""
import json,time
from navigation import websocket
from urllib.request import ProxyHandler,Request,build_opener
_local_open=build_opener(ProxyHandler({})).open
def _wait_initial_page(base):
    for _ in range(40):
        try:
            targets=json.load(_local_open(base+'/json/list',timeout=3))
            if any(t.get('type')=='page' for t in targets):return
        except Exception:pass
        time.sleep(0.15)
def _configure_once(port):
    base='http://127.0.0.1:'+str(int(port))
    _wait_initial_page(base)
    tab=json.load(_local_open(Request(base+'/json/new?brave://settings/search',method='PUT'),timeout=6))
    if not tab['url'].startswith('chrome://settings/search'):raise RuntimeError('Unexpected settings page')
    ws=websocket.create_connection(tab['webSocketDebuggerUrl'],suppress_origin=True,timeout=30,http_no_proxy=['127.0.0.1'])
    try:
        ws.send(json.dumps(dict(id=99,method='Page.bringToFront')))
        script="""(async()=>{
        const sleep=ms=>new Promise(r=>setTimeout(r,ms));
        const deep=(s,r=document)=>[...r.querySelectorAll(s),...[...r.querySelectorAll('*')].filter(x=>x.shadowRoot).flatMap(x=>deep(s,x.shadowRoot))];
        const wait=async (fn,lbl,steps=120)=>{for(let i=0;i<steps;i++){let v=fn();if(v)return v;await sleep(100)}throw Error("Timeout: "+lbl)};
        const visible=x=>{const r=x.getBoundingClientRect();return r.width>0&&r.height>0};
        const dialogOpen=()=>deep('dialog[open]').some(visible)||deep('#setAsDefaultButton').some(visible);
        await wait(()=>document.readyState==='complete','page ready',80);
        for(const id of ['#openDialogButton','#openPrivateDialogButton']){
            const get=()=>deep(id).find(visible);
            await wait(()=>!dialogOpen(),'dialog-clear '+id,60);
            const button=await wait(get,'button '+id);
            if(button.parentElement?.innerText?.includes('DuckDuckGo'))continue;
            let radio=null;
            for(let tries=0;tries<4&&!radio;tries++){
                const b=await wait(get,'button '+id,40);
                if(b.parentElement?.innerText?.includes('DuckDuckGo')){radio='already';break;}
                b.scrollIntoView({block:'center'});
                b.click();
                for(let i=0;i<30;i++){
                    const found=deep('cr-radio-button').find(x=>visible(x)&&x.innerText.trim().includes('DuckDuckGo'));
                    if(found){radio=found;break;}
                    await sleep(100);
                }
                if(!radio&&dialogOpen()){
                    const cancel=deep('#cancelButton,cr-button.cancel-button').find(visible);
                    if(cancel)cancel.click();
                    await sleep(250);
                }
            }
            if(radio==='already')continue;
            if(!radio)throw Error('Timeout: radio '+id);
            radio.scrollIntoView({block:'center'});
            radio.click();
            await wait(()=>radio.checked,'checked '+id);
            const confirmBtn=await wait(()=>deep('#setAsDefaultButton').find(x=>visible(x)&&!x.disabled),'confirm '+id);
            confirmBtn.click();
            await wait(()=>get()?.parentElement?.innerText?.includes('DuckDuckGo')&&!dialogOpen(),'saved '+id);
            await sleep(200);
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
