function lsGet(k){ try { return localStorage.getItem(k); } catch(e){ return null; } }
function lsNum(k){ const v=lsGet(k); if(v===null||v==='') return undefined; const n=Number(v); return isNaN(n)?undefined:n; }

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

async function fetchJSON(path){
  const r=await fetch(path,{credentials:'include'});
  if(!r.ok) throw new Error(r.statusText);
  return r.json();
}

function showToast(msg, type='info'){
  const container=document.getElementById('toastContainer');
  if(!container) return;
  const t=document.createElement('div');
  t.className='toast'+(type==='success'?' toast--success':type==='error'?' toast--error':'');
  t.textContent=msg;
  container.appendChild(t);
  setTimeout(()=>t.remove(),3000);
}

function updateViewAll(id, total){
  const el=document.getElementById(id);
  if(!el) return;
  el.textContent = total>2 ? `View all ${total} →` : 'View all →';
}

function skeletonCards(el, n){
  el.innerHTML = Array.from({length:n}).map(()=>'<div class="card skeleton skeleton--card"></div>').join('');
}
function skeletonLines(el, n){
  el.innerHTML = Array.from({length:n}).map(()=>'<div class="skeleton skeleton--line"></div>').join('');
}
function empty(el, msg, retry){
  const tag = el.tagName === 'UL' ? 'li' : 'div';
  const retryHtml = retry ? `<button class="btn btn--ghost" style="font-size:.8rem;margin-left:.5rem;" onclick="${retry}">Retry</button>` : '';
  el.innerHTML = `<${tag} class="empty">${esc(msg)}${retryHtml}</${tag}>`;
}

// Theme toggle
const themeBtn = document.getElementById('themeToggle');
const storedTheme = lsGet('theme') || 'dark';
const resolvedTheme = (storedTheme === 'system') ? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light') : storedTheme;
document.documentElement.setAttribute('data-theme', resolvedTheme);
if (themeBtn) { themeBtn.setAttribute('data-icon', resolvedTheme === 'light' ? 'themeLight' : 'themeDark'); if (window.DPIcons) window.DPIcons.inject(); }
themeBtn.addEventListener('click', () => {
  const isLight = document.documentElement.getAttribute('data-theme') === 'light';
  const next = isLight ? 'dark' : 'light';
  document.documentElement.setAttribute('data-theme', next);
  if (themeBtn) { themeBtn.setAttribute('data-icon', next === 'light' ? 'themeLight' : 'themeDark'); if (window.DPIcons) window.DPIcons.inject(); }
  try { localStorage.setItem('theme', next); } catch(e){}
});

function imgTag(src, alt){
  if(!src) return '';
  return `<div class="thumb"><img src="${esc(src)}" alt="${esc(alt||'')}" decoding="async" loading="lazy" onerror="this.parentElement.classList.add('thumb--broken');this.style.display='none';" /><span class="thumb-fallback" style="display:none;align-items:center;justify-content:center;width:100%;height:100%;color:var(--muted);font-size:.7rem;">Image unavailable</span></div>`;
}

