(() => {
  const storageKey = "ferroviere-theme";
  const root = document.documentElement;
  let toggle;

  function applyTheme(theme) {
    root.dataset.theme = theme;
    toggle?.setAttribute("aria-pressed", String(theme === "light"));
  }

  function restoreTheme() {
    try {
      applyTheme(localStorage.getItem(storageKey) === "light" ? "light" : "dark");
    } catch {
      applyTheme(root.dataset.theme || "dark");
    }
  }

  restoreTheme();

  document.addEventListener("DOMContentLoaded", () => {
    toggle = document.getElementById("theme-toggle");
    applyTheme(root.dataset.theme);
    toggle.hidden = false;
    toggle.addEventListener("click", () => {
      const theme = root.dataset.theme === "light" ? "dark" : "light";
      applyTheme(theme);
      try {
        localStorage.setItem(storageKey, theme);
      } catch {
        // The current page can still change theme when storage is disabled.
      }
    });
  });

  window.addEventListener("pageshow", restoreTheme);
  window.addEventListener("storage", (event) => {
    if (event.key === storageKey || event.key === null) restoreTheme();
  });
})();
