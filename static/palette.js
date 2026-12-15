(function () {
  const pages = [
    { title: 'Dashboard', url: '/static/index.html', type: 'page' },
    { title: 'Free Games', url: '/static/games.html', type: 'page' },
    { title: 'Discounts', url: '/static/deals.html', type: 'page' },
    { title: 'Game News', url: '/static/news.html', type: 'page' },
    { title: 'Settings', url: '/static/settings.html', type: 'page' },
  ];

  function collectItems() {
    const items = [...pages];
    try { if (typeof allGames !== 'undefined' && Array.isArray(allGames)) allGames.forEach(g => items.push({ title: g.title, url: g.url, type: 'game' })); } catch (e) {}
    try { if (typeof allDeals !== 'undefined' && Array.isArray(allDeals)) allDeals.forEach(d => items.push({ title: d.title, url: d.url, type: 'deal' })); } catch (e) {}
    try { if (typeof allNews !== 'undefined' && Array.isArray(allNews)) allNews.forEach(n => items.push({ title: n.title, url: n.url, type: 'news' })); } catch (e) {}
    try { if (typeof allDev !== 'undefined' && Array.isArray(allDev)) allDev.forEach(n => items.push({ title: n.title, url: n.url, type: 'news' })); } catch (e) {}
    try { if (typeof items !== 'undefined' && Array.isArray(window._devItems)) window._devItems.forEach(n => items.push({ title: n.title, url: n.url, type: 'news' })); } catch (e) {}
    return items;
  }

  function fuzzy(q, s) {
    q = q.toLowerCase(); s = (s || '').toLowerCase();
    let i = 0;
    for (let c of s) { if (c === q[i]) i++; if (i === q.length) return true; }
    return q === '';
  }

  let modal = null;
  function create() {
    if (modal) return;
    modal = document.createElement('div');
    modal.id = 'paletteModal';
    modal.style.cssText = 'position:fixed;inset:0;z-index:10001;display:none;align-items:flex-start;justify-content:center;padding-top:12vh;background:rgba(0,0,0,0.5);backdrop-filter:blur(4px);';
    modal.innerHTML = `
      <div class="glass" style="width:min(640px,92vw);border-radius:var(--radius);overflow:hidden;">
        <div style="display:flex;align-items:center;gap:.5rem;padding:.75rem 1rem;border-bottom:1px solid var(--glass-border);">
          <span data-icon="search"></span>
          <input id="paletteInput" type="text" placeholder="Search pages, games, deals, news..." style="flex:1;border:none;background:transparent;outline:none;color:var(--text);font-size:1rem;" />
        </div>
        <ul id="paletteResults" style="list-style:none;padding:.5rem;margin:0;max-height:50vh;overflow:auto;display:flex;flex-direction:column;gap:.25rem;"></ul>
      </div>`;
    document.body.appendChild(modal);
    if (window.DPIcons) window.DPIcons.inject();
    modal.addEventListener('click', (ev) => { if (ev.target === modal) close(); });
    const input = document.getElementById('paletteInput');
    input.addEventListener('input', render);
    input.addEventListener('keydown', onKey);
  }

  let activeIndex = 0;
  let current = [];
  function render() {
    const q = document.getElementById('paletteInput').value.trim();
    const items = collectItems();
    current = items.filter(it => fuzzy(q, it.title)).slice(0, 30);
    activeIndex = 0;
    const ul = document.getElementById('paletteResults');
    ul.innerHTML = '';
    current.forEach((it, idx) => {
      const li = document.createElement('li');
      li.className = 'palette-item';
      li.style.cssText = 'padding:.5rem .75rem;border-radius:var(--radius-sm);cursor:pointer;display:flex;justify-content:space-between;align-items:center;' + (idx === 0 ? 'background:var(--surface-glass-strong);' : '');
      li.innerHTML = `<span>${escapeHtml(it.title)}</span><span class="badge">${it.type}</span>`;
      li.addEventListener('click', () => go(it));
      ul.appendChild(li);
    });
    if (!current.length) {
      const li = document.createElement('li');
      li.className = 'empty';
      li.textContent = 'No results';
      ul.appendChild(li);
    }
  }

  function escapeHtml(s){ return String(s||'').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

  function onKey(e) {
    if (e.key === 'ArrowDown') { e.preventDefault(); activeIndex = Math.min(activeIndex + 1, current.length - 1); highlight(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); activeIndex = Math.max(activeIndex - 1, 0); highlight(); }
    else if (e.key === 'Enter') { e.preventDefault(); if (current[activeIndex]) go(current[activeIndex]); }
    else if (e.key === 'Escape') { e.preventDefault(); close(); }
  }
  function highlight() {
    const ul = document.getElementById('paletteResults');
    [...ul.querySelectorAll('.palette-item')].forEach((li, idx) => {
      li.style.background = idx === activeIndex ? 'var(--surface-glass-strong)' : '';
    });
  }
  function go(it) {
    close();
    if (it.url) window.location.href = it.url;
  }
  function open() {
    create();
    modal.style.display = 'flex';
    const input = document.getElementById('paletteInput');
    input.value = '';
    render();
    setTimeout(() => input.focus(), 10);
  }
  function close() {
    if (modal) modal.style.display = 'none';
  }

  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K')) {
      e.preventDefault();
      open();
    }
  });

  window.DPPalette = { open, close };
})();
if (document.readyState === 'loading') {}