let allGames=[];
async function loadGames(){
  skeletonCards(document.getElementById('games'), 4);
  try {
    allGames=await fetchJSON('/api/games');
  } catch(e){
    allGames=[];
    empty(document.getElementById('games'), 'Unable to load games', 'loadGames()');
    return;
  }
  const cats=[...new Set(allGames.map(g=>g.category).filter(Boolean))].sort();
  const sel=document.getElementById('catFilter');
  sel.innerHTML='<option value="">All</option>'+cats.map(c=>`<option value="${esc(c)}">${esc(c)}</option>`).join('');
  renderGames();
}
function renderGames(){
  const mode=document.getElementById('gameSort').value;
  const cat=document.getElementById('catFilter').value;
  const filtered=cat?allGames.filter(g=>g.category===cat):allGames;
  const sorted=[...filtered].sort((a,b)=>{
    if(mode==='platform') return String(a.platform||'').localeCompare(String(b.platform||''));
    if(mode==='end'){ const ta=a.end_date?new Date(a.end_date).getTime():Infinity; const tb=b.end_date?new Date(b.end_date).getTime():Infinity; return ta-tb; }
    if(mode==='title') return String(a.title||'').localeCompare(String(b.title||''));
    return new Date(b.created_at||0).getTime()-new Date(a.created_at||0).getTime();
  });
  const el=document.getElementById('games');
  el.innerHTML='';
  if(!sorted.length){ empty(el,'No free games yet'); updateViewAll('gamesViewAll', 0); return; }
  // render preview
  for(const g of sorted.slice(0,2)){
    const card=document.createElement('article');
    card.className='card';
    const cd=countdown(g.end_date);
    card.innerHTML=`${imgTag(g.thumbnail,g.title)}
      <div class="card__body">
        <h3>${esc(g.title)}</h3>
        <div class="meta">${esc(g.category||'Game')} · ${esc(g.platform||'')} · ${esc(g.source||'')}</div>
        <div class="card__foot">
          ${cd?`<span class="chip ${cd==='Expired'?'chip--muted':''}">${esc(cd)}</span>`:''}
          <a class="link" href="${esc(g.url||'#')}" target="_blank" rel="noopener">Open</a>
        </div>
      </div>`;
    el.appendChild(card);
  }
  updateViewAll('gamesViewAll', sorted.length);
}

async function loadDev(){
  let items=[];
  try { items=await fetchJSON('/api/dev'); } catch(e){
    items=[];
    empty(document.getElementById('dev'), 'Unable to load news', 'loadDev()');
    return;
  }
  skeletonLines(document.getElementById('dev'), 5);
  const el=document.getElementById('dev');
  el.innerHTML='';
  if(!items.length){ empty(el,'No news items', 'loadDev()'); updateViewAll('newsViewAll', 0); return; }
  for(const it of items.slice(0,5)){
    const li=document.createElement('li');
    li.className='feed__item';
    li.innerHTML=`<a href="${esc(it.url||'#')}" target="_blank" rel="noopener">${esc(it.title)}</a> <span class="badge">${esc(it.source||'')}</span>`;
    el.appendChild(li);
  }
  updateViewAll('newsViewAll', items.length);
}

async function loadDeals(){
  let items=[];
  skeletonCards(document.getElementById('deals'), 4);
  try { items=await fetchJSON('/api/deals'); } catch(e){
    items=[];
    empty(document.getElementById('deals'), 'Unable to load deals', 'loadDeals()');
    return;
  }
  const el=document.getElementById('deals');
  el.innerHTML='';
  if(!items.length){ empty(el,'No deals available', 'loadDeals()'); updateViewAll('dealsViewAll', 0); return; }
  for(const d of items.slice(0,2)){
    const card=document.createElement('article');
    card.className='card';
    const pct=Math.round(d.savings||0);
    card.innerHTML=`${imgTag(d.thumb,d.title)}
      <div class="card__body">
        <h3>${esc(d.title)}</h3>
        <div class="meta">$${esc(d.salePrice)} <span class="strike">$${esc(d.normalPrice)}</span></div>
        <div class="card__foot">
          ${pct?`<span class="chip chip--accent">${pct}% off</span>`:''}
          <a class="link" href="${esc(d.url||'#')}" target="_blank" rel="noopener">Open</a>
        </div>
      </div>`;
    el.appendChild(card);
  }
  updateViewAll('dealsViewAll', items.length);
}

