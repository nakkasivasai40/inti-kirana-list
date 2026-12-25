function initTheme() {
  const saved = localStorage.getItem('kirana_theme') || 'light';
  document.body.classList.toggle('dark', saved === 'dark');
  updateThemeBtn();
}
function toggleTheme() {
  const isDark = document.body.classList.toggle('dark');
  localStorage.setItem('kirana_theme', isDark ? 'dark' : 'light');
  updateThemeBtn();
}
function updateThemeBtn() {
  const btn = document.getElementById('themeToggleBtn');
  if (btn) btn.textContent = document.body.classList.contains('dark') ? '☀️ Light' : '🌙 Dark';
}

function isManualOffline() {
  return localStorage.getItem('kirana_manual_offline') === 'true';
}
function isEffectiveOnline() {
  return navigator.onLine && !isManualOffline();
}
function updateNetBtn() {
  const btn = document.getElementById('netToggleBtn');
  if (!btn) return;
  if (isEffectiveOnline()) {
    btn.textContent = '🟢 Online';
    btn.style.borderColor = '#16a34a';
    btn.style.color = '#16a34a';
  } else {
    btn.textContent = '🟠 Offline';
    btn.style.borderColor = '#d97706';
    btn.style.color = '#d97706';
  }
}
function toggleNetMode() {
  const next = !isManualOffline();
  localStorage.setItem('kirana_manual_offline', String(next));
  updateNetBtn();
  if (!next && navigator.onLine) {
    syncOfflineQueue();
  }
}
function queueOfflineAction(action) {
  const queue = JSON.parse(localStorage.getItem('kirana_offline_queue') || '[]');
  queue.push({ ...action, ts: Date.now() });
  localStorage.setItem('kirana_offline_queue', JSON.stringify(queue));
}
async function syncOfflineQueue() {
  if (!isEffectiveOnline()) return;
  const queue = JSON.parse(localStorage.getItem('kirana_offline_queue') || '[]');
  if (!queue.length) return;
  const remaining = [];
  for (const item of queue) {
    try {
      const res = await fetch(item.url, {
        method: item.method || 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(item.body)
      });
      if (!res.ok) remaining.push(item);
    } catch {
      remaining.push(item);
    }
  }
  localStorage.setItem('kirana_offline_queue', JSON.stringify(remaining));
  if (remaining.length < queue.length) {
    alert(`Synced ${queue.length - remaining.length} offline action(s) to server!`);
  }
}

window.addEventListener('online', () => { updateNetBtn(); syncOfflineQueue(); });
window.addEventListener('offline', updateNetBtn);

let deferredPrompt;
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js').catch(() => {});
}
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  deferredPrompt = e;
  const btn = document.getElementById('installBtn');
  if (btn) btn.style.display = 'inline-flex';
});
async function installApp() {
  if (!deferredPrompt) return alert('Browser menu nundi "Add to Home Screen" click cheyandi.');
  deferredPrompt.prompt();
  await deferredPrompt.userChoice;
  deferredPrompt = null;
}

let brandTaps = 0;
let tapTimer;
function handleBrandTap() {
  brandTaps++;
  clearTimeout(tapTimer);
  tapTimer = setTimeout(() => { brandTaps = 0; }, 1500);
  if (brandTaps >= 5) {
    brandTaps = 0;
    window.location.href = '/admin';
  }
}

async function logout() {
  await fetch('/api/logout', { method: 'POST' });
  localStorage.removeItem('kirana_cached_user');
  window.location.href = '/';
}

document.addEventListener('DOMContentLoaded', () => {
  initTheme();
  updateNetBtn();
  const brand = document.getElementById('brandTitle');
  if (brand) brand.addEventListener('click', handleBrandTap);
});
