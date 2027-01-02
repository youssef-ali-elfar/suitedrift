'use strict';
const path = require('node:path');
const fs = require('node:fs');
const {promisify} = require('node:util');
const exec = promisify(require('node:child_process').execFile);

function find(names, value = process.env.PATH || '') {
  for (const dir of value.split(path.delimiter).filter(d=>path.isAbsolute(d))) {
    for (const name of names) {
      const file = path.join(dir, process.platform === 'win32' ? name+'.exe' : name);
      try { if (fs.statSync(file).isFile()) return file; } catch { /* next location */ }
    }
  }
  throw Error('Runtime missing: '+names.join(', '));
}

function python(config) {
  const chosen = config.get('pythonPath');
  if (!chosen) {
    try { return find(process.platform === 'win32' ? ['python','python3'] : ['python3','python']); }
    catch { return find(['py']); }
  }
  if (!path.isAbsolute(chosen)) throw Error('Set an absolute Python path');
  return chosen;
}

function bundled(config) {
  const file = python(config);
  const archive = path.join(__dirname,'suitedrift.pyz');
  if (!fs.existsSync(archive)) throw Error('Missing bundled CLI');
  return {file,args:['-I','-S',archive]};
}

function invoke(cli,args,options) {
  return typeof cli === 'string' ? exec(cli,args,options) : exec(cli.file,[...cli.args,...args],options);
}

async function resolveTest(folder, name) {
  const git = find(['git']);
  const {stdout} = await exec(git,['rev-parse','--show-toplevel'],{cwd:folder,timeout:5000});
  const root = await fs.promises.realpath(stdout.replace(/[\r\n]+$/,''));
  if (!name || /[\x00-\x1f\x7f\\]/.test(name) || path.isAbsolute(name) ||
      name.split('/').some(part=>!part || part==='.' || part==='..')) throw Error('Invalid path');
  const file = path.resolve(root,name);
  const actual = await fs.promises.realpath(file);
  if (actual!==file || path.relative(root,actual).startsWith('..') ||
      path.isAbsolute(path.relative(root,actual)) || !(await fs.promises.stat(actual)).isFile())
    throw Error('Invalid test');
  return {root,file};
}

async function start(v, config, node, refresh) {
  if (!v.workspace.isTrusted || node?.signal?.aborted || !node?.testPath ||
      !v.workspace.workspaceFolders?.some(f=>f.uri.fsPath===node.folder.uri.fsPath)) return;
  try {
    const {root,file} = await resolveTest(node.folder.uri.fsPath,node.testPath);
    const py = file.endsWith('.py');
    const choices = py ? ['pytest','unittest'] : ['Node.js built-in test runner'];
    const choice = await v.window.showQuickPick(choices,{title:'Run one suggested test file',placeHolder:'Choose a runner compatible with your project'});
    if (!choice || node.signal.aborted) return;
    const binary = py ? python(config) : find(['node']);
    const args = py ? ['-B','-X','pycache_prefix='+path.join(require('node:os').tmpdir(),
      'suitedrift-'+require('node:crypto').randomUUID()),'-m',choice,...(choice==='pytest'?['--']:[]),'./'+node.testPath] : ['--test',file];
    const detail = [root,JSON.stringify([binary,...args]),'Runs project code. This does not update the suite baseline or replace the full suite.'].join('\n\n');
    const answer = await v.window.showWarningMessage('Run this test file?',{modal:true,detail},'Run test');
    if (answer!=='Run test' || !v.workspace.isTrusted || node.signal.aborted) return;
    const verified = await resolveTest(node.folder.uri.fsPath,node.testPath);
    if (verified.file!==file || node.signal.aborted) return;
    const task = new v.Task({type:'suitedrift'},node.folder,'Run suggested test','SuiteDrift',
      new v.ProcessExecution(binary,args,{cwd:root}));
    await execute(v,task,refresh);
  } catch {
    v.window.showErrorMessage('Check the test path and selected runtime. Refresh SuiteDrift and try again.');
  }
}

async function execute(v, task, refresh) {
    const listener = v.tasks.onDidEndTask(e=>{
      if (e.execution.task===task) { listener.dispose(); refresh(); }
    });
    try { await v.tasks.executeTask(task); } catch (err) { listener.dispose(); throw err; }
}

async function record(v, config, refresh) {
  if (!v.workspace.isTrusted || !v.workspace.workspaceFolders?.length) return;
  const folders = v.workspace.workspaceFolders;
  const folder = folders.length === 1 ? folders[0] : await v.window.showWorkspaceFolderPick();
  if (!folder) return;
  const choice = await v.window.showQuickPick(['unittest','pytest','Node.js built-in test runner'],{title:'Record suite from the Git root'});
  if (!choice) return;
  try {
    const {stdout} = await exec(find(['git']),['rev-parse','--show-toplevel'],{cwd:folder.uri.fsPath,timeout:5000});
    const cwd = stdout.replace(/[\r\n]+$/,'');
    const cli = config.get('executable') ? {file:config.get('executable'),args:[]} : bundled(config);
    if (!path.isAbsolute(cli.file)) throw Error('Invalid path');
    const command = choice.startsWith('Node') ? [find(['node']),'--test'] :
      config.get('executable') ? [python(config),'-B','-m',choice] : ['--python-suite',choice];
    const suite = choice.startsWith('Node') ? 'node' : choice;
    const args = [...cli.args,'run','--suite',suite,...command];
    const answer = await v.window.showWarningMessage('Run project tests and update the '+suite+' suite?',
      {modal:true, detail:[cwd,JSON.stringify([cli.file,...args]),'A failed run clears the previous suite baseline.'].join('\n\n')},'Run and record');
    if (answer !== 'Run and record' || !v.workspace.isTrusted || !v.workspace.workspaceFolders?.some(f=>f.uri.fsPath===folder.uri.fsPath)) return;
    await execute(v,new v.Task({type:'suitedrift'},folder,'Record '+suite,'SuiteDrift',
      new v.ProcessExecution(cli.file,args,{cwd})),refresh);
  } catch {
    v.window.showErrorMessage('Check Git, Python 3.11+ and your test runner. Configure SuiteDrift in Settings.');
  }
}
module.exports={find,bundled,invoke,resolveTest,start,record};
