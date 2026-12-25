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
    prefs = { theme: legacy || "system" };
  }

  // styles/base.css starts in monospace; only a saved other choice needs setting.
  if (prefs.appFont === "system") {
    document.documentElement.style.setProperty("--font", "system-ui, sans-serif");
  } else if (prefs.appFont === "serif") {
    document.documentElement.style.setProperty("--font", 'Georgia, "Times New Roman", serif');
  }

  var theme = prefs.theme;
  var systemDark = false;
  try {
    systemDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  } catch (e) {}

  var root = document.documentElement;
  root.dataset.theme = theme === "dark" || theme === "light" ? theme : systemDark ? "dark" : "light";
  root.dataset.accent = typeof prefs.accent === "string" ? prefs.accent : "red";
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
    attributeFilter: ["data-theme", "style"],
  });
  window.addEventListener("load", paint);
})();
