'use strict';

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

// Everything that reaches innerHTML goes through this. Captions and titles
// come from a model and from GHL, so they are never trusted as markup.
function esc(value) {
  if (value === null || value === undefined) return '';
  return String(value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function toast(message, bad) {
  const el = document.createElement('div');
  el.className = 'toast' + (bad ? ' bad' : '');
  el.textContent = message;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), bad ? 8000 : 4000);
}

async function api(path, options = {}) {
  const opts = Object.assign({ headers: {} }, options);
  if (opts.json !== undefined) {
    opts.method = opts.method || 'POST';
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(opts.json);
    delete opts.json;
  }
  const resp = await fetch(path, opts);
  let data;
  try { data = await resp.json(); } catch (err) { data = { ok: false, error: 'bad response' }; }
  if (!resp.ok || data.ok === false) throw new Error(data.error || ('HTTP ' + resp.status));
  return data;
}

function busy(button, on) {
  if (!button) return;
  button.disabled = !!on;
  if (on) {
    button.dataset.label = button.textContent;
    button.innerHTML = '<span class="spin"></span>';
  } else if (button.dataset.label) {
    button.textContent = button.dataset.label;
  }
}

const PLAT_CLASS = { youtube: 'yt', tiktok: 'tt', instagram: 'ig', facebook: 'fb', linkedin: 'li' };
const PLAT_SHORT = { youtube: 'YT', tiktok: 'TikTok', instagram: 'IG', facebook: 'FB', linkedin: 'LI' };

function platPills(list) {
  return (list || []).map(p =>
    `<span class="plat ${PLAT_CLASS[p] || ''}">${esc(PLAT_SHORT[p] || p)}</span>`).join('');
}

function secs(value) {
  if (value === null || value === undefined) return '—';
  const n = Math.max(0, Math.round(Number(value)));
  return `${Math.floor(n / 60)}:${String(n % 60).padStart(2, '0')}`;
}

function localToIso(value) {
  if (!value) return null;
  const d = new Date(value);
  if (isNaN(d.getTime())) return null;
  return d.toISOString().replace(/\.\d{3}Z$/, 'Z');
}

