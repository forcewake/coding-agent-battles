const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { validateReceipt, indexPacks } = require('../docs/pack/viewer.js');
const read = file=>fs.readFileSync(path.join(__dirname,'../docs/pack',file),'utf8');
const first = JSON.parse(read('pack-01.json'));
const second = JSON.parse(read('pack-02.json'));
const index = indexPacks([first,second]);

function receipt(key,kind) {
  const pack = index.get(key), task = pack.tasks[key], {smoke,...r} = task.controls[kind];
  return {pack:pack.id, task:key, task_sha256:task.task_sha256, solution_sha256:'f'.repeat(64), ...r};
}

test('standalone view has identical data for both manifests and all six exercises',()=>{
  const context = {window:{}};
  vm.runInNewContext(read('data.js'),context);
  vm.runInNewContext(read('upstream.js'),context);
  assert.deepEqual(JSON.parse(JSON.stringify(context.window.PACK)),first);
  assert.deepEqual(JSON.parse(JSON.stringify(context.window.UPSTREAM)),second);
  assert.deepEqual([...index.keys()],['BB-013','BB-014','BB-015','BB-016','BB-017','BB-018']);
  assert.throws(() => indexPacks([first,first]), /Duplicate task/);
  assert.throws(() => indexPacks([second,second]), /Duplicate task/);
});

test('accept receipts for the current exercise without inferring smoke success',()=>{
  for (const [key,pack] of index) {
    const task = pack.tasks[key];
    for (const kind of Object.keys(task.controls)) {
      const row = validateReceipt(pack,key,receipt(key,kind));
      assert.equal(row.smoke,null);
      assert.deepEqual(row.failed,task.controls[kind].failed);
    }
    assert.ok(task.controls['near-miss'].smoke);
    assert.ok(task.controls['near-miss'].critical_failed.length > 0);
    assert.equal(task.controls.reference.verdict,'pass');
  }
});

test('reject other tasks, drift, extra fields, invented passes and malformed failures',()=>{
  const key='BB-013', row=receipt(key,'near-miss');
  for (const patch of [
    {task:'BB-014'}, {pack:'wrong'}, {task_sha256:'e'.repeat(64)}, {solution_sha256:1},
    {failed:['unrecognized']}, {failed:[row.failed[0],row.failed[0]]}, {failed:'not an array'},
    {verdict:'pass'}, {passed:row.total}, {critical_failed:[]}, {total:0}, {private_log:'unexpected'}
  ]) assert.throws(()=>validateReceipt(first,key,{...row,...patch}));
});

test('a valid receipt for one pack cannot masquerade as a receipt from the other',()=>{
  for (const [key,pack] of index) {
    const row = receipt(key,'reference');
    const other = pack===first ? second : first;
    assert.throws(()=>validateReceipt(pack,key,{...row,pack:other.id}), /this task and revision/);
    const foreign = Object.keys(other.tasks)[0];
    assert.throws(()=>validateReceipt(other,foreign,row), /this task and revision/);
    if (pack===second) assert.ok(pack.tasks[key].sha256['PROVENANCE.md']);
  }
});

test('an aborted pilot batch has no check outcomes',()=>{
  const key = 'BB-018';
  const batch = {...receipt(key,'reference'), verdict:'fail', passed:null, error:'process exited 1'};
  const result = validateReceipt(second,key,batch);
  assert.equal(result.crashed,true);
  assert.equal(result.passed,null);
  assert.equal(result.failed,undefined);
  for (const patch of [{error:'other'}, {verdict:'pass'}, {passed:0}, {extra:'detail'},
      {failed:['large-index-range']}, {critical_failed:['large-index-range']}, {total:0}]) {
    assert.throws(()=>validateReceipt(second,key,{...batch,...patch}));
  }
});
