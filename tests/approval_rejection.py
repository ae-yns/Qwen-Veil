"""Exercise the actual patched approval branch with Node, without starting Desktop.
Pass a pristine acpAgent bundle to check both patch formats, or a patched one.
"""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import patch_engine


def check(data):
    subprocess.run(['node', '--input-type=module', '--check'], input=data, check=True)
    source = data.decode()
    start = source.index('let outcome;let resolvedAnswers;let expectedPlanExecutionMode;')
    branch = source[start:source.index('state.todoPlanApproval=todoPlanApproval;', start)]
    helpers = source[source.index('function qtcRefusedAction('):]
    helpers = helpers[:helpers.index('\n}', helpers.index('function qtcExplicitRefusal(')) + 2]
    resolved = '{outcome:decision}' if '({outcome,answers:resolvedAnswers}' in branch else 'decision'
    script = """
const assert = require('node:assert/strict');
const DAEMON_PERMISSION_CANCEL_REASON_META_KEY = 'reason';
""" + helpers + """
async function test(response, type='exec') {
 const details={type}, tools={signal:{}}, request={name:'shell'}, params={};
 const offeredOptions=[{optionId:'cancel',kind:'reject_once'}];
 const host={requestPermission:async()=>response,ctx:{}};
 const isExitPlanMode=type==='exit_plan_mode',todoPlanApproval=null;
 const shouldUseFormElicitationForAskUser=()=>false;
 let questionDeclined=false,questionSessionClosed=false,stopped=false,message;
 const stopBatch=()=>{stopped=true},state={},cancel=async(s,d,m)=>{message=m};
 const decision=response.outcome.optionId==='proceed_once'?'proceed_once':'cancel';
 const resolvePermissionOutcome=()=>(""" + resolved + """);
 await (async()=>{
""" + branch + """
 })();
 return {stopped,message};
}
(async()=>{
 const reject={outcome:{outcome:'selected',optionId:'cancel'}};
 const declined=await test(reject);
 assert.equal(declined.stopped,false);
 assert.match(declined.message,/not executed.*Continue other permitted work/);
 assert.deepEqual(await test({outcome:{outcome:'selected',optionId:'proceed_once'}}),
                  {stopped:false,message:undefined});
 for(const reason of ['timeout','session_closed'])
   assert.equal((await test({...reject,_meta:{reason}})).stopped,true);
 for(const type of ['ask_user_question','exit_plan_mode','enter_plan_mode'])
   assert.equal((await test(reject,type)).stopped,true);
 assert.equal((await test({outcome:{outcome:'cancelled'}})).stopped,true);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run(['node'], input=script.encode(), check=True)


if __name__ == '__main__':
    bundle = Path(sys.argv[1])
    raw = bundle.read_bytes()
    if b'function qtcExplicitRefusal(' in raw:
        check(raw)
    else:
        pinned = ROOT / 'patches' / (bundle.name + '.json')
        for edits in (json.loads(pinned.read_text('utf8'))['edits'],
                      [vars(e) for e in patch_engine._resolve_acp_agent(raw)]):
            data = raw
            for edit in sorted(edits, key=lambda e: e['offset'], reverse=True):
                pos = edit['offset']
                data = data[:pos] + edit['text'].encode() + data[pos + edit['count']:]
            check(data)
    print('Passed approval checks for', bundle.name)
