/* Trophic — live UI. Vanilla JS, no build step. */

const ROLE_ORDER = ['producer', 'detritus', 'primary', 'secondary', 'predator', 'apex'];
const ROLE_LABEL = {
  producer: 'Producers', detritus: 'Detritus', primary: 'Primary consumers',
  secondary: 'Secondary consumers', predator: 'Predators', apex: 'Apex',
};
const ROLE_SINGLE = {
  producer: 'Producer', detritus: 'Detritus', primary: 'Primary consumer',
  secondary: 'Secondary consumer', predator: 'Predator', apex: 'Apex',
};
const ROLE_COLOR = {
  producer: '#34d399', detritus: '#b3a86b', primary: '#38bdf8',
  secondary: '#22d3ee', predator: '#fbbf24', apex: '#fb7185',
};
const ROLE_RGB = {
  producer: '52,211,153', detritus: '179,168,107', primary: '56,189,248',
  secondary: '34,211,238', predator: '251,191,36', apex: '251,113,133',
};
const STAGE_COLORS = ['#f59e0b', '#f97316', '#ef4444', '#dc2626', '#b91c1c', '#7f1d1d'];

const state = {
  species: [], edges: [], speciesById: new Map(), nodeEls: new Map(), edgeEls: [],
  rank: [], rankById: new Map(), selected: null, stages: [], extinct: new Map(),
  mode: 'energy', thr: 0.7, engine: 'relate', cypher: [], runToken: 0,
};

const $ = (id) => document.getElementById(id);
const el = (tag, attrs = {}) => {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  return e;
};
const esc = (s) => String(s).replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const stageColor = (n) => STAGE_COLORS[Math.min(n - 1, STAGE_COLORS.length - 1)];

