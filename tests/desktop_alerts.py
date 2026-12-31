"""Run against a patched Qwen runtime's lib/chunks, without a live provider."""
from pathlib import Path
import re
import subprocess
import sys


def check(chunks):
    def chunk(needle):
        files = [p for p in chunks.glob('chunk-*.js') if needle in p.read_bytes()]
        assert len(files) == 1, files
        return files[0].read_text('utf8')

    web = chunk(b'systemInstruction:/nemo[-_ ]?chonk')
    review = chunk(b'function qLocalPendingPopup')
    turns = chunk(b'"popup","complete",veilHash')
    tail_anchor = ':"Extract and summarize the requested information from the provided web content. Be concise and accurate. Respond only with the requested information."'
    start_idx = web.index('systemInstruction:/nemo') + len('systemInstruction:')
    end_idx = web.index(tail_anchor, start_idx) + len(tail_anchor)
    extract = web[start_idx:end_idx]
    assert 'veilFetches' not in web and '512-token limit' not in web
    helper = review[review.index('function qLocalPendingPopup'):].split('\n}\n', 1)[0] + '\n}'
    m_fin = re.search(
        r'if\(!([A-Za-z_$][\w$]*)&&\(([A-Za-z_$][\w$]*)\.stopReason\?\?"end_turn"\)==="end_turn"&&'
        r'process\.platform==="win32"&&process\.env\.BASALT_DESKTOP_DUAL_REVIEW==="1"\)\{'
        r'void import\("node:child_process"\)\.then\(\(\{spawn\}\)=>\{'
        r'const child=spawn\("[^"]+",\["-I","-B","-X","utf8","-x","[^"]+","popup","complete",'
        r'veilHash\("sha256"\)\.update\(String\(([A-Za-z_$][\w$]*)\)\)\.digest\("hex"\)\.slice\(0,24\)\],'
        r'\{windowsHide:true,stdio:"ignore"\}\);child\.on\("error",\(\)=>\{\}\);child\.unref\(\)\}\)\.catch\(\(\)=>\{\}\)\}',
        turns,
    )
    assert m_fin, 'Missing patched turn-complete alert block'
    canc_v, res_v, sid_v = m_fin.groups()
    finish = m_fin.group(0)
    test = r"""
import assert from 'node:assert/strict';
import {createHash as veilHash} from 'node:crypto';
import {EventEmitter} from 'node:events';
function prompt(){return EXTRACT}
const original="Extract and summarize the requested information from the provided web content. Be concise and accurate. Respond only with the requested information.";
for(const [main,fast,nemo] of [["qwen4",undefined,false],["NemoChonk","qwen4",false],["nemochonk-gsq-rco-iq2_s",undefined,true],["qwen4","Nemo-Chonk",true]]){
 const text=prompt.call({config:{getModel:()=>main,getFastModel:()=>fast}});
 if(nemo)assert.match(text,/NOT FOUND/);
 else assert.equal(text,original);
}
const process={platform:"win32",env:{BASALT_DESKTOP_DUAL_REVIEW:"1"}};
let children=[],votes=[];
function qLocalSpawn(path,args,opts){
 const child=Object.assign(new EventEmitter(),{args,opts,unref(){},stdin:Object.assign(new EventEmitter(),{end(){}}),stdout:new EventEmitter()});
 children.push(child);return child;
}
HELPER
const mediator={policy:"first-responder",vote:x=>votes.push(x)};
const record={sessionId:"test",requestId:"1"},entry={pendingPermissionIds:new Set(["1"])};
const call={_meta:{toolName:"read_file"},rawInput:{}};
const options=[{kind:"allow_once",optionId:"proceed_once"},{kind:"reject_once",optionId:"cancel"}];
qLocalPendingPopup(mediator,record,entry,call,options);
const child=children.pop();
assert.equal(child.args.at(-1),"desktop-review");
child.emit("close",0);
assert.equal(votes.length,0);
qLocalPendingPopup(mediator,record,entry,call,[]);
assert.equal(children.pop().args.at(-2),"approval");
qLocalPendingPopup(mediator,record,entry,{_meta:{toolName:"ask_user_question"}},[]);
assert.equal(children.pop().args.at(-2),"question");
async function finish(RES_V,CANC_V){const SID_V="test";FINISH await new Promise(resolve=>setImmediate(resolve))}
await finish({stopReason:"cancelled"});
await finish({},true);
assert.equal(children.length,0);
await finish({stopReason:"end_turn"});
assert.equal(children.pop().args.at(-2),"complete");
process.env.BASALT_DESKTOP_DUAL_REVIEW="0";
await finish({});
qLocalPendingPopup(mediator,record,entry,call,options);
assert.equal(children.length,0);
assert.equal(votes.length,0);
"""
    finish = finish.replace('import("node:child_process")', 'Promise.resolve({spawn:qLocalSpawn})')
    source = (
        test.replace('EXTRACT', extract)
        .replace('HELPER', helper)
        .replace('RES_V', res_v)
        .replace('CANC_V', canc_v)
        .replace('SID_V', sid_v)
        .replace('FINISH', finish)
    )
    subprocess.run(['node', '--input-type=module'], input=source.encode('utf8'), check=True)
    print('PASS WebFetch, permission fallback and completion', chunks)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit("Provide a patched runtime lib/chunks path")
    for folder in sys.argv[1:]:
        check(Path(folder))
