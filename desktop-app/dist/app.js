(function() {
  'use strict';

  // Utility functions
  function lsGet(k) { try { return localStorage.getItem(k); } catch(e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch(e) {} }
  function lsNum(k) { const v = lsGet(k); if (v === null || v === '') return undefined; const n = Number(v); return isNaN(n) ? undefined : n; }

  function countdown(end) {
    if (!end) return '';
    const t = new Date(end).getTime();
    if (isNaN(t)) return '';
    const diff = t - Date.now();
    if (diff <= 0) return 'Expired';
    const h = Math.floor(diff / 3600000);
    const m = Math.floor((diff % 3600000) / 60000);
    return `Ends in ${h}h ${m}m`;
  }

  function esc(s) {
    return String(s || '').replace(/[&<>"']/g, c => ({'&': '&', '<': '<', '>': '>', '"': '"', "'": '''}[c]));
  }

  function updateViewAll(id, total) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = total > 2 ? `View all ${total} →` : 'View all →';
  }

  function skeletonCards(el, n) {
    el.innerHTML = Array.from({length: n}).map(() => '<div class="card skeleton skeleton--card"></div>').join('');
  }
  function skeletonLines(el, n) {
    el.innerHTML = Array.from({length: n}).map(() => '<div class="skeleton skeleton--line"></div>').join('');
  }
  function empty(el, msg) {
    const tag = el.tagName === 'UL' ? 'li' : 'div';
    el.innerHTML = `<${tag} class="empty">${esc(msg)}</${tag}>`;
  }

  function imgTag(src, alt) {
    if (!src) return '';
    return `<div class="thumb"><img src="${esc(src)}" alt="${esc(alt || '')}" decoding="async" loading="lazy" onerror="this.parentElement.classList.add('thumb--broken')" /></div>`;
  }

  function platformTag(platform) {
    if (!platform) return '';
    const platforms = platform.split(',').map(p => p.trim()).filter(Boolean);
    if (!platforms.length) return '';
    const icons = {
      'windows': '🪟', 'mac': '🍎', 'linux': '🐧', 'web': '🌐',
      'ps5': '🎮', 'ps4': '🎮', 'xbox': '🎮', 'switch': '🎮',
      'android': '🤖', 'ios': '📱'
    };
    return platforms.map(p => {
      const key = p.toLowerCase();
      const icon = icons[key] || '🖥️';
      return `<span class="platform-icon" title="${esc(p)}">${icon}</span>`;
    }).join('');
  }

  function showToast(message, type = 'info', duration = 4000) {
    let container = document.getElementById('toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'toast-container';
      container.className = 'toast-container';
      document.body.appendChild(container);
    }
    const toast = document.createElement('div');
    toast.className = `toast toast--${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.animation = 'slideInRight 0.3s ease reverse';
      setTimeout(() => toast.remove(), 300);
    }, duration);
  }

  function setTheme(theme) {
    document.body.setAttribute('data-theme', theme);
    lsSet('theme', theme);
    const toggle = document.getElementById('themeToggle');
    if (toggle) toggle.textContent = theme === 'dark' ? '☀️' : '🌙';
  }

  function initTheme() {
    const saved = lsGet('theme');
    const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    const theme = saved || (prefersDark ? 'dark' : 'light');
    setTheme(theme);
  }

  function getAuthHeaders() {
    const token = lsGet('access_token');
    return token ? { 'Authorization': `Bearer ${token}` } : {};
  }

  async function fetchJSON(url, options = {}) {
    const headers = { 'Content-Type': 'application/json', ...options.headers, ...getAuthHeaders() };
    const res = await fetch(url, { ...options, headers });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || res.statusText);
    }
    return res.json();
  }

  // Game rendering
  let allGames = [];
  async function loadGames() {
    const el = document.getElementById('games');
    if (!el) return;
    skeletonCards(el, 4);
    try {
      allGames = await fetchJSON('/api/games');
    } catch (e) {
      allGames = [];
      showToast('Failed to load games', 'error');
    }
    const cats = [...new Set(allGames.map(g => g.category).filter(Boolean))].sort();
    const sel = document.getElementById('catFilter');
    if (sel) {
      sel.innerHTML = '<option value="">All</option>' + cats.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
    }
    renderGames();
  }

  function renderGames() {
    const mode = document.getElementById('gameSort')?.value || 'created';
    const cat = document.getElementById('catFilter')?.value || '';
    const filtered = cat ? allGames.filter(g => g.category === cat) : allGames;
    const sorted = [...filtered].sort((a, b) => {
      if (mode === 'platform') return String(a.platform || '').localeCompare(String(b.platform || ''));
      if (mode === 'end') {
        const ta = a.end_date ? new Date(a.end_date).getTime() : Infinity;
        const tb = b.end_date ? new Date(b.end_date).getTime() : Infinity;
        return ta - tb;
      }
      if (mode === 'title') return String(a.title || '').localeCompare(String(b.title || ''));
      return new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime();
    });
    const el = document.getElementById('games');
    if (!el) return;
    el.innerHTML = '';
    if (!sorted.length) {
      empty(el, 'No free games yet');
      updateViewAll('gamesViewAll', 0);
      return;
    }
    for (const g of sorted.slice(0, 6)) { // Show 6 games on dashboard
      const card = document.createElement('article');
      card.className = 'card';
      const cd = countdown(g.end_date);
      card.innerHTML = `${imgTag(g.thumbnail, g.title)}
        <div class="card__body">
          <h3>${esc(g.title)}</h3>
          <div class="meta">${platformTag(g.platform)} ${esc(g.category || 'Game')} · ${esc(g.source || '')}</div>
          <div class="card__foot">
            ${cd ? `<span class="chip ${cd === 'Expired' ? 'chip--muted' : 'chip--warning'}">${esc(cd)}</span>` : ''}
            <a class="link" href="${esc(g.url || '#')}" target="_blank" rel="noopener">Open</a>
          </div>
        </div>`;
      el.appendChild(card);
    }
    updateViewAll('gamesViewAll', sorted.length);
  }

  // Dev feed
  async function loadDev() {
    const el = document.getElementById('dev');
    if (!el) return;
    skeletonLines(el, 5);
    let items = [];
    try { items = await fetchJSON('/api/dev'); } catch (e) { items = []; }
    el.innerHTML = '';
    if (!items.length) { empty(el, 'No news items'); updateViewAll('newsViewAll', 0); return; }
    for (const it of items.slice(0, 8)) {
      const li = document.createElement('li');
      li.className = 'feed__item';
      const source = (it.source || '').replace('_', ' ');
      li.innerHTML = `<a href="${esc(it.url || '#')}" target="_blank" rel="noopener">${esc(it.title)}</a> <span class="badge badge--source">${esc(source)}</span>`;
      el.appendChild(li);
    }
    updateViewAll('newsViewAll', items.length);
  }

  // Deals
  async function loadDeals() {
    const el = document.getElementById('deals');
    if (!el) return;
    skeletonCards(el, 4);
    let items = [];
    try { items = await fetchJSON('/api/deals'); } catch (e) { items = []; }
    el.innerHTML = '';
    if (!items.length) { empty(el, 'No deals available'); updateViewAll('dealsViewAll', 0); return; }
    for (const d of items.slice(0, 6)) {
      const card = document.createElement('article');
      card.className = 'card';
      const pct = Math.round(d.savings || 0);
      card.innerHTML = `${imgTag(d.thumb, d.title)}
        <div class="card__body">
          <h3>${esc(d.title)}</h3>
          <div class="meta">$${esc(d.salePrice)} <span class="strike">$${esc(d.normalPrice)}</span></div>
          <div class="card__foot">
            ${pct ? `<span class="chip chip--accent">${pct}% off</span>` : ''}
            <a class="link" href="${esc(d.url || '#')}" target="_blank" rel="noopener">Open</a>
          </div>
        </div>`;
      el.appendChild(card);
    }
    updateViewAll('dealsViewAll', items.length);
  }

  // Weather
  async function loadWeather() {
    const el = document.getElementById('weather');
    if (!el) return;
    el.innerHTML = '<div class="skeleton skeleton--line"></div>';
    try {
      const lat = lsGet('weatherLat');
      const lon = lsGet('weatherLon');
      const qs = (lat && lon) ? `?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}` : '';
      const w = await fetchJSON('/api/weather' + qs);
      const code = w.code != null ? ` · code ${esc(w.code)}` : '';
      if (w.temperature != null) {
        el.innerHTML = `<div class="weather__temp">${esc(w.temperature)}°C</div><div class="weather__meta">Wind ${esc(w.wind)} km/h${code}</div>`;
      } else {
        el.innerHTML = '<div class="empty">Unavailable</div>';
      }
    } catch (e) {
      el.innerHTML = '<div class="empty">Unavailable</div>';
    }
  }

  // Digest
  async function loadDigest() {
    const el = document.getElementById('digest');
    if (!el) return;
    el.innerHTML = '<div class="skeleton skeleton--line"></div><div class="skeleton skeleton--line"></div><div class="skeleton skeleton--line"></div>';
    try {
      const d = await fetchJSON('/api/digest');
      el.textContent = d.text || 'No digest available';
    } catch (e) {
      el.textContent = 'Unable to load digest.';
    }
  }

  // Wishlist
  async function loadWishlist() {
    let items = [];
    try { items = await fetchJSON('/api/wishlist'); } catch (e) { items = []; }
    const el = document.getElementById('wishlist');
    if (!el) return;
    skeletonLines(el, 3);
    el.innerHTML = '';
    if (!items.length) { empty(el, 'No wishlist items'); return; }
    for (const it of items) {
      const li = document.createElement('li');
      li.className = 'list__item';
      li.innerHTML = `<span>${esc(it.name)}</span> <button data-id="${esc(it.id)}" class="btn btn--ghost wishDel" type="button" aria-label="Remove ${esc(it.name)}">×</button>`;
      el.appendChild(li);
    }
    el.querySelectorAll('.wishDel').forEach(b => b.addEventListener('click', async e => {
      await fetch('/api/wishlist/' + encodeURIComponent(e.currentTarget.dataset.id), { method: 'DELETE', headers: getAuthHeaders() });
      showToast('Removed from wishlist', 'success');
      await loadWishlist();
    }));
  }

  async function addWish() {
    const input = document.getElementById('wishInput');
    if (!input) return;
    const v = input.value.trim();
    if (!v) return;
    try {
      await fetchJSON('/api/wishlist', { method: 'POST', body: JSON.stringify({ name: v }) });
      input.value = '';
      showToast('Added to wishlist', 'success');
      await loadWishlist();
    } catch (e) {
      showToast('Failed to add wishlist item: ' + e.message, 'error');
    }
  }

  // Chat
  const chatMessages = [];
  function appendChat(role, text) {
    const log = document.getElementById('chatLog');
    if (!log) return;
    const div = document.createElement('div');
    div.className = 'chat-msg chat-msg--' + role;
    div.textContent = text;
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
  }

  async function sendChat() {
    const input = document.getElementById('chatInput');
    const btn = document.getElementById('chatSend');
    if (!input || !btn) return;
    const v = input.value.trim();
    if (!v) return;
    input.value = '';
    appendChat('user', v);
    chatMessages.push({ role: 'user', content: v });
    btn.disabled = true;
    const controller = new AbortController();
    const timeoutSec = lsNum('requestTimeout') || 60;
    const to = setTimeout(() => controller.abort(), timeoutSec * 1000);
    try {
      const body = {
        messages: chatMessages,
        model: lsGet('llmModel') || lsGet('chatModel') || undefined,
        base_url: lsGet('llmBaseUrl') || undefined,
        api_key: lsGet('llmApiKey') || undefined,
        temperature: lsNum('llmTemperature'),
        max_tokens: lsNum('llmMaxTokens'),
        system_prompt: lsGet('systemPrompt') || undefined,
        timeout: timeoutSec,
      };
      const r = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
        body: JSON.stringify(body),
        signal: controller.signal
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || r.statusText);
      const reply = data.reply || 'No response';
      appendChat('assistant', reply);
      chatMessages.push({ role: 'assistant', content: reply });
    } catch (e) {
      if (e.name !== 'AbortError') {
        appendChat('assistant', 'Error: ' + e.message);
      }
    } finally {
      clearTimeout(to);
      btn.disabled = false;
    }
  }

  // Refresh all
  async function refresh() {
    const btn = document.getElementById('refresh');
    if (btn) { btn.disabled = true; btn.textContent = 'Refreshing...'; }
    try {
      await fetch('/api/refresh', { method: 'POST', headers: getAuthHeaders() });
      await Promise.all([loadGames(), loadDev(), loadDigest(), loadWishlist(), loadDeals(), loadWeather()]);
      showToast('Data refreshed', 'success');
    } catch (e) {
      showToast('Refresh failed: ' + e.message, 'error');
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = 'Refresh'; }
    }
  }

  // Theme toggle
  function initThemeToggle() {
    const toggle = document.getElementById('themeToggle');
    if (toggle) {
      toggle.addEventListener('click', () => {
        const current = document.body.getAttribute('data-theme') || 'dark';
        setTheme(current === 'dark' ? 'light' : 'dark');
      });
    }
  }

  // Initialize on DOM ready
  document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    initThemeToggle();

    // Event listeners
    const refreshBtn = document.getElementById('refresh');
    if (refreshBtn) refreshBtn.addEventListener('click', refresh);

    const gameSort = document.getElementById('gameSort');
    if (gameSort) gameSort.addEventListener('change', renderGames);

    const catFilter = document.getElementById('catFilter');
    if (catFilter) catFilter.addEventListener('change', renderGames);

    const wishAdd = document.getElementById('wishAdd');
    if (wishAdd) wishAdd.addEventListener('click', addWish);

    const wishInput = document.getElementById('wishInput');
    if (wishInput) wishInput.addEventListener('keydown', e => { if (e.key === 'Enter') addWish(); });

    const chatSend = document.getElementById('chatSend');
    if (chatSend) chatSend.addEventListener('click', sendChat);

    const chatClear = document.getElementById('chatClear');
    if (chatClear) chatClear.addEventListener('click', () => {
      chatMessages.length = 0;
      const log = document.getElementById('chatLog');
      if (log) log.innerHTML = '';
    });

    const chatInput = document.getElementById('chatInput');
    if (chatInput) chatInput.addEventListener('keydown', e => { if (e.key === 'Enter') sendChat(); });

    // Load initial data
    Promise.all([
      loadGames(),
      loadDev(),
      loadDigest(),
      loadWishlist(),
      loadDeals(),
      loadWeather()
    ]).catch(e => console.error('Initial load error:', e));
  });
})();