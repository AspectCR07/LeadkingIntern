// Runs before the first paint so a dark screen never flashes white.
document.documentElement.dataset.theme = localStorage.getItem('theme') || 'light';
