(() => {
  const storageKey = "ferroviere-theme";
  const root = document.documentElement;
  let choices = [];

  function applyTheme(theme) {
    root.dataset.theme = theme;
    for (const choice of choices) choice.checked = choice.value === theme;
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
    const switcher = document.getElementById("theme-switch");
    choices = switcher.querySelectorAll("input");
    applyTheme(root.dataset.theme);
    switcher.hidden = false;
    switcher.addEventListener("change", (event) => {
      const theme = event.target.value;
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
