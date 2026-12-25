'use strict';

// A local file is untrusted. Only return fields that the viewer can derive
// independently from the check names or constrain to a fixed format.
function validateReceipt(pack, key, raw) {
  const task = pack.tasks[key];
  const fields = ['pack','task','task_sha256','solution_sha256','verdict','passed','total','failed','critical_failed'];
  if (raw && Object.hasOwn(raw,'error')) fields.push('error');
  const reject = () => { throw new Error('Expected an unmodified JSON grading receipt.'); };
  if (!raw || typeof raw !== 'object' || Object.keys(raw).length !== fields.length ||
      fields.some(f => !Object.hasOwn(raw,f))) reject();
  if (raw.task !== key || raw.pack !== pack.id || raw.task_sha256 !== task.task_sha256) {
    throw new Error('Choose a receipt for this task and revision.');
  }
  if (typeof raw.solution_sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(raw.solution_sha256)) reject();
  const ids = task.checks.map(c=>c.id);
  if (!Array.isArray(raw.failed) || new Set(raw.failed).size !== raw.failed.length ||
      raw.failed.some(id => !ids.includes(id))) reject();
  // The pilot records a process error separately when an entire batch crashes.
  // Empty arrays in this envelope provide no evidence for individual checks.
  if (Object.hasOwn(raw,'error')) {
    if (raw.error !== 'process exited 1' || raw.verdict !== 'fail' || raw.passed !== null ||
        raw.total !== ids.length || raw.failed.length || !Array.isArray(raw.critical_failed) ||
        raw.critical_failed.length) reject();
    return {crashed:true, passed:null, total:raw.total, digest:raw.solution_sha256, smoke:null};
  }
  const misses = task.checks.filter(c=>c.critical && raw.failed.includes(c.id)).map(c=>c.id).sort();
  const verdict = raw.failed.length ? 'fail' : 'pass';
  if (JSON.stringify(raw.critical_failed) !== JSON.stringify(misses) || raw.verdict !== verdict ||
      raw.total !== ids.length || raw.passed !== ids.length - raw.failed.length) reject();
  return {failed:raw.failed, critical_failed:misses, total:raw.total, passed:raw.passed,
    digest:raw.solution_sha256, smoke:null};
}

// Preserve each task's original pack ID and digest for receipt checks.
function indexPacks(packs) {
  const index = new Map();
  for (const pack of packs) {
    for (const key of Object.keys(pack.tasks)) {
      if (index.has(key)) throw new Error('Duplicate task '+key);
      index.set(key,pack);
    }
  }
  return index;
}

