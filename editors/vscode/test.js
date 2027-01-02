const test = require('node:test');
const assert = require('node:assert/strict');
const {summary, executable, dashboard} = require('./extension');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');

test('keeps stale and missing evidence visible',()=>{
  assert.equal(summary(['MATCH','UNKNOWN','STALE','MATCH'].map(status=>({status}))), '1 STALE · 1 UNKNOWN · 2 MATCH');
});
test('rejects relative executable settings and relative PATH entries',()=>{
  assert.throws(()=>executable('./local'));
  assert.throws(()=>executable('', '.'));
  assert.equal(executable(process.execPath),process.execPath);
});
test('real CLI in a disposable repository',async t=>{
  const cwd=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'SuiteDrift test '));
  t.after(()=>fs.rmSync(cwd,{recursive:true,force:true}));
  const cli=executable(process.env.SUITEDRIFT_CLI);
  const run=(file,...args)=>execFileSync(file,args,{cwd,stdio:'pipe'});
  await assert.rejects(dashboard(cwd,cli));
  run('git','init','-q');
  const read=async()=> (await dashboard(cwd,cli)).find(r=>r.suite==='default');
  assert.equal((await read()).status,'UNKNOWN');
  const file=path.join(cwd,'price file.py');
  fs.writeFileSync(file,'price=10');
  fs.writeFileSync(path.join(cwd,'score.py'),'value=10');
  fs.writeFileSync(path.join(cwd,'test_score.py'),'import score');
  run(cli,'run','--suite','unit',process.execPath,'-e','process.exit(0)');
  fs.writeFileSync(path.join(cwd,'score.py'),'value=12');
  const unit=(await dashboard(cwd,cli)).find(r=>r.suite==='unit');
  const proposed=await require('./sidebar').suggest(cli,cwd,unit);
  assert.ok(proposed.some(t=>t.label==='test_score.py'));
  run(cli,'run',process.execPath,'-e','process.exit(0)');
  assert.equal((await read()).status,'MATCH');
  fs.writeFileSync(file,'price=12');
  const row=await read();
  assert.equal(row.status,'STALE');
  assert.deepEqual(row.changed,['price file.py']);
  assert.throws(()=>run(cli,'run',process.execPath,'-e','process.exit(1)'));
  assert.equal((await read()).status,'UNKNOWN');
});
const {advice,provider}=require('./sidebar');
test('full-suite warning precedes tests and outdated advice is discarded',()=>{
  const row={suite:'unit',status:'STALE',changed:['a.py']};
  const data={...row,full_suite:true,reasons:['dynamic import'],tests:{'test_a.py':['test_a.py','a.py']}};
  assert.equal(advice(data,row)[0].label,'Run the full suite');
  assert.match(advice(data,row).at(-1).tooltip,/a.py$/);
  for(const change of [{suite:'other'},{changed:['b.py']},{status:'MATCH'}]){
    assert.match(advice({...data,...change},row)[0].label,/Refresh/);
  }
  assert.throws(()=>advice({...data,tests:{a:123}},row));
});
test('expanded suggestions coalesce, cancellation prevents outdated UI',async()=>{
  const tree=provider({EventEmitter:class{}});
  const controller=new AbortController();
  let count=0;
  const node={signal:controller.signal,load:async()=>{count++;return ['old'];}};
  const calls=[tree.getChildren(node),tree.getChildren(node)];
  controller.abort();
  assert.deepEqual(await Promise.all(calls),[[],[]]);
  assert.equal(count,1);
});

test('bundled CLI, approval gates and test-only rerun',async t=>{
  const {bundled,resolveTest,start,record} = require('./run');
  const cwd=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'sd editor '));
  t.after(()=>fs.rmSync(cwd,{recursive:true,force:true}));
  execFileSync('git',['init','-q'],{cwd});
  fs.writeFileSync(path.join(cwd,'score.py'),'value=10');
  fs.writeFileSync(path.join(cwd,'test_score.py'),'import unittest, score\nclass Demo(unittest.TestCase):\n def test_value(self): self.assertTrue(score.value)\n');
  const config={get:()=>''};
  const folder={uri:{fsPath:cwd}};
  const node={folder,testPath:'test_score.py',signal:new AbortController().signal};
  const calls=[];
  let approve=false;
  const v={workspace:{isTrusted:true,workspaceFolders:[folder]},
    window:{showQuickPick:()=> 'unittest',showWarningMessage:(text,options,ok)=>approve?ok:undefined,
      showErrorMessage:msg=>assert.fail(msg)},
    Task:class {constructor(type,scope,name,source,process){this.process=process;}},
    ProcessExecution:class {constructor(file,args,options){Object.assign(this,{file,args,options});}},
    tasks:{onDidEndTask:()=>({dispose(){}}),executeTask:task=>{
      const {file,args,options}=task.process;
      calls.push(args);
      execFileSync(file,args,{...options,stdio:'pipe'});
    }}};
  await assert.rejects(resolveTest(cwd,'../test_score.py'));
  await record(v,config,()=>{});
  await start(v,config,node,()=>{});
  assert.equal(calls.length,0);
  approve=true;
  await record(v,config,()=>{});
  assert.equal((await dashboard(cwd,bundled(config))).find(r=>r.suite==='unittest').status,'MATCH');
  fs.writeFileSync(path.join(cwd,'score.py'),'value=1234');
  await start(v,config,node,()=>{});
  assert.equal(calls.length,2);
  assert.deepEqual(calls[0].slice(-2),['--python-suite','unittest']);
  assert.deepEqual(calls[1].slice(0,2),['-B','-X']);
  assert.match(calls[1][2],/^pycache_prefix=.+suitedrift-/);
  assert.deepEqual(calls[1].slice(3),['-m','unittest','./test_score.py']);
  assert.equal((await dashboard(cwd,bundled(config))).find(r=>r.suite==='unittest').status,'STALE');
  v.workspace.isTrusted=false;
  await start(v,config,node,()=>{});
  assert.equal(calls.length,2);
});

test('explains a command mismatch in the sidebar',()=>{
  const {suiteNode}=require('./sidebar');
  const node=suiteNode({suite:'unit',status:'UNKNOWN',last_result:'SCOPE_CHANGED'},
    {name:'demo',uri:{fsPath:'demo'}});
  assert.match(node.children[1].label,/original command/);
});
