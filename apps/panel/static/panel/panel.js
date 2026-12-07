(function () {
  function renderMarkdown(root) {
    root.querySelectorAll("[data-md]:not([data-done])").forEach((el) => {
      el.dataset.done = "1";
      if (!window.marked || !window.DOMPurify) return;
      el.innerHTML = DOMPurify.sanitize(marked.parse(el.textContent));
    });
    root.querySelectorAll("pre code:not([data-hl])").forEach((c) => {
      c.dataset.hl = "1";
      if (window.hljs) hljs.highlightElement(c);
    });
  }

  function enhance(root) {
    root = root || document;
    renderMarkdown(root);
    if (window.lucide) {
      try {
        lucide.createIcons({ attrs: { "stroke-width": 1.5 } });
      } catch (e) {
        /* an unknown icon name must not break the page */
      }
    }
  }

  function applyTheme(t) {
    document.documentElement.dataset.theme = "slidegen-" + t;
    localStorage.setItem("theme", t);
    var light = document.getElementById("hl-light");
    var dark = document.getElementById("hl-dark");
    if (light) light.disabled = t === "dark";
    if (dark) dark.disabled = t !== "dark";
  }

  window.toast = function (text, kind) {
    var slot = document.getElementById("toast-slot");
    if (!slot) return;
    var el = document.createElement("div");
    el.className =
      "alert " +
      ({ error: "alert-error", success: "alert-success", warning: "alert-warning" }[kind] || "");
    el.textContent = text;
    slot.appendChild(el);
    setTimeout(function () {
      el.remove();
    }, 6000);
  };

  document.addEventListener("DOMContentLoaded", function () {
    applyTheme(document.documentElement.dataset.theme.endsWith("dark") ? "dark" : "light");
    enhance();
  });
  document.body.addEventListener("htmx:afterSettle", function () {
    enhance();
  });
  document.body.addEventListener("toast", function (e) {
    window.toast(e.detail.text, e.detail.kind);
  });
  document.body.addEventListener("htmx:responseError", function (e) {
    window.toast("خطا " + e.detail.xhr.status, "error");
  });
  document.body.addEventListener("htmx:sendError", function () {
    window.toast("ارتباط با سرور برقرار نشد", "error");
  });
  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-theme-toggle]")) {
      applyTheme(document.documentElement.dataset.theme.endsWith("dark") ? "light" : "dark");
    }
  });
})();