async function loadWeather(){
  document.getElementById('weather').innerHTML='<div class="skeleton skeleton--line"></div>';
  try {
    const lat = lsGet('weatherLat');
    const lon = lsGet('weatherLon');
    const latInput=document.getElementById('weatherLat');
    const lonInput=document.getElementById('weatherLon');
    if(latInput&&lat) latInput.value=lat;
    if(lonInput&&lon) lonInput.value=lon;
    const qs = (lat && lon) ? `?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}` : '';
    const w=await fetchJSON('/api/weather'+qs);
    const code=w.code!=null?` · code ${esc(w.code)}`:'';
    document.getElementById('weather').innerHTML = w.temperature!=null
      ? `<div class="weather__temp">${esc(w.temperature)}°C</div><div class="weather__meta">Wind ${esc(w.wind)} km/h${code}</div>`
      : '<div class="empty">Unavailable</div>';
  } catch(e){
    document.getElementById('weather').innerHTML='<div class="empty">Unavailable <button class="btn btn--ghost" style="font-size:.8rem;margin-left:.5rem;" onclick="loadWeather()">Retry</button></div>';
  }
}
async function loadDigest(){
  document.getElementById('digest').innerHTML='<div class="skeleton skeleton--line"></div><div class="skeleton skeleton--line"></div><div class="skeleton skeleton--line"></div>';
  try {
    const d=await fetchJSON('/api/digest');
    document.getElementById('digest').textContent=d.text||'';
  } catch(e){
    document.getElementById('digest').innerHTML='Unable to load digest. <button class="btn btn--ghost" style="font-size:.8rem;margin-left:.5rem;" onclick="loadDigest()">Retry</button>';
  }
}

async function loadWishlist(){
  const el=document.getElementById('wishlist');
  skeletonLines(el, 3);
  let items=[];
  try { items=await fetchJSON('/api/wishlist'); } catch(e){ items=[]; empty(el,'Unable to load wishlist', 'loadWishlist()'); return; }
  el.innerHTML='';
    if(!items.length){ empty(el,'No wishlist items'); return; }
    for(const it of items){
      const li=document.createElement('li');
      li.className='list__item';
      li.innerHTML=`<span>${esc(it.name)}</span> <a href="https://www.google.com/search?q=${encodeURIComponent(it.name)}+game" target="_blank" rel="noopener" class="link" style="font-size:.75rem;">Search</a> <button data-id="${esc(it.id)}" class="btn btn--ghost wishDel" type="button" aria-label="Remove ${esc(it.name)}">×</button>`;
      el.appendChild(li);
  }
    el.querySelectorAll('.wishDel').forEach(b=>b.addEventListener('click',async e=>{
      await fetch('/api/wishlist/'+encodeURIComponent(e.currentTarget.dataset.id),{method:'DELETE'});
      await loadWishlist();
      showToast('Removed from wishlist','success');
    }));
}

async function refresh(){
  const btn=document.getElementById('refresh');
  btn.disabled=true;
  try {
    await fetch('/api/refresh',{method:'POST'});
    await Promise.all([loadGames(),loadDev(),loadDigest(),loadWishlist(),loadDeals(),loadWeather()]);
    showToast('Refreshed','success');
  } catch(e){
    showToast('Refresh failed','error');
  } finally { btn.disabled=false; }
}

document.getElementById('refresh').addEventListener('click',refresh);
document.getElementById('gameSort').addEventListener('change',renderGames);
document.getElementById('catFilter').addEventListener('change',renderGames);
document.getElementById('wishAdd').addEventListener('click',addWish);
document.getElementById('wishInput').addEventListener('keydown',e=>{ if(e.key==='Enter') addWish(); });

const weatherSetBtn=document.getElementById('weatherSet');
if(weatherSetBtn){
  weatherSetBtn.addEventListener('click',()=>{
    const latInput=document.getElementById('weatherLat');
    const lonInput=document.getElementById('weatherLon');
    const lat=latInput.value.trim();
    const lon=lonInput.value.trim();
    if(lat&&lon){
      try{ localStorage.setItem('weatherLat',lat); }catch(e){}
      try{ localStorage.setItem('weatherLon',lon); }catch(e){}
      showToast('Weather location saved','success');
      loadWeather();
    }
  });
}

