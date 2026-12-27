// Apply the saved/system colour scheme before first paint (avoids a light flash in dark mode).
// Kept as an external file so the production CSP can stay `script-src 'self'`.
(function () {
  try {
    var pref = localStorage.getItem('qq-theme') || 'system';
    var dark = pref === 'dark' || (pref === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches);
    if (dark) document.documentElement.classList.add('dark');
  } catch {
    /* storage unavailable: keep the default light theme */
  }
})();
