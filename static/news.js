async function fetchJSON(url){ const r=await fetch(url); if(!r.ok) throw new Error(r.statusText); return r.json(); }

function lsGet(k){ try { return localStorage.getItem(k); } catch(e){ return null; } }

function esc(s){
  return String(s||'').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function skeletonLines(el, n){
  el.innerHTML = Array.from({length:n}).map(()=>'<div class="skeleton skeleton--line"></div>').join('');
}

function empty(el, msg){
  const tag = el.tagName === 'UL' ? 'li' : 'div';
  el.innerHTML = `<${tag} class="empty">${esc(msg)}</${tag}>`;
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
  document.body.setAttribute('data-theme', theme);
  localStorage.setItem('theme', theme);
  const toggle = document.getElementById('themeToggle');
  if(toggle) toggle.textContent = theme === 'dark' ? '☀️' : '🌙';
}

function initTheme(){
  const saved = localStorage.getItem('theme');
  const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  const theme = saved || (prefersDark ? 'dark' : 'light');
  setTheme(theme);
}

let allNews=[];
let newsSearch='';
async function loadDev(){
  const el = document.getElementById('dev');
  if(!el) return;
  skeletonLines(el, 8);
  let items=[];
  try { items=await fetchJSON('/api/dev'); } catch(e){ items=[]; showToast('Failed to load news', 'error'); }
  allNews=items;
  renderDev();
}

function renderDev(){
  const el = document.getElementById('dev');
  if(!el) return;
  el.innerHTML='';
  let filtered=allNews;
  if(newsSearch){
    const q=newsSearch.toLowerCase();
    filtered=filtered.filter(it=>String(it.title||'').toLowerCase().includes(q));
  }
  if(!filtered.length){ empty(el,'No news items'); return; }
  for(const it of filtered){
    const li=document.createElement('li');
    li.className='feed__item';
    const source = (it.source || '').replace('_', ' ');
    li.innerHTML=`<a href="${esc(it.url||'#')}" target="_blank" rel="noopener">${esc(it.title)}</a> <span class="badge badge--source">${esc(source)}</span>`;
    el.appendChild(li);
  }
}

document.addEventListener('DOMContentLoaded', () => {
  initTheme();
  const toggle = document.getElementById('themeToggle');
  if(toggle) toggle.addEventListener('click', () => {
    const current = document.body.getAttribute('data-theme') || 'dark';
    setTheme(current === 'dark' ? 'light' : 'dark');
  });
  loadDev();
  const newsSearchInput=document.getElementById('newsSearch');
  if(newsSearchInput) newsSearchInput.addEventListener('input', e=>{ newsSearch=e.target.value; renderDev(); });
});