'use strict';

function wilson(passes, n) {
  if (!n) return null;
  const z = 1.959963984540054;
  const center = passes + z*z/2;
  const half = z * Math.sqrt(passes * (n - passes) / n + z*z/4);
  return [Math.max(0, (center-half)/(n+z*z)), Math.min(1, (center+half)/(n+z*z))];
}

// Conditional on the number of discordant tasks, each direction has probability 1/2.
function exact(a, b) {
  const n = a + b;
  let mass = 2 ** -n, tail = mass;
  for (let k = 1; k <= Math.min(a,b); k++) {
    mass *= (n-k+1)/k;
    tail += mass;
  }
  return Math.min(1, 2 * tail);
}

const scored = r => r.verdict === 'pass' || r.verdict === 'fail';
function summarize(results) {
  const valid = results.filter(scored).length;
  const passes = results.filter(r => r.verdict === 'pass').length;
  return {passes, valid, excluded:results.length-valid};
}

// Only the four original exercises enter the planned pair.
const original = task => /^BB-01[3-6]$/.test(task.id);
const groups = [
  {label:'Original', tasks:'BB-013 to BB-016', include:original},
  {label:'OSS', tasks:'BB-017 and BB-018', include:task => /^BB-01[78]$/.test(task.id)}
];
function matches(cell, focus, sessions) {
  if (focus === 'unscored') return cell.some(r => r.verdict === 'fail' && r.passed == null);
  if (focus === 'protocol') return sessions.some(r => r.status === 'protocol');
  if (focus === 'mixed') return cell.some(r => r.verdict === 'pass') && cell.some(r => r.verdict === 'fail');
  if (focus === 'rejected') return cell.some(r => r.rejected);
  if (focus === 'critical') return cell.some(r => !r.rejected && r.critical_failed?.length);
  if (focus === 'gap') return cell.some(r => !scored(r));
  return true;
}

function matrix(data) {
  return data.configs.map(config => {
    const attempts = data.attempts.filter(r => r.config === config.id);
    const sessions = Array.from({length:data.repetitions}, (_,i) =>
      attempts.find(a => a.rep === i+1) || {status:'missing'});
    const cells = data.tasks.map(task => sessions.map(a => {
      const result = a.results?.[task.id] || {verdict:'missing'};
      return task.id === 'BB-016' && a.booking_review?.invalid_before
        ? {...result, rejected:true} : result;
    }));
    const first = groups.map(group =>
      summarize(cells.filter((_,i) => group.include(data.tasks[i])).map(cell => cell[0])));
    return {config, sessions, cells, first, tasks:data.tasks};
  });
}

function countPairs(a, b, run, include, exclude = false) {
  const counts = {both:0, a:0, b:0, neither:0, excluded:0};
  for (const [i,task] of a.tasks.entries()) {
    if (!include(task)) continue;
    const x = a.cells[i][run], y = b.cells[i][run];
    if (exclude || !scored(x) || !scored(y)) counts.excluded++;
    else if (x.verdict === 'pass') counts[y.verdict === 'pass' ? 'both' : 'a']++;
    else counts[y.verdict === 'pass' ? 'b' : 'neither']++;
  }
  return {...counts, n:counts.both + counts.a + counts.b + counts.neither};
}

function headToHead(a, b) {
  return groups.map(group => a.sessions.map((session, run) => {
    const flags = [];
    if (session.status === 'protocol') flags.push('A');
    if (b.sessions[run].status === 'protocol') flags.push('B');
    return {...countPairs(a,b,run,group.include), flags};
  }));
}

// A protocol flag applies to the whole first session, including completed tasks.
// Strict pairs and diagnostic pairs are disjoint. Never fill gaps from a later run.
function paired(rows, ids, diagnostic = false) {
  const [a,b] = ids.map(id => rows.find(r => r.config.id === id));
  if (!a || !b) return null;
  const flagged = [a,b].some(r => r.sessions[0].status === 'protocol');
  const counts = countPairs(a,b,0,original,flagged !== diagnostic);
  return {...counts, p:!diagnostic && counts.n ? exact(counts.a, counts.b) : null};
}

