const assert = require('node:assert/strict');
const test = require('node:test');
const {pairFromHash, wilson, exact, matrix, paired, matches, contrast, headToHead} = require('../docs/pilot/viewer.js');

function attempt(config, rep, outcomes) {
  const results = Object.fromEntries(outcomes.map((verdict, i) => ['BB-0'+(13+i), {verdict}]));
  return {config, rep, results};
}

function sample() {
  return {
    repetitions:3,
    tasks:Array.from({length:6}, (_, i) => ({id:'BB-0'+(13+i)})),
    configs:[{id:'a'},{id:'b'},{id:'unavailable'}],
    attempts:[
      attempt('b', 3, Array(6).fill('pass')),
      attempt('a', 1, ['pass','pass','fail','fail','invalid','pass']),
      attempt('b', 1, ['pass','fail','pass','fail','pass']),
      attempt('a', 2, Array(6).fill('pass'))
    ]
  };
}

test('first scores exclude missing and invalid outcomes and never substitute repeats', () => {
  const [a,b,c] = matrix(sample());
  assert.deepEqual(a.first,[{valid:4,passes:2,excluded:0},{valid:1,passes:1,excluded:1}]);
  assert.deepEqual(b.first,a.first);
  assert.deepEqual(b.cells[1].map(r => r.verdict), ['fail','missing','pass']);
  assert.deepEqual(c.first,[{valid:0,passes:0,excluded:4},{valid:0,passes:0,excluded:2}]);
});

test('the primary comparison counts each common first-session task once', () => {
  const rows = matrix(sample());
  assert.deepEqual(paired(rows,['a','b']), {both:1,a:1,b:1,neither:1,excluded:0,n:4,p:1});
  assert.equal(paired(rows,['a','unavailable']).p,null);
  assert.equal(paired(rows,['a','absent']),null);
  const sparse = sample();
  sparse.attempts[2] = attempt('b', 1, ['fail','fail','fail']);
  assert.deepEqual(paired(matrix(sparse),['b','a']), {both:0,a:0,b:2,neither:1,excluded:1,n:3,p:0.5});
});

test('the exact two-sided test handles concordance, ties and both directions', () => {
  assert.equal(exact(0,0),1);
  assert.equal(exact(3,3),1);
  assert.equal(exact(3,2),1);
  assert.equal(exact(6,0),0.03125);
  assert.equal(exact(1,5),0.21875);
  assert.equal(exact(5,1),exact(1,5));
});

test('Wilson intervals show uncertainty even for all passes or all failures', () => {
  const rounded = (x,n) => wilson(x,n).map(p => Math.round(p*1000));
  assert.deepEqual(rounded(6,6),[610,1000]);
  assert.deepEqual(rounded(0,6),[0,390]);
  assert.deepEqual(rounded(3,6),[188,812]);
  assert.equal(wilson(0,0),null);
});

test('upstream tasks never enter the primary pair, even when both were graded', () => {
  const pilot = sample();
  pilot.attempts = [attempt('a',1,Array(6).fill('pass')),attempt('b',1,Array(6).fill('fail'))];
  const rows = matrix(pilot);
  assert.deepEqual(rows[0].first.map(s => s.passes),[4,2]);
  assert.deepEqual(paired(rows,['a','b']), {both:0,a:4,b:0,neither:0,excluded:0,n:4,p:0.125});
  const first = rows[0].cells[0];
  assert.equal(matches(first,'mixed'),false);
  assert.equal(matches(first,'gap'),true);
  assert.equal(matches(first,'protocol',rows[0].sessions),false);
  assert.equal(matches(first,'protocol',[{status:'protocol'}]),true);
  assert.equal(matches(first,'critical'),false);
  first[1] = {verdict:'fail',critical_failed:['lost-claim']};
  assert.equal(matches(first,'mixed'),true);
  assert.equal(matches(first,'critical'),true);
});

test('both flagged first runs give diagnostic pairs only, even after clean repeats', () => {
  const pilot = sample();
  const ids = ['hy-high','hy-none'];
  pilot.configs = ids.map(id => ({id,name:id}));
  pilot.attempts = ids.flatMap((id, i) => [
    {...attempt(id,1,Array(6).fill(i ? 'fail' : 'pass')),status:'protocol',reason:'Recorded deviation '+i},
    {...attempt(id,2,Array(6).fill('pass')),status:'complete'}
  ]);
  const report = contrast(matrix(pilot),ids);
  assert.equal(report.strict.n,0);
  assert.equal(report.strict.p,null);
  assert.equal(report.diagnostic.n,4);
  assert.equal(report.diagnostic.a,4);
  assert.equal(report.diagnostic.p,null);
  assert.equal(report.kind,'Diagnostic');
  assert.match(report.coverage,/0\/4 strict pairs · 4 diagnostic pairs · 0 unpaired/);
  assert.match(report.notes,/hy-high — Recorded deviation 0.*hy-none — Recorded deviation 1/);
  assert.match(report.notes,/No strict comparison/);
  assert.doesNotMatch(report.test,/Wilson|p =|0.125/);
});

