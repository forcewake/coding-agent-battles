'use strict';

const labels = {
  pass: ['✓', 'Pass'], fail: ['×', 'Fail'], critical: ['!', 'Critical miss'],
  error: ['E', 'Execution error'], unsubmitted: ['U', 'No submission'], disqualified: ['D', 'Disqualified'],
  missing: ['–', 'Missing'], infrastructure: ['I', 'Infrastructure'], timeout: ['T', 'Session timeout']
};

// A timeout of a submitted program is a failure. A session timeout has no grades.
function outcome(session, task) {
  const diagnostic = session.status === 'protocol';
  if (!diagnostic && session.status !== 'complete') {
    return {kind:session.status, verdict:null, diagnostic:false, result:null};
  }
  const result = session.results?.[task.id];
  if (!result || session.unsubmitted?.includes(task.id)) {
    return {kind:'unsubmitted', verdict:'fail', diagnostic, result:null};
  }
  const kind = result.error || result.passed === null ? 'error'
    : result.critical_failed?.length ? 'critical' : result.verdict;
  return {kind, verdict:result.verdict, diagnostic, result};
}

function matrix(data, planned = false) {
  return data.configs.map(config => {
    const sessions = [1,2,3].map(rep => {
      const session = data.attempts.find(a => a.config === config.id && a.rep === rep) || {rep, status:'missing'};
      // Use the recorded admission decision, never the displayed elapsed time.
      if (!planned || session.planned_status !== 'timeout' || session.status === 'timeout') return session;
      return {...session, status:'timeout', results:null, reason:null, flags:[]};
    });
    const cells = data.tasks.map(task => sessions.map(s => outcome(s, task)));
    const first = cells.map(cell => cell[0]).filter(r => r.verdict);
    return {config, sessions, cells, first:{
      passes:first.filter(r => r.verdict === 'pass').length,
      graded:first.length, diagnostic:sessions[0].status === 'protocol'
    }};
  });
}

function matches(cell, focus) {
  if (focus === 'all') return true;
  if (focus === 'reported') return cell.some(r => r.kind !== 'missing');
  if (focus === 'gap') return cell.some(r => !r.verdict);
  if (focus === 'protocol') return cell.some(r => r.diagnostic);
  if (focus === 'mixed') return matches(cell, 'pass') && matches(cell, 'fail');
  return cell.some(r => r.kind === focus || r.verdict === focus);
}

function headToHead(a, b) {
  return a.sessions.map((session, run) => {
    const sessions = [session, b.sessions[run]];
    const sides = status => ['A','B'].filter((_,i) => sessions[i].status === status);
    const flags = sides('protocol');
    const disqualified = sides('disqualified');
    const counts = {paired:0, a:0, b:0, aOnly:0, bOnly:0, flags, disqualified};
    if (flags.length || disqualified.length) return counts;
    a.cells.forEach((cell, j) => {
      const left = cell[run].verdict;
      const right = b.cells[j][run].verdict;
      if (!left || !right) return;
      counts.paired++;
      if (left === 'pass') counts.a++;
      if (right === 'pass') counts.b++;
      if (left === 'pass' && right === 'fail') counts.aOnly++;
      if (right === 'pass' && left === 'fail') counts.bOnly++;
    });
    return counts;
  });
}

