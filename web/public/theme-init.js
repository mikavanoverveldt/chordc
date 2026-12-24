/*
 * Pre-paint theme bootstrap.  The CSP forbids inline scripts, so this tiny
 * external file runs before the React bundle and applies the localStorage
 * mirror.  It never touches the server; bad data is ignored.
 */
(function () {
  var KEY = "chordc.preferences.v1";
  var prefs = null;
  try {
    var raw = localStorage.getItem(KEY);
    if (raw) prefs = JSON.parse(raw);
  } catch (e) {
    prefs = null;
  }
  if (!prefs || typeof prefs !== "object") {
    var legacy = null;
    try {
      legacy = localStorage.getItem("chordc.theme");
    } catch (e) {}
    prefs = { theme: legacy || "system", customThemes: [] };
  }

  // styles/base.css starts in monospace; only a saved other choice needs setting.
  if (prefs.appFont === "system") {
    document.documentElement.style.setProperty("--font", "system-ui, sans-serif");
  } else if (prefs.appFont === "serif") {
    document.documentElement.style.setProperty("--font", 'Georgia, "Times New Roman", serif');
  }

  var theme = typeof prefs.theme === "string" ? prefs.theme : "system";
  var themes = Array.isArray(prefs.customThemes) ? prefs.customThemes : [];
  var custom = null;
  for (var i = 0; i < themes.length; i += 1) {
    if (themes[i] && themes[i].id === theme) custom = themes[i];
  }
  var systemDark = false;
  try {
    systemDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  } catch (e) {}
  var base =
    theme === "dark"
      ? "dark"
      : theme === "light"
        ? "light"
        : custom && custom.base === "dark"
          ? "dark"
          : systemDark
            ? "dark"
            : "light";

  var root = document.documentElement;
  root.dataset.theme = base;
  root.dataset.themeId = theme;
  if (custom && custom.tokens && typeof custom.tokens === "object") {
    var tokens = [
      "--bg", "--surface", "--surface-2", "--border", "--text", "--text-muted",
      "--accent", "--accent-text", "--danger", "--warning", "--success",
      "--editor-bg", "--editor-gutter", "--editor-selection", "--preview-backdrop",
      "--syn-chord", "--syn-section", "--syn-comment", "--syn-annotation",
      "--syn-frontmatter", "--syn-repeat", "--syn-marker"
    ];
    for (var j = 0; j < tokens.length; j += 1) {
      var value = custom.tokens[tokens[j]];
      if (typeof value === "string" && /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(value)) {
        root.style.setProperty(tokens[j], value);
      }
    }
  }
})();

// Phones and tablets: home-screen install and a system bar in the page colour.
// Added here so a desktop browser never sees a manifest or offers to install.
(function () {
  if (!window.matchMedia || !window.matchMedia("(pointer: coarse)").matches) return;
  // The app may sit under a sub-path: the files are next to this script.
  var base = document.currentScript.src.replace(/theme-init\.js.*$/, "");
  function add(tag, attributes) {
    var node = document.createElement(tag);
    for (var name in attributes) node.setAttribute(name, attributes[name]);
    return document.head.appendChild(node);
  }
  add("link", { rel: "manifest", href: base + "manifest.webmanifest" });
  add("link", { rel: "apple-touch-icon", href: base + "icon-180.png" });
  add("meta", { name: "mobile-web-app-capable", content: "yes" });
  add("meta", { name: "apple-mobile-web-app-capable", content: "yes" });
  add("meta", { name: "apple-mobile-web-app-title", content: "chordc" });
  var color = add("meta", { name: "theme-color" });
  var root = document.documentElement;
  function paint() {
    var bg = getComputedStyle(root).getPropertyValue("--bg").trim();
    if (bg) color.setAttribute("content", bg);
  }
  new MutationObserver(paint).observe(root, {
    attributes: true,
    attributeFilter: ["data-theme", "data-theme-id", "style"],
  });
  window.addEventListener("load", paint);
})();
