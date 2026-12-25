(function () {
  "use strict";

  const PAGE_SIZE = 30;
  const STORAGE_KEY = "remotescope_saved_ids_v1";

  const state = {
    jobs: [],
    meta: null,
    search: "",
    category: "All",
    source: "all",
    worldwide: false,
    hasSalary: false,
    contractsOnly: false,
    savedOnly: false,
    visibleCount: PAGE_SIZE,
    savedIds: new Set()
  };

  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
    if (Array.isArray(raw)) state.savedIds = new Set(raw);
  } catch (_e) {
    state.savedIds = new Set();
  }

  const els = {
    statTotal: document.getElementById("stat-total"),
    statSalary: document.getElementById("stat-salary"),
    statWorldwide: document.getElementById("stat-worldwide"),
    statContracts: document.getElementById("stat-contracts"),
    updatedStamp: document.getElementById("updated-stamp"),
    search: document.getElementById("search-input"),
    sourceSelect: document.getElementById("source-select"),
    toggleWorldwide: document.getElementById("toggle-worldwide"),
    toggleSalary: document.getElementById("toggle-salary"),
    toggleContract: document.getElementById("toggle-contract"),
    headerSavedBtn: document.getElementById("btn-saved-filter"),
    headerSavedCount: document.getElementById("saved-count"),
    categoriesRow: document.getElementById("categories-row"),
    resultsSummary: document.getElementById("results-summary"),
    clearFiltersBtn: document.getElementById("btn-clear-filters"),
    copyDigestBtn: document.getElementById("btn-copy-digest"),
    jobsList: document.getElementById("jobs-list"),
    loadMoreWrap: document.getElementById("load-more-wrap"),
    loadMoreBtn: document.getElementById("btn-load-more"),
    sourcesGrid: document.getElementById("sources-grid"),
    newsletterCard: document.getElementById("newsletter-card"),
    sponsorCard: document.getElementById("sponsor-card"),
    toast: document.getElementById("toast")
  };

  let toastTimer = null;

  function showToast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.remove("show"), 2400);
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function relativeDate(iso) {
    const t = Date.parse(iso);
    if (!Number.isFinite(t)) return (iso || "").slice(0, 10);
    const diffMs = Date.now() - t;
    const hrs = Math.floor(diffMs / 36e5);
    if (hrs < 1) return "Just now";
    if (hrs < 24) return hrs + "h ago";
    const days = Math.floor(hrs / 24);
    if (days === 1) return "Yesterday";
    if (days < 30) return days + "d ago";
    return iso.slice(0, 10);
  }

  function persistSaved() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(Array.from(state.savedIds)));
    } catch (_e) {
      // Ignore storage quota / privacy mode errors
    }
    els.headerSavedCount.textContent = String(state.savedIds.size);
  }

  function getFilteredJobs() {
    const q = state.search.trim().toLowerCase();
    return state.jobs.filter((j) => {
      if (state.savedOnly && !state.savedIds.has(j.id)) return false;
      if (state.category !== "All" && j.category !== state.category) return false;
      if (state.source !== "all" && j.source !== state.source) return false;
      if (state.worldwide && !j.worldwide) return false;
      if (state.hasSalary && !j.salary) return false;
      if (state.contractsOnly && j.jobType !== "Contract") return false;
      if (q) {
        const hay = (j.title + " " + j.company + " " + j.location + " " + j.category + " " + (j.tags || []).join(" ")).toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function renderCategories() {
    const counts = { All: state.jobs.length };
    state.jobs.forEach((j) => {
      counts[j.category] = (counts[j.category] || 0) + 1;
    });
    const order = ["All"].concat(
      Object.keys(counts)
        .filter((k) => k !== "All")
        .sort((a, b) => counts[b] - counts[a] || a.localeCompare(b))
    );
    els.categoriesRow.innerHTML = order
      .map((cat) => {
        const active = state.category === cat;
        return (
          '<button type="button" class="cat-btn" data-cat="' + escapeHtml(cat) + '" aria-pressed="' + active + '">' +
          escapeHtml(cat) + ' <span class="cat-count">' + counts[cat] + "</span></button>"
        );
      })
      .join("");

    els.categoriesRow.querySelectorAll(".cat-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.category = btn.dataset.cat;
        state.visibleCount = PAGE_SIZE;
        renderCategories();
        renderJobs();
      });
    });
  }

  function renderSourceFilter() {
    const sources = Array.from(new Set(state.jobs.map((j) => j.source))).sort();
    els.sourceSelect.innerHTML =
      '<option value="all">All sources (' + sources.length + ")</option>" +
      sources.map((s) => '<option value="' + escapeHtml(s) + '">' + escapeHtml(s) + "</option>").join("");
    els.sourceSelect.value = state.source;
  }

  function renderStatsAndSources() {
    const m = state.meta || {};
    els.statTotal.textContent = String(state.jobs.length);
    els.statSalary.textContent = String(m.withSalary ?? state.jobs.filter((j) => j.salary).length);
    els.statWorldwide.textContent = String(m.worldwide ?? state.jobs.filter((j) => j.worldwide).length);
    els.statContracts.textContent = String(m.contracts ?? state.jobs.filter((j) => j.jobType === "Contract").length);

    if (m.updatedAt) {
      const d = new Date(m.updatedAt);
      const formatted = Number.isNaN(d.getTime())
        ? m.updatedAt
        : d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
      els.updatedStamp.textContent = "Updated " + formatted;
    }

    if (Array.isArray(m.feeds) && m.feeds.length) {
      els.sourcesGrid.innerHTML = m.feeds
        .map((f) => {
          const ok = f.status === "ok";
          return (
            '<div class="source-status-card">' +
            '<span class="source-name-wrap">' +
            '<span class="source-dot' + (ok ? "" : " err") + '" title="' + (ok ? "Online" : "Temporarily unavailable") + '"></span>' +
            '<a href="' + escapeHtml(f.url) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(f.name) + "</a>" +
            "</span>" +
            '<span class="source-count">' + (ok ? f.count + " fetched" : "retry later") + "</span>" +
            "</div>"
          );
        })
        .join("");
    }
  }

  function renderJobs() {
    const filtered = getFilteredJobs();
    const hasActiveFilter =
      state.search.trim() !== "" ||
      state.category !== "All" ||
      state.source !== "all" ||
      state.worldwide ||
      state.hasSalary ||
      state.contractsOnly ||
      state.savedOnly;

    els.resultsSummary.textContent =
      "Showing " + Math.min(filtered.length, state.visibleCount) + " of " + filtered.length +
      (state.savedOnly ? " saved roles" : " matching roles");
    els.clearFiltersBtn.classList.toggle("is-hidden", !hasActiveFilter);

    if (!filtered.length) {
      els.jobsList.innerHTML =
        '<div class="empty-state"><strong>No roles match those filters.</strong><br />' +
        "Try clearing search terms or toggling off one of the filters above.</div>";
      els.loadMoreWrap.classList.add("is-hidden");
      return;
    }

    const slice = filtered.slice(0, state.visibleCount);
    els.jobsList.innerHTML = slice
      .map((j) => {
        const saved = state.savedIds.has(j.id);
        const pills = ['<span class="pill">' + escapeHtml(j.category) + "</span>"];
        if (j.jobType && j.jobType !== "Unspecified") {
          pills.push('<span class="pill pill-muted">' + escapeHtml(j.jobType) + "</span>");
        }
        if (j.salary) {
          pills.push('<span class="pill pill-salary">' + escapeHtml(j.salary) + "</span>");
        }
        if (j.worldwide) {
          pills.push('<span class="pill pill-muted">Worldwide</span>');
        }
        return (
          '<article class="job-card">' +
          '<div class="job-main">' +
          '<h3 class="job-title"><a href="' + escapeHtml(j.url) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(j.title) + "</a></h3>" +
          '<div class="job-meta"><strong>' + escapeHtml(j.company) + "</strong> · " + escapeHtml(j.location) +
          ' · <time datetime="' + escapeHtml(j.dateIso) + '">' + escapeHtml(relativeDate(j.dateIso)) + "</time></div>" +
          '<div class="pill-row">' + pills.join("") + "</div>" +
          "</div>" +
          '<div class="job-side">' +
          '<div class="job-btn-row">' +
          '<button type="button" class="save-btn" data-save-id="' + escapeHtml(j.id) + '" aria-pressed="' + saved + '" title="' + (saved ? "Remove bookmark" : "Save role") + '">' + (saved ? "★" : "☆") + "</button>" +
          '<a class="apply-btn" href="' + escapeHtml(j.url) + '" target="_blank" rel="noopener noreferrer">View role</a>' +
          "</div>" +
          '<a class="source-link" href="' + escapeHtml(j.sourceUrl) + '" target="_blank" rel="noopener noreferrer">via ' + escapeHtml(j.source) + "</a>" +
          "</div>" +
          "</article>"
        );
      })
      .join("");

    els.jobsList.querySelectorAll(".save-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.saveId;
        if (state.savedIds.has(id)) {
          state.savedIds.delete(id);
          showToast("Removed from saved roles");
        } else {
          state.savedIds.add(id);
          showToast("Saved role to browser bookmarks");
        }
        persistSaved();
        renderJobs();
      });
    });

    const remaining = filtered.length - slice.length;
    if (remaining > 0) {
      els.loadMoreBtn.textContent = "Show " + Math.min(PAGE_SIZE, remaining) + " more (" + remaining + " left)";
      els.loadMoreWrap.classList.remove("is-hidden");
    } else {
      els.loadMoreWrap.classList.add("is-hidden");
    }
  }

  function applyConfig() {
    fetch("./config.json")
      .then((r) => (r.ok ? r.json() : null))
      .then((cfg) => {
        if (!cfg || !cfg.monetization) return;
        const nl = cfg.monetization.newsletter;
        if (nl && nl.enabled && els.newsletterCard) {
          document.getElementById("nl-heading").textContent = nl.heading;
          document.getElementById("nl-desc").textContent = nl.description;
          const a = document.getElementById("nl-cta");
          a.textContent = nl.ctaLabel;
          a.href = nl.url;
          els.newsletterCard.classList.remove("is-hidden");
        }
        const sp = cfg.monetization.sponsor;
        if (sp && sp.enabled && els.sponsorCard) {
          document.getElementById("sp-label").textContent = sp.label + (sp.affiliate ? " · Affiliate" : "");
          document.getElementById("sp-title").textContent = sp.title;
          document.getElementById("sp-desc").textContent = sp.description;
          const a = document.getElementById("sp-cta");
          a.textContent = sp.ctaLabel;
          a.href = sp.url;
          if (sp.affiliate) a.rel = "noopener noreferrer sponsored";
          els.sponsorCard.classList.remove("is-hidden");
        }
      })
      .catch(() => {});
  }

  function bindEvents() {
    els.search.addEventListener("input", () => {
      state.search = els.search.value;
      state.visibleCount = PAGE_SIZE;
      renderJobs();
    });

    els.sourceSelect.addEventListener("change", () => {
      state.source = els.sourceSelect.value;
      state.visibleCount = PAGE_SIZE;
      renderJobs();
    });

    els.toggleWorldwide.addEventListener("click", () => {
      state.worldwide = !state.worldwide;
      els.toggleWorldwide.setAttribute("aria-pressed", String(state.worldwide));
      state.visibleCount = PAGE_SIZE;
      renderJobs();
    });

    els.toggleSalary.addEventListener("click", () => {
      state.hasSalary = !state.hasSalary;
      els.toggleSalary.setAttribute("aria-pressed", String(state.hasSalary));
      state.visibleCount = PAGE_SIZE;
      renderJobs();
    });

    els.toggleContract.addEventListener("click", () => {
      state.contractsOnly = !state.contractsOnly;
      els.toggleContract.setAttribute("aria-pressed", String(state.contractsOnly));
      state.visibleCount = PAGE_SIZE;
      renderJobs();
    });

    els.headerSavedBtn.addEventListener("click", () => {
      state.savedOnly = !state.savedOnly;
      els.headerSavedBtn.classList.toggle("active", state.savedOnly);
      els.headerSavedBtn.setAttribute("aria-pressed", String(state.savedOnly));
      state.visibleCount = PAGE_SIZE;
      renderJobs();
    });

    els.clearFiltersBtn.addEventListener("click", () => {
      state.search = "";
      state.category = "All";
      state.source = "all";
      state.worldwide = false;
      state.hasSalary = false;
      state.contractsOnly = false;
      state.savedOnly = false;
      els.search.value = "";
      els.sourceSelect.value = "all";
      els.toggleWorldwide.setAttribute("aria-pressed", "false");
      els.toggleSalary.setAttribute("aria-pressed", "false");
      els.toggleContract.setAttribute("aria-pressed", "false");
      els.headerSavedBtn.classList.remove("active");
      els.headerSavedBtn.setAttribute("aria-pressed", "false");
      state.visibleCount = PAGE_SIZE;
      renderCategories();
      renderJobs();
    });

    els.loadMoreBtn.addEventListener("click", () => {
      state.visibleCount += PAGE_SIZE;
      renderJobs();
    });

    els.copyDigestBtn.addEventListener("click", () => {
      const top = getFilteredJobs().slice(0, 10);
      if (!top.length) return showToast("No roles to copy");
      const lines = ["RemoteScope — Top " + top.length + " Remote Roles", ""];
      top.forEach((j, i) => {
        const extra = [j.company, j.location, j.salary || null].filter(Boolean).join(" · ");
        lines.push(i + 1 + ". " + j.title + " (" + extra + ")\n   " + j.url);
      });
      const text = lines.join("\n");
      if (navigator.clipboard?.writeText) {
        navigator.clipboard.writeText(text).then(
          () => showToast("Copied top " + top.length + " roles for email/social"),
          () => showToast("Could not copy automatically")
        );
      }
    });
  }

  function hydrate(payload) {
    state.meta = payload;
    state.jobs = Array.isArray(payload.jobs) ? payload.jobs : [];
    els.headerSavedCount.textContent = String(state.savedIds.size);
    renderStatsAndSources();
    renderSourceFilter();
    renderCategories();
    renderJobs();
  }

  function init() {
    bindEvents();
    applyConfig();
    let loaded = false;
    const bootEl = document.getElementById("jobs-bootstrap");
    if (bootEl && bootEl.textContent.trim().length > 2) {
      try {
        const boot = JSON.parse(bootEl.textContent);
        if (boot && Array.isArray(boot.jobs) && boot.jobs.length) {
          hydrate(boot);
          loaded = true;
        }
      } catch (_e) {
        // Fallback to fetch below
      }
    }
    if (!loaded) {
      fetch("./data/jobs.json")
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => {
          if (data) hydrate(data);
        })
        .catch(() => {});
    }
  }

  init();
})();
