// Internship Tracker dashboard: plain JavaScript, no build step.

const STATUSES = ["wishlist", "applied", "assessment", "interview", "offer", "rejected", "withdrawn"];
const LABELS = { wishlist: "Wishlist", applied: "Applied", assessment: "Assessment", interview: "Interview",
  offer: "Offer", rejected: "Rejected", withdrawn: "Withdrawn" };
const SOURCES = ["LinkedIn", "Company site", "Referral", "Career fair", "School job board", "Other"];
const color = (s) => `var(--s-${s})`;

const $ = (sel) => document.querySelector(sel);
const els = {
  rows: $("#rows"), empty: $("#empty"), search: $("#search"), filter: $("#filter-status"),
  sort: $("#sort"), active: $("#active-only"), dialog: $("#dialog"), form: $("#form"),
  title: $("#dialog-title"), error: $("#form-error"), del: $("#delete-btn"), history: $("#history"),
};
let editingId = null;

// Text from the API is always inserted with textContent or escaped, never as raw HTML.
function esc(value) {
  const d = document.createElement("div");
  d.textContent = value ?? "";
  return d.innerHTML;
}

async function api(path, options = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  if (res.status === 204) return null;
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const names = { company: "Company", role: "Role", url: "Posting URL", applied_on: "Date applied",
      deadline: "Deadline", status: "Status", source: "Source", body: "Form" };
    const msg = body.errors ? body.errors.map((e) => `${names[e.field] || e.field} ${e.message}`).join(" · ") : body.detail;
    throw new Error(msg || `Request failed (${res.status})`);
  }
  return body;
}

function fmtDate(iso) {
  if (!iso) return "";
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function daysUntil(iso) {
  const today = new Date(); today.setHours(0, 0, 0, 0);
  return Math.round((new Date(iso + "T00:00:00") - today) / 86400000);
}

function pill(status) {
  return `<span class="pill" style="background:${color(status)}">${LABELS[status]}</span>`;
}

// ---- stats panels -------------------------------------------------------------------

async function loadStats() {
  const s = await api("/api/stats");
  $("#kpi-submitted").textContent = s.submitted;
  $("#kpi-week").textContent = `${s.applied_this_week} in the last 7 days`;
  $("#kpi-response").textContent = `${Math.round(s.response_rate * 100)}%`;
  $("#kpi-interview").textContent = `${Math.round(s.interview_rate * 100)}%`;
  $("#kpi-offers").textContent = s.offers;
  $("#kpi-wishlist").textContent = `${s.by_status.wishlist} on the wishlist`;

  const max = Math.max(1, ...Object.values(s.by_status));
  $("#pipeline").innerHTML = STATUSES.map((st) => `
    <div class="stage" role="listitem" data-status="${st}" title="Show ${LABELS[st]}">
      <span>${LABELS[st]}</span>
      <div class="track"><div class="fill" style="width:${(s.by_status[st] / max) * 100}%;background:${color(st)}"></div></div>
      <span class="n">${s.by_status[st]}</span>
    </div>`).join("");

  const dl = $("#deadlines");
  dl.innerHTML = s.upcoming_deadlines.length
    ? s.upcoming_deadlines.map((d) => {
        const n = daysUntil(d.deadline);
        const when = n === 0 ? "Today" : n === 1 ? "Tomorrow" : `${n} days`;
        return `<li class="${n <= 3 ? "urgent" : ""}" data-id="${d.id}">
          <span><b>${esc(d.company)}</b><br><span class="muted">${esc(d.role)}</span></span>
          <span class="when">${when}</span></li>`;
      }).join("")
    : `<li class="none">Nothing due soon.</li>`;

  const wmax = Math.max(1, ...s.weekly.map((w) => w.n));
  $("#weekly").innerHTML = s.weekly.length
    ? s.weekly.map((w) => `<div class="bar" title="${w.week}: ${w.n}">
        <span class="v">${w.n}</span><div class="col" style="height:${(w.n / wmax) * 100}%"></div>
        <span>${w.week.split("-W")[1] ? "W" + w.week.split("-W")[1] : ""}</span></div>`).join("")
    : `<p class="muted">Applications you send will show up here.</p>`;
}

// ---- table -----------------------------------------------------------------------

async function loadTable() {
  const params = new URLSearchParams({ sort: els.sort.value });
  if (els.search.value.trim()) params.set("q", els.search.value.trim());
  if (els.filter.value) params.set("status", els.filter.value);
  if (els.active.checked) params.set("active", "true");
  const apps = await api(`/api/applications?${params}`);

  els.empty.hidden = apps.length > 0;
  els.rows.innerHTML = apps.map((a) => {
    const due = a.deadline ? daysUntil(a.deadline) : null;
    const dueCls = due !== null && due < 0 && ["wishlist"].includes(a.status) ? "overdue" : "";
    return `<tr data-id="${a.id}">
      <td class="company">${esc(a.company)}${a.url ? `<a href="${esc(a.url)}" target="_blank" rel="noopener" title="Open posting">↗</a>` : ""}</td>
      <td>${esc(a.role)}</td>
      <td class="muted">${esc(a.location)}</td>
      <td class="muted">${esc(a.source)}</td>
      <td>${fmtDate(a.applied_on)}</td>
      <td class="${dueCls}">${fmtDate(a.deadline)}</td>
      <td>${pill(a.status)}</td>
      <td><select class="inline-status" data-id="${a.id}" aria-label="Change status">
        ${STATUSES.map((s) => `<option value="${s}" ${s === a.status ? "selected" : ""}>${LABELS[s]}</option>`).join("")}
      </select></td></tr>`;
  }).join("");
}

async function refresh() {
  await Promise.all([loadStats(), loadTable()]);
}

// ---- add / edit dialog ------------------------------------------------------------

function fillSelect(select, values, labels = {}) {
  select.innerHTML = values.map((v) => `<option value="${v}">${labels[v] || v}</option>`).join("");
}

async function openDialog(id = null) {
  editingId = id;
  els.form.reset();
  els.error.textContent = "";
  els.del.hidden = id === null;
  els.history.hidden = true;
  els.title.textContent = id ? "Edit application" : "Add application";
  if (id) {
    const a = await api(`/api/applications/${id}`);
    for (const [k, v] of Object.entries(a)) {
      if (els.form.elements[k]) els.form.elements[k].value = v ?? "";
    }
    els.history.innerHTML = "History: " + a.history.map((h) =>
      `${pill(h.status)} <span>${new Date(h.changed_at).toLocaleDateString()}</span>`).join(" → ");
    els.history.hidden = false;
  } else {
    els.form.elements.status.value = "applied";
    els.form.elements.applied_on.value = new Date().toISOString().slice(0, 10);
  }
  els.dialog.showModal();
  els.form.elements.company.focus();
}

els.form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(els.form).entries());
  if (!data.company.trim() || !data.role.trim()) {
    els.error.textContent = "Company and role are required.";
    return;
  }
  try {
    if (editingId) {
      await api(`/api/applications/${editingId}`, { method: "PATCH", body: JSON.stringify(data) });
    } else {
      await api("/api/applications", { method: "POST", body: JSON.stringify(data) });
    }
    els.dialog.close();
    await refresh();
  } catch (err) {
    els.error.textContent = err.message;
  }
});

