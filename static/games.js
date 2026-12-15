async function fetchJSON(url){ const r=await fetch(url); if(!r.ok) throw new Error(r.statusText); return r.json(); }

function lsGet(k){ try { return localStorage.getItem(k); } catch(e){ return null; } }

function countdown(end){
  if(!end) return '';
  const t=new Date(end).getTime();
  if(isNaN(t)) return '';
  const diff=t-Date.now();
  if(diff<=0) return 'Expired';
  const h=Math.floor(diff/3600000);
  const m=Math.floor((diff%3600000)/60000);
  return `Ends in ${h}h ${m}m`;
}

function esc(s){
  return String(s||'').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function skeletonCards(el, n){
  el.innerHTML = Array.from({length:n}).map(()=>'<div class="card skeleton skeleton--card"></div>').join('');
}

function empty(el, msg){
  const tag = el.tagName === 'UL' ? 'li' : 'div';
  el.innerHTML = `<${tag} class="empty">${esc(msg)}</${tag}>`;
}

function imgTag(src, alt){
  if(!src) return '';
  return `<div class="thumb"><img src="${esc(src)}" alt="${esc(alt||'')}" decoding="async" loading="lazy" onerror="this.parentElement.classList.add('thumb--broken');this.style.display='none';" /><span class="thumb-fallback" style="display:none;align-items:center;justify-content:center;width:100%;height:100%;color:var(--muted);font-size:.7rem;">Image unavailable</span></div>`;
}

function platformTag(platform){
  if(!platform) return '';
  const platforms = platform.split(',').map(p => p.trim()).filter(Boolean);
  if(!platforms.length) return '';
  const icons = {'windows':'🪟','mac':'🍎','linux':'🐧','web':'🌐','ps5':'🎮','ps4':'🎮','xbox':'🎮','switch':'🎮','android':'🤖','ios':'📱'};
  return platforms.map(p => {
    const key = p.toLowerCase();
    const icon = icons[key] || '🖥️';
    return `<span class="platform-icon" title="${esc(p)}">${icon}</span>`;
  }).join('');
}

function showToast(message, type='info'){
  let container = document.getElementById('toast-container');
  if(!container){
    container = document.createElement('div');
    container.id = 'toast-container';
    container.className = 'toast-container';
    document.body.appendChild(container);
  }
  const toast = document.createElement('div');
  toast.className = `toast toast--${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => { toast.style.animation = 'slideInRight 0.3s ease reverse'; setTimeout(() => toast.remove(), 300); }, 4000);
}

function setTheme(theme){
  const resolved = (theme === 'system') ? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light') : theme;
  document.body.setAttribute('data-theme', resolved);
  try { localStorage.setItem('theme', theme); } catch(e){}
  const toggle = document.getElementById('themeToggle');
  if(toggle){ toggle.setAttribute('data-icon', resolved === 'dark' ? 'themeLight' : 'themeDark'); if(window.DPIcons) window.DPIcons.inject(); }
}

function initTheme(){
  const saved = localStorage.getItem('theme');
  const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  const theme = saved || (prefersDark ? 'dark' : 'light');
  setTheme(theme);
}

let allGames=[];
let gameSearch='';
async function loadGames(){
  const el = document.getElementById('games');
  if(!el) return;
  skeletonCards(el, 6);
  try { allGames=await fetchJSON('/api/games'); } catch(e){ allGames=[]; }
  const cats=[...new Set(allGames.map(g=>g.category).filter(Boolean))].sort();
  const sel=document.getElementById('catFilter');
  if(sel) sel.innerHTML='<option value="">All</option>'+cats.map(c=>`<option value="${esc(c)}">${esc(c)}</option>`).join('');
  try {
    const ds = localStorage.getItem('defaultGameSort');
    if(ds) document.getElementById('gameSort').value = ds;
    const dc = localStorage.getItem('defaultGameCat');
    if(dc){
      const opt = [...sel.options].find(o=>o.value===dc);
      if(opt) sel.value = dc;
    }
  } catch(e){}
  renderGames();
}

function renderGames(){
  const mode=document.getElementById('gameSort')?.value || 'created';
  const cat=document.getElementById('catFilter')?.value || '';
  let filtered=allGames;
  if(cat) filtered=filtered.filter(g=>g.category===cat);
  if(gameSearch){
    const q=gameSearch.toLowerCase();
    filtered=filtered.filter(g=>String(g.title||'').toLowerCase().includes(q) || String(g.category||'').toLowerCase().includes(q));
  }
  const sorted=[...filtered].sort((a,b)=>{
    if(mode==='platform') return String(a.platform||'').localeCompare(String(b.platform||''));
    if(mode==='end'){ const ta=a.end_date?new Date(a.end_date).getTime():Infinity; const tb=b.end_date?new Date(b.end_date).getTime():Infinity; return ta-tb; }
    if(mode==='title') return String(a.title||'').localeCompare(String(b.title||''));
    return new Date(b.created_at||0).getTime()-new Date(a.created_at||0).getTime();
  });
  const el=document.getElementById('games');
  if(!el) return;
  el.innerHTML='';
  if(!sorted.length){ empty(el,'No free games yet'); return; }
  for(const g of sorted){
    const card=document.createElement('article');
    card.className='card';
    const cd=countdown(g.end_date);
    card.innerHTML=`${imgTag(g.thumbnail,g.title)}
      <div class="card__body">
        <h3>${esc(g.title)}</h3>
        <div class="meta">${platformTag(g.platform)} ${esc(g.category||'Game')} · ${esc(g.source||'')}</div>
        <div class="card__foot">
          ${cd?`<span class="chip ${cd==='Expired'?'chip--muted':'chip--warning'}">${esc(cd)}</span>`:''}
          <a class="link" href="${esc(g.url||'#')}" target="_blank" rel="noopener">Open</a>
        </div>
      </div>`;
    el.appendChild(card);
  }
}

document.addEventListener('DOMContentLoaded', () => {
  initTheme();
  const toggle = document.getElementById('themeToggle');
  if(toggle) toggle.addEventListener('click', () => {
    const current = document.body.getAttribute('data-theme') || 'dark';
    setTheme(current === 'dark' ? 'light' : 'dark');
  });

  document.getElementById('gameSort')?.addEventListener('change', renderGames);
  document.getElementById('catFilter')?.addEventListener('change', renderGames);
  const gameSearchInput=document.getElementById('gameSearch');
  if(gameSearchInput) gameSearchInput.addEventListener('input', e=>{ gameSearch=e.target.value; renderGames(); });
  loadGames();
});