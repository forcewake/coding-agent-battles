'use strict';

// All scorekeeping uses the first attempt. Repairs are only joined in repairRows().
function score(round, row) {
  const task = round.tasks[row.task];
  const misses = row.failed.filter(id => task.critical.includes(id));
  return {...row, clean: !row.failed.length, misses,
    checks: task.checks.length - row.failed.length, critical: task.critical.length - misses.length};
}

function first(round, lane) {
  return round.attempts.filter(r => r.lane === lane && r.attempt === 1).map(r => score(round, r));
}

function totalUSD(rows) {
  // Add integer nanos before formatting.
  return rows.reduce((acc,r) => acc + Number(r.usd.replace('.', '')), 0) / 1e9;
}

function aggregate(rows) {
  const ms = rows.map(r => r.ms).sort((a,b) => a-b);
  const mid = Math.floor(ms.length / 2);
  return {
    clean: rows.filter(r => r.clean).length,
    safe: rows.filter(r => !r.misses.length).length,
    checks: rows.reduce((acc,r) => acc + r.checks, 0),
    median: (ms[mid] + ms[Math.floor((ms.length-1)/2)]) / 2,
    usd: totalUSD(rows),
    calls: rows.reduce((acc,r) => acc + r.calls, 0)
  };
}

function paired(round, a, b) {
  const one = first(round,a), two = first(round,b);
  return Object.keys(round.tasks).map(task => {
    const x = one.find(row => row.task === task), y = two.find(row => row.task === task);
    return {task, x, y, outcome: x.clean ? (y.clean ? 'both':'a') : (y.clean ? 'b':'neither'),
      different: x.failed.length !== y.failed.length || x.failed.some(id => !y.failed.includes(id))};
  });
}

function repairRows(round) {
  return round.attempts.filter(r => r.attempt === 2).map(row => {
    const original = round.attempts.find(r => r.id === row.parent);
    return {before:score(round,original), after:score(round,row),
      cost:totalUSD([original,row]), ms:original.ms+row.ms};
  });
}

function taskScope(round, machine) {
  if (!machine) return round;
  const tasks = Object.fromEntries(Object.entries(round.tasks).filter(([,t]) => t.grader==='Automated checks'));
  return {...round, tasks, attempts:round.attempts.filter(r => Object.hasOwn(tasks,r.task))};
}

