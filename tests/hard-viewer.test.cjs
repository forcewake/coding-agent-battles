'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {matrix, outcome, matches, headToHead} = require('../docs/hard/viewer.js');

const a = {id:'a'}, b = {id:'b'};
const tasks = [{id:'edit'}, {id:'bill'}];
const pass = {verdict:'pass', passed:5};
const miss = {verdict:'fail', passed:4, critical_failed:['expiring-credit']};
const error = {verdict:'fail', passed:null, error:'process timed out'};
const run = (config, rep, status, edit, bill) =>
  ({config:config.id, rep, status, results:{bill, edit}});

test('first scores cannot be replaced by later successes', () => {
  const [left, right] = matrix({tasks, configs:[a,b], attempts:[
    run(a,3,'complete',pass,pass), run(a,2,'protocol',pass,pass),
    run(a,1,'infrastructure'), run(b,1,'complete',pass,miss),
    run(b,2,'complete',miss,pass), run(b,3,'complete',null,error)
  ]});
  assert.equal(left.first.graded,0);
  assert.deepEqual(right.first,{graded:2,passes:1,diagnostic:false});
  assert.deepEqual(headToHead(left,right),[
    {paired:0, a:0, b:0, aOnly:0, bOnly:0, flags:[], disqualified:[]},
    {paired:0, a:0, b:0, aOnly:0, bOnly:0, flags:['A'], disqualified:[]},
    {paired:2, a:2, b:0, aOnly:2, bOnly:0, flags:[], disqualified:[]}
  ]);
  assert.equal(matches(left.cells[0],'protocol'),true);
  assert.equal(matches(right.cells[1],'mixed'),true);
  assert.equal(matches(right.cells[1],'critical'),true);
  assert.equal(matches(right.cells[0],'unsubmitted'),true);
});

test('disqualification withholds all results and excludes only that run from pairing', () => {
  const reason = 'A protected file changed.';
  const [left, right] = matrix({tasks, configs:[a,b], attempts:[
    {...run(a,1,'disqualified',pass,error), reason, unsubmitted:['bill']},
    run(a,2,'complete',pass,pass), run(a,3,'protocol',pass,miss),
    run(b,1,'complete',pass,pass), run(b,2,'complete',pass,miss),
    {...run(b,3,'disqualified'), reason}
  ]});
  assert.deepEqual(left.first,{graded:0,passes:0,diagnostic:false});
  assert.equal(left.sessions[0].reason,reason);
  for (const cell of left.cells) {
    assert.deepEqual(cell[0],{kind:'disqualified',verdict:null,diagnostic:false,result:null});
    for (const focus of ['reported','gap','disqualified']) assert.equal(matches([cell[0]],focus),true);
    for (const focus of ['pass','fail','protocol','unsubmitted','error','missing','timeout','infrastructure']) {
      assert.equal(matches([cell[0]],focus),false);
    }
  }
  const empty = {paired:0, a:0, b:0, aOnly:0, bOnly:0};
  assert.deepEqual(headToHead(left,right),[
    {...empty, flags:[], disqualified:['A']},
    {paired:2, a:2, b:1, aOnly:1, bOnly:0, flags:[], disqualified:[]},
    {...empty, flags:['A'], disqualified:['B']}
  ]);
});

test('batch failures and unanswered tasks differ from missing observations', () => {
  for (const status of ['timeout','infrastructure','missing']) {
    assert.equal(outcome(run(a,1,status),tasks[0]).verdict,null);
  }
  assert.equal(outcome(run(a,1,'complete',error),tasks[0]).kind,'error');
  assert.equal(outcome(run(a,1,'complete'),tasks[0]).verdict,'fail');
  const [row] = matrix({tasks, configs:[a], attempts:[]});
  assert.equal(matches(row.cells[0],'reported'),false);
  assert.equal(matches(row.cells[0],'fail'),false);
});

test('original status excludes late grades, while the default counts eligible final files', () => {
  const data = {tasks, configs:[a,b], attempts:[
    {...run(a,1,'complete',pass,error), planned_status:'timeout', elapsed_s:2700.001},
    {...run(a,2,'protocol',miss,pass), planned_status:'timeout', flags:['smoke-skipped']},
    run(a,3,'complete',pass,pass),
    run(b,1,'complete',miss,pass), run(b,2,'complete',pass,pass), run(b,3,'complete',pass,miss)
  ]};
  const [left,right] = matrix(data);
  assert.deepEqual(left.first,{graded:2,passes:1,diagnostic:false});
  assert.equal(matches([left.cells[1][0]],'error'),true);
  assert.equal(matches(left.cells[0],'timeout'),false);
  assert.equal(matches(left.cells[0],'protocol'),true);
  assert.deepEqual(headToHead(left,right)[0],
    {paired:2,a:1,b:1,aOnly:1,bOnly:1,flags:[],disqualified:[]});
  assert.equal(headToHead(left,right)[1].paired,0);

  const [original,other] = matrix(data,true);
  assert.deepEqual(original.first,{graded:0,passes:0,diagnostic:false});
  assert.deepEqual(original.sessions.map(s => s.status),['timeout','timeout','complete']);
  assert.equal(original.sessions[0].elapsed_s,2700.001);
  assert.deepEqual(headToHead(original,other).map(r => r.paired),[0,0,2]);
  assert.deepEqual(headToHead(original,other)[1].flags,[]);
  for (const cell of original.cells) {
    for (const value of cell.slice(0,2)) {
      assert.deepEqual(value,{kind:'timeout',verdict:null,diagnostic:false,result:null});
      for (const filter of ['gap','reported','timeout']) assert.equal(matches([value],filter),true);
      for (const filter of ['pass','fail','protocol','critical','error','unsubmitted']) {
        assert.equal(matches([value],filter),false);
      }
    }
  }
  assert.equal(original.sessions[0].results,null);
  assert.deepEqual(matrix(data),[left,right]);
  assert.equal(data.attempts[0].results.edit,pass);
});

test('the original view trusts recorded status and never imposes a client-side clock', () => {
  const data = {tasks, configs:[a,b], attempts:[
    {...run(a,1,'complete',pass,miss), planned_status:'complete', elapsed_s:3700},
    {...run(a,2,'protocol',error,pass), planned_status:'protocol'},
    {...run(a,3,'infrastructure'), planned_status:'infrastructure', elapsed_s:3700},
    {...run(b,1,'disqualified'), planned_status:'disqualified'},
    run(b,2,'timeout'), run(b,3,'missing')
  ]};
  assert.deepEqual(matrix(data,true),matrix(data));
});
