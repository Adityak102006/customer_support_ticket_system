(function () {
  "use strict";

  // Mobile navigation rail drawer
  const rail = document.getElementById("nav-rail");
  const openBtn = document.getElementById("rail-open");
  const closeBtn = document.getElementById("rail-close");
  const backdrop = document.getElementById("rail-backdrop");

  function setRailOpen(open) {
    if (!rail || !backdrop) return;
    rail.classList.toggle("is-open", open);
    backdrop.hidden = !open;
    if (openBtn) openBtn.setAttribute("aria-expanded", String(open));
  }

  if (openBtn) openBtn.addEventListener("click", () => setRailOpen(true));
  if (closeBtn) closeBtn.addEventListener("click", () => setRailOpen(false));
  if (backdrop) backdrop.addEventListener("click", () => setRailOpen(false));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") setRailOpen(false);
  });

  // Dismissible flash notices
  document.querySelectorAll(".flash-dismiss").forEach((btn) => {
    btn.addEventListener("click", () => {
      const box = btn.closest(".flash");
      if (box) box.remove();
    });
  });

  // Category -> default priority auto-selection on Submit Ticket
  const categorySelect = document.getElementById("category_id");
  const prioritySelect = document.getElementById("priority_id");
  const categoryHint = document.getElementById("category-hint");
  const priorityHint = document.getElementById("priority-hint");

  if (categorySelect && prioritySelect) {
    let priorityManuallyChanged = false;
    prioritySelect.addEventListener("change", () => {
      priorityManuallyChanged = true;
      if (priorityHint) priorityHint.textContent = "Custom priority override selected.";
    });

    categorySelect.addEventListener("change", () => {
      const opt = categorySelect.options[categorySelect.selectedIndex];
      if (!opt || !opt.value) return;

      const desc = opt.getAttribute("data-description");
      const defId = opt.getAttribute("data-default-priority");
      const defName = opt.getAttribute("data-default-priority-name");

      if (categoryHint && desc) categoryHint.textContent = desc;
      if (defId && (!priorityManuallyChanged || !prioritySelect.value)) {
        prioritySelect.value = defId;
        if (priorityHint && defName) {
          priorityHint.textContent = "Auto-selected category default (" + defName + "). You may change it.";
        }
      }
    });
  }

  // ER diagram switcher, zoom, and drag-to-pan
  const switchBtns = document.querySelectorAll("[data-diagram-switch]");
  const imgLogical = document.getElementById("img-logical");
  const imgPhysical = document.getElementById("img-physical");
  const expLogical = document.getElementById("export-links-logical");
  const expPhysical = document.getElementById("export-links-physical");
  const caption = document.getElementById("diagram-caption");
  const panel = document.getElementById("panel-diagram");
  const viewport = document.getElementById("diagram-viewport");
  const stage = document.getElementById("diagram-stage");
  const zoomReadout = document.getElementById("zoom-readout");
  const zoomInBtn = document.getElementById("zoom-in");
  const zoomOutBtn = document.getElementById("zoom-out");
  const zoomResetBtn = document.getElementById("zoom-reset");

  if (switchBtns.length && stage && viewport) {
    const captions = {
      logical:
        "<strong>Logical Model:</strong> Entities, 5 logical attributes each, PK/FK/UQ identifiers, and Crow's Foot cardinality &amp; optionality — no database-specific data types.",
      physical:
        "<strong>Physical Model:</strong> PostgreSQL 17 tables, exact column types, CHECK constraints, secondary B-tree indexes, and ON DELETE referential actions.",
    };

    let zoom = 100;

    function applyZoom(nextZoom) {
      zoom = Math.max(60, Math.min(220, nextZoom));
      stage.style.width = zoom + "%";
      if (zoomReadout) zoomReadout.textContent = zoom + "%";
    }

    switchBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const model = btn.getAttribute("data-diagram-switch");
        const isLogical = model === "logical";

        switchBtns.forEach((other) => {
          const active = other === btn;
          other.classList.toggle("is-active", active);
          other.setAttribute("aria-selected", String(active));
        });

        if (imgLogical) imgLogical.hidden = !isLogical;
        if (imgPhysical) imgPhysical.hidden = isLogical;
        if (expLogical) expLogical.hidden = !isLogical;
        if (expPhysical) expPhysical.hidden = isLogical;
        if (caption) caption.innerHTML = captions[model] || "";
        if (panel) panel.setAttribute("aria-labelledby", "tab-" + model);

        const url = new URL(window.location.href);
        url.searchParams.set("model", model);
        window.history.replaceState({}, "", url.toString());
        applyZoom(100);
        viewport.scrollTo(0, 0);
      });
    });

    if (zoomInBtn) zoomInBtn.addEventListener("click", () => applyZoom(zoom + 25));
    if (zoomOutBtn) zoomOutBtn.addEventListener("click", () => applyZoom(zoom - 25));
    if (zoomResetBtn) {
      zoomResetBtn.addEventListener("click", () => {
        applyZoom(100);
        viewport.scrollTo(0, 0);
      });
    }

    let dragging = false;
    let startX = 0;
    let startY = 0;
    let scrollLeft = 0;
    let scrollTop = 0;

    viewport.addEventListener("mousedown", (e) => {
      if (e.button !== 0 || zoom <= 100) return;
      dragging = true;
      viewport.classList.add("is-dragging");
      startX = e.pageX - viewport.offsetLeft;
      startY = e.pageY - viewport.offsetTop;
      scrollLeft = viewport.scrollLeft;
      scrollTop = viewport.scrollTop;
    });

    window.addEventListener("mouseup", () => {
      dragging = false;
      viewport.classList.remove("is-dragging");
    });

    viewport.addEventListener("mousemove", (e) => {
      if (!dragging) return;
      e.preventDefault();
      const x = e.pageX - viewport.offsetLeft;
      const y = e.pageY - viewport.offsetTop;
      viewport.scrollLeft = scrollLeft - (x - startX);
      viewport.scrollTop = scrollTop - (y - startY);
    });
  }
})();
