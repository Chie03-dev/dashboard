async function fetchJSON(url){ const r=await fetch(url); if(!r.ok) throw new Error(r.statusText); return r.json(); }

function lsGet(k){ try { return localStorage.getItem(k); } catch(e){ return null; } }

function esc(s){
  return String(s||'').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function relativeTime(dateStr){
  if(!dateStr) return '';
  const d=new Date(dateStr).getTime();
  if(isNaN(d)) return '';
  const diff=Date.now()-d;
  const sec=Math.floor(diff/1000);
  if(sec<60) return 'just now';
  const min=Math.floor(sec/60);
  if(min<60) return min+'m ago';
  const h=Math.floor(min/60);
  if(h<24) return h+'h ago';
  return Math.floor(h/24)+'d ago';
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

let allDeals=[];
let dealSearch='';
async function loadDeals(){
  const el = document.getElementById('deals');
  if(!el) return;
  skeletonCards(el, 6);
  let items=[];
  try { items=await fetchJSON('/api/deals'); } catch(e){ items=[]; showToast('Failed to load deals', 'error'); }
  allDeals=items;
  renderDeals();
}

function renderDeals(){
  const el = document.getElementById('deals');
  if(!el) return;
  el.innerHTML='';
  let filtered=allDeals;
  if(dealSearch){
    const q=dealSearch.toLowerCase();
    filtered=filtered.filter(d=>String(d.title||'').toLowerCase().includes(q));
  }
  if(!filtered.length){ empty(el,'No deals available'); return; }
  for(const d of filtered){
    const card=document.createElement('article');
    card.className='card';
    const pct=Math.round(d.savings||0);
    card.innerHTML=`${imgTag(d.thumb,d.title)}
      <div class="card__body">
        <h3>${esc(d.title)}</h3>
        <div class="meta">$${esc(d.salePrice)} <span class="strike">$${esc(d.normalPrice)}</span> ${relativeTime(d.created_at||d.date)?`<span class="badge">${relativeTime(d.created_at||d.date)}</span>`:''}</div>
        <div class="card__foot">
          ${pct?`<span class="chip chip--accent">${pct}% off</span>`:''}
          <a class="link" href="${esc(d.url||'#')}" target="_blank" rel="noopener">Open</a>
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
  loadDeals();
  const dealSearchInput=document.getElementById('dealSearch');
  if(dealSearchInput) dealSearchInput.addEventListener('input', e=>{ dealSearch=e.target.value; renderDeals(); });
});