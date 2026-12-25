const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { validateReceipt } = require('../docs/pack/viewer.js');
const read = file=>fs.readFileSync(path.join(__dirname,'../docs/pack',file),'utf8');
const pack = JSON.parse(read('pack-01.json'));

function receipt(key,kind) {
  const task = pack.tasks[key], {smoke,...r} = task.controls[kind];
  return {pack:pack.id, task:key, task_sha256:task.task_sha256, solution_sha256:'f'.repeat(64), ...r};
}

test('standalone view has identical data for all four exercises',()=>{
  const context = {window:{}};
  vm.runInNewContext(read('data.js'),context);
  assert.deepEqual(JSON.parse(JSON.stringify(context.window.PACK)),pack);
  assert.equal(Object.keys(pack.tasks).length,4);
});

test('accept receipts for the current exercise without inferring smoke success',()=>{
  for (const [key,task] of Object.entries(pack.tasks)) {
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
  ]) assert.throws(()=>validateReceipt(pack,key,{...row,...patch}));
});