test('one visible deviation excludes both sides of the comparison and keeps gaps', () => {
  const pilot = sample();
  pilot.attempts[1].status = 'protocol';
  pilot.attempts[1].results['BB-014'].verdict = 'invalid';
  const report = contrast(matrix(pilot),['a','b']);
  assert.equal(report.strict.n,0);
  assert.equal(report.strict.p,null);
  assert.equal(report.diagnostic.n,3);
  assert.equal(report.diagnostic.p,null);
  assert.match(report.coverage,/3 diagnostic pairs · 1 unpaired/);
  assert.doesNotMatch(report.notes,/directory listing/);
});

test('no paired outcomes give neither a p-value nor a substitute from later runs', () => {
  const pilot = sample();
  for (const status of ['complete','protocol']) {
    pilot.attempts[1].status = status;
    const report = contrast(matrix(pilot),['a','unavailable']);
    assert.equal(report.strict.p,null);
    assert.equal(report.diagnostic.p,null);
    assert.match(report.coverage,/0\/4 strict pairs · 0 diagnostic pairs · 4 unpaired/);
    assert.doesNotMatch(report.test,/p =/);
    assert.match(report.test,/No interval or test/);
  }
  assert.equal(contrast(matrix(pilot),['a','absent']),null);
});

test('later protocol flags cannot invalidate a strict first comparison', () => {
  const pilot = sample();
  pilot.attempts[3].status = 'protocol';
  const report = contrast(matrix(pilot),['a','b']);
  assert.equal(report.strict.n,4);
  assert.equal(report.strict.p,1);
  assert.equal(report.diagnostic.n,0);
  assert.equal(report.diagnostic.p,null);
  assert.equal(report.kind,'Strict');
  assert.match(report.test,/95% Wilson.*2 discordant pairs.*p = 1/);
});

test('exploratory pairs use shared valid tasks from each run and pack separately', () => {
  const pilot = sample();
  const second = attempt('b',2,['fail','pass','pass','missing','fail','fail']);
  second.status = 'protocol';
  second.results['BB-013'].reason = 'No submission';
  pilot.attempts.push(second);
  const [a,b] = matrix(pilot);
  const [original,oss] = headToHead(a,b);
  assert.deepEqual(original,[
    {n:4,excluded:0,a:1,b:1,both:1,neither:1,flags:[]},
    {n:3,excluded:1,a:1,b:0,both:2,neither:0,flags:['B']},
    {n:0,excluded:4,a:0,b:0,both:0,neither:0,flags:[]}
  ]);
  assert.deepEqual(oss,[
    {n:0,excluded:2,a:0,b:0,both:0,neither:0,flags:[]},
    {n:2,excluded:0,a:2,b:0,both:0,neither:0,flags:['B']},
    {n:0,excluded:2,a:0,b:0,both:0,neither:0,flags:[]}
  ]);
  assert.deepEqual(headToHead(b,a)[1][1],{n:2,excluded:0,a:0,b:2,both:0,neither:0,flags:['A']});
});

test('empty routes stay unpaired and every flagged exploratory run is identified', () => {
  const pilot = sample();
  pilot.attempts[1].status = pilot.attempts[2].status = 'protocol';
  const [a,b,absent] = matrix(pilot);
  assert.deepEqual(headToHead(a,b)[0][0].flags,['A','B']);
  assert.ok(headToHead(a,absent).flat().every(r => r.n === 0 && r.a === 0 && r.b === 0));
});

test('review counts solutions once and keeps changed grades separate',()=>{
  const {judgeSummary} = require('../docs/pilot/viewer.js');
  const attempts = [
    {booking_review:{invalid_before:true,revised_misses:[]}},
    {booking_review:{invalid_before:true,revised_misses:['a']}},
    {booking_review:{invalid_before:false,revised_misses:[]}}, {}
  ];
  assert.deepEqual(judgeSummary(attempts), {reviewed:3,rejected:2,restored:1});
  assert.equal(matches([{passed:null, verdict:'fail'}],'unscored'),true);
  assert.equal(matches([{passed:0, verdict:'fail'}],'unscored'),false);
});

test('a rejected file stays a failure without inventing critical findings', () => {
  const data = sample();
  const run = data.attempts.find(a => a.config === 'b' && a.rep === 1);
  run.booking_review = {invalid_before:true, revised_passed:16, revised_misses:[]};
  run.results['BB-016'].critical_failed = ['rejected'];
  const b = matrix(data)[1];
  assert.equal(matches(b.cells[3], 'critical'), false);
  assert.equal(matches(b.cells[3], 'rejected'), true);
  assert.equal(matches(b.cells[2], 'rejected'), false);
  assert.equal(b.cells[3][0].verdict, 'fail');
  assert.equal(run.results['BB-016'].rejected, undefined);
});

test('share links preserve pair order and ignore unknown or identical sides', () => {
  const rows = matrix(sample());
  assert.deepEqual(pairFromHash(rows, '#a=b&b=a'), [rows[1], rows[0]]);
  for (const hash of ['#a=a&b=a', '#a=x&b=a', '#a=b', '#explore', '#a=__proto__&b=b']) {
    assert.equal(pairFromHash(rows, hash), null);
  }
});