function contrast(rows, ids) {
  const strict = paired(rows, ids);
  if (!strict) return null;
  const diagnostic = paired(rows, ids, true);
  const lanes = ids.map(id => rows.find(r => r.config.id === id));
  const flagged = lanes.filter(r => r.sessions[0].status === 'protocol');
  const kind = flagged.length ? 'Diagnostic' : 'Strict';
  const unavailable = strict.excluded - diagnostic.n;
  const pairs = (n, kind) => n+' '+kind+(n===1 ? ' pair' : ' pairs');
  const coverage = strict.n+'/'+(strict.n+strict.excluded)+' strict pairs · '+pairs(diagnostic.n,'diagnostic')+
    ' · '+unavailable+' unpaired';
  const notes = flagged.map(r => r.config.name+' — '+(r.sessions[0].reason || 'Protocol flag with no recorded reason.'));
  if (!strict.n) notes.unshift('No strict comparison is possible.');
  if (diagnostic.n) notes.push('The task outcomes are diagnostic only.');
  const test = strict.n
    ? 'Descriptive 95% Wilson intervals · '+pairs(strict.a+strict.b,'discordant')+
        ' · Two-sided exact sign test p = '+Number(strict.p.toPrecision(4))
    : 'No interval or test is available.';
  return {strict, diagnostic, kind, lanes, coverage, notes:notes.join(' '), test};
}

function judgeSummary(attempts) {
  const available = attempts.filter(a => a.booking_review);
  const invalid = available.filter(a => a.booking_review.invalid_before);
  const changed = invalid.filter(a => a.booking_review.revised_misses.length === 0);
  return {reviewed:available.length, rejected:invalid.length, restored:changed.length};
}