function viewer(packs) {
  const index = indexPacks(packs);
  const projects = {'BB-017':'slugify','BB-018':'more-itertools'};
  const $ = id=>document.getElementById(id);
  const names = {fixture:'Starter', 'near-miss':'Partial fix', reference:'Reference'};
  const sides = ['a','b'];
  const offline = location.protocol === 'file:';
  const repo = offline ? '../../tasks/' : 'https://github.com/forcewake/coding-agent-battles/tree/main/tasks/';
  const files = repo.replace('/tree/','/blob/');
  if (offline) $('isolation').href = '../isolation.md';
  const local = {};
  let key, task, pack, revision = 0;
  const reading = {a:0, b:0};
  for (const [id, group] of index) {
    const info = group.tasks[id];
    const link = document.createElement('a');
    link.href = '#'+id;
    const label = document.createElement('span');
    label.textContent = id+' / '+info.runtime;
    const origin = document.createElement('small');
    origin.textContent = projects[id] ? '02 · '+projects[id] : '01 · Original';
    if (projects[id]) origin.className = 'adapted';
    link.append(label,info.title,origin);
    $('picker').append(link);
  }

  function result(side) {
    const which = $(side).value;
    const row = which==='local' ? local[side] : task.controls[which];
    const target = $(side+'Result');
    const text = document.createElement('div');
    text.className = 'config';
    text.textContent = row.digest ? 'Local file · unverified · '+row.digest.slice(0,12) : 'Calibration solution';
    if (row.crashed) text.textContent += ' · Process exited 1';
    const stats = document.createElement('div');
    stats.className = 'stats';
    const smoke = row.smoke === null ? 'Unknown' : row.smoke ? 'Pass' : 'Fail';
    const metrics = row.crashed
      ? [['Fail','Batch'],['—','Critical misses'],[smoke,'Smoke test']]
      : [[row.passed+'/'+row.total,'Passed'], [row.critical_failed.length,'Critical misses'],[smoke,'Smoke test']];
    for (const [value,caption] of metrics) {
      const col=document.createElement('div'), label=document.createElement('b');
      label.textContent = value;
      if (value===smoke) label.className='status';
      col.append(label,caption);
      stats.append(col);
    }
    target.replaceChildren(text,stats);
    return row;
  }

  function render() {
    const [a,b] = sides.map(result);
    let shown=0;
    $('matrix').replaceChildren();
    for (const check of task.checks) {
      const fails = [a,b].map(row=>row.crashed ? null : row.failed.includes(check.id));
      if ($('diff').checked && fails[0]===fails[1]) continue;
      const tr = document.createElement('tr');
      const header = document.createElement('th');
      header.scope = 'row';
      if (check.critical) {
        const flag = document.createElement('span');
        flag.className='miss';
        flag.textContent='!';
        flag.setAttribute('aria-label','Critical');
        header.append(flag);
      }
      header.append(check.id);
      tr.append(header);
      for (const fail of fails) {
        const cell = tr.insertCell();
        cell.textContent = fail===null ? 'Unknown' : fail ? 'Fail' : 'Pass';
        cell.className = fail===null ? 'unknown' : fail ? 'fail' : 'pass';
      }
      $('matrix').append(tr);
      shown++;
    }
    $('empty').hidden = shown!==0;
    $('scopeNote').textContent = shown+' of '+task.checks.length+' checks shown · ! marks a critical check';
  }

  function choose() {
    const hash=location.hash.slice(1);
    key = index.has(hash) ? hash : index.keys().next().value;
    pack = index.get(key);
    task = pack.tasks[key];
    revision++;
    for (const link of $('picker').children) {
      if (link.hash==='#'+key) link.setAttribute('aria-current','page');
      else link.removeAttribute('aria-current');
    }
    $('name').textContent=task.title;
    $('runtime').textContent=key+' / '+task.runtime+' / '+task.edit;
    $('description').textContent=task.brief;
    $('erratum').hidden=key!=='BB-016';
    $('correction').href=files+'booking-review.md';
    $('fresh').href=files+'booking-v2.md';
    $('source').href=repo+task.slug+'/';
    $('prompt').href=files+task.slug+'/task.md';
    $('setup').href=files+pack.id+'.md';
    $('manifest').href=pack.id+'.json';
    $('manifest').textContent='Download Pack '+pack.id.split('-')[1]+' manifest ↓';
    $('upstream').hidden=!projects[key];
    if (projects[key]) {
      $('provenance').href=files+task.slug+'/PROVENANCE.md';
      $('provenance').textContent=projects[key]+' · Upstream fix and adaptations ↗';
    } else {
      $('provenance').removeAttribute('href');
      $('provenance').textContent='';
    }
    const dir = '../try-'+key;
    $('start').textContent='python3 scripts/battle.py prepare '+key+' '+dir;
    $('grade').textContent='python3 scripts/battle.py --isolate grade '+key+' '+dir+' > '+dir+'.json';
    $('diff').checked=false;
    for (const side of sides) {
      delete local[side];
      $(side+'Error').textContent='';
      $(side+'File').value='';
      $(side).replaceChildren(...Object.entries(names).map(([v,label])=>new Option(label,v)));
      $(side).value=side==='a'?'near-miss':'reference';
    }
    render();
  }

  for (const side of sides) {
    $(side).onchange=()=>{ $(side+'Error').textContent=''; render(); };
    $(side+'File').onchange=async e=>{
      const file=e.target.files[0];
      if (!file) return;
      const selected=revision, request=++reading[side];
      const current=()=>selected===revision && request===reading[side];
      e.target.value='';
      try {
        if (file.size>65536) throw new Error('Receipt is too large.');
        const contents = await file.text();
        if (!current()) return;
        local[side] = validateReceipt(pack,key,JSON.parse(contents));
        if (!$(side).querySelector('option[value="local"]')) $(side).add(new Option('Local receipt','local'));
        $(side).value='local';
        $(side+'Error').textContent='';
        render();
      } catch (error) {
        if (!current()) return;
        const reason = error instanceof SyntaxError ? 'This file is not valid JSON.' : error.message;
        $(side+'Error').textContent = reason+' Previous result still shown.';
      }
    };
  }
  $('diff').onchange=render;
  window.addEventListener('hashchange',choose);
  choose();
}

if (typeof module !== 'undefined') module.exports={validateReceipt,indexPacks};
else viewer([window.PACK,window.UPSTREAM]);
