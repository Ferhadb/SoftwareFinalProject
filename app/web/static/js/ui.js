/**
 * SpendSmart UI helpers: toasts, the confirm dialog, the "Okydoky" button
 * state, the new-line highlight and one small easter egg.
 */
const SpendSmartUI = (() => {
  const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }

  // --- Toasts ---
  function toast(message, { type = "ok", okydoky = type === "ok", duration = 2800 } = {}) {
    const box = document.getElementById("toasts");
    if (!box) return;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    const seal = type === "error" ? "!" : "✓";
    const lead = okydoky ? "<b>Okydoky</b> — " : "";
    el.innerHTML = `<span class="seal" aria-hidden="true">${seal}</span><span>${lead}${escapeHtml(message)}</span>`;
    box.appendChild(el);
    while (box.children.length > 3) box.firstElementChild.remove();
    setTimeout(() => {
      el.classList.add("leaving");
      setTimeout(() => el.remove(), 240);
    }, type === "error" ? Math.max(duration, 4500) : duration);
  }

  const error = (message) => toast(message, { type: "error" });

  // --- "Okydoky" on a button after its action worked ---
  function okydoky(btn, ms = 1400) {
    if (!btn || btn.classList.contains("is-okydoky")) return;
    const original = btn.innerHTML;
    btn.classList.add("is-okydoky");
    btn.innerHTML = `<span class="oky">Okydoky <span aria-hidden="true">✓</span></span>`;
    setTimeout(() => {
      btn.classList.remove("is-okydoky");
      btn.innerHTML = original;
    }, ms);
  }

  // --- Mark a freshly added receipt line: a soft glow and a small tag that fades ---
  function markNew(el) {
    if (!el) return false;
    el.querySelector(".oky-tag")?.remove();
    el.classList.remove("is-new");
    void el.offsetWidth; // restart the animation
    el.classList.add("is-new");
    const tag = document.createElement("span");
    tag.className = "oky-tag";
    tag.setAttribute("aria-hidden", "true");
    tag.textContent = "Okydoky";
    // Sits next to the category, so it never covers the edit and delete buttons
    (el.querySelector(".item-cat") || el).appendChild(tag);
    setTimeout(() => tag.remove(), 3300);
    return true;
  }

  // --- Confirm dialog: a native <dialog> opened with showModal(), so the page
  //     behind it is inert, focus stays inside and Escape cancels. Resolves true or false ---
  let openDialog = null;

  function confirmDialog({ title, body = "", confirmText = "Confirm", danger = false }) {
    if (openDialog) return openDialog; // never stack a second dialog on top
    openDialog = new Promise((resolve) => {
      const dlg = document.createElement("dialog");
      dlg.className = "confirm";
      dlg.setAttribute("aria-labelledby", "confirm-title");
      dlg.setAttribute("aria-describedby", "confirm-text");
      dlg.innerHTML = `
        <div class="modal-content">
          <div class="modal-head"><h3 class="modal-title" id="confirm-title">${escapeHtml(title)}</h3></div>
          <div class="modal-body"><p class="confirm-text" id="confirm-text">${escapeHtml(body)}</p></div>
          <div class="modal-foot">
            <button type="button" class="btn btn-secondary" data-answer="no" autofocus>Cancel</button>
            <button type="button" class="btn ${danger ? "btn-danger" : "btn-primary"}" data-answer="yes">${escapeHtml(confirmText)}</button>
          </div>
        </div>`;
      const previous = document.activeElement;
      let answer = false;

      dlg.addEventListener("click", (e) => {
        if (e.target === dlg) return dlg.close(); // click on the backdrop
        const b = e.target.closest("[data-answer]");
        if (b) { answer = b.dataset.answer === "yes"; dlg.close(); }
      });
      dlg.addEventListener("cancel", () => { answer = false; }); // Escape
      dlg.addEventListener("close", () => {
        dlg.remove();
        openDialog = null;
        if (previous && previous.focus) previous.focus();
        resolve(answer);
      });

      document.body.appendChild(dlg);
      dlg.showModal();
    });
    return openDialog;
  }

  function rand(min, max) { return min + Math.random() * (max - min); }

  // --- Easter egg: tap the logo five times, petals ride the wind once ---
  let taps = [];
  let falling = false;

  function petals() {
    if (falling || reducedMotion()) return;
    falling = true;
    const made = [];
    for (let i = 0; i < 34; i++) {
      const p = document.createElement("span");
      p.className = "petal";
      p.style.left = `${rand(-5, 100)}vw`;
      p.style.setProperty("--s", `${rand(9, 15).toFixed(0)}px`);
      p.style.setProperty("--t", `${rand(6, 10).toFixed(1)}s`);
      p.style.setProperty("--d", `${rand(0, 2.6).toFixed(2)}s`);
      p.style.setProperty("--sway", `${rand(20, 70).toFixed(0)}px`);
      p.style.setProperty("--drift", `${rand(60, 220).toFixed(0)}px`);
      document.body.appendChild(p);
      made.push(p);
    }
    setTimeout(() => { made.forEach((p) => p.remove()); falling = false; }, 13500);
  }

  function onLogoClick(e) {
    const logo = e.target.closest(".brand, .brand-mark");
    if (!logo) return;
    // On the dashboard the logo links to the page you are already on; count taps instead of reloading.
    if (logo.closest("a.brand") && location.pathname === "/") e.preventDefault();
    const now = Date.now();
    taps = taps.filter((t) => now - t < 3000);
    taps.push(now);
    if (taps.length >= 5) { taps = []; petals(); }
  }

  document.addEventListener("click", onLogoClick);
  
  return { toast, error, okydoky, markNew, confirm: confirmDialog, petals, escapeHtml };
})();