function isoToLocal(value) {
  if (!value) return '';
  const d = new Date(value);
  if (isNaN(d.getTime())) return '';
  const pad = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/* ------------------------------------------------------------------ */
/* state + navigation                                                  */
/* ------------------------------------------------------------------ */

const state = { config: null, assets: [], openAsset: null };

const LOADERS = {
  library: loadAssets,
  suggestions: loadSuggestions,
  drafts: loadDrafts,
  calendar: loadCalendar,
  trends: loadTrends,
  ideas: loadIdeas,
  plan: loadPlan,
  settings: renderSettings,
};

function show(name) {
  $$('#nav button').forEach(b => b.classList.toggle('on', b.dataset.screen === name));
  $$('.screen').forEach(s => s.classList.toggle('on', s.id === 'screen-' + name));
  location.hash = name;
  if (LOADERS[name]) LOADERS[name]();
}

$('#nav').addEventListener('click', ev => {
  const btn = ev.target.closest('button[data-screen]');
  if (btn) show(btn.dataset.screen);
});

/* ------------------------------------------------------------------ */
/* config                                                              */
/* ------------------------------------------------------------------ */

async function loadConfig() {
  state.config = await api('/api/config');
  const k = state.config.keys;
  const row = [
    ['Submagic', k.submagic], ['Claude', k.anthropic], ['GHL', k.ghl],
    ['YouTube', k.youtube], ['Descript', k.descript],
  ];
  $('#keys').innerHTML = row.map(([label, on]) =>
    `<span class="key"><span class="dot${on ? ' on' : ''}"></span>${esc(label)}</span>`).join('');
  return state.config;
}

/* ------------------------------------------------------------------ */
/* library                                                            */
/* ------------------------------------------------------------------ */

async function loadAssets() {
  const data = await api('/api/assets');
  state.assets = data.assets;
  const box = $('#asset-list');
  if (!data.assets.length) {
    box.innerHTML = '<div class="empty">Nothing in the library yet. Upload a video above.</div>';
    return;
  }
  box.innerHTML = data.assets.map(a => {
    const ready = a.submagic_status === 'completed';
    return `<div class="card">
      <div class="row between">
        <div>
          <h3 style="margin-bottom:2px">${esc(a.title)}</h3>
          <div class="small muted">
            ${esc(a.source)} · ${a.duration_s ? esc(secs(a.duration_s)) : '—'} ·
            <span class="pill ${ready ? 'good' : 'warn'}">${esc(a.submagic_status || 'queued')}</span>
            · ${a.clips || 0} clips · ${a.pending || 0} waiting · ${a.posts || 0} posts
          </div>
        </div>
        <div class="row">
          <button class="btn ghost small" data-sync="${a.id}">Check Submagic</button>
          <button class="btn small" data-analyse="${a.id}" ${ready ? '' : 'disabled'}>Analyse</button>
          <button class="btn ghost small" data-open="${a.id}">Clips</button>
          <button class="btn danger small" data-del-asset="${a.id}">Delete</button>
        </div>
      </div>
      <div id="asset-body-${a.id}"></div>
    </div>`;
  }).join('');
}

$('#asset-list').addEventListener('click', async ev => {
  const btn = ev.target.closest('button');
  if (!btn) return;
  const { sync, analyse, open } = btn.dataset;
  const del = btn.dataset.delAsset;
  try {
    if (sync) {
      busy(btn, true);
      await api(`/api/assets/${sync}/sync`, { json: {} });
      toast('Pulled the latest from Submagic');
      await loadAssets();
    } else if (analyse) {
      busy(btn, true);
      const r = await api(`/api/assets/${analyse}/analyse`, { json: {} });
      toast(`${r.suggestions.length} suggestions ready`);
      show('suggestions');
    } else if (open) {
      await openAssetClips(open);
    } else if (del) {
      if (!confirm('Delete this video and everything built from it?')) return;
      await api(`/api/assets/${del}`, { method: 'DELETE' });
      await loadAssets();
    }
  } catch (err) {
    busy(btn, false);
    toast(err.message, true);
  }
});

async function openAssetClips(id) {
  const data = await api(`/api/assets/${id}`);
  const a = data.asset;
  const box = $(`#asset-body-${id}`);
  if (!box) return;
  const clips = a.clips.map(c => {
    const score = Number(c.score || 0);
    const cls = score >= 75 ? 'hi' : score >= 55 ? 'mid' : '';
    return `<tr>
      <td><span class="score ${cls}">${c.score === null ? '—' : esc(c.score)}</span></td>
      <td><b>${esc(c.title || 'untitled')}</b><div class="small muted">${esc((c.analysis || '').slice(0, 220))}</div></td>
      <td class="mono">${esc(secs(c.start_s))}–${esc(secs(c.end_s))}</td>
      <td>${c.preview_url ? `<a href="${esc(c.preview_url)}" target="_blank" rel="noopener">preview</a>` : ''}</td>
    </tr>`;
  }).join('');
  box.innerHTML = `<div style="margin-top:14px">
    ${a.clips.length ? `<table><thead><tr><th>Score</th><th>Clip</th><th>Window</th><th></th></tr></thead><tbody>${clips}</tbody></table>`
      : '<div class="empty">Submagic has not returned clip candidates yet.</div>'}
    ${a.transcript ? `<details style="margin-top:12px"><summary>Transcript</summary><pre class="mono" style="white-space:pre-wrap;color:var(--muted)">${esc(a.transcript)}</pre></details>` : ''}
  </div>`;
}

$('#up-go').addEventListener('click', async ev => {
  const file = $('#up-file').files[0];
  if (!file) { toast('Pick a file first', true); return; }
  const form = new FormData();
  form.append('file', file);
  form.append('title', $('#up-title').value || file.name);
  if ($('#up-note').value) form.append('note', $('#up-note').value);
  busy(ev.target, true);
  try {
    await api('/api/assets', { method: 'POST', body: form });
    toast('Uploaded. Submagic is transcribing it now.');
    $('#up-file').value = '';
    await loadAssets();
  } catch (err) { toast(err.message, true); }
  busy(ev.target, false);
});

$('#up-url-go').addEventListener('click', async ev => {
  const url = $('#up-url').value.trim();
  if (!url) { toast('Paste a video URL first', true); return; }
  busy(ev.target, true);
  try {
    await api('/api/assets', { json: { video_url: url, title: $('#up-title').value || 'Untitled', note: $('#up-note').value } });
    toast('Queued in Submagic');
    $('#up-url').value = '';
    await loadAssets();
  } catch (err) { toast(err.message, true); }
  busy(ev.target, false);
});

/* ------------------------------------------------------------------ */
/* suggestions                                                        */
/* ------------------------------------------------------------------ */

const EDIT_LABEL = {
  hookTitle: 'On-screen hook',
  magicZooms: 'Punch-in zooms',
  magicBrolls: 'Auto B-roll',
  magicBrollsPercentage: 'B-roll density',
  removeSilencePace: 'Cut dead air',
  removeBadTakes: 'Drop bad takes',
  cleanAudio: 'Clean the audio',
  eyeContact: 'Fix eye contact',
  hook_rewrite: 'Rewritten opening line',
};

function editChips(edits) {
  const out = [];
  Object.keys(EDIT_LABEL).forEach(key => {
    const value = edits[key];
    if (value === undefined || value === null || value === false) return;
    const shown = value === true ? 'on' : String(value);
    out.push(`<span class="edit-chip"><b>${esc(EDIT_LABEL[key])}</b> ${esc(shown)}</span>`);
  });
  (edits.broll || []).forEach(b => {
    out.push(`<span class="edit-chip"><b>B-roll ${esc(secs(b.start))}</b> ${esc(b.prompt)}</span>`);
  });
  return out.join('');
}

async function loadSuggestions() {
  const status = $('#sugg-filter').value;
  const data = await api('/api/suggestions?status=' + encodeURIComponent(status));
  const box = $('#sugg-list');
  if (!data.suggestions.length) {
    box.innerHTML = '<div class="empty">Nothing here. Analyse a video in the Library.</div>';
    return;
  }
  box.innerHTML = data.suggestions.map(s => {
    const e = s.edits || {};
    const pending = s.status === 'pending';
    return `<div class="card">
      <div class="row between">
        <div style="flex:1;min-width:280px">
          <h3 style="margin-bottom:3px">${esc(s.headline)}</h3>
          <div class="small muted">${esc(s.asset_title)} · ${esc(secs(e.start))}–${esc(secs(e.end))}
            · ${esc(s.credit_cost)} Submagic credits
            ${pending ? '' : `· <span class="pill ${s.status === 'applied' ? 'good' : s.status === 'failed' ? 'bad' : ''}">${esc(s.status)}</span>`}
          </div>
        </div>
        <div class="platforms">${platPills(s.platforms)}</div>
      </div>
      <p class="small" style="margin:9px 0">${esc(s.rationale)}</p>
      ${e.hook_rewrite ? `<p class="small" style="margin:0 0 8px"><span class="muted">Open with:</span> “${esc(e.hook_rewrite)}”</p>` : ''}
      <div class="edits">${editChips(e)}</div>
      ${s.error ? `<p class="small" style="color:var(--bad)">${esc(s.error)}</p>` : ''}
      ${pending ? `<div class="row">
        <button class="btn small" data-approve="${s.id}">Approve and apply</button>
        <button class="btn ghost small" data-skip="${s.id}">Skip</button>
        <button class="btn ghost small" data-tweak="${s.id}">Edit the edits</button>
      </div>` : (s.render_id ? `<div class="row">
        <button class="btn small" data-drafts="${s.render_id}">Write the posts</button>
        <span class="small muted">render #${esc(s.render_id)}</span>
      </div>` : '')}
      <div id="tweak-${s.id}"></div>
    </div>`;
  }).join('');
}

$('#sugg-list').addEventListener('click', async ev => {
  const btn = ev.target.closest('button');
  if (!btn) return;
  const d = btn.dataset;
  try {
    if (d.approve) {
      busy(btn, true);
      await api(`/api/suggestions/${d.approve}/approve`, { json: {} });
      toast('Approved. Submagic is rendering it — check back in a few minutes.');
      await loadSuggestions();
    } else if (d.skip) {
      await api(`/api/suggestions/${d.skip}/skip`, { json: {} });
      await loadSuggestions();
    } else if (d.drafts) {
      busy(btn, true);
      const r = await api(`/api/renders/${d.drafts}/drafts`, { json: {} });
      toast(`${r.posts.length} drafts written`);
      show('drafts');
    } else if (d.tweak) {
      const data = await api('/api/suggestions?status=all');
      const s = data.suggestions.find(x => String(x.id) === d.tweak);
      $(`#tweak-${d.tweak}`).innerHTML = `<label class="field" style="margin-top:12px">
        <span>Edits, as JSON — change it and approve</span>
        <textarea id="tweak-box-${d.tweak}" rows="8" class="mono">${esc(JSON.stringify(s.edits, null, 2))}</textarea>
      </label>
      <button class="btn small" data-approve-tweak="${d.tweak}">Save and approve</button>`;
    } else if (d.approveTweak) {
      let edits;
      try { edits = JSON.parse($(`#tweak-box-${d.approveTweak}`).value); }
      catch (err) { toast('That is not valid JSON', true); return; }
      busy(btn, true);
      await api(`/api/suggestions/${d.approveTweak}/approve`, { json: { edits } });
      toast('Approved with your changes');
      await loadSuggestions();
    }
  } catch (err) { busy(btn, false); toast(err.message, true); }
});

$('#sugg-filter').addEventListener('change', loadSuggestions);
$('#sugg-refresh').addEventListener('click', loadSuggestions);
$('#render-sync').addEventListener('click', async ev => {
  busy(ev.target, true);
  try {
    const r = await api('/api/renders/sync', { json: {} });
    toast(`${r.completed} render(s) finished`);
    await loadSuggestions();
  } catch (err) { toast(err.message, true); }
  busy(ev.target, false);
});

/* ------------------------------------------------------------------ */
/* drafts                                                             */
/* ------------------------------------------------------------------ */

async function loadDrafts() {
  const status = $('#draft-filter').value;
  const data = await api('/api/posts' + (status ? '?status=' + encodeURIComponent(status) : ''));
  const box = $('#draft-list');
  if (!data.posts.length) {
    box.innerHTML = '<div class="empty">No posts yet. Approve a suggestion, then write the posts.</div>';
    return;
  }
  const accounts = (state.config && state.config.accounts) || [];
  box.innerHTML = data.posts.map(p => {
    const options = accounts.filter(a => a.platform === p.platform).map(a =>
      `<option value="${esc(a.id)}"${a.id === p.account_id ? ' selected' : ''}>${esc(a.name)}${a.expired ? ' (expired)' : ''}</option>`).join('');
    return `<div class="card" data-post="${p.id}">
      <div class="row between">
        <div class="row">
          <span class="plat ${PLAT_CLASS[p.platform] || ''}">${esc(PLAT_SHORT[p.platform] || p.platform)}</span>
          <span class="pill ${p.status === 'scheduled' ? 'good' : p.status === 'failed' ? 'bad' : ''}">${esc(p.status)}</span>
          <span class="small muted">${esc(p.post_type || '')}</span>
        </div>
        <div class="row">
          ${p.media_url ? `<a class="small" href="${esc(p.media_url)}" target="_blank" rel="noopener">video</a>` : '<span class="small muted">no video</span>'}
          <button class="btn danger small" data-del-post="${p.id}">Delete</button>
        </div>
      </div>
      <div class="grid2" style="margin-top:12px">
        <div>
          ${p.platform === 'youtube' ? `<label class="field"><span>Title (${esc((p.title || '').length)}/100)</span><input type="text" data-f="title" value="${esc(p.title)}"></label>` : ''}
          <label class="field"><span>Caption</span><textarea data-f="caption" rows="6">${esc(p.caption)}</textarea></label>
          <label class="field"><span>Hashtags</span><input type="text" data-f="hashtags" value="${esc(p.hashtags)}"></label>
        </div>
        <div>
          <label class="field"><span>Post from</span><select data-f="account_id">${options || '<option value="">no connected account</option>'}</select></label>
          <label class="field"><span>When (your local time)</span><input type="datetime-local" data-f="scheduled_at_local" value="${esc(isoToLocal(p.scheduled_at))}"></label>
          ${p.error ? `<p class="small" style="color:var(--bad)">${esc(p.error)}</p>` : ''}
          <div class="row">
            <button class="btn ghost small" data-save="${p.id}">Save</button>
            <button class="btn small" data-schedule="${p.id}">Schedule it</button>
            <button class="btn ghost small" data-ghldraft="${p.id}">Send as GHL draft</button>
          </div>
        </div>
      </div>
    </div>`;
  }).join('');
}

function readPost(card) {
  const out = {};
  $$('[data-f]', card).forEach(el => { out[el.dataset.f] = el.value; });
  if ('scheduled_at_local' in out) {
    out.scheduled_at = localToIso(out.scheduled_at_local);
    delete out.scheduled_at_local;
  }
  return out;
}

$('#draft-list').addEventListener('click', async ev => {
  const btn = ev.target.closest('button');
  if (!btn) return;
  const card = btn.closest('[data-post]');
  const id = card && card.dataset.post;
  const d = btn.dataset;
  try {
    if (d.save) {
      busy(btn, true);
      await api(`/api/posts/${id}`, { method: 'PUT', json: readPost(card) });
      toast('Saved');
      busy(btn, false);
    } else if (d.schedule) {
      const fields = readPost(card);
      if (!fields.scheduled_at) { toast('Pick a date and time first', true); return; }
      busy(btn, true);
      await api(`/api/posts/${id}`, { method: 'PUT', json: fields });
      await api(`/api/posts/${id}/schedule`, { json: { scheduled_at: fields.scheduled_at } });
      toast('Scheduled in GHL');
      await loadDrafts();
    } else if (d.ghldraft) {
      busy(btn, true);
      await api(`/api/posts/${id}`, { method: 'PUT', json: readPost(card) });
      await api(`/api/posts/${id}/schedule`, { json: { as_draft: true } });
      toast('Sent to GHL as a draft');
      await loadDrafts();
    } else if (d.delPost) {
      if (!confirm('Delete this post? If it is already scheduled in GHL it is removed there too.')) return;
      await api(`/api/posts/${d.delPost}`, { method: 'DELETE' });
      await loadDrafts();
    }
  } catch (err) { busy(btn, false); toast(err.message, true); }
});

$('#draft-filter').addEventListener('change', loadDrafts);
$('#draft-refresh').addEventListener('click', loadDrafts);

/* ------------------------------------------------------------------ */
/* calendar                                                           */
/* ------------------------------------------------------------------ */

async function loadCalendar() {
  const data = await api('/api/calendar?days=28');
  const byDay = {};
  data.posts.forEach(p => {
    const key = (p.scheduled_at || '').slice(0, 10);
    (byDay[key] = byDay[key] || []).push(p);
  });
  const batchDays = new Set((data.batches || []).map(b => b.film_date));

  const start = new Date();
  start.setDate(start.getDate() - start.getDay());
  const cells = [];
  for (let i = 0; i < 35; i++) {
    const day = new Date(start);
    day.setDate(start.getDate() + i);
    const key = day.toISOString().slice(0, 10);
    const events = (byDay[key] || []).map(p =>
      `<div class="ev"><span class="plat ${PLAT_CLASS[p.platform] || ''}">${esc(PLAT_SHORT[p.platform] || p.platform)}</span> ${esc((p.title || p.caption || '').slice(0, 44))}</div>`).join('');
    cells.push(`<div class="day${batchDays.has(key) ? ' batch' : ''}">
      <div class="dnum">${day.getDate()}${batchDays.has(key) ? ' · film' : ''}</div>${events}</div>`);
  }

  $('#cal-wrap').innerHTML = `
    <div class="card tight"><div class="row between">
      <div class="small muted">${data.posts.length} scheduled · ${data.unscheduled.length} drafts with no date</div>
      <div class="small muted">Green border = batch filming day</div>
    </div></div>
    <div class="cal">${cells.join('')}</div>
    ${data.unscheduled.length ? `<div class="card" style="margin-top:14px"><h3>Waiting for a date</h3>
      <table><tbody>${data.unscheduled.map(p => `<tr>
        <td><span class="plat ${PLAT_CLASS[p.platform] || ''}">${esc(PLAT_SHORT[p.platform] || p.platform)}</span></td>
        <td>${esc((p.title || p.caption || '').slice(0, 90))}</td>
      </tr>`).join('')}</tbody></table></div>` : ''}`;
}

/* ------------------------------------------------------------------ */
/* trends                                                             */
/* ------------------------------------------------------------------ */

async function loadTrends() {
  const data = await api('/api/trends');
  const groups = {};
  data.latest.forEach(t => {
    const key = `${t.source} · ${t.category} · ${t.kind}`;
    (groups[key] = groups[key] || []).push(t);
  });
  const keys = Object.keys(groups);
  $('#trend-status').textContent = data.status.youtube_configured
    ? '' : 'YOUTUBE_API_KEY is not set, so the automatic pull is off.';
  $('#trend-list').innerHTML = keys.length ? keys.map(key => `<div class="card">
    <h3>${esc(key)}</h3>
    <div class="small muted" style="margin-bottom:8px">captured ${esc(groups[key][0].captured_at)}</div>
    <table><tbody>${groups[key].map(t => `<tr>
      <td class="mono" style="width:34px">${esc(t.rank)}</td>
      <td>${t.url ? `<a href="${esc(t.url)}" target="_blank" rel="noopener">${esc(t.title)}</a>` : esc(t.title)}
        ${t.author ? `<div class="small muted">${esc(t.author)}</div>` : ''}</td>
      <td class="small muted" style="white-space:nowrap">${esc(t.metric)}</td>
    </tr>`).join('')}</tbody></table></div>`).join('')
    : '<div class="empty">No trend data captured yet.</div>';
}

$('#trend-refresh').addEventListener('click', async ev => {
  busy(ev.target, true);
  try {
    const r = await api('/api/trends/refresh', { json: {} });
    toast('Captured: ' + Object.entries(r.captured).map(([k, v]) => `${k} ${v}`).join(', '));
    await loadTrends();
  } catch (err) { toast(err.message, true); }
  busy(ev.target, false);
});

/* ------------------------------------------------------------------ */
/* film-this                                                          */
/* ------------------------------------------------------------------ */

async function loadIdeas() {
  const data = await api('/api/ideas');
  $('#idea-list').innerHTML = data.ideas.length ? data.ideas.map(i => `<div class="card">
    <div class="row between">
      <h3 style="margin-bottom:2px">${esc(i.title)}</h3>
      <div class="row"><span class="pill">${esc(i.format || '')}</span>
        <div class="platforms">${platPills(JSON.parse(i.platforms_json || '[]'))}</div></div>
    </div>
    ${i.hook ? `<p style="margin:8px 0 6px">“${esc(i.hook)}”</p>` : ''}
    <p class="small" style="white-space:pre-wrap;margin:0 0 8px">${esc(i.body)}</p>
    <p class="small muted" style="margin:0 0 10px"><b>Why now:</b> ${esc(i.why)}</p>
    <div class="row">
      <button class="btn ghost small" data-idea-status="${i.id}" data-to="filmed">Mark filmed</button>
      <button class="btn ghost small" data-idea-status="${i.id}" data-to="skipped">Skip</button>
      <span class="small muted">${esc(i.status)} · week of ${esc(i.week)}</span>
    </div>
  </div>`).join('') : '<div class="empty">No ideas yet. Write this week\u2019s list above.</div>';
}

$('#idea-list').addEventListener('click', async ev => {
  const btn = ev.target.closest('button[data-idea-status]');
  if (!btn) return;
  try {
    await api(`/api/ideas/${btn.dataset.ideaStatus}`, { method: 'PUT', json: { status: btn.dataset.to } });
    await loadIdeas();
  } catch (err) { toast(err.message, true); }
});

$('#idea-go').addEventListener('click', async ev => {
  busy(ev.target, true);
  try {
    const r = await api('/api/ideas/generate', { json: { focus: $('#idea-focus').value, count: 7 } });
    toast(`${r.ideas.length} ideas ready`);
    await loadIdeas();
  } catch (err) { toast(err.message, true); }
  busy(ev.target, false);
});

$('#idea-fill').addEventListener('click', async ev => {
  busy(ev.target, true);
  try {
    const r = await api('/api/plan/fill', { json: {} });
    toast(`${r.filled} slots filled on ${r.batch.film_date}`);
  } catch (err) { toast(err.message, true); }
  busy(ev.target, false);
});

/* ------------------------------------------------------------------ */
/* plan                                                               */
/* ------------------------------------------------------------------ */

async function loadPlan() {
  const data = await api('/api/plan?count=2');
  const mix = data.mix;
  const pct = v => Math.round(v * 100);
  const bar = `<div class="bar">
    <i style="width:${pct(mix.actual.education)}%;background:var(--accent)"></i>
    <i style="width:${pct(mix.actual.entertainment)}%;background:var(--warn)"></i>
    <i style="width:${pct(mix.actual.proof)}%;background:#6b9bff"></i>
  </div>`;

  $('#plan-wrap').innerHTML = `
    <div class="card">
      <h3>The mix, last 30 days</h3>
      ${mix.total_shorts ? bar : '<div class="small muted">Nothing filmed yet.</div>'}
      <table style="margin-top:10px"><thead><tr><th>Kind</th><th>Filmed</th><th>Actual</th><th>Target</th><th>Drift</th></tr></thead>
      <tbody>${Object.keys(mix.target).map(k => `<tr>
        <td>${esc(k)}</td><td>${esc(mix.counts[k] || 0)}</td>
        <td>${pct(mix.actual[k])}%</td><td>${pct(mix.target[k])}%</td>
        <td style="color:${mix.total_shorts && mix.drift[k] < -0.1 ? 'var(--bad)' : 'var(--muted)'}">${mix.drift[k] > 0 ? '+' : ''}${pct(mix.drift[k])}%</td>
      </tr>`).join('')}</tbody></table>
    </div>
    ${data.batches.map(b => `<div class="card">
      <div class="row between">
        <div><h3 style="margin-bottom:2px">${esc(b.label || b.film_date)}</h3>
          <div class="small muted">${esc(b.filled)} of ${esc(b.total)} slots planned</div></div>
        <span class="pill ${b.filled === b.total ? 'good' : ''}">${esc(b.status)}</span>
      </div>
      <div class="slotgrid" style="margin-top:12px">${b.slots.map(s => `
        <div class="slot${s.status === 'empty' ? '' : ' filled'}" data-slot="${s.id}">
          <div class="k">${esc(s.block)} · ${esc(s.kind.replace('_', ' '))}</div>
          <div>${esc(s.title || 'empty')}</div>
        </div>`).join('')}</div>
    </div>`).join('')}`;
}

$('#plan-wrap').addEventListener('click', async ev => {
  const slot = ev.target.closest('[data-slot]');
  if (!slot) return;
  const title = prompt('What is filling this slot?', slot.querySelector('div:last-child').textContent.trim());
  if (title === null) return;
  try {
    await api(`/api/slots/${slot.dataset.slot}`, { method: 'PUT', json: { title, status: title ? 'planned' : 'empty' } });
    await loadPlan();
  } catch (err) { toast(err.message, true); }
});

/* ------------------------------------------------------------------ */
/* settings                                                           */
/* ------------------------------------------------------------------ */

async function renderSettings() {
  const cfg = await loadConfig();
  const platforms = ['youtube', 'facebook', 'instagram', 'tiktok', 'linkedin'];
  $('#settings-wrap').innerHTML = `
    <div class="card">
      <h3>Where each platform posts from</h3>
      ${platforms.map(p => {
        const options = cfg.accounts.filter(a => a.platform === p);
        return `<label class="field"><span>${esc(p)}</span>
          <select data-acc="${esc(p)}">
            <option value="">— not set —</option>
            ${options.map(a => `<option value="${esc(a.id)}"${cfg.chosen_accounts[p] === a.id ? ' selected' : ''}>${esc(a.name)}${a.expired ? ' (expired)' : ''}</option>`).join('')}
          </select></label>`;
      }).join('')}
      <label class="field"><span>Auto-pick accounts whose name contains (comma separated)</span>
        <input type="text" id="set-hints" value="${esc(cfg.handle_hints)}"></label>
      <p class="small muted">This GHL account also holds another business's pages, so the engine matches your own handles first rather than taking whichever account comes back first.</p>
      ${cfg.accounts_error ? `<p class="small" style="color:var(--bad)">${esc(cfg.accounts_error)}</p>` : ''}
    </div>

    <div class="card">
      <h3>Filming cadence</h3>
      <div class="grid2">
        <label class="field"><span>Weeks between batch days</span><input type="number" min="1" max="8" data-plan="cadence_weeks" value="${esc(cfg.plan.cadence_weeks)}"></label>
        <label class="field"><span>Day of week (0 = Monday)</span><input type="number" min="0" max="6" data-plan="film_weekday" value="${esc(cfg.plan.film_weekday)}"></label>
        <label class="field"><span>Long form per batch</span><input type="number" min="0" max="8" data-plan="long_form" value="${esc(cfg.plan.long_form)}"></label>
        <label class="field"><span>Education shorts per batch</span><input type="number" min="0" max="40" data-plan="education" value="${esc(cfg.plan.education)}"></label>
        <label class="field"><span>Entertainment / memes per batch</span><input type="number" min="0" max="40" data-plan="entertainment" value="${esc(cfg.plan.entertainment)}"></label>
        <label class="field"><span>Proof / behind the scenes per batch</span><input type="number" min="0" max="40" data-plan="proof" value="${esc(cfg.plan.proof)}"></label>
      </div>
    </div>

    <div class="card">
      <h3>Submagic</h3>
      <label class="field"><span>Caption template name</span><input type="text" id="set-template" value="${esc(cfg.submagic_template)}"></label>
    </div>

    <div class="card">
      <h3>What we are pushing</h3>
      <label class="field"><span>This week's focus (used by the shot list)</span><input type="text" id="set-focus" value="${esc(cfg.focus)}"></label>
    </div>

    <div class="card">
      <h3>Brand brief</h3>
      <p class="small muted">Everything Claude writes comes off this. The compliance rules at the bottom are load-bearing — keep them.</p>
      <textarea id="set-brand" rows="22" class="mono">${esc(cfg.brand)}</textarea>
    </div>

    <button class="btn" id="set-save">Save settings</button>`;

  $('#set-save').addEventListener('click', async ev => {
    busy(ev.target, true);
    const accounts = {};
    $$('[data-acc]').forEach(el => { accounts[el.dataset.acc] = el.value; });
    const planCfg = {};
    $$('[data-plan]').forEach(el => { planCfg[el.dataset.plan] = el.value; });
    try {
      await api('/api/config', {
        json: {
          accounts, plan: planCfg,
          brand: $('#set-brand').value,
          submagic_template: $('#set-template').value,
          focus: $('#set-focus').value,
          handle_hints: $('#set-hints').value,
        },
      });
      toast('Saved');
      await loadConfig();
    } catch (err) { toast(err.message, true); }
    busy(ev.target, false);
  });
}

/* ------------------------------------------------------------------ */
/* boot                                                               */
/* ------------------------------------------------------------------ */

window.addEventListener('hashchange', () => {
  const name = (location.hash || '#library').slice(1);
  if (LOADERS[name]) show(name);
});

(async function boot() {
  try { await loadConfig(); } catch (err) { toast(err.message, true); }
  const start = (location.hash || '#library').slice(1);
  show(LOADERS[start] ? start : 'library');
})();
