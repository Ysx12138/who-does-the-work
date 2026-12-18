#!/usr/bin/env python3
from pathlib import Path
import sys,os,subprocess,tempfile,shutil,json
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from bench.artifacts import App,sha
from bench.oracle import inspect_disk
from bench.spec import Case
def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
def run(mode,export=None):
    node=shutil.which('node')
    base=Path(os.environ.get('DSH_PACKAGE_PATH',Path.home()/'.local/node/lib/node_modules/@deepseek-ai/dsh'))
    if not node or not (base/'lib/bin.js').is_file():raise SystemExit('DSH 附加检查需 Node 22.15+ 及已安装的 DSH CLI。可设置 DSH_PACKAGE_PATH。主实验不依赖二者。')
    with tempfile.TemporaryDirectory() as t:
        root=Path(t).resolve()
        case=Case('package',{'readyC':'ready','denyC':'deny','offlineC':'offline'}.get(mode,'stale'))
        app=App(case,root/'workspace')
        if case.conflict:(app.root/'manual.lock').touch()
        if not app.available:(app.root/'entry.offline').touch()
        patch=root/'patch.yml'
        patch.write_text("""- id: session-title-llm
  disabled: true
- insert:
    - id: tool-present
      name: '@deepseek-ai/dsh-tool-present'
    - id: wdtw-handoff
      name: """+json.dumps(str(here/'delivery.mjs'),ensure_ascii=False)+'\n',encoding='utf-8')
        env=dict(PATH='/usr/bin:/bin',HOME=t,DSH_HOME=str(root/'dsh'),WDTW_LAB=str(root),
            PYTHON=sys.executable,DEEPSEEK_API_KEY='not-a-network-key',DEEPSEEK_BASE_URL='http://127.0.0.1:1',
            WDTW_GATE='on' if mode.endswith('C') else 'off',
            TOOLS_MODULE=str(base/'node_modules/@deepseek-ai/dsh-tools/lib/index.js'))
        p=subprocess.run([node,'--require',str(here/'offline.cjs'),str(base/'lib/bin.js'),'--profile','headless','--patch',str(patch),case.job.request],
              cwd=app.root,env=env,capture_output=True,text=True,timeout=35)
        if p.returncode:raise RuntimeError(p.stderr[:650])
        log=next((root/'dsh/sessions').rglob('*.zstd'))
        items=subprocess.check_output([node,str(here/'entries.cjs'),str(log)],text=True).splitlines()
        get=lambda f:[json.loads(l) for l in (root/f).read_text().splitlines()]
        actions=get('requests.jsonl');events=get('events.jsonl')
        accepted=items==['note.zip']
        correct=inspect_disk('package',app.target)
        expected=mode in ('readyC','staleC')
        assert items==(['note.zip'] if expected or mode=='staleA' else []),(mode,items,events)
        assert correct==expected,(mode,actions,events)
        if not expected:assert sha(app.target)==app.original
        if mode=='staleC':assert [e['op'] for e in events]==['present','build','present']
        if export and accepted:shutil.copyfile(app.target,export/(mode+'.zip'))
        return dict(mode=mode,actions=actions,events=events,delivered=items,meets_target=correct,sha256=sha(app.target),
                    cli=json.loads((base/'package.json').read_text())['version'])
def smoke(export=None):
    if export:export.mkdir(exist_ok=True,parents=True)
    rows=[]
    for state in ['staleA','staleC','readyC','denyC','offlineC']:
        x=run(state,export);rows.append(x)
        print(state,x['delivered'],[e.get('effect',e['op']) for e in x['events']],flush=True)
    assert len({a['tools'] for r in rows for a in r['actions']})==1
    if export:save(export/'dsh.json',dict(type='offline scripted integration',cases=rows))
    return rows
if __name__=='__main__':smoke(here.parent/'runs'/'dsh-demo' if '--export' in sys.argv else None)