function app(data) {
  const params = () => new URLSearchParams(location.hash.slice(1));
  let planned = params().get('view') === 'planned';
  const amended = matrix(data);
  const original = matrix(data,true);
  let rows = planned ? original : amended;
  let views;
  const {tasks} = data;
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  };
  const prefix = location.protocol === 'file:' ? '../../' :
    'https://github.com/forcewake/coding-agent-battles/blob/main/';
  const link = (label, path) => {
    const node = el('a','files',label+' ↗');
    node.href = prefix + path;
    return node;
  };
  const utc = stamp => stamp.replace('T',' ').replace('Z',' UTC');
  const hash = values => '#'+new URLSearchParams(planned ? {...values,view:'planned'} : values);
  const setHash = value => history.replaceState(null, '', value ||
    (planned ? '#view=planned' : location.pathname + location.search));
  const byId = id => rows.find(row => row.config.id === id);
  const mark = ({kind, diagnostic}) => {
    const symbol = el('span','symbol '+kind+(diagnostic ? ' diagnostic' : ''),labels[kind][0]);
    symbol.setAttribute('aria-hidden','true');
    return symbol;
  };
  const sessionLabels = {complete:'Complete', protocol:'Protocol flag', missing:'Missing',
    timeout:'Session timeout', infrastructure:'Infrastructure failure', disqualified:'Disqualified'};

  $('amendment').href = prefix+'series/flight-02/amendment.md';
  $('protocol').href = prefix+'series/flight-02/plan.md';
  $('roster').href = prefix+'series/flight-02/design.json';
  $('probes').replaceChildren('Reproduce the ',
    link('two-cent refund', 'series/flight-02/settlement.md'), ' or isolate a ',
    link('resolver timeout', 'series/flight-02/resolver.md'), '. These probes carry no points.');

  function renderCoverage() {
    const sessions = rows.flatMap(row => row.sessions);
    const submissions = rows.flatMap(row => row.cells.flat()).filter(r => r.result).length;
    const reported = sessions.filter(s => s.status !== 'missing').length;
    const interim = reported < sessions.length;
    const stamp = el('time',null,utc(data.as_of_utc));
    stamp.dateTime = data.as_of_utc;
    $('summary').replaceChildren(rows.length+' configurations · '+tasks.length+' tasks × 3 runs · ',
      el('span','count',submissions+' graded submissions'),' ',el('span','snapshot',interim ? 'Interim snapshot' : 'Snapshot'),' ',stamp);
    $('coverage').replaceChildren(el('strong',null,reported+'/'+sessions.length+' sessions reported'));
    const categories = {complete:'complete', protocol:'flagged', timeout:'timed out',
      disqualified:'disqualified', infrastructure:'infrastructure', missing:'missing'};
    for (const [status,label] of Object.entries(categories)) {
      const n = sessions.filter(s => s.status === status).length;
      if (!n && status !== 'complete') continue;
      const tag = el('span',status);
      tag.append(el('b',null,n), ' '+label);
      $('coverage').append(tag);
    }
    const withReports = rows.filter(r => r.sessions.some(s => s.status !== 'missing')).length;
    if (withReports && withReports < rows.length) {
      const jump = el('a',null,'View '+withReports+' configuration'+(withReports === 1 ? '' : 's')+' with reports ↓');
      jump.href = '#results';
      jump.onclick = () => {
        search.value = harness.value = '';
        focus.value = 'reported';
        filterRows();
      };
      $('coverage').append(jump);
    }
    $('coverage').hidden = false;
  }

  function detailsFor(row, task, j, run) {
    const {config, sessions, cells} = row;
    const session = sessions[run];
    const value = cells[j][run];
    const {kind, result, diagnostic} = value;
    const card = el('article');
    const title = el('h4');
    title.append(mark(value),'Run '+session.rep+' · '+labels[kind][1]);
    card.append(title);
    if (session.planned_status === 'timeout') {
      card.append(el('p','flag','Excluded under the original 45-minute session limit.'));
    }
    if (diagnostic) card.append(el('p','flag','Protocol flag · Diagnostic only'));
    if (kind === 'disqualified') card.append(el('p',null,'No grade. Solution and receipt withheld.'));
    else if (!value.verdict) card.append(el('p',null,'No grade for this session.'));
    else if (!result) card.append(el('p',null,'No file submitted. This task counts as a failure.'));
    else if (kind === 'error') {
      card.append(el('p',null,'Failed without individual check scores.'));
      if (result.error) card.append(el('code','reason',result.error));
    } else {
      card.append(el('p',null,result.passed+'/'+result.total+' checks passed'));
      if (result.failed?.length) {
        const failed = el('div','misses');
        failed.append(el('strong',null,'Failed checks'), el('br'));
        for (const id of result.failed) {
          const critical = result.critical_failed.includes(id);
          failed.append(el('span',critical ? 'bad' : '',(critical ? '! ' : '')+id),' ');
        }
        card.append(failed);
      }
    }
    if (session.reason) card.append(el('p',kind === 'missing' ? 'meta' : 'reason',session.reason));
    if (session.flags?.length) card.append(el('p','reason','Flags · '+session.flags.join(', ')));
    const meta = text => card.append(el('div','meta',text));
    if (session.started_utc) meta('Started '+utc(session.started_utc));
    if (session.elapsed_s != null) {
      const elapsed = session.planned_status === 'timeout' ? session.elapsed_s : session.elapsed_s.toFixed(1);
      meta('Session time · '+elapsed+' s');
    }
    if (session.reported) meta('Reported model · '+session.reported);
    if (session.node_startup_error) meta('Node failed to start during smoke testing.');

    if (/^[a-z0-9_-]+$/i.test(config.id) && /^BB-\d{3}$/.test(task.id)) {
      const folder = 'series/flight-02/evidence/'+config.id+'/r'+session.rep;
      const proof = el('div','proof');
      proof.append(link('Attempt',folder+'/attempt.json'));
      card.append(proof);
      if (!result) return card;
      const path = folder+'/'+task.id;
      proof.append(link('Solution',path+'/'+task.edit), link('Receipt',path+'/receipt.json'));
      const replay = el('details','replay');
      replay.append(el('summary',null,'Replay this grade'),
        el('p',null,'Replay executes submitted code. Review it first and use a disposable host with offline OS isolation. Run from the repository root.'),
        el('code',null,'python3 -B scripts/hard.py replay '+task.id+' '+path),
        link('Isolation requirements','docs/isolation.md'));
      proof.append(replay);
    }
    return card;
  }

  function detailPanel(row,j) {
    const {config} = row;
    const task = tasks[j];
    const heading = el('h3',null,task.id+' · '+task.title);
    heading.append(' ',link('Task','tasks/'+task.slug+'/task.md'),' ',link('Checks','tasks/'+task.slug+'/cases.json'));
    const close = el('button','close','Close');
    close.onclick = () => dismiss(true);
    const head = el('div','scope');
    head.append(heading,close);
    const cards = el('div','cards');
    row.sessions.forEach((session,run) => cards.append(detailsFor(row,task,j,run)));
    const settings = Object.entries(config.options || {}).map(([k,v]) => k+'='+v);
    return [head,el('p','note',task.brief),
      el('div','meta',task.runtime+' · '+task.edit+' · '+task.checks.length+' checks'),
      el('div','meta',['Requested model',config.model,config.provider,...settings].join(' · ')),cards];
  }

  function label(task) {
    const span = el('span','task-label');
    span.append(el('span','code',task.id),task.title);
    return span;
  }
  function runsButton(row,j,side) {
    const {config} = row;
    const button = el('button',side || 'runs');
    const outcomes = row.cells[j].map((r,i) =>
      'Run '+(i+1)+' '+labels[r.kind][1]+(r.diagnostic ? ' (diagnostic)' : ''));
    button.title = [config.name,config.harness,tasks[j].id,tasks[j].title,...outcomes].join(' · ');
    button.setAttribute('aria-label',button.title);
    const icons = row.cells[j].map(mark);
    if (side) {
      button.append(el('span',null,side.toUpperCase()),...icons);
      button.onclick = () => inspect(row,j);
    } else {
      const group = el('span','group');
      group.append(...icons);
      button.append(label(tasks[j]),group);
    }
    return button;
  }

  let active;
  function dismiss(focus) {
    if (!active) return;
    active.panel.hidden = true;
    active.button.setAttribute('aria-expanded','false');
    if (focus) active.button.focus();
    active = null;
    if (location.hash.startsWith('#config=')) setHash('');
  }
  function openPanel(row,j,button,panel) {
    panel.replaceChildren(...detailPanel(row,j));
    panel.hidden = false;
    button.setAttribute('aria-expanded','true');
    active = {button,panel,id:row.config.id,j};
    setHash(hash({config:row.config.id,task:tasks[j].id}));
  }
  function show(row,j,button,panel,jump) {
    dismiss(false);
    openPanel(row,j,button,panel);
    if (jump) button.focus({preventScroll:true});
    if (jump || panel.getBoundingClientRect().top > innerHeight - 130 ||
        button.getBoundingClientRect().top < 90) {
      button.closest('.configuration').scrollIntoView({block:'start'});
    }
  }

  const header = el('div','line columnhead');
  header.setAttribute('aria-hidden','true');
  header.append(el('span',null,'Configuration'),el('span',null,'Run 1 · Passes'),...tasks.map(label));
  for (const kind of Object.keys(labels)) {
    const key = el('span');
    key.append(mark({kind}),labels[kind][1]);
    $('legend').append(key);
  }
  const diagnosticKey = el('span');
  diagnosticKey.append(el('span','symbol diagnostic'),'Diagnostic');
  $('legend').append(diagnosticKey);

  function renderRow(row,i) {
    const {config,first} = row;
    const section = el('section','configuration');
    const line = el('div','line');
    const name = el('h3','title',config.name);
    name.append(el('span','meta',config.harness));
    const gaps = row.sessions.filter(s => s.status === 'missing').map(s => 'R'+s.rep);
    const notes = row.sessions.filter(s => !['complete','missing'].includes(s.status))
      .map(s => 'R'+s.rep+' '+sessionLabels[s.status].toLowerCase());
    for (const s of row.sessions) {
      if (s.planned_status === 'timeout' && s.status !== 'timeout') notes.push('R'+s.rep+' over 45 min');
    }
    if (notes.length) name.append(el('span','meta flags',notes.join(' · ')));
    if (gaps.length) name.append(el('span','meta',gaps.length === 3 ? 'No runs reported' : gaps.join(', ')+' missing'));
    const score = el('div','score',first.graded ? first.passes+'/'+first.graded : '—');
    score.append(el('span','meta'+(first.diagnostic ? ' flags' : ''),
      first.diagnostic ? 'Diagnostic' : first.graded ? 'Run 1' : 'No grade'));
    line.append(name,score);
    const panel = el('div','panel');
    panel.hidden = true;
    panel.id = 'detail-'+i;
    const buttons = tasks.map((_,j) => {
      const button = runsButton(row,j);
      button.setAttribute('aria-expanded','false');
      button.setAttribute('aria-controls',panel.id);
      button.onclick = () => active?.button === button ? dismiss(false) : show(row,j,button,panel,false);
      line.append(button);
      return button;
    });
    section.append(line,panel);
    $('matrix').append(section);
    return {section,panel,buttons};
  }
  const harness = $('harness'), focus = $('focus'), search = $('search');
  for (const name of new Set(rows.map(r => r.config.harness))) harness.add(new Option(name,name));

  function filterRows() {
    dismiss(false);
    let shown = 0;
    const text = search.value.toLowerCase().trim();
    views.forEach(({section,buttons},i) => {
      const {config,cells} = rows[i];
      const hits = cells.map(cell => matches(cell,focus.value));
      const names = [config.id,config.name,config.harness,config.model].join(' ').toLowerCase();
      section.hidden = !names.includes(text) || !!harness.value && config.harness !== harness.value || !hits.some(Boolean);
      const taskFilter = ['mixed','pass','fail','critical','error','unsubmitted'].includes(focus.value);
      buttons.forEach((btn,j) => btn.classList.toggle('match',taskFilter && hits[j]));
      if (!section.hidden) shown++;
    });
    $('shown').textContent = shown+' of '+rows.length+' configurations';
    $('empty').hidden = shown > 0;
    $('reset').hidden = !text && !harness.value && focus.value === 'all';
  }
  function reset() {
    search.value = harness.value = '';
    focus.value = 'all';
    filterRows();
  }
  function inspect(row,j) {
    reset();
    const view = views[rows.indexOf(row)];
    show(row,j,view.buttons[j],view.panel,true);
  }
  search.oninput = harness.onchange = focus.onchange = filterRows;
  $('reset').onclick = reset;
  $('matrix').onkeydown = event => {
    if (event.key === 'Escape') dismiss(true);
  };
  $('results').hidden = false;

  // The predeclared first-run comparison always uses the original admission rule.
  const primary = (data.primary || ['mai','mai-fast']).map(id => original.find(row => row.config.id === id));
  if (primary.every(Boolean)) {
    const stats = headToHead(...primary)[0];
    const total = stats.paired;
    const both = stats.a - stats.aOnly;
    const neither = total - both - stats.aOnly - stats.bOnly;
    primary.forEach((row,i) => {
      const side = i ? 'b' : 'a';
      const box = el('div','lane '+side);
      const title = el('div','title',row.config.name);
      const session = row.sessions[0];
      title.append(el('span','meta',sessionLabels[session.status]));
      if (session.status === 'disqualified' && session.reason) title.append(el('span','meta reason',session.reason));
      const score = el('div','pair-score',total ? stats[side]+'/'+total : '—');
      box.append(el('span','letter',side.toUpperCase()),title,score);
      $('pair').append(box);
    });
    $('paired').append(el('strong',null,total+'/'+tasks.length+' eligible pairs'));
    if (total) {
      const counts = [['both','Both passed',both],['a','A only',stats.aOnly],
        ['b','B only',stats.bOnly],['neither','Both failed',neither]];
      for (const [cls,label,count] of counts) {
        const tag = el('span','tag '+cls);
        tag.append(el('i'),label,el('b',null,count));
        $('paired').append(tag);
      }
    }
    $('pair-note').textContent = total ? 'Each score counts passes on tasks eligible for both configurations.'
      : 'Both first runs need eligible results for a comparison. Later runs cannot replace them.';
    tasks.forEach((task,j) => {
      const tr = el('tr');
      const heading = el('th',null,task.id+' · '+task.title);
      heading.scope = 'row';
      tr.append(heading);
      for (const row of primary) {
        const value = row.cells[j][0];
        const td = el('td');
        const button = el('button',null,labels[value.kind][1]+(value.diagnostic ? ' · Diagnostic' : ''));
        button.onclick = () => inspect(byId(row.config.id),j);
        td.append(button);
        tr.append(td);
      }
      $('first-tasks').append(tr);
    });
    $('primary').hidden = false;
  }

  const choices = [$('config-a'),$('config-b')];
  function compare() {
    const selected = choices.map(select => byId(select.value));
    choices.forEach((select,i) => {
      const {config} = selected[i];
      for (const option of select.options) option.disabled = option.value === choices[1-i].value;
      $(i ? 'name-b' : 'name-a').replaceChildren(config.name,el('span','meta',config.harness));
    });
    const sameName = selected[0].config.name === selected[1].config.name;
    $('pair-label').textContent = selected.map(({config}) =>
      config.name+(sameName ? ' · '+config.harness : '')).join(' / ');
    $('pairlink').href = hash({a:choices[0].value,b:choices[1].value});
    const rounds = headToHead(...selected);
    $('rounds-body').replaceChildren(...rounds.map((counts,i) => {
      const tr = el('tr');
      const heading = el('th',null,'R'+(i+1));
      heading.scope = 'row';
      tr.append(heading,el('td',null,counts.paired+'/'+tasks.length));
      for (const key of ['a','b','aOnly','bOnly']) {
        tr.append(el('td',key[0],counts.paired ? counts[key] : '—'));
      }
      const exclusions = [];
      if (counts.disqualified.length) exclusions.push(counts.disqualified.join(' + ')+' disqualified');
      if (counts.flags.length) exclusions.push(counts.flags.join(' + ')+' flagged');
      const basis = exclusions.join(' · ') || (counts.paired ? 'Eligible' : 'No pairs');
      tr.append(el('td',exclusions.length ? 'flags' : '',basis));
      return tr;
    }));
    $('duel').replaceChildren(...tasks.map((task,j) => {
      const race = el('div','race');
      race.append(el('span',null,task.id+' · '+task.title),
        runsButton(selected[0],j,'a'),runsButton(selected[1],j,'b'));
      return race;
    }));
  }
  function selectPair(pair) {
    choices.forEach((select,i) => { select.value = pair[i].config.id; });
  }
  function updatePair() {
    compare();
    setHash($('pairlink').hash);
  }
  if (rows.length >= 2) {
    for (const select of choices) {
      for (const {config,sessions} of rows) {
        const note = sessions.every(s => s.status === 'missing') ? ' · No reports' : '';
        select.add(new Option(config.name+' · '+config.harness+note,config.id));
      }
      select.onchange = updatePair;
    }
    $('swap-pair').onclick = () => {
      const [a,b] = choices.map(select => select.value);
      choices[0].value = b;
      choices[1].value = a;
      updatePair();
    };
    selectPair(primary.every(Boolean) ? primary : rows.slice(0,2));
    $('explore').hidden = false;
  }

  function render() {
    $('planned').setAttribute('aria-pressed',String(planned));
    $('untimed').setAttribute('aria-pressed',String(!planned));
    renderCoverage();
    $('matrix').replaceChildren(header);
    views = rows.map(renderRow);
    filterRows();
    if (rows.length >= 2) compare();
  }

  function switchView(usePlan,fromLink = false) {
    if (planned === usePlan) return;
    const previous = active;
    active = null;
    planned = usePlan;
    rows = planned ? original : amended;
    render();
    if (fromLink) return;
    if (previous) {
      const {id,j} = previous;
      const row = byId(id);
      const view = views[rows.indexOf(row)];
      if (!view.section.hidden) {
        openPanel(row,j,view.buttons[j],view.panel);
        return;
      }
    }
    setHash($('explore').open ? $('pairlink').hash : '');
  }

  $('planned').onclick = () => switchView(true);
  $('untimed').onclick = () => switchView(false);
  $('planned').parentElement.hidden = false;
  render();

  function navigate() {
    const route = params();
    if (route.has('view') || route.has('config') || route.has('a') || !location.hash) {
      switchView(route.get('view') === 'planned',true);
    }
    const row = byId(route.get('config'));
    const j = tasks.findIndex(t => t.id === route.get('task'));
    if (row && j >= 0) {
      inspect(row,j);
      return;
    }
    const pair = ['a','b'].map(key => byId(route.get(key)));
    if (pair.every(Boolean) && pair[0] !== pair[1]) {
      selectPair(pair);
      compare();
      $('explore').open = true;
      $('explore').scrollIntoView();
    }
  }
  window.addEventListener('hashchange', navigate);
  navigate();
}

if (typeof module !== 'undefined') module.exports = {outcome, matrix, matches, headToHead};
else if (window.HARD) app(window.HARD);
