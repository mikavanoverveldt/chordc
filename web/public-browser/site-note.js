// Closes the note about the site and remembers that. Loaded in <head>, so a
// dismissed note is never painted. A file, because the CSP forbids inline scripts.
(function () {
  var KEY = "chordc.siteNoteClosed";
  function close() {
    document.documentElement.classList.add("site-note-closed");
  }
  try {
    if (localStorage.getItem(KEY)) close();
  } catch (e) {}
  document.addEventListener("click", function (event) {
    if (!event.target.closest(".site-note button")) return;
    close();
    try {
      localStorage.setItem(KEY, "1");
    } catch (e) {} // closed until the page is reloaded
  });
})();