async function addWish(){
  const input=document.getElementById('wishInput');
  const v=input.value.trim();
  if(!v) return;
  await fetch('/api/wishlist',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:v})});
  input.value='';
  await loadWishlist();
  showToast('Added to wishlist','success');
}

Promise.all([loadGames(),loadDev(),loadDigest(),loadWishlist(),loadDeals(),loadWeather()]);
const chatMessages=[];
try {
  if (localStorage.getItem('clearChatHistory') === 'true') {
    localStorage.removeItem('clearChatHistory');
    const log=document.getElementById('chatLog');
    if(log) log.innerHTML='';
  }
} catch(e){}

// Widget layout persistence
document.querySelectorAll('#widgets .widget').forEach(w=>{
  const saved=lsGet('widget-h:'+w.id);
  if(saved){ w.style.height=saved; }
  w.addEventListener('resize',()=>{
    try{ localStorage.setItem('widget-h:'+w.id, w.style.height); }catch(e){}
  });
});
// Widget drag reorder
(function(){
  const container=document.getElementById('widgets');
  if(!container) return;
  let dragged=null;
  const savedOrder=lsGet('widget-order');
  if(savedOrder){
    try{
      const order=JSON.parse(savedOrder);
      order.forEach(id=>{
        const el=document.getElementById(id);
        if(el) container.appendChild(el);
      });
    }catch(e){}
  }
  container.querySelectorAll('.widget').forEach(w=>{ w.draggable=true; });
  container.addEventListener('dragstart',e=>{
    if(e.target.classList.contains('widget')){ dragged=e.target; e.target.classList.add('dragging'); }
  });
  container.addEventListener('dragend',e=>{
    if(e.target.classList.contains('widget')){ e.target.classList.remove('dragging'); dragged=null; saveOrder(); }
  });
  container.addEventListener('dragover',e=>{
    e.preventDefault();
    const afterElement=getDragAfterElement(container,e.clientY);
    if(dragged){
      const el=afterElement?container.querySelector(afterElement):null;
      if(el) container.insertBefore(dragged,el); else container.appendChild(dragged);
    }
  });
  function getDragAfterElement(container,y){
    const draggables=[...container.querySelectorAll('.widget:not(.dragging)')];
    return draggables.reduce((closest,child)=>{
      const box=child.getBoundingClientRect();
      const offset=y-box.top-box.height/2;
      if(offset<0&&offset>closest.offset){ return {offset:offset,element:child}; }
      return closest;
    },{offset:Number.NEGATIVE_INFINITY}).element;
  }
  function saveOrder(){
    try{ localStorage.setItem('widget-order',JSON.stringify([...container.querySelectorAll('.widget')].map(w=>w.id))); }catch(e){}
  }
})();
function appendChat(role, text){
  const log=document.getElementById('chatLog');
  if(!log) return;
  const div=document.createElement('div');
  div.className='chat-msg chat-msg--'+role;
  div.textContent=text;
  log.appendChild(div);
  log.scrollTop=log.scrollHeight;
}
async function sendChat(){
  const input=document.getElementById('chatInput');
  const btn=document.getElementById('chatSend');
  const v=input.value.trim();
  if(!v) return;
  input.value='';
  appendChat('user', v);
  chatMessages.push({role:'user', content:v});
  btn.disabled=true;
  const controller = new AbortController();
  const timeoutSec = lsNum('requestTimeout') || 60;
  const to = setTimeout(() => controller.abort(), timeoutSec * 1000);
  try {
    const body = {
      messages: chatMessages,
      model: lsGet('llmModel') || lsGet('chatModel') || undefined,
      temperature: lsNum('llmTemperature'),
      max_tokens: lsNum('llmMaxTokens'),
      system_prompt: lsGet('systemPrompt') || undefined,
      timeout: timeoutSec,
    };
    const r=await fetch('/api/chat', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body), signal:controller.signal});
    const data=await r.json();
    if(!r.ok) throw new Error(data.detail||r.statusText);
    const reply=data.response||'No response';
    appendChat('assistant', reply);
    chatMessages.push({role:'assistant', content:reply});
  } catch(e){
    appendChat('assistant', 'Error: '+e.message);
  } finally {
    clearTimeout(to);
    btn.disabled=false;
  }
}
const chatClearBtn=document.getElementById('chatClear');
if(chatClearBtn){ chatClearBtn.addEventListener('click', ()=>{ chatMessages.length=0; const log=document.getElementById('chatLog'); if(log) log.innerHTML=''; }); }
const chatInputEl=document.getElementById('chatInput');
if(chatInputEl){ chatInputEl.addEventListener('keydown', e=>{ if(e.key==='Enter') sendChat(); }); }