function stateFrom(rounds, hash) {
  const args = new URLSearchParams(hash.replace(/^#/,''));
  const round = rounds.find(r => r.id === args.get('set')) || rounds[0];
  const lanes = Object.keys(round.lanes);
  const choice = (key,list) => list.includes(args.get(key)) ? args.get(key) : list[0];
  const a = choice('a',lanes);
  const machine = round.id==='field-14' && args.get('machine')==='1';
  return {round, machine, a, b:choice('b',lanes.filter(id => id !== a)),
    metric:choice('metric',['checks','critical','usd','ms','calls']),
    filter:choice('filter',['all','different','critical','clean']),
    task:choice('task',['',...Object.keys(taskScope(round,machine).tasks)])};
}

function visible(row,filter) {
  return filter === 'all' || (filter === 'different' && row.different) ||
    (filter === 'critical' && (row.x.misses.length || row.y.misses.length)) ||
    (filter === 'clean' && row.outcome === 'both');
}

function app(rounds) {
  const $ = id => document.getElementById(id);
  const esc = text => String(text).replaceAll('&','&amp;').replaceAll('<','&lt;')
    .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
  const fmt = n => n.toLocaleString('en-US');
  const seconds = ms => (ms/1000).toFixed(1)+'s';
  const dollars = n => '$'+Number(n).toFixed(5);
  const ratio = (x,total) => `${x}<small>/${total}</small>`;
  const repo = 'https://github.com/forcewake/coding-agent-battles/blob/main/docs/rounds/';
  const state = stateFrom(rounds, location.hash);

  function writeURL() {
    const params = new URLSearchParams({set:state.round.id, a:state.a, b:state.b});
    if (state.machine) params.set('machine','1');
    for (const id of ['metric','filter','task']) {
      if (state[id] && state[id] !== {metric:'checks',filter:'all'}[id]) params.set(id,state[id]);
    }
    history.replaceState(null,'','#'+params.toString());
  }

  function laneCard(round,side,n) {
    const lane = state[side], meta = round.lanes[lane];
    $(side).innerHTML = Object.entries(round.lanes).map(([id,c]) =>
      `<option value="${id}" ${id === lane?'selected':''}>${esc(c.label)}</option>`).join('');
    const r = aggregate(first(round,lane));
    $(side+'-summary').innerHTML = `<div class="config">${esc(meta.provider)} ${esc(meta.version)} · ${meta.date}</div>
      <div class="stats">
        <div><b>${ratio(r.clean,n)}</b>All passed</div>
        <div><b>${ratio(r.safe,n)}</b>No critical miss</div>
        <div><b>${seconds(r.median)}</b>Median time</div>
        <div><b>${dollars(r.usd)}</b>Est. total</div>
      </div>`;
  }

  function overview(round,n) {
    const groups = Object.values(round.tasks).reduce((sum,t) => sum+t.checks.length,0);
    $('count').textContent = '('+Object.keys(round.lanes).length+')';
    $('overview').innerHTML = `<thead><tr><th>Configuration</th><th>All passed</th><th>No critical miss</th>
      <th>Checks</th><th>Calls</th><th>Median</th><th>Est. total</th></tr></thead><tbody>`+
      Object.entries(round.lanes).map(([id,c]) => {
        const s = aggregate(first(round,id));
        return `<tr><th scope="row">${esc(c.label)}</th><td>${s.clean}/${n}</td><td>${s.safe}/${n}</td>
          <td>${s.checks}/${groups}</td><td>${s.calls}</td><td>${seconds(s.median)}</td><td>${dollars(s.usd)}</td></tr>`;
      }).join('')+'</tbody>';
  }

  function measurement(row,side,max) {
    const m = state.metric;
    const value = Number(row[m]);
    let label = m==='ms' ? seconds(value) : m==='usd' ? dollars(value) : value;
    if (m==='checks'||m==='critical') label = ratio(value,max);
    const critical = row.misses.length ? `<span class="miss" title="${row.misses.length} critical misses" aria-label="${row.misses.length} critical misses">!</span>` : '';
    return `<span class="barcell ${side}"><span class="track"><span style="width:${100*value/max}%"></span></span>
      <span class="value">${label}</span><span class="flag">${critical}</span></span>`;
  }

  function receipt(row,side) {
    const meta = state.round.lanes[row.lane];
    const failures = row.failed.map(id => `<span class="${row.misses.includes(id)?'bad':''}">${row.misses.includes(id)?'! ':''}${esc(id)}</span>`);
    const audit = row.outside_launcher === null ? 'No comparable launcher audit' :
      `${row.outside_launcher} shell call(s) flagged for launcher review${row.git_summary ? ' · Git command recorded' : ''}`;
    return `<article class="${side}"><strong>${esc(meta.label)}</strong>
      <div class="misses">${failures.join(' ') || 'All checks passed'}</div>
      <div class="telemetry">${seconds(row.ms)} · $${row.usd} estimated · ${row.calls} calls · ${row.tools} tool uses<br>
        Tokens · ${fmt(row.uncached)} input + ${fmt(row.cached)} cached + ${fmt(row.output)} output (${fmt(row.reasoning)} reasoning included)<br>
        ${audit}</div>
      <details class="digests"><summary>Attempt ID and digests</summary>
        <code>${esc(row.id)}</code>Prompt template <code>${row.prompt_sha256}</code>Result manifest <code>${row.result_sha256}</code>
      </details></article>`;
  }

  function breakdown(pairs) {
    const {round, metric, filter} = state;
    const shown = pairs.filter(row => visible(row,filter));
    const max = Math.max(...pairs.flatMap(r => [Number(r.x[metric]), Number(r.y[metric])]));
    const fraction = metric==='checks' || metric==='critical';
    $('hint').innerHTML = `${shown.length} of ${pairs.length} tasks · ${fraction?'Bars use each task’s total':'Bars share one scale'} ·
      <span class="miss">!</span> Critical miss · Open a row for evidence`;
    $('rows').innerHTML = `<div class="grid columns"><span>Task</span><span class="a">A · ${esc(round.lanes[state.a].label)}</span>
      <span class="b">B · ${esc(round.lanes[state.b].label)}</span></div>` + shown.map(({task:key,x,y}) => {
      const t = round.tasks[key], scale = fraction ? t[metric].length : max;
      const findings = {
        bid: 'Hy4 none used a revision past the cutoff. The same choice propagated into pricing, payments and the client brief. Those failed checks are related.',
        dutch: 'Hy4 none returned an offline state after a successful call to the evaluator stub. Its own test accepted an absent verdict. The independent check required a rejection with the correct explanation.',
        stream: 'Hy4 none tracked the last send time across all buttons. Sending on a second button delayed the first button’s timeout.',
        play: 'Both Hy4 tests passed an unsupported argument to a Playwright assertion. They failed on healthy input. The zero reflects the gate, not twelve independent misses.'
      };
      const relevant = [x,y].some(r => r.lane === 'hy-none' || (key === 'play' && r.lane === 'hy-high'));
      const note = relevant && findings[key] ? '<p><b>Operator note.</b> '+findings[key]+'</p>' : '';
      return `<details data-task="${key}" ${key===state.task?'open':''}>
        <summary class="grid"><span class="task">${esc(t.title)}<small>${esc(t.area)}</small></span>
          ${measurement(x,'a',scale)}${measurement(y,'b',scale)}<span class="chev" aria-hidden="true">+</span></summary>
        <div class="evidence"><p><b>${esc(t.grader)}.</b> ${esc(t.description)}</p>${note}
          <div class="receipts">${receipt(x,'a')}${receipt(y,'b')}</div>
          <details class="digests"><summary>All ${t.checks.length} checks · ${t.critical.length} critical</summary>
            <p>${t.checks.map(id => (t.critical.includes(id)?'<b>! '+esc(id)+'</b>':esc(id))).join(' · ')}</p>
            Frozen task manifest <code>${t.freeze_sha256}</code></details>
        </div></details>`;
    }).join('') + (shown.length?'':'<p>No tasks match this filter. Choose All tasks to clear it.</p>');
    for (const el of $('rows').querySelectorAll('[data-task]')) {
      el.addEventListener('toggle', () => {
        if (!el.isConnected) return;
        if (el.open) {
          state.task = el.dataset.task;
          for (const peer of $('rows').querySelectorAll('[data-task][open]')) if(peer!==el) peer.open=false;
        } else if (state.task===el.dataset.task) state.task='';
        writeURL();
      });
    }
  }

  function repairs(round) {
    const fixes = repairRows(round);
    $('repairs').hidden = !fixes.length;
    if (!fixes.length) return;
    $('repairs').innerHTML = `<h2>Playwright repairs</h2>
      <p>Both Hy4 tests failed on a healthy page. Each agent got its own code and the first error in a fresh session. These are all the repairs in this set. First attempts above stay unchanged.</p>`+
      fixes.map(({before,after,cost,ms}) => `<details><summary>${esc(round.lanes[after.lane].label)} · ${before.checks} → ${after.checks}/15 · ${seconds(ms)} · ${dollars(cost)} combined</summary>
        ${receipt(after,'')}</details>`).join('');
  }

  function render() {
    const {a,b} = state;
    const round=taskScope(state.round,state.machine);
    $('scope').hidden=round.id!=='field-14';
    $('machine').checked=state.machine;
    const pairs = paired(round,a,b), n = pairs.length;
    $('filter').value=state.filter;
    $('metric').value=state.metric;
    for(const button of $('rounds').children) button.setAttribute('aria-pressed',String(button.dataset.round===round.id));
    $('summary').innerHTML = `<strong>${n} matched tasks</strong> · First attempts only${round.id==='field-14'&&!state.machine?' · Includes 2 memos':''} · <a href="#evidence" id="source">Private tasks, public metrics ↓</a>`;
    $('source').onclick = event => {event.preventDefault(); $('evidence').scrollIntoView(); $('evidence').focus({preventScroll:true});};
    laneCard(round,'a',n); laneCard(round,'b',n);
    const outcomes = [['both','Both passed'],['a','A only'],['b','B only'],['neither','Neither passed']];
    $('paired').innerHTML = outcomes.map(([key,label]) =>
      `<span class="tag ${key}"><i></i>${label} <b>${pairs.filter(p => p.outcome===key).length}</b></span>`).join('')+
      '<div class="strip" aria-hidden="true">'+pairs.map(p => `<i class="${p.outcome}" title="${esc(round.tasks[p.task].title)}"></i>`).join('')+'</div>';
    overview(round,n);
    breakdown(pairs);
    repairs(round);
    $('about').innerHTML = `<p>${esc(round.description)} Each task counts once. An all-pass requires every check. A critical miss is a failed check in a predefined subset. Related failures can come from one defect.</p>
      <p>${round.id==='field-14'?'Two memos use blinded rubric judgments. The other twelve tasks use automated checks. The clients and run dates differ.':'The screenshot review, UI and test script use different graders. A broken test on a healthy page earns zero before any fault detection credit.'} Timings include contention. These runs cannot establish a general ranking.</p>
      <p>The public extract supports recalculation. Private source files, answers and session logs are withheld. Costs use recorded token rates in USD and exclude evaluation. Actual charges and provider weights are unknown.</p>`;
    const path='rounds/'+round.id+'/';
    $('downloads').innerHTML = `<a download href="${path}attempts.csv">CSV ↓</a><a download href="${path}attempts.jsonl">JSONL ↓</a>
      <a download href="${path}round.json">Task &amp; rate data ↓</a><a href="${repo}README.md">Data notes ↗</a>`;
  }

  for (const round of rounds) {
    const key = document.createElement('button');
    key.dataset.round = round.id;
    key.textContent = round.title+' · '+Object.keys(round.tasks).length;
    key.onclick = () => {
      if (state.round===round) return;
      Object.assign(state,stateFrom(rounds,new URLSearchParams({set:round.id,a:state.a,b:state.b}).toString()));
      render(); writeURL();
    };
    $('rounds').appendChild(key);
  }
  for(const id of ['a','b','metric','filter']) {
    $(id).onchange = e => {
      const other = id==='a'?'b':'a';
      if ((id==='a'||id==='b') && e.target.value===state[other]) state[other]=state[id];
      state[id]=e.target.value;
      if(id==='filter') state.task='';
      render(); writeURL();
    };
  }
  $('machine').onchange = e => {
    state.machine=e.target.checked; state.task=''; render(); writeURL();
  };
  $('swap').onclick = () => {[state.a,state.b]=[state.b,state.a];render();writeURL();};
  function restore() {
    Object.assign(state,stateFrom(rounds,location.hash));
    render();
    if (state.task) document.querySelector('[data-task][open]')?.scrollIntoView({block:'center'});
  }
  window.addEventListener('hashchange',restore);
  restore();
}
if (typeof module !== 'undefined') module.exports={first,aggregate,paired,repairRows,stateFrom,visible,taskScope};
else app(window.LOGBOOK);
