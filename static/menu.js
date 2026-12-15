const menuToggle=document.getElementById('menuToggle');
const sideMenu=document.getElementById('sideMenu');
const menuOverlay=document.getElementById('menuOverlay');
const menuClose=document.getElementById('menuClose');
function openMenu(){
  if(!sideMenu) return;
  sideMenu.classList.add('is-open');
  sideMenu.setAttribute('aria-hidden','false');
  if(menuOverlay) menuOverlay.hidden=false;
  if(menuToggle) menuToggle.setAttribute('aria-expanded','true');
  const focusable=sideMenu.querySelector('a,button');
  if(focusable) focusable.focus();
}
function closeMenu(){
  if(!sideMenu) return;
  sideMenu.classList.remove('is-open');
  sideMenu.setAttribute('aria-hidden','true');
  if(menuOverlay) menuOverlay.hidden=true;
  if(menuToggle) menuToggle.setAttribute('aria-expanded','false');
  if(menuToggle) menuToggle.focus();
}
if(menuToggle) menuToggle.addEventListener('click', openMenu);
if(menuClose) menuClose.addEventListener('click', closeMenu);
if(menuOverlay) menuOverlay.addEventListener('click', closeMenu);
document.addEventListener('keydown', e=>{ if(e.key==='Escape') closeMenu(); });

// Shared preference helpers and application
window.DP = window.DP || {};
(function(){
  const DP = window.DP;
  DP.get = function(k){ try { return localStorage.getItem(k); } catch(e){ return null; } };
  DP.set = function(k,v){ try { localStorage.setItem(k,v); } catch(e){} };
  DP.remove = function(k){ try { localStorage.removeItem(k); } catch(e){} };
  DP.getJSON = function(k, fallback){ try { const v=localStorage.getItem(k); return v?JSON.parse(v):fallback; } catch(e){ return fallback; } };
  DP.setJSON = function(k,v){ try { localStorage.setItem(k, JSON.stringify(v)); } catch(e){} };

  function applyTheme(){
    const t = DP.get('theme') || 'dark';
    const resolved = (t === 'system') ? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light') : t;
    document.body.setAttribute('data-theme', resolved);
    const btn = document.getElementById('themeToggle');
    if (btn) {
      btn.setAttribute('data-icon', resolved === 'light' ? 'themeLight' : 'themeDark');
      if (window.DPIcons) window.DPIcons.inject();
    }
  }
  // Live-update when system theme changes and user chose 'system'
  try {
    const mql = window.matchMedia('(prefers-color-scheme: dark)');
    mql.addEventListener('change', () => {
      if ((DP.get('theme') || 'dark') === 'system') applyTheme();
    });
  } catch(e){}
  function applyCompact(){
    const c = DP.get('compactness') || 'comfortable';
    document.body.classList.toggle('compact', c === 'compact');
  }
  function applyReducedMotion(){
    const r = DP.get('reducedMotion') === 'true';
    document.body.classList.toggle('reduce-motion', r);
  }
  function applyWidgetHeight(){
    const h = DP.get('widgetHeight');
    if (h) document.documentElement.style.setProperty('--widget-min-h', h + 'px');
    else document.documentElement.style.removeProperty('--widget-min-h');
  }
  function applyHiddenWidgets(){
    let hidden = [];
    try { hidden = JSON.parse(DP.get('hiddenWidgets') || '[]'); } catch(e){ hidden=[]; }
    hidden.forEach(id => {
      const el = document.getElementById(id);
      if (el) el.style.display = 'none';
    });
  }
  function applyAll(){
    applyTheme();
    applyCompact();
    applyReducedMotion();
    applyWidgetHeight();
    applyHiddenWidgets();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', applyAll);
  } else {
    applyAll();
  }
  DP.applyAll = applyAll;
  DP.applyTheme = applyTheme;
  DP.applyCompact = applyCompact;
  DP.applyReducedMotion = applyReducedMotion;
  DP.applyWidgetHeight = applyWidgetHeight;
  DP.applyHiddenWidgets = applyHiddenWidgets;
})();


// Offline indicator
(function(){
  function createBanner(){
    if (document.getElementById('offlineBanner')) return;
    const b = document.createElement('div');
    b.id = 'offlineBanner';
    b.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:9999;display:none;align-items:center;justify-content:center;gap:.75rem;padding:.6rem 1rem;background:var(--surface-glass-strong);backdrop-filter:blur(12px);border-bottom:1px solid var(--glass-border);color:var(--text);font-size:.85rem;';
    b.innerHTML = '<span>You are offline.</span><button class="btn btn--ghost" type="button" id="offlineRetry" style="font-size:.8rem;">Retry</button>';
    document.body.appendChild(b);
    document.getElementById('offlineRetry').addEventListener('click', () => { if (navigator.onLine) location.reload(); });
  }
  function setOffline(on){
    const b = document.getElementById('offlineBanner');
    if (!b) return;
    b.style.display = on ? 'flex' : 'none';
  }
  function init(){
    createBanner();
    setOffline(!navigator.onLine);
    window.addEventListener('online', () => setOffline(false));
    window.addEventListener('offline', () => setOffline(true));
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();

  // Wrap fetch to detect network failures
  const origFetch = window.fetch;
  window.fetch = function(...args){
    return origFetch.apply(this, args).catch(err => {
      setOffline(true);
      throw err;
    });
  };
})();


// Scroll reveal (all pages)
(function(){
  function init(){
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    if (document.body.classList.contains('reduce-motion')) return;
    const targets = document.querySelectorAll('.widget, .card, .feed__item');
    targets.forEach(t => t.classList.add('reveal'));
    if (!('IntersectionObserver' in window)) { targets.forEach(t=>t.classList.add('is-visible')); return; }
    const io = new IntersectionObserver((entries)=>{
      entries.forEach(e=>{
        if(e.isIntersecting){ e.target.classList.add('is-visible'); io.unobserve(e.target); }
      });
    }, { threshold: 0.12 });
    targets.forEach(t => io.observe(t));
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