async function getJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}
async function postJSON(url, body) {
  const r = await fetch(url, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

/* ── graph ─────────────────────────────────────────────────── */
function renderGraph(graph) {
  const svg = $('graph');
  svg.setAttribute('viewBox', `0 0 ${graph.width} ${graph.height}`);
  svg.innerHTML = '';
  state.species = graph.species;
  state.edges = graph.edges;
  state.speciesById = new Map(graph.species.map((s) => [s.id, s]));

  const gEdges = el('g');
  const gNodes = el('g');
  const ef = document.createDocumentFragment();
  state.edgeEls = [];

  for (const [a, b] of graph.edges) {
    const pa = state.speciesById.get(a), pb = state.speciesById.get(b);
    if (!pa || !pb) continue;
    const line = el('line', { x1: pa.x, y1: pa.y, x2: pb.x, y2: pb.y, class: 'edge' });
    line.setAttribute('stroke', 'rgba(148,163,184,.07)');
    ef.appendChild(line);
    state.edgeEls.push({ el: line, a, b });
  }
  gEdges.appendChild(ef);

  const nf = document.createDocumentFragment();
  state.nodeEls = new Map();
  for (const s of graph.species) {
    const g = el('g', { class: 'node' + (s.label ? ' labeled' : '') });
    const halo = el('circle', { class: 'halo', cx: s.x, cy: s.y, r: s.r + 6 });
    const core = el('circle', { class: 'core', cx: s.x, cy: s.y, r: s.r });
    core.style.fill = ROLE_COLOR[s.role] || '#8b98a9';
    const left = s.x > 842;
    const label = el('text', {
      class: 'label', x: left ? s.x - s.r - 4 : s.x + s.r + 4, y: s.y + 0.5,
      'text-anchor': left ? 'end' : 'start', 'dominant-baseline': 'central',
    });
    label.textContent = s.name;
    const bx = s.x + s.r * 0.72, by = s.y - s.r * 0.72;
    const badge = el('circle', { class: 'badge', cx: bx, cy: by, r: 6.5 });
    const badgeText = el('text', { class: 'badge-txt', x: bx, y: by + 0.5 });

    g.append(halo, core, label, badge, badgeText);
    g.addEventListener('click', () => selectSpecies(s.id, true));
    g.addEventListener('mousemove', (e) => showTooltip(s, e));
    g.addEventListener('mouseleave', hideTooltip);
    nf.appendChild(g);
    state.nodeEls.set(s.id, { g, halo, core, label, badge, badgeText });
  }
  gNodes.appendChild(nf);
  svg.append(gEdges, gNodes);
}

function showBadge(ref, text, color) {
  ref.badge.style.display = '';
  ref.badge.style.fill = color;
  ref.badgeText.style.display = '';
  ref.badgeText.textContent = text;
}
function hideBadge(ref) {
  ref.badge.style.display = 'none';
  ref.badgeText.style.display = 'none';
}

function paint() {
  const ext = state.extinct;
  for (const [id, ref] of state.nodeEls) {
    const st = ext.get(id);
    ref.g.classList.toggle('extinct', !!st);
    ref.g.classList.toggle('selected', id === state.selected);
    if (id === state.selected) showBadge(ref, '×', '#fb7185');
    else if (st) showBadge(ref, String(st), stageColor(st));
    else hideBadge(ref);
  }
  for (const e of state.edgeEls) {
    const cut = e.a === state.selected || e.b === state.selected;
    const dead = !cut && (ext.has(e.a) || ext.has(e.b));
    e.el.classList.toggle('cut', cut);
    e.el.classList.toggle('dead', dead);
  }
}

/* ── left list ─────────────────────────────────────────────── */
function renderList(filter = '') {
  if (!state.species.length) return;
  const q = filter.trim().toLowerCase();
  let html = '';
  for (const role of ROLE_ORDER) {
    const rows = state.species.filter(
      (s) => s.role === role && (!q || s.name.toLowerCase().includes(q)));
    if (!rows.length) continue;
    rows.sort((a, b) => (state.rankById.get(b.id) || 0) - (state.rankById.get(a.id) || 0)
      || a.name.localeCompare(b.name));
    html += `<div class="grp-title">${ROLE_LABEL[role]}<span>${rows.length}</span></div>`;
    for (const s of rows) {
      const c = state.rankById.get(s.id) || 0;
      html += `<button class="sp-row ${s.id === state.selected ? 'on' : ''}" data-id="${s.id}">
        <i class="dot" style="background:${ROLE_COLOR[s.role]};color:${ROLE_COLOR[s.role]}"></i>
        <span class="sp-name">${esc(s.name)}</span>
        <span class="sp-collapse ${c ? 'hot' : ''}">${c || ''}</span>
      </button>`;
    }
  }
  $('speciesList').innerHTML = html
    || `<div class="empty">No species match “${esc(filter)}”.</div>`;
}

/* ── ranking ───────────────────────────────────────────────── */
async function loadRank() {
  const res = await getJSON(`/api/keystones?mode=${state.mode}&threshold=${state.thr}&top=200`);
  state.rank = res.ranking;
  state.rankById = new Map(res.ranking.map((r) => [r.id, r.collapse]));
  renderKeystones(res.ranking.slice(0, 4));
}

function renderKeystones(rows) {
  const max = Math.max(1, rows[0] ? rows[0].collapse : 1);
  $('keystoneList').innerHTML = rows.map((r, i) => `
    <div class="mini-row" data-id="${r.id}" style="cursor:pointer">
      <span class="mini-v">${i + 1}</span>
      <span class="mini-name">${esc(r.name)}</span>
      <span class="mini-track"><i style="width:${Math.max(2, (r.collapse / max) * 100)}%"></i></span>
      <span class="mini-v">${r.collapse}</span>
    </div>`).join('');
}

/* ── selection + cascade ───────────────────────────────────── */
async function selectSpecies(id, animate) {
  const s = state.speciesById.get(id);
  if (!s) return;
  state.selected = id;
  state.runToken++;
  const token = state.runToken;
  state.extinct = new Map();
  paint();
  renderList($('search').value);

  $('stageTitle').textContent = `Removing ${s.name}`;
  $('stageSub').textContent = 'Running the cascade…';
  $('pillStage').textContent = '…';

  try {
    const res = await postJSON('/api/cascade',
      { removed: id, mode: state.mode, threshold: state.thr });
    if (token !== state.runToken) return;
    state.stages = res.stages;
    state.cypher = res.cypher || [];
    state.engine = res.engine;
    updateCascade(res);
    if (animate) animateStages(res.stages, token);
    else { state.extinct = stagesToMap(res.stages); paint(); }

    postJSON('/api/inverse', { removed: id, mode: state.mode, threshold: state.thr })
      .then((inv) => { if (token === state.runToken) updateInverse(inv); })
      .catch(() => {});
    scheduleUncertainty(token);
  } catch (err) {
    $('stageSub').textContent = 'Error: ' + err.message;
  }
}

function stagesToMap(stages) {
  const m = new Map();
  stages.forEach((st, i) => st.ids.forEach((id) => { if (!m.has(id)) m.set(id, i + 1); }));
  return m;
}

function animateStages(stages, token) {
  const m = new Map();
  let i = 0;
  const tick = () => {
    if (token !== state.runToken) return;
    if (i >= stages.length) return;
    stages[i].ids.forEach((id) => m.set(id, i + 1));
    state.extinct = m;
    paint();
    i++;
    setTimeout(tick, 380);
  };
  setTimeout(tick, 120);
}

function updateCascade(res) {
  $('lostCount').textContent = res.collapse;
  $('stageCount').textContent = res.stageCount
    ? `across ${res.stageCount} stage${res.stageCount === 1 ? '' : 's'}`
    : 'no secondary loss';
  $('pillStage').textContent = res.stageCount
    ? `${res.stageCount} stage${res.stageCount === 1 ? '' : 's'}` : 'no cascade';

  const max = Math.max(1, ...res.stages.map((s) => s.count));
  $('stages').innerHTML = res.stages.length
    ? res.stages.map((s, i) => `
        <div class="stage-row">
          <span class="stage-k" style="color:${stageColor(i + 1)}">${i + 1}</span>
          <div class="track"><i style="width:${Math.max(6, (s.count / max) * 100)}%;background:${stageColor(i + 1)}"></i></div>
          <span class="stage-v">${s.count}</span>
        </div>`).join('')
    : `<div class="empty">Nothing else starves at this tolerance — not a keystone.</div>`;

  $('engineBadge').textContent = res.engine === 'relate' ? 'via Relate · Cypher' : 'via Python engine';
  const name = state.speciesById.get(res.removed) ? state.speciesById.get(res.removed).name : 'this species';
  $('stageSub').textContent = res.collapse
    ? `${res.collapse} of ${state.species.length} species collapse as a consequence.`
    : `No cascade — ${name} is not a keystone at this tolerance.`;

  const cypher = res.cypher || [];
  $('cypherPre').textContent = cypher.join('\n\n');
  $('cypherDrawer').hidden = true;
  $('cypherLink').style.display = cypher.length ? '' : 'none';
}

/* ── inverse ───────────────────────────────────────────────── */
function updateInverse(inv) {
  const protList = $('protectList');
  if (!inv.baseline) {
    protList.innerHTML = '<div class="empty">Nothing collapses — no protection needed.</div>';
    $('restoreSummary').textContent = '';
    $('restoreChips').innerHTML = '';
    return;
  }
  const prot = inv.protectors.slice(0, 3);
  const maxP = Math.max(1, ...prot.map((p) => p.saved));
  protList.innerHTML = prot.length ? prot.map((p) => `
    <div class="mini-row">
      <span class="mini-name">${esc(p.name)}</span>
      <span class="mini-track"><i style="width:${Math.max(4, (p.saved / maxP) * 100)}%"></i></span>
      <span class="mini-v">+${p.saved}</span>
    </div>`).join('') : '<div class="empty">No single protection helps.</div>';

  const r = inv.restoration;
  const total = r.set.length;
  $('restoreSummary').innerHTML = total
    ? `Restore <b>${total}</b> species → <b>${r.remaining}</b> still lost <span style="color:var(--dim)">(from ${inv.baseline})</span>.`
    : 'No restoration set helps.';
  $('restoreChips').innerHTML = r.set
    .map((p) => `<span class="chip-s">${esc(p.name)}</span>`).join('');
}

/* ── uncertainty ───────────────────────────────────────────── */
let uncTimer = null;
function scheduleUncertainty(token) {
  clearTimeout(uncTimer);
  uncTimer = setTimeout(() => {
    if (token === state.runToken) runUncertainty(300, true);
  }, 380);
}

async function runUncertainty(samples, silent = false) {
  if (state.selected == null) return;
  const token = state.runToken;
  const btn = $('uncertaintyBtn');
  btn.disabled = true;
  btn.textContent = silent ? btn.textContent : 'Sampling…';
  $('uncNote').innerHTML = '<span class="spinner"></span> sampling plausible webs…';
  try {
    const u = await postJSON('/api/uncertainty',
      { removed: state.selected, mode: state.mode, threshold: state.thr, samples });
    if (token !== state.runToken) return;
    updateUncertainty(u);
    btn.textContent = `Run ${samples} webs`;
  } catch (err) {
    $('uncNote').textContent = 'Error: ' + err.message;
    btn.textContent = 'Retry';
  } finally {
    btn.disabled = false;
  }
}

function updateUncertainty(u) {
  const d = u.dist;
  $('uncDist').innerHTML = [['min', d.min], ['p50', d.p50], ['p95', d.p95], ['max', d.max]]
    .map(([k, v]) => `<div><b>${v}</b><span>${k}</span></div>`).join('');

  const maxw = Math.max(1, ...u.histogram.map((h) => h.webs));
  $('uncHist').innerHTML = u.histogram.map((h) =>
    `<i style="height:${Math.max(2, (h.webs / maxw) * 100)}%" title="${h.count} lost · ${h.webs} webs"></i>`).join('');

  $('uncNote').innerHTML = `<b>${u.certain.length}</b> die in every plausible web · `
    + `<b>${u.uncertain.length}</b> depend on which links are real.`;

  const rows = [...u.uncertain]
    .sort((a, b) => Math.abs(a.prob - 0.5) - Math.abs(b.prob - 0.5))
    .slice(0, 3);
  $('uncList').innerHTML = rows.length ? rows.map((f) => `
    <div class="mini-row">
      <span class="mini-name">${esc(f.name)}</span>
      <span class="mini-track"><i style="width:${Math.max(2, f.prob * 100)}%"></i></span>
      <span class="mini-v">${Math.round(f.prob * 100)}%</span>
    </div>`).join('') : '<div class="empty">All outcomes are certain.</div>';
}

/* ── tooltip ───────────────────────────────────────────────── */
function showTooltip(s, e) {
  const tip = $('tooltip');
  tip.querySelector('.tt-name').textContent = s.name;
  const c = state.rankById.get(s.id) || 0;
  const group = s.group ? `<br>${esc(s.group)}` : '';
  tip.querySelector('.tt-meta').innerHTML =
    `<span class="tt-role"><i style="background:${ROLE_COLOR[s.role]}"></i>${ROLE_SINGLE[s.role]}</span>`
    + ` · trophic ${s.level}<br>${s.indeg} prey · ${s.outdeg} predators${group}`
    + (c ? `<br><b style="color:#fbbf24">${c}</b> lost if removed` : '');
  tip.style.opacity = 1;
  const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
  let x = e.clientX + pad, y = e.clientY + pad;
  if (x + w > innerWidth - 8) x = e.clientX - w - pad;
  if (y + h > innerHeight - 8) y = e.clientY - h - pad;
  tip.style.left = x + 'px';
  tip.style.top = y + 'px';
}
function hideTooltip() { $('tooltip').style.opacity = 0; }

/* ── events ────────────────────────────────────────────────── */
$('speciesList').addEventListener('click', (e) => {
  const b = e.target.closest('.sp-row');
  if (b) selectSpecies(+b.dataset.id, true);
});
$('keystoneList').addEventListener('click', (e) => {
  const b = e.target.closest('.mini-row');
  if (b) selectSpecies(+b.dataset.id, true);
});
$('search').addEventListener('input', (e) => renderList(e.target.value));

document.querySelectorAll('#mode button').forEach((btn) => {
  btn.addEventListener('click', async () => {
    document.querySelectorAll('#mode button').forEach((b) => b.classList.toggle('active', b === btn));
    state.mode = btn.dataset.mode;
    $('sliderWrap').classList.toggle('off', state.mode === 'obligate');
    $('threshold').disabled = state.mode === 'obligate';
    $('pillMode').textContent = state.mode === 'obligate' ? 'Obligate-loss' : 'Energy-budget';
    await loadRank();
    if (state.selected != null) selectSpecies(state.selected, true);
  });
});

let thrTimer = null;
$('threshold').addEventListener('input', () => {
  const v = +$('threshold').value;
  state.thr = v / 100;
  $('thval').textContent = v + '%';
  clearTimeout(thrTimer);
  thrTimer = setTimeout(async () => {
    if (state.mode !== 'energy') return;
    await loadRank();
    if (state.selected != null) selectSpecies(state.selected, false);
  }, 300);
});

$('run').addEventListener('click', () => {
  if (state.selected != null) selectSpecies(state.selected, true);
});
$('uncertaintyBtn').addEventListener('click', () => runUncertainty(400));
$('cypherLink').addEventListener('click', () => {
  const d = $('cypherDrawer');
  d.hidden = !d.hidden;
});

/* ── boot ──────────────────────────────────────────────────── */
async function boot() {
  try {
    const graph = await getJSON('/api/graph');
    renderGraph(graph);
    $('taxaCount').textContent = `${graph.species.length} species`;
    $('storeInfo').textContent = `${graph.species.length} species · ${graph.edges.length.toLocaleString()} EAT links`;
    await loadRank();
    renderList('');
    if (state.rank[0]) selectSpecies(state.rank[0].id, true);
  } catch (err) {
    $('stageTitle').textContent = 'Could not load the web';
    $('stageSub').textContent = String(err);
  }
}
boot();