function pairFromHash(rows, hash) {
  const values = new URLSearchParams(hash.replace(/^#/,''));
  const sides = ['a','b'].map(key => rows.find(row => row.config.id === values.get(key)));
  return sides.every(Boolean) && sides[0] !== sides[1] ? sides : null;
}

function app(data) {
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  };
  const rows = matrix(data);
  const requested = pairFromHash(rows, location.hash);
  let share = '';
  function linkToPair() {
    $('explore').open = true;
    history.replaceState(null, '', share);
    $('explore').scrollIntoView();
  }
  const count = data.tasks.length;
  const range = interval => interval
    ? interval.map(x => Math.round(x*100)+'%').join('–') : 'No grade';
  const score = (n, d) => d ? n + '/' + d : '—';
  const labels = {
    pass:['✓','Pass'], fail:['×','Fail'], critical:['!','Critical miss'],
    rejected:['R','File rejected'], invalid:['?','Invalid'], missing:['–','Missing']
  };
  const marker = result => result.rejected ? 'rejected' : result.verdict === 'fail' && result.critical_failed?.length
    ? 'critical' : result.verdict;
  const mark = kind => el('span','symbol '+kind, labels[kind][0]);

  if (location.protocol === 'file:') {
    $('protocol').href = '../../series/flight-01/plan.md';
    $('amendment').href = '../../series/flight-01/amendment.md';
  }
  const all = rows.flatMap(r => r.sessions);
  const receipts = all.filter(s => s.evidence).reduce((n,s) => n + count - (s.unsubmitted || []).length, 0);
  const flags = all.filter(s => s.status === 'protocol').length;
  const noFiles = all.filter(s => s.unsubmitted?.length === count && ['complete','protocol'].includes(s.status)).length;
  const returned = all.filter(s => s.status !== 'missing').length;
  const crashes = all.reduce((n,a) => n + Object.values(a.results || {})
    .filter(r => r.reason?.startsWith('Process exited ')).length, 0);
  $('summary').textContent = (returned === all.length ? 'All slots reported' : 'Interim snapshot') +
    ' · ' + data.as_of_utc.replace('T',' ').replace('Z',' UTC') + ' · ' + rows.length + ' configurations · ' + count + ' tasks × ' + data.repetitions +
    ' runs · ' + returned + '/' + all.length + ' session results · ' + (all.length - returned) +
    ' missing · ' + flags + ' flagged · ' + noFiles + ' finished without submissions · ' +
    receipts + ' submissions · ' + crashes + ' process failures';

  const withdrawn = data.withdrawn || [];
  const launches = withdrawn.reduce((n,r) => n + r.dispatches.length,0);
  $('scope-note').textContent = rows.length + ' configurations in scope across ' + new Set(rows.map(r => r.config.harness)).size +
    ' clients. Another ' + withdrawn.length + ' routes left the scope after ' + launches +
    ' startup failures. They produced no solutions and do not enter any score. See the JSON download for the dispatch record.';
  const study = judgeSummary(data.attempts);
  if (study.reviewed) {
    $('regrade').textContent = 'A separate replay allowed object() on the same ' + study.reviewed +
      ' submitted suites. The original judge rejected ' + study.rejected +
      ' suites before testing their behaviour. With this one change, ' + study.restored +
      ' of them passed all 16 checks. The others still missed defects. Select BB-016 in the matrix to see both grades.';
  }
  const analysis = contrast(rows,data.primary);
  if (analysis) {
    const {strict:pair, lanes, kind} = analysis;
    $('primary').hidden = false;
    $('coverage').textContent = analysis.coverage;
    $('qualification').textContent = analysis.notes;
    $('basis').classList.toggle('caution',kind === 'Diagnostic');
    for (const [i, row] of lanes.entries()) {
      const cfg = row.config;
      const side = i ? 'b' : 'a';
      const box = el('div', 'lane '+side);
      const title = el('div','title',cfg.name);
      title.append(el('span','meta',cfg.harness+' · '+kind));
      box.append(el('span','letter',side.toUpperCase()),title);
      if (pair.n) {
        const hits = pair[side]+pair.both;
        const result = el('div','pair-score',score(hits,pair.n));
        result.append(el('span','meta',range(wilson(hits,pair.n))));
        box.append(result);
      }
      $('pair').append(box);
    }
    const categories = [['both','Both passed'],['a','A only'],['b','B only'],['neither','Both failed'],['excluded','Excluded']];
    for (const [key,label] of pair.n ? categories : []) {
      const tag = el('div','tag '+key);
      tag.append(el('i'),label,el('b',null,pair[key]));
      $('paired').append(tag);
    }
    $('test').textContent = analysis.test;
    $('outcomes').open = !pair.n;
    $('outcomes').querySelector('summary').textContent = kind+' first-run outcomes by task';
    data.tasks.forEach((task,i) => {
      if (!original(task)) return;
      const tr = document.createElement('tr');
      const heading = el('th',null,task.id+' · '+task.title);
      heading.scope = 'row';
      tr.append(heading);
      for (const lane of lanes) {
        const value = lane.cells[i][0];
        const blocked = task.id === 'BB-016' && lane.sessions[0].booking_review?.invalid_before;
        tr.append(el('td',null,blocked ? 'File rejected' : labels[value.verdict][1]));
      }
      $('first-tasks').append(tr);
    });
  }

  function detail(cell, attempt, i, config, taskId) {
    const configId = config.id;
    const item = el('article');
    const kind = marker(cell);
    const heading = el('h4');
    heading.append(mark(kind),'Run '+(i+1)+' · '+labels[kind][1]+(attempt.status==='protocol' ? ' · Diagnostic' : ''));
    item.append(heading);
    if (!cell.rejected && cell.passed != null && scored(cell)) item.append(el('p',null,cell.passed+'/'+cell.total+' checks passed'));
    if (cell.reason) item.append(el('p',null,cell.reason));
    if (taskId === 'BB-018' && cell.reason?.startsWith('Process exited ')) {
      const followup = el('a','files','Which inputs caused the exits? ↗');
      followup.href = (location.protocol === 'file:' ? '../../' :
        'https://github.com/forcewake/coding-agent-battles/blob/main/') + 'series/flight-01/range-exits.md';
      item.append(followup);
    }
    const review = taskId === 'BB-016' && attempt.booking_review;
    if (review) {
      const note = el('div','correction');
      if (review.invalid_before) note.append(el('p',null,'The original judge rejected the file before running the calendar tests.'));
      note.append(el('strong',null,'Separate replay · '+review.revised_passed+'/'+cell.total+' with object() allowed'));
      if (review.revised_misses.length) note.append(el('p',null,'Remaining misses · '+review.revised_misses.join(', ')));
      item.append(note);
    }
    const misses = el('div','misses');
    for (const name of review?.invalid_before ? [] : cell.failed || []) {
      const critical = cell.critical_failed?.includes(name);
      misses.append(el('span',critical ? 'bad' : '',(critical ? '! ' : '') + name),' ');
    }
    if (misses.childElementCount) item.append(misses);
    const time = attempt.elapsed_s == null ? 'duration unknown' : attempt.elapsed_s.toFixed(1)+'s';
    const status = attempt.status === 'complete' ? 'No deviation observed' : 'Session '+attempt.status;
    item.append(el('div','meta',status+' · '+time));
    if (attempt.started_utc) item.append(el('div','meta','Started '+attempt.started_utc.replace('T',' ').replace('Z',' UTC')));
    if (attempt.activity?.length) item.append(el('div','meta','Activity sources · '+attempt.activity.join(', ')));
    if (attempt.reason && attempt.reason !== cell.reason) item.append(el('div','meta',attempt.reason));
    item.append(el('div','meta','Requested · '+config.model));
    const settings = Object.entries(config.options || {}).map(([k,v]) => k+'='+v);
    if (settings.length) item.append(el('div','meta', settings.join(' · ')));
    const from = {t3:'T3',opencode:'OpenCode'}[attempt.report_source];
    item.append(el('div','meta', (from ? 'Reported by '+from : 'Reported model')+' · '+(attempt.reported || 'unknown')));
    if (attempt.evidence === true && /^[a-z0-9_-]+$/i.test(configId)) {
      const path = 'series/flight-01/evidence/'+configId+'/r'+(i+1)+'/';
      const link = (label, file) => {
        const a = el('a','files',label+' ↗');
        a.href = (location.protocol === 'file:' ? '../../' :
          'https://github.com/forcewake/coding-agent-battles/blob/main/') + path + file;
        return a;
      };
      const nav = el('div','proof');
      nav.append(link('Attempt','attempt.json'));
      if (!attempt.unsubmitted?.includes(taskId) && scored(cell)) {
        const filename = {'BB-013':'ledger.py','BB-014':'search.mjs','BB-015':'report.sql',
          'BB-016':'tests.py','BB-017':'solve.mjs','BB-018':'solve.py'}[taskId];
        nav.append(link('Solution',taskId+'/'+filename), link('Receipt',taskId+'/receipt.json'));
        const replay = el('details','replay');
        replay.append(el('summary',null,'Replay this grade'),
          el('p',null,'Executes submitted code. Use a disposable host with offline isolation.'),
          el('code',null,'python3 -B scripts/replay_flight.py --config '+configId+' --repetition '+(i+1)+' --task '+taskId));
        nav.append(replay);
      }
      item.append(nav);
    }
    return item;
  }

  if (rows.length >= 2) {
    $('explore').hidden = false;
    const choices = [$('config-a'),$('config-b')];
    for (const select of choices) {
      for (const {config} of rows) select.add(new Option(config.name+' · '+config.harness,config.id));
    }
    const left = rows.find(r => r.config.id === 'astra') || rows[0];
    const right = rows.find(r => r.config.id === 'mai' && r !== left) || rows.find(r => r !== left);
    choices[0].value = (requested?.[0] || left).config.id;
    choices[1].value = (requested?.[1] || right).config.id;
    function compare() {
      const selected = choices.map(select => rows[select.selectedIndex]);
      choices.forEach((select, i) => {
        for (const option of select.options) option.disabled = option.value === choices[1-i].value;
        const {config} = selected[i];
        $(i ? 'name-b' : 'name-a').replaceChildren(config.name,el('span','meta',config.harness));
      });
      const tables = headToHead(...selected).map((rounds, index) => {
        const table = el('table');
        const group = groups[index];
        table.createCaption().append(group.label+' · '+group.tasks);
        const head = table.createTHead().insertRow();
        for (const title of ['Run','Paired','A pass','B pass','A only','B only']) {
          const th = el('th',null,title);
          th.scope = 'col';
          head.append(th);
        }
        const body = table.createTBody();
        rounds.forEach(({n,excluded,both,a,b,flags}, i) => {
          const tr = body.insertRow();
          const th = el('th',null,'R'+(i+1));
          th.scope = 'row';
          if (flags.length) th.append(el('span','meta flags','Diagnostic '+flags.join('+')));
          tr.append(th);
          tr.insertCell().textContent = score(n,n+excluded);
          for (const value of [both+a,both+b,a,b]) tr.insertCell().textContent = n ? value : '—';
        });
        return table;
      });
      $('rounds').replaceChildren(...tables);
      const [a,b] = choices.map(select => select.value);
      share = '#'+new URLSearchParams({a,b});
      $('pairlink').href = share;
      $('jump-pair').href = share;
      $('duel').replaceChildren(...data.tasks.map((task,j) => {
        const race = el('div','race');
        race.append(el('span',null,task.id+' · '+task.title));
        selected.forEach((row,i) => {
          const btn = el('button',i ? 'b' : 'a');
          const kinds = row.cells[j].map(marker);
          const title = [row.config.name,row.config.harness,task.title,
            ...kinds.map((kind,k) => 'R'+(k+1)+' '+labels[kind][1])].join(', ');
          btn.setAttribute('aria-label',title);
          btn.title = title;
          btn.append(el('span',null,i ? 'B' : 'A'),...kinds.map(mark));
          btn.onclick = () => inspect(row,j);
          race.append(btn);
        });
        return race;
      }));
    }
    function updatePair() {
      compare();
      history.replaceState(null, '', share);
    }
    choices.forEach(select => select.onchange = updatePair);
    $('swap-pair').onclick = () => {
      const [a,b] = choices.map(s => s.value);
      choices[0].value = b;
      choices[1].value = a;
      updatePair();
    };
    for (const link of [$('jump-pair'), $('pairlink')]) {
      link.onclick = event => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        linkToPair();
      };
    }
    compare();
  }

  $('results').hidden = false;
  for (const kind of Object.keys(labels)) {
    const legend = el('span');
    legend.append(mark(kind),labels[kind][1]);
    $('legend').append(legend);
  }
  const head = el('div','line columnhead');
  head.setAttribute('aria-hidden','true');
  function taskLabel(task) {
    const label = el('span','task-label');
    label.append(el('span','code',task.id + (original(task) ? '' : ' · OSS')),task.title);
    return label;
  }
  head.append(el('span',null,'Configuration'),el('span',null,'Run 1 · Passes'));
  for (const task of data.tasks) head.append(taskLabel(task));
  $('matrix').append(head);
  const filter = $('harness');
  for (const name of new Set(rows.map(r => r.config.harness))) filter.add(new Option(name,name));

  let active;
  function close() {
    if (!active) return;
    active.button.setAttribute('aria-expanded','false');
    active.panel.hidden = true;
    active = null;
  }
  function select(button, panel, row, j) {
    const opened = active?.button === button;
    close();
    if (opened) return;
    const task = data.tasks[j];
    const cards = el('div','cards');
    const cell = row.cells[j];
    cell.forEach((value,i) => cards.append(detail(value, row.sessions[i], i, row.config, task.id)));
    const title = el('h3',null,task.id+' · '+task.title);
    const brief = el('a','files','Inspect task ↗');
    brief.href = '../pack/index.html#'+task.id;
    const totals = summarize(cell);
    const coverage = totals.valid
      ? score(totals.passes, totals.valid)+' scored runs passed'+
        (row.sessions.some(s => s.status === 'protocol') ? ' · Includes diagnostic runs' : '')
      : 'No scored runs';
    title.append(' ',brief,el('span','meta',coverage));
    panel.replaceChildren(title,cards);
    panel.hidden = false;
    button.setAttribute('aria-expanded','true');
    active = {button,panel};
  }
  const fields = new URLSearchParams(location.hash.slice(1));
  const sections = rows.map((row,i) => {
    const {config, first} = row;
    const section = el('section','configuration');
    const line = el('div','line');
    const title = el('h3','title',config.name);
    title.append(el('span','meta',config.harness));
    const flags = row.sessions.map((session,k) =>
      session.status === 'complete' ? '' : 'R'+(k+1)+' '+session.status).filter(Boolean);
    if (flags.length) title.append(el('span','meta flags',flags.join(' · ')));
    const result = el('div','score');
    first.forEach(({passes,valid,excluded}, j) => {
      const group = el('div','subset',groups[j].label+' ');
      group.append(el('b',null,score(passes,valid)));
      if (excluded) group.append(el('span','meta',excluded+' excluded'));
      result.append(group);
    });
    if (row.sessions[0].status==='protocol') result.append(el('span','meta flags','Diagnostic'));
    result.setAttribute('role','group');
    result.setAttribute('aria-label','Run 1 passes out of scored original and open-source tasks');
    line.append(title,result);
    const panel = el('div','panel');
    panel.hidden = true;
    panel.id = 'detail-'+i;
    row.cells.forEach((cell,j) => {
      const task = data.tasks[j];
      const button = el('button','runs');
      const kinds = cell.map(marker);
      const statuses = kinds.map((k,r) => 'Run '+(r+1)+' '+labels[k][1]).join(', ');
      button.title = task.title+' · '+statuses;
      button.setAttribute('aria-label',[config.name,config.harness,task.title,statuses].join(', '));
      button.setAttribute('aria-expanded','false');
      button.setAttribute('aria-controls',panel.id);
      const group = el('span','group');
      group.append(...kinds.map(mark));
      button.append(taskLabel(task),group);
      button.onclick = () => {
        select(button,panel,row,j);
        if (active && (panel.getBoundingClientRect().top > innerHeight - 130 ||
                       button.getBoundingClientRect().top < 70)) {
          section.scrollIntoView({block:'start'});
        }
        const params = new URLSearchParams({config:config.id,task:task.id});
        history.replaceState(null,'',active ? '#'+params : location.pathname + location.search);
      };
      if (fields.get('config') === config.id && fields.get('task') === task.id) {
        select(button,panel,row,j);
      }
      line.append(button);
    });
    section.append(line,panel);
    $('matrix').append(section);
    return section;
  });
  function inspect(row,j) {
    filter.value = '';
    $('focus').value = 'all';
    filterRows();
    close();
    const target = sections[rows.indexOf(row)].querySelectorAll('button.runs')[j];
    target.click();
    target.focus({preventScroll:true});
    target.scrollIntoView({block:'center'});
  }
  $('example-link').onclick = event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button) return;
    const params = new URLSearchParams(event.currentTarget.hash.slice(1));
    const row = rows.find(r => r.config.id === params.get('config'));
    const j = data.tasks.findIndex(t => t.id === params.get('task'));
    if (row && j >= 0) {
      event.preventDefault();
      inspect(row,j);
    }
  };
  function filterRows() {
    let n=0;
    const focus = $('focus').value;
    sections.forEach((section,i) => {
      const hits = rows[i].cells.map(cell => matches(cell,focus,rows[i].sessions));
      section.hidden = (filter.value && filter.value !== rows[i].config.harness) || !hits.some(Boolean);
      section.querySelectorAll('.runs').forEach((btn,j) => {
        btn.classList.toggle('match',focus !== 'all' && hits[j]);
      });
      if (!section.hidden) n++;
    });
    $('shown').textContent = n+' of '+rows.length+' configurations';
  }
  filter.onchange = $('focus').onchange = () => {
    if (active) active.button.click();
    filterRows();
  };
  $('matrix').onkeydown = event => {
    if (event.key === 'Escape' && active) {
      active.button.focus();
      active.button.click();
    }
  };
  filterRows();
  if (requested && !active) linkToPair();
  active?.button.scrollIntoView({block:'center'});
}

if (typeof module !== 'undefined') module.exports = {pairFromHash, judgeSummary, wilson, exact, summarize, matrix, paired, matches, contrast, headToHead};
else if (window.PILOT) app(window.PILOT);