els.del.addEventListener("click", async () => {
  if (!editingId) return;
  const company = els.form.elements.company.value;
  if (!window.confirm(`Delete the ${company} application? This cannot be undone.`)) return;
  await api(`/api/applications/${editingId}`, { method: "DELETE" });
  els.dialog.close();
  await refresh();
});

$("#cancel-btn").addEventListener("click", () => els.dialog.close());
$("#add-btn").addEventListener("click", () => openDialog());

// ---- table interactions ----------------------------------------------------------

els.rows.addEventListener("click", (e) => {
  if (e.target.closest("select, a")) return;
  const row = e.target.closest("tr[data-id]");
  if (row) openDialog(Number(row.dataset.id));
});

els.rows.addEventListener("change", async (e) => {
  const sel = e.target.closest("select.inline-status");
  if (!sel) return;
  await api(`/api/applications/${sel.dataset.id}`, { method: "PATCH", body: JSON.stringify({ status: sel.value }) });
  await refresh();
});

$("#deadlines").addEventListener("click", (e) => {
  const li = e.target.closest("li[data-id]");
  if (li) openDialog(Number(li.dataset.id));
});

$("#pipeline").addEventListener("click", (e) => {
  const stage = e.target.closest(".stage");
  if (!stage) return;
  els.filter.value = els.filter.value === stage.dataset.status ? "" : stage.dataset.status;
  loadTable();
});

let searchTimer;
els.search.addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(loadTable, 200); });
[els.filter, els.sort, els.active].forEach((el) => el.addEventListener("change", loadTable));

// ---- start --------------------------------------------------------------------

fillSelect(els.filter, ["", ...STATUSES], { "": "All statuses", ...LABELS });
fillSelect(els.form.elements.status, STATUSES, LABELS);
fillSelect(els.form.elements.source, SOURCES);
refresh().catch((err) => { els.empty.hidden = false; els.empty.textContent = `Could not load data: ${err.message}`; });
