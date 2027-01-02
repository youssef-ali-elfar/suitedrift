'use strict';
const run = require('./run').invoke;
const strings = arr => Array.isArray(arr) && arr.every(s => typeof s === 'string');
const clean = value => JSON.stringify(value).slice(1,-1);
const note = label => ({label, icon:'info'});

function advice(data, row) {
  if (data.suite !== row.suite || data.status !== 'STALE' ||
      !strings(data.changed) || data.changed.length !== row.changed.length ||
      data.changed.some((s,i)=>s !== row.changed[i])) {
    return [note('Results changed. Refresh SuiteDrift.')];
  }
  if (!data.tests || typeof data.tests !== 'object' || Array.isArray(data.tests) ||
      !strings(data.reasons) || typeof data.full_suite !== 'boolean' ||
      !Object.values(data.tests).every(strings)) throw Error('Invalid suggestions');
  const tests = Object.entries(data.tests).map(([name,chain])=>({
    testPath:name, label:clean(name), icon:'beaker', tooltip:chain.map(clean).join(' → ')
  }));
  if (data.full_suite || !tests.length || data.reasons.length) {
    return [{label:'Run the full suite', icon:'warning'}, ...data.reasons.map(r=>note(clean(r))), ...tests];
  }
  return [note('Run these first. Suggestions do not prove coverage.'), ...tests];
}

async function suggest(cli,cwd,row,signal) {
  const {stdout} = await run(cli,['suggest','--suite',row.suite,'--json'],
    {cwd,signal,windowsHide:true,timeout:30000,maxBuffer:4194304});
  return advice(JSON.parse(stdout),row);
}

function suiteNode(row,folder,cli,signal) {
  const children = [note('Last run · ' + (row.last_result || 'unknown') + (row.recorded_at ? ' · ' + row.recorded_at : ''))];
  if (row.status === 'STALE') {
    if (strings(row.reasons)) children.push(...row.reasons.map(r=>note(clean(r))));
    children.push({label:'Changed files',description:String(row.changed.length),icon:'diff',
      children:row.changed.map(f=>({label:clean(f),icon:'file'}))});
    children.push({label:'Suggested tests',icon:'beaker',load:async()=> (await suggest(cli,folder.uri.fsPath,row,signal)).map(t=>t.testPath ? {...t,folder,signal} : t),signal});
  } else if (row.status === 'UNKNOWN' && row.last_result === 'SCOPE_CHANGED') {
    children.push(note('Command mismatch. Rerun the original command or choose a different suite name.'));
  } else {
    children.push(note(row.status === 'MATCH' ? 'Saved files match the recorded scope.' : 'Run the full suite to record a passing result.'));
  }
  return {label:row.suite,description:row.status+' · '+folder.name,tooltip:folder.uri.fsPath,
    icon:{MATCH:'pass',STALE:'warning',UNKNOWN:'question'}[row.status],children};
}

function provider(v) {
  const emitter = new v.EventEmitter();
  let roots = [];
  return {
    onDidChangeTreeData:emitter.event,
    dispose:()=>emitter.dispose(),
    replace(nodes) { roots=nodes; emitter.fire(undefined); },
    getTreeItem(node) {
      const item = new v.TreeItem(node.label, node.children || node.load ?
        v.TreeItemCollapsibleState.Collapsed : v.TreeItemCollapsibleState.None);
      item.iconPath = new v.ThemeIcon(node.icon);
      if (node.testPath) item.contextValue = 'suggestedTest';
      item.description = node.description;
      item.tooltip = node.tooltip || node.label;
      return item;
    },
    async getChildren(node) {
      if (!node) return roots;
      if (!node.load) return node.children || [];
      if (node.signal.aborted) return [];
      try {
        node.pending ??= node.load();
        const items = await node.pending;
        return node.signal.aborted ? [] : items;
      } catch {
        node.pending = undefined;
        return node.signal.aborted ? [] : [note('Suggestions unavailable. Run the full suite.')];
      }
    }
  };
}
module.exports = {provider,suiteNode,advice,suggest};
