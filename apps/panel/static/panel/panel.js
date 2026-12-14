(function () {
  // ------------------------------------------------------------- markdown + icons
  var ARTICLE_OPTS = { ADD_TAGS: ["video", "source"], ADD_ATTR: ["controls", "preload", "poster", "playsinline"] };

  // article media are relative paths written inside article/: resolve them against the media URL; remote media is dropped
  function localizeMedia(el) {
    var base = el.dataset.base || "/";
    el.querySelectorAll("img[src], video[src], source[src], video[poster]").forEach(function (n) {
      ["src", "poster"].forEach(function (a) {
        var v = n.getAttribute(a);
        if (!v) return;
        if (/^(https?:)?\/\//i.test(v)) {
          n.remove();
          return;
        }
        if (!/^(data:|\/)/i.test(v)) n.setAttribute(a, new URL(v, location.origin + base).pathname);
      });
    });
  }

  function renderMarkdown(root) {
    root.querySelectorAll("[data-md]:not([data-done])").forEach(function (el) {
      el.dataset.done = "1";
      if (!window.marked || !window.DOMPurify) return;
      var article = el.hasAttribute("data-article");
      el.innerHTML = DOMPurify.sanitize(marked.parse(el.textContent), article ? ARTICLE_OPTS : undefined);
      if (article) localizeMedia(el);
    });
    root.querySelectorAll("pre code:not([data-hl])").forEach(function (c) {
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

  // ------------------------------------------------- flow: keep state across OOB swaps
  var kept = {}; // id of <details data-keep> -> open
  var pending = false;

  function restoreFlow() {
    document.querySelectorAll("details[data-keep][id]").forEach(function (d) {
      if (d.id in kept && d.open !== kept[d.id]) d.open = kept[d.id];
    });
  }

  function schedule() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(function () {
      pending = false;
      enhance();
      restoreFlow();
    });
  }

  window.flowParam = function (id, attr) {
    var el = document.getElementById(id);
    return el ? el.getAttribute(attr) || "" : "";
  };

  // "toggle" does not bubble: listen in the capture phase
  document.addEventListener(
    "toggle",
    function (e) {
      var d = e.target;
      if (d.matches && d.matches("details[data-keep][id]")) kept[d.id] = d.open;
    },
    true
  );

  // ------------------------------------------- flow scroll: follow the end, or stay put
  // follow = the user is at the bottom, so everything new scrolls into view.
  // Not following = nothing may move: after every layout change the element that was at the
  // top of the view goes back to the same offset. The browser's own anchoring cannot do this
  // because the poller replaces the flow's nodes. settle() is the only writer of scroll position.
  var fs = null;
  var jumpBtn = null;
  var follow = true;
  var anchor = null; // {id, off}: element at the top of the view and its distance from the top
  var mine = -1; // scroll position we set ourselves: its scroll event is not the user
  var quiet = 0; // scroll events caused by a swap (layout clamp) are ignored until this time
  var picking = false;

  function atEnd() {
    return fs.scrollHeight - fs.scrollTop - fs.clientHeight < 60;
  }

  function pickAnchor() {
    picking = false;
    var top = fs.getBoundingClientRect().top;
    var best = null;
    var bestBottom = Infinity;
    fs.querySelectorAll("#flow [id]").forEach(function (el) {
      var r = el.getBoundingClientRect(); // zero rect = inside a closed <details>: skipped by the test below
      if (r.bottom > top + 1 && r.bottom < bestBottom) {
        best = el;
        bestBottom = r.bottom;
      }
    });
    anchor = best ? { id: best.id, off: best.getBoundingClientRect().top - top } : null;
  }

  function settle() {
    if (!fs) return;
    if (follow) {
      fs.scrollTop = fs.scrollHeight;
    } else {
      var el = anchor && document.getElementById(anchor.id);
      if (!el) return pickAnchor();
      var d = el.getBoundingClientRect().top - fs.getBoundingClientRect().top - anchor.off;
      if (Math.abs(d) > 0.5) fs.scrollTop += d;
    }
    mine = fs.scrollTop;
  }

  function onFlowScroll() {
    if (fs.scrollTop === mine || performance.now() < quiet) return;
    follow = atEnd();
    jumpBtn.hidden = follow;
    if (!picking) {
      picking = true;
      requestAnimationFrame(pickAnchor);
    }
  }

  function initFlowScroll() {
    fs = document.getElementById("flow-scroll");
    jumpBtn = document.getElementById("jump-bottom");
    var col = fs && fs.querySelector(".ws-col");
    if (!fs || !jumpBtn || !col) {
      fs = null;
      return;
    }
    var ro = new ResizeObserver(settle); // runs after layout and before paint: no visible jump
    ro.observe(col); // the stable column, NOT #flow (it is replaced every second)
    ro.observe(fs); // the viewport itself changes size too (strip <-> composer)
    fs.addEventListener("scroll", onFlowScroll, { passive: true });
    jumpBtn.addEventListener("click", function () {
      follow = true;
      jumpBtn.hidden = true;
      settle();
    });
  }

  document.body.addEventListener("htmx:beforeSwap", function (e) {
    if (e.detail.shouldSwap) quiet = performance.now() + 150;
  });

  // ------------------------------------------------------------------ uploads
  function csrfToken() {
    var h = document.body.getAttribute("hx-headers");
    return h ? JSON.parse(h)["X-CSRFToken"] : "";
  }

  function uploadFiles(files, inp) {
    var target = document.querySelector(inp.dataset.target);
    var field = inp.dataset.field || "upload";
    var formId = inp.dataset.form || "";
    Array.from(files).forEach(function (file) {
      var fd = new FormData();
      fd.append("file", file);
      fd.append("field", field);
      fetch(inp.dataset.chatUpload, { method: "POST", body: fd, headers: { "X-CSRFToken": csrfToken() } })
        .then(function (r) {
          var trig = r.headers.get("HX-Trigger");
          if (trig) {
            try {
              var obj = JSON.parse(trig);
              if (obj.toast) window.toast(obj.toast.text, obj.toast.kind);
            } catch (err) {}
          }
          return r.ok ? r.text() : "";
        })
        .then(function (html) {
          if (!html || !target) return;
          target.insertAdjacentHTML("beforeend", html);
          if (formId) {
            var added = target.lastElementChild;
            if (added) {
              added.querySelectorAll("input[type='hidden']").forEach(function (h) {
                h.setAttribute("form", formId);
              });
            }
          }
          enhance();
        })
        .catch(function () {
          window.toast("آپلود ناموفق بود", "error");
        });
    });
  }
  window.uploadFiles = uploadFiles;

  document.addEventListener("change", function (e) {
    var inp = e.target.closest("[data-chat-upload]");
    if (!inp) return;
    uploadFiles(inp.files || [], inp);
    inp.value = "";
  });

  // ---------------------------------------------------- voice -> WAV 16kHz mono
  var REC_MAX_S = 540; // ~17MB WAV, under the 18MB upload cap
  var rec = null;

  function wavFromBuffer(buf) {
    var data = buf.getChannelData(0);
    var n = data.length;
    var v = new DataView(new ArrayBuffer(44 + n * 2));
    function str(o, s) {
      for (var i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i));
    }
    str(0, "RIFF");
    v.setUint32(4, 36 + n * 2, true);
    str(8, "WAVE");
    str(12, "fmt ");
    v.setUint32(16, 16, true);
    v.setUint16(20, 1, true); // PCM
    v.setUint16(22, 1, true); // mono
    v.setUint32(24, buf.sampleRate, true);
    v.setUint32(28, buf.sampleRate * 2, true);
    v.setUint16(32, 2, true);
    v.setUint16(34, 16, true);
    str(36, "data");
    v.setUint32(40, n * 2, true);
    for (var i = 0; i < n; i++) {
      var s = Math.max(-1, Math.min(1, data[i]));
      v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Blob([v], { type: "audio/wav" });
  }

  function toWav16k(blob) {
    return blob
      .arrayBuffer()
      .then(function (ab) {
        var AC = window.AudioContext || window.webkitAudioContext;
        var ctx = new AC();
        return ctx.decodeAudioData(ab).then(function (decoded) {
          ctx.close();
          var off = new OfflineAudioContext(1, Math.ceil(decoded.duration * 16000), 16000);
          var src = off.createBufferSource();
          src.buffer = decoded;
          src.connect(off.destination); // stereo is down-mixed to the 1-channel destination
          src.start();
          return off.startRendering();
        });
      })
      .then(wavFromBuffer);
  }

  function stopRec() {
    if (rec && rec.mr.state !== "inactive") rec.mr.stop();
  }

  function startRec(btn) {
    var form = btn.closest("form");
    var inp = form ? form.querySelector("[data-chat-upload]") : null;
    if (!inp || !navigator.mediaDevices || !window.MediaRecorder) {
      window.toast("مرورگر ضبط صوت را پشتیبانی نمی‌کند", "error");
      return;
    }
    navigator.mediaDevices
      .getUserMedia({ audio: true })
      .then(function (stream) {
        var chunks = [];
        var mr = new MediaRecorder(stream);
        var t0 = Date.now();
        var clock = btn.parentElement.querySelector("[data-rec-time]");
        rec = {
          mr: mr,
          timer: setInterval(function () {
            var s = Math.floor((Date.now() - t0) / 1000);
            if (clock) clock.textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
            if (s >= REC_MAX_S) stopRec();
          }, 500),
        };
        btn.dataset.recording = "1";
        if (clock) clock.hidden = false;
        mr.ondataavailable = function (e) {
          if (e.data.size) chunks.push(e.data);
        };
        mr.onstop = function () {
          clearInterval(rec.timer);
          rec = null;
          stream.getTracks().forEach(function (t) {
            t.stop();
          });
          delete btn.dataset.recording;
          if (clock) {
            clock.hidden = true;
            clock.textContent = "0:00";
          }
          toWav16k(new Blob(chunks, { type: mr.mimeType || "audio/webm" }))
            .then(function (wav) {
              var name = "voice-" + new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-") + ".wav";
              uploadFiles([new File([wav], name, { type: "audio/wav" })], inp);
            })
            .catch(function () {
              window.toast("تبدیل صدا ناموفق بود", "error");
            });
        };
        mr.start(1000);
      })
      .catch(function () {
        window.toast("دسترسی به میکروفون داده نشد", "error");
      });
  }

  // ------------------------------------------------------------------ composer
  function grow(ta) {
    ta.style.height = "auto";
    var max = parseFloat(getComputedStyle(ta).maxHeight) || 9999;
    ta.style.height = Math.min(ta.scrollHeight, max) + "px";
  }

  function resetComposer(form) {
    var ta = form.querySelector("[data-autogrow]");
    if (ta) {
      ta.value = "";
      grow(ta);
    }
    var chips = form.querySelector(".composer-chips");
    if (chips) chips.innerHTML = "";
  }

  document.addEventListener("input", function (e) {
    if (e.target.matches && e.target.matches("[data-autogrow]")) grow(e.target);
  });

  document.addEventListener("keydown", function (e) {
    var ta = e.target.closest && e.target.closest("[data-autogrow]");
    if (ta && e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      var btn = ta.form.querySelector("button[type=submit]");
      if (!btn || !btn.disabled) ta.form.requestSubmit(btn || undefined);
      return;
    }
    var pm = document.getElementById("preview-modal");
    if (!pm) return;
    if (e.key === "Escape") {
      pm.remove();
    } else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.target.closest("input, textarea")) {
      var nav = pm.querySelector(e.key === "ArrowLeft" ? "[data-nav=next]" : "[data-nav=prev]"); // RTL
      if (nav) nav.click();
    }
  });

  // ------------------------------------------------------------------ clicks
  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-theme-toggle]")) {
      applyTheme(document.documentElement.dataset.theme.endsWith("dark") ? "light" : "dark");
    }
    var rm = e.target.closest("[data-remove-chip]");
    if (rm) rm.closest("[data-chip]").remove();

    var rb = e.target.closest("[data-rec]");
    if (rb) {
      if (rec) stopRec();
      else startRec(rb);
    }

    var p = e.target.closest("[data-preview]");
    if (p) {
      var ws = document.querySelector("[data-preview-url]");
      if (ws && window.htmx) {
        htmx.ajax("GET", ws.dataset.previewUrl + "?ref=" + encodeURIComponent(p.dataset.preview), {
          target: "#modal-slot",
          swap: "innerHTML",
        });
      }
    }
    if (e.target.closest("[data-preview-close]")) {
      var pm = document.getElementById("preview-modal");
      if (pm) pm.remove();
    }
    if (e.target.closest("[data-tree-toggle]")) {
      var w = document.querySelector(".ws");
      if (w) w.classList.toggle("tree-open");
    }
    var st = e.target.closest("[data-scroll-to]");
    if (st) {
      var t = document.querySelector(st.dataset.scrollTo);
      if (t) t.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });

  // ------------------------------------------------------------------ htmx hooks
  document.addEventListener("DOMContentLoaded", function () {
    applyTheme(document.documentElement.dataset.theme.endsWith("dark") ? "dark" : "light");
    enhance();
    document.querySelectorAll("[data-autogrow]").forEach(grow);
    restoreFlow();
    initFlowScroll();
  });
  document.body.addEventListener("htmx:afterSettle", function () {
    enhance();
  });
  if (window.htmx) htmx.onLoad(schedule); // after htmx processed new (also OOB) content
  document.body.addEventListener("htmx:afterRequest", function (e) {
    var c = document.getElementById("composer");
    var cfg = e.detail.requestConfig || {};
    if (
      c &&
      c.dataset.mode === "chat" &&
      e.detail.successful &&
      cfg.path === c.getAttribute("hx-post") &&
      !e.detail.xhr.getResponseHeader("HX-Retarget") // the stale-cache modal is not a send
    ) {
      resetComposer(c);
    }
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
})();
