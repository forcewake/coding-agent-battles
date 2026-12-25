const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { first, aggregate, paired, repairRows, stateFrom, visible } = require('../docs/logbook.js');

const context = { window: {} };
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../docs/rounds/data.js'),'utf8'),context);
const rounds = JSON.parse(JSON.stringify(context.window.LOGBOOK));
const [field, browser] = rounds;
const a = 'hy-none', b = 'hy-high';

test('field outcomes come from the full attempt matrix', () => {
  const snapshot = Object.keys(field.lanes).map(key => {
    const s = aggregate(first(field,key));
    return [s.clean,s.safe,s.checks,s.usd];
  });
  assert.deepEqual(snapshot, [
    [7,9,233,0.166653906], [10,11,249,0.152760991], [9,11,251,0.144239262],
    [8,11,246,0.213199050], [10,10,251,0.272549400], [10,11,246,0.742403400]
  ]);
  assert.equal(aggregate(first(field,a)).median,111319);
  assert.equal(aggregate(first(field,b)).median,158856);
});

test('match by task even if rows are shuffled, and distinguish ties from both failing', () => {
  const rows = paired({...field,attempts:[...field.attempts].reverse()},a,b);
  assert.deepEqual(['a','b','both','neither'].map(k => rows.filter(r=>r.outcome===k).length),[0,3,7,4]);
  assert.equal(rows.filter(r=>visible(r,'different')).length,5);
  assert.equal(rows.filter(r=>visible(r,'critical')).length,5);
  assert.ok(rows.every(r=>r.x.task===r.y.task));
  assert.equal(rows.find(r=>r.task==='bid').x.misses.length,5);
  assert.equal(paired(field,b,a).filter(r=>r.outcome==='a').length,3);
});

test('a repair cannot lift a first attempt, and its cost is additional', () => {
  assert.equal(repairRows(field).length,0);
  assert.equal(first(browser,b).length,3);
  assert.equal(aggregate(first(browser,b)).clean,0);
  assert.equal(aggregate(first(browser,a)).clean,1);
  assert.equal(aggregate(first(browser,'ds-high')).clean,3);
  const rows = repairRows(browser);
  assert.deepEqual(rows.map(r => [r.before.checks,r.after.checks,r.cost,r.ms]),
    [[0,0,0.013999114,219796],[0,15,0.023614278,443442]]);
});

test('deep links preserve a valid comparison, and fall back for unknown or duplicate IDs', () => {
  const state = stateFrom(rounds,'#set=browser-3&a=ds-high&b=hy-none&task=play&metric=usd&filter=different');
  assert.equal(state.task,'play');
  assert.equal(state.metric,'usd');
  assert.equal(state.round,browser);
  const bad = stateFrom(rounds,'#set=bad&a=hy-high&b=hy-high&metric=constructor&task=__proto__');
  assert.equal(bad.round,field);
  assert.notEqual(bad.a,bad.b);
  assert.equal(bad.metric,'checks');
  assert.equal(bad.task,'');
});

test('automated-only cut removes both rubric tasks including cost and timing', () => {
  const { taskScope } = require('../docs/logbook.js');
  const scope = taskScope(field,true);
  assert.equal(first(scope,a).length,12);
  assert.equal(scope.attempts.length,72);
  assert.equal(aggregate(first(scope,a)).usd,0.159059051);
  assert.equal(aggregate(first(scope,b)).checks,238);
  assert.equal(stateFrom(rounds,'#machine=1&task=release').task,'');
});
