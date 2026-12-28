// The app's colours, light or dark (Settings, Theme): the system's unless one is chosen. style.css gives each colour as
// light-dark(), which follows the page's color-scheme, so choosing one only sets that. The choice is
// kept here too (localStorage), and index.html's head sets it before the page is drawn; settings.json has the last
// word (wiring.js).
const THEME_KEY = "acrmg.theme";
export function setTheme(theme) {
  document.documentElement.style.colorScheme = theme === "light" || theme === "dark" ? theme : "";
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch (_) {} // no storage: the settings have it
}
