/**
 * Toggles the theme (dark / light mode) when user clicks on the theme icon.
 * - Adding light-mode class -> changes the color variables in theme.css to light color
 * - Removing light-mode class -> goes back to dark mode colors set in root
 * - Saves the user's preference in localStorage
 * - Syncs theme across multiple tabs
 */

document.addEventListener('DOMContentLoaded', () => {
  const html = document.documentElement;
  const themeIcon = document.querySelector('.theme-icon');
  const navTopBar = document.querySelector('.topbar-nav');
  if (!themeIcon) return;

  const darkModeIcon = themeIcon.dataset.darkModeSrc || themeIcon.src;
  const lightModeIcon = themeIcon.dataset.lightModeSrc;

  // apply saved theme so user preference persists between sessions
  const savedTheme = localStorage.getItem('theme');
  const isLight = savedTheme === 'light';
  html.classList.toggle('light-mode', isLight);
  themeIcon.src = isLight ? lightModeIcon : darkModeIcon;
  themeIcon.classList.toggle('light', isLight);
  navTopBar.classList.toggle('light', isLight);

  themeIcon.addEventListener('click', () => {
    // store preference each time user toggles
    const nowLight = html.classList.toggle('light-mode');
    themeIcon.classList.toggle('light');
    navTopBar.classList.toggle('light');
    newTheme = nowLight ? 'light' : 'dark';
    localStorage.setItem('theme', nowLight ? 'light' : 'dark');
    themeIcon.src = nowLight ? lightModeIcon : darkModeIcon;
    window.CURRENT_THEME = newTheme;

    window.dispatchEvent(new StorageEvent('storage', { key: 'theme', newValue: newTheme }));
  });

  // sync preference across open tabs
  window.addEventListener('storage', (e) => {
    if (e.key === 'theme') {
      const isLight = e.newValue === 'light';
      html.classList.toggle('light-mode', isLight);
      themeIcon.classList.toggle('light', isLight);
      navTopBar.classList.toggle('light', isLight);
      themeIcon.src = isLight ? lightModeIcon : darkModeIcon;
      window.CURRENT_THEME = isLight ? 'light' : 'dark';
    }
  });
});

window.CURRENT_THEME = localStorage.getItem('theme') || 'dark';