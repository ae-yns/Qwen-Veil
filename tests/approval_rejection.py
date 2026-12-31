"""Exercise the actual patched approval, refusal, and unified permission/memory logic with Node.
Pass a pristine acpAgent / permission chunk to check patch resolution, or a patched one.
"""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import patch_engine


def check(data):
    subprocess.run(['node', '--input-type=module', '--check'], input=data, check=True)
    source = data.decode('utf8')

    # Extract actual patched helper functions (qtcIsSafeVeilBrowserCmd, qtcEvalUnifiedPerm, qtcRefusedAction, qtcExplicitRefusal)
    helpers_start = source.index('const QTC_PERM_WRITE_TOOLS=')
    helpers = source[helpers_start:]
    helpers = helpers[:helpers.index('\n}', helpers.index('function qtcExplicitRefusal(')) + 2]
    m_ck = re.search(r'!output\._meta\?\.\[([A-Za-z_$][\w$]*)\]', helpers)
    assert m_ck, 'Missing cancel reason key in qtcExplicitRefusal'
    cancel_key = m_ck.group(1)

    # Extract actual batch approval branch (supports both unminified 0.30.9-0.33.1 and minified 0.35.0+)
    m_unmin = re.search(r'let outcome;let resolvedAnswers;let expectedPlanExecutionMode;', source)
    if m_unmin:
        start = m_unmin.start()
        branch = source[start:source.index('state.todoPlanApproval=todoPlanApproval;', start)]
        resolved = '{outcome:decision}' if '({outcome,answers:resolvedAnswers}' in branch else 'decision'
        branch_harness = f"""
const {cancel_key} = 'reason';
async function test(response, type='exec') {{
 const details={{type}}, tools={{signal:{{}}}}, request={{name:'shell'}}, params={{}};
 const offeredOptions=[{{optionId:'cancel',kind:'reject_once'}}];
 const host={{requestPermission:async()=>response,ctx:{{}}}};
 const isExitPlanMode=type==='exit_plan_mode',todoPlanApproval=null;
 const shouldUseFormElicitationForAskUser=()=>false;
 let questionDeclined=false,questionSessionClosed=false,stopped=false,message;
 const stopBatch=()=>{{stopped=true}},state={{}},cancel=async(s,d,m)=>{{message=m}};
 const decision=response.outcome.optionId==='proceed_once'?'proceed_once':'cancel';
 const resolvePermissionOutcome=()=>({resolved});
 await (async()=>{{
{branch}
 }})();
 return {{stopped,message}};
}}
"""
    else:
        # Minified 0.35.0+ batch branch: locate `let qtcOut;try{` up to `<state>.todoPlanApproval=`
        m_try = re.search(r'let qtcOut;try\{let [A-Za-z_$][\w$]*=([A-Za-z_$][\w$]*)\.type==="ask_user_question"', source)
        assert m_try, 'Could not locate patched batch approval branch'
        det_v = m_try.group(1)
        m_end = re.search(r'([A-Za-z_$][\w$]*)\.todoPlanApproval=([A-Za-z_$][\w$]*);', source[m_try.start():m_try.start() + 4500])
        assert m_end, 'Could not locate end of patched batch approval branch'
        state_v = m_end.group(1)
        branch = source[m_try.start():m_try.start() + m_end.start()]
        # Capture all minified identifiers used inside the extracted branch
        m_reqp = re.search(r'qtcOut=await ([A-Za-z_$][\w$]*)\.requestPermission\(([A-Za-z_$][\w$]*),([A-Za-z_$][\w$]*)\.signal\)', branch)
        host_v, params_v, tools_v = m_reqp.group(1), m_reqp.group(2), m_reqp.group(3)
        m_do = re.search(r'\{outcome:([A-Za-z_$][\w$]*),answers:([A-Za-z_$][\w$]*),planApprovalId:([A-Za-z_$][\w$]*),grantSessionAccess:([A-Za-z_$][\w$]*)=!1\}=([A-Za-z_$][\w$]*)\([A-Za-z_$][\w$]*,([A-Za-z_$][\w$]*),', branch)
        it_v, wt_v, me_v, mt_v, do_v, off_v = m_do.groups()
        m_meta = re.search(r'([A-Za-z_$][\w$]*)=[A-Za-z_$][\w$]*\.expectedPlanExecutionMode,([A-Za-z_$][\w$]*)=[A-Za-z_$][\w$]*\.planExecutionMode,([A-Za-z_$][\w$]*)=[A-Za-z_$][\w$]*\._meta', branch)
        gt_v, xt_v, rt_v = m_meta.groups()
        m_ref = re.search(r'if\(!([A-Za-z_$][\w$]*)&&qtcExplicitRefusal\(qtcOut,[A-Za-z_$][\w$]*,[A-Za-z_$][\w$]*\)\)\{\s*await ([A-Za-z_$][\w$]*)\([A-Za-z_$][\w$]*,[A-Za-z_$][\w$]*,qtcRefusedAction\(([A-Za-z_$][\w$]*)\.name\)\);return', branch)
        exit_v, cancel_v, req_v = m_ref.groups()
        m_stop = re.search(r'\}\s*([A-Za-z_$][\w$]*)\(\),await ' + re.escape(cancel_v) + r'\(', branch)
        stop_v = m_stop.group(1)
        m_elicit = re.search(r'type==="ask_user_question"&&([A-Za-z_$][\w$]*)\(', branch)
        elicit_v = m_elicit.group(1)
        m_flags = re.search(r'==="session_closed"&&\(([A-Za-z_$][\w$]*)=!0\).*?&&\(([A-Za-z_$][\w$]*)=!0\)', branch)
        r_v, s_v = m_flags.group(1), m_flags.group(2)
        m_ee = re.search(r'if\(([A-Za-z_$][\w$]*)&&' + re.escape(host_v) + r'\.isTodoPlanApprovalStale', branch)
        ee_v = m_ee.group(1)
        m_gn = re.search(r'([A-Za-z_$][\w$]*)\.error\(`Permission request failed', branch)
        gn_v = m_gn.group(1)
        m_is = re.search(r'\$\{([A-Za-z_$][\w$]*)\([A-Za-z_$][\w$]*\)\}`', branch)
        is_v = m_is.group(1)
        m_fm = re.search(r'await ' + re.escape(cancel_v) + r'\([^,]+,[^,]+,([A-Za-z_$][\w$]*),"aborted"\)', branch)
        fm_v = m_fm.group(1)
        branch_harness = f"""
const {cancel_key} = 'reason';
async function test(response, type='exec') {{
 const {det_v}={{type}}, {tools_v}={{signal:{{}}}}, {req_v}={{name:'shell'}}, {params_v}={{}};
 const {off_v}=[{{optionId:'cancel',kind:'reject_once'}}];
 const {host_v}={{requestPermission:async()=>response,ctx:{{clientCapabilities:{{}}}},isTodoPlanApprovalStale:()=>false}};
 const {exit_v}=type==='exit_plan_mode',{ee_v}=null,{fm_v}='stale';
 const {elicit_v}=()=>false,{gn_v}={{error:()=>{{}}}},{is_v}=()=>'';
 let {it_v},{mt_v}=false,{wt_v},{gt_v},{xt_v},{me_v},{rt_v},{r_v}=false,{s_v}=false,stopped=false,message;
 const {stop_v}=()=>{{stopped=true}},{state_v}={{}},{cancel_v}=async(s,d,m)=>{{message=m}};
 const decision=response.outcome.optionId==='proceed_once'?'proceed_once':'cancel';
 const {do_v}=()=>({{outcome:decision}});
 await (async()=>{{
{branch}
 }})();
 return {{stopped,message}};
}}
"""

    script = f"""
import assert from 'node:assert/strict';
import * as qtcPermFs from 'node:fs';
import * as qtcPermPath from 'node:path';
import * as qtcPermOs from 'node:os';
{helpers}
{branch_harness}
(async()=>{{
 // 1. Explicit refusal vs timeout/session_closed/plan/ask_user_question
 const reject={{outcome:{{outcome:'selected',optionId:'cancel'}}}};
 const declined=await test(reject);
 assert.equal(declined.stopped,false);
 assert.match(declined.message,/not executed.*Continue other permitted work/);
 assert.deepEqual(await test({{outcome:{{outcome:'selected',optionId:'proceed_once'}}}}),
                  {{stopped:false,message:undefined}});
 for(const reason of ['timeout','session_closed'])
   assert.equal((await test({{...reject,_meta:{{reason}}}})).stopped,true);
 for(const type of ['ask_user_question','exit_plan_mode','enter_plan_mode'])
   assert.equal((await test(reject,type)).stopped,true);
 assert.equal((await test({{outcome:{{outcome:'cancelled'}}}})).stopped,true);

 // 2. Unified permission & Temporary Chat memory/privacy guards (qtcEvalUnifiedPerm)
 const tmpHome = qtcPermFs.mkdtempSync(qtcPermPath.join(qtcPermOs.tmpdir(), 'veil-perm-test-'));
 const volMem = qtcPermPath.join(tmpHome, 'volatile-mem');
 const realQwen = qtcPermPath.join(tmpHome, '.qwen');
 const realMem = qtcPermPath.join(realQwen, 'memories');
 const bRoot = qtcPermPath.join(tmpHome, 'Qwen4-Local', 'Browser');
 qtcPermFs.mkdirSync(bRoot, {{recursive:true}});
 const savedEnv = {{
   VEIL_REAL_USERPROFILE: process.env.VEIL_REAL_USERPROFILE,
   VEIL_TEMP_INSTANCE: process.env.VEIL_TEMP_INSTANCE,
   VEIL_TEMP_PERSONALIZED: process.env.VEIL_TEMP_PERSONALIZED,
   VEIL_TEMP_VOLATILE_MEM: process.env.VEIL_TEMP_VOLATILE_MEM,
 }};
 try {{
   process.env.VEIL_REAL_USERPROFILE = tmpHome;
   process.env.VEIL_TEMP_INSTANCE = '1';
   process.env.VEIL_TEMP_PERSONALIZED = '0';
   process.env.VEIL_TEMP_VOLATILE_MEM = volMem;
   const mkCfg = (mode='default', deny=false, ask=false) => ({{
     getTargetDir: () => tmpHome,
     getApprovalMode: () => mode,
     getPermissionManager: () => ({{
       findMatchingDenyRule: () => deny,
       hasMatchingAskRule: () => ask,
     }}),
   }});

   // Temp Chat blocks writes to ~/.qwen, volatile memories, QWEN.md, QWEN.local.md
   for (const fp of [
     qtcPermPath.join(realQwen, 'settings.json'),
     qtcPermPath.join(realMem, 'note.md'),
     qtcPermPath.join(volMem, 'note.md'),
     qtcPermPath.join(tmpHome, 'QWEN.md'),
     qtcPermPath.join(tmpHome, 'QWEN.local.md'),
   ]) {{
     const r = qtcEvalUnifiedPerm(mkCfg('auto'), 'write_file', {{file_path: fp}}, {{}});
     assert.equal(r?.allow, false, 'Expected write block for ' + fp);
   }}
   // Unpersonalized Temp Chat blocks reading ~/.qwen/memories
   const unpRead = qtcEvalUnifiedPerm(mkCfg('auto'), 'read_file', {{file_path: qtcPermPath.join(realMem, 'MEMORY.md')}}, {{}});
   assert.equal(unpRead?.allow, false, 'Expected Unpersonalized memory read block');

   // Personalized Temp Chat allows read-only access to volatile memory mirror, still blocks writes
   process.env.VEIL_TEMP_PERSONALIZED = '1';
   const persRead = qtcEvalUnifiedPerm(mkCfg('default'), 'read_file', {{file_path: qtcPermPath.join(volMem, 'MEMORY.md')}}, {{}});
   assert.equal(persRead?.allow, true, 'Expected Personalized volatile memory read allow');
   const persWrite = qtcEvalUnifiedPerm(mkCfg('auto'), 'edit', {{file_path: qtcPermPath.join(volMem, 'MEMORY.md')}}, {{}});
   assert.equal(persWrite?.allow, false, 'Expected Personalized volatile memory write block');

   // Normal Chat unified auto / auto-edit permissions & PermissionManager respect
   process.env.VEIL_TEMP_INSTANCE = '0';
   assert.equal(qtcEvalUnifiedPerm(mkCfg('default'), 'read_file', {{file_path: 'a.txt'}}, {{}}), null);
   assert.equal(qtcEvalUnifiedPerm(mkCfg('auto'), 'read_file', {{file_path: 'a.txt'}}, {{}})?.allow, true);
   assert.equal(qtcEvalUnifiedPerm(mkCfg('auto-edit'), 'skill', {{name: 'local-pdf'}}, {{}})?.allow, true);
   assert.equal(qtcEvalUnifiedPerm(mkCfg('auto', true, false), 'read_file', {{file_path: 'a.txt'}}, {{}}), null);
   assert.equal(qtcEvalUnifiedPerm(mkCfg('auto', false, true), 'read_file', {{file_path: 'a.txt'}}, {{}}), null);
   assert.equal(qtcEvalUnifiedPerm(mkCfg('auto'), 'ask_user_question', {{}}, {{type:'ask_user_question'}}), null);

   // Safe Brave command auto-allow ONLY when FULL_ACCESS is enabled and command is clean
   assert.equal(qtcEvalUnifiedPerm(mkCfg('auto'), 'run_shell_command', {{command: 'veil-browser.cmd open https://example.com'}}, {{}}), null);
   qtcPermFs.writeFileSync(qtcPermPath.join(bRoot, 'FULL_ACCESS'), 'on');
   assert.equal(qtcEvalUnifiedPerm(mkCfg('auto'), 'run_shell_command', {{command: 'veil-browser.cmd open https://example.com'}}, {{}})?.allow, true);
   assert.equal(qtcEvalUnifiedPerm(mkCfg('auto'), 'run_shell_command', {{command: 'veil-browser.cmd enable'}}, {{}}), null);
   assert.equal(qtcEvalUnifiedPerm(mkCfg('auto'), 'run_shell_command', {{command: 'veil-browser.cmd open https://a.com && calc'}}, {{}}), null);
 }} finally {{
   for (const [k, v] of Object.entries(savedEnv)) {{
     if (v === undefined) delete process.env[k]; else process.env[k] = v;
   }}
   qtcPermFs.rmSync(tmpHome, {{recursive:true, force:true}});
 }}
}})().catch(e=>{{console.error(e);process.exitCode=1}});
"""
    subprocess.run(['node', '--input-type=module'], input=script.encode('utf8'), check=True)


if __name__ == '__main__':
    bundle = Path(sys.argv[1])
    raw = bundle.read_bytes()
    if b'function qtcExplicitRefusal(' in raw:
        check(raw)
    else:
        pinned = ROOT / 'patches' / (bundle.name + '.json')
        edit_sets = [[vars(e) for e in patch_engine._resolve_acp_agent(raw)]]
        if pinned.is_file():
            edit_sets.insert(0, json.loads(pinned.read_text('utf8'))['edits'])
        for edits in edit_sets:
            data = raw
            for edit in sorted(edits, key=lambda e: e['offset'], reverse=True):
                pos = edit['offset']
                data = data[:pos] + edit['text'].encode('utf8') + data[pos + edit['count']:]
            check(data)
    print('Passed approval, refusal, and unified permission/memory checks for', bundle.name)
