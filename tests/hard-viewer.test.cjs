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
    {paired:0, a:0, b:0, aOnly:0, bOnly:0, flags:[]},
    {paired:0, a:0, b:0, aOnly:0, bOnly:0, flags:['A']},
    {paired:2, a:2, b:0, aOnly:2, bOnly:0, flags:[]}
  ]);
  assert.equal(matches(left.cells[0],'protocol'),true);
  assert.equal(matches(right.cells[1],'mixed'),true);
  assert.equal(matches(right.cells[1],'critical'),true);
  assert.equal(matches(right.cells[0],'unsubmitted'),true);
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