// Scroll reveal
(function(){
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  if (document.body.classList.contains('reduce-motion')) return;
  const targets = document.querySelectorAll('.widget, .card');
  targets.forEach(t => t.classList.add('reveal'));
  if (!('IntersectionObserver' in window)) { targets.forEach(t=>t.classList.add('is-visible')); return; }
  const io = new IntersectionObserver((entries)=>{
    entries.forEach(e=>{
      if(e.isIntersecting){ e.target.classList.add('is-visible'); io.unobserve(e.target); }
    });
  }, { threshold: 0.12 });
  targets.forEach(t => io.observe(t));
})();

// Keyboard shortcuts modal
document.addEventListener('keydown', e=>{
  if(e.key==='?'&&!e.ctrlKey&&!e.altKey&&!e.metaKey){
    const active = document.activeElement;
    if (active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.tagName === 'SELECT')) return;
    e.preventDefault();
    openShortcutsModal();
  }
});
function openShortcutsModal(){
  let m = document.getElementById('shortcutsModal');
  if (!m) {
    m = document.createElement('div');
    m.id = 'shortcutsModal';
    m.style.cssText = 'position:fixed;inset:0;z-index:10000;display:none;align-items:center;justify-content:center;background:rgba(0,0,0,0.5);backdrop-filter:blur(4px);';
    m.innerHTML = '<div class="glass" style="width:min(480px,90vw);padding:1.5rem;border-radius:var(--radius);"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:1rem;"><h2 style="margin:0;font-family:var(--font-display);">Keyboard shortcuts</h2><button class="btn btn--ghost" type="button" data-icon="close" id="shortcutsClose"></button></div><ul style="list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:.5rem;font-size:.9rem;"><li><kbd>?</kbd> Show this help</li><li><kbd>Esc</kbd> Close menu / modal</li><li><kbd>Ctrl/Cmd + K</kbd> Open command palette</li><li><kbd>Enter</kbd> Submit chat / wish</li></ul></div>';
    document.body.appendChild(m);
    if (window.DPIcons) window.DPIcons.inject();
    m.addEventListener('click', (ev) => { if (ev.target === m) closeShortcutsModal(); });
    document.getElementById('shortcutsClose').addEventListener('click', closeShortcutsModal);
  }
  m.style.display = 'flex';
  const closeBtn = document.getElementById('shortcutsClose');
  if (closeBtn) closeBtn.focus();
}
function closeShortcutsModal(){
  const m = document.getElementById('shortcutsModal');
  if (m) m.style.display = 'none';
}
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeShortcutsModal(); });

// System theme listener
(function(){
  try {
    const mql = window.matchMedia('(prefers-color-scheme: dark)');
    mql.addEventListener('change', () => {
      if ((lsGet('theme') || 'dark') === 'system') {
        const resolved = mql.matches ? 'dark' : 'light';
        document.documentElement.setAttribute('data-theme', resolved);
        const btn = document.getElementById('themeToggle');
        if (btn) { btn.setAttribute('data-icon', resolved === 'light' ? 'themeLight' : 'themeDark'); if (window.DPIcons) window.DPIcons.inject(); }
      }
    });
  } catch(e){}
})();
