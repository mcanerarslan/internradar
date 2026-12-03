const state = {
  companies: [],
  statuses: ["Araştırılacak", "Araştırıldı", "Taslak hazır", "Gönderildi", "Görüşme", "İlan kapalı", "Olumsuz"],
  fits: ["Yüksek", "Orta", "Düşük"],
  skillLevels: ["Temel", "Orta", "İyi", "İleri"],
  favoriteOnly: false,
  activeMailCompanyId: null,
  skills: [],
};

const $ = (id) => document.getElementById(id);

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add("hidden"), 2600);
}

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `HTTP ${res.status}`);
  }
  return res.json();
}

// Theme
function initTheme() {
  const saved = localStorage.getItem("staj_theme") || "light";
  applyTheme(saved);
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("staj_theme", theme);
  $("btnTheme").textContent = theme === "dark" ? "☀️" : "🌙";
}

function openModal(id) { $(id).classList.remove("hidden"); }
function closeModal(id) { $(id).classList.add("hidden"); }

function populateSelects() {
  const sf = $("statusFilter");
  const ff = $("fitFilter");
  const cs = $("c_status");
  const cf = $("c_fit");

  sf.innerHTML = `<option value="">Tüm Durumlar</option>` + state.statuses.map(s => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
  ff.innerHTML = `<option value="">Tüm Uygunluklar</option>` + state.fits.map(f => `<option value="${esc(f)}">${esc(f)}</option>`).join("");
  cs.innerHTML = state.statuses.map(s => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
  cf.innerHTML = state.fits.map(f => `<option value="${esc(f)}">${esc(f)}</option>`).join("");
}

async function loadCompanies() {
  const params = new URLSearchParams();
  const q = $("searchInput").value.trim();
  const status = $("statusFilter").value;
  const fit = $("fitFilter").value;
  if (q) params.set("q", q);
  if (status) params.set("status", status);
  if (fit) params.set("fit", fit);
  if (state.favoriteOnly) params.set("favorite_only", "true");

  state.companies = await api(`/api/companies?${params.toString()}`);
  renderStats();
  renderTable();
  renderMobileCards();
}

function renderStats() {
  const total = state.companies.length;
  const favs = state.companies.filter(c => c.is_favorite).length;
  const sent = state.companies.filter(c => c.status === "Gönderildi").length;
  const draft = state.companies.filter(c => c.status === "Taslak hazır").length;
  $("statsBar").textContent = `${total} şirket · ★ ${favs} favori · ${draft} taslak · ${sent} gönderildi`;
}

function buildLinkPills(c) {
  const pills = [];
  if (c.linkedin_url) pills.push(`<a class="pill pill-li" href="${esc(c.linkedin_url)}" target="_blank" rel="noopener">LinkedIn</a>`);
  if (c.career_url) pills.push(`<a class="pill" href="${esc(c.career_url)}" target="_blank" rel="noopener">Kariyer</a>`);
  if (c.source_url && c.source_url !== c.linkedin_url && c.source_url !== c.career_url) {
    pills.push(`<a class="pill" href="${esc(c.source_url)}" target="_blank" rel="noopener">Web</a>`);
  }
  const socials = c.social_links || {};
  for (const [k, v] of Object.entries(socials)) {
    if (!v || k === "linkedin") continue;
    pills.push(`<a class="pill" href="${esc(v)}" target="_blank" rel="noopener">${esc(k)}</a>`);
  }
  return pills.length ? `<div class="link-pills">${pills.join("")}</div>` : "";
}

function renderTable() {
  const tbody = $("tableBody");
  if (!state.companies.length) {
    tbody.innerHTML = `<tr><td colspan="13" style="text-align:center; padding:28px;" class="muted">Kayıt bulunamadı.</td></tr>`;
    return;
  }

  tbody.innerHTML = state.companies.map(c => `
    <tr data-id="${c.id}">
      <td class="col-fav">
        <button class="star-btn ${c.is_favorite ? "fav" : ""}" onclick="toggleFav(${c.id})" title="Favori">${c.is_favorite ? "★" : "☆"}</button>
      </td>
      <td>
        <div class="comp-title">${esc(c.name)}</div>
        ${buildLinkPills(c)}
      </td>
      <td><span class="muted">${esc(c.sector)}</span></td>
      <td>${esc(c.location)}</td>
      <td>${c.email ? `<a class="email-link" href="#" onclick="openMailModal(${c.id}); return false;">${esc(c.email)}</a>` : `<span class="muted">—</span>`}</td>
      <td>${c.phone ? `<a class="email-link" href="tel:${esc(c.phone)}">${esc(c.phone)}</a>` : `<span class="muted">—</span>`}</td>
      <td>
        <select class="inline-select" onchange="inlineUpdate(${c.id}, 'status', this.value)">
          ${state.statuses.map(s => `<option value="${esc(s)}" ${c.status === s ? "selected" : ""}>${esc(s)}</option>`).join("")}
        </select>
      </td>
      <td><span class="muted">${esc(c.applied_date)}</span></td>
      <td><span class="muted">${esc(c.channel)}</span></td>
      <td>${esc(c.position)}</td>
      <td>
        <select class="inline-select fit-${esc(c.fit)}" onchange="inlineUpdate(${c.id}, 'fit', this.value)">
          ${state.fits.map(f => `<option value="${esc(f)}" ${c.fit === f ? "selected" : ""}>${esc(f)}</option>`).join("")}
        </select>
      </td>
      <td><span class="muted">${esc(c.notes)}</span></td>
      <td>
        <div class="action-group">
          <button class="btn btn-sm" onclick="openMailModal(${c.id})" title="Mail Taslağı Oluştur">✉️</button>
          <button class="btn btn-sm" onclick="enrichOne(${c.id})" title="Siteyi Tekrar Tara">🔄</button>
          <button class="btn btn-sm" onclick="openEditCompany(${c.id})" title="Düzenle">✏️</button>
          <button class="btn btn-sm btn-danger" onclick="deleteCompany(${c.id})" title="Sil">🗑️</button>
        </div>
      </td>
    </tr>
  `).join("");
}

function renderMobileCards() {
  const wrap = $("mobileCards");
  if (!state.companies.length) {
    wrap.innerHTML = `<div class="muted" style="text-align:center; padding:24px;">Kayıt bulunamadı.</div>`;
    return;
  }

  wrap.innerHTML = state.companies.map(c => `
    <div class="m-card">
      <div class="m-card-head">
        <div>
          <div class="comp-title">${esc(c.name)}</div>
          <div class="muted">${esc(c.location || "")}${c.position ? " · " + esc(c.position) : ""}</div>
        </div>
        <button class="star-btn ${c.is_favorite ? "fav" : ""}" onclick="toggleFav(${c.id})">${c.is_favorite ? "★" : "☆"}</button>
      </div>
      ${c.sector ? `<div class="muted">${esc(c.sector)}</div>` : ""}
      <div class="m-card-meta">
        ${c.email ? `<span>✉️ ${esc(c.email)}</span>` : ""}
        ${c.phone ? `<a class="email-link" href="tel:${esc(c.phone)}">📞 ${esc(c.phone)}</a>` : ""}
      </div>
      ${buildLinkPills(c)}
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px;">
        <select class="inline-select" onchange="inlineUpdate(${c.id}, 'status', this.value)">
          ${state.statuses.map(s => `<option value="${esc(s)}" ${c.status === s ? "selected" : ""}>${esc(s)}</option>`).join("")}
        </select>
        <select class="inline-select fit-${esc(c.fit)}" onchange="inlineUpdate(${c.id}, 'fit', this.value)">
          ${state.fits.map(f => `<option value="${esc(f)}" ${c.fit === f ? "selected" : ""}>${esc(f)}</option>`).join("")}
        </select>
      </div>
      ${c.notes ? `<div class="muted">📝 ${esc(c.notes)}</div>` : ""}
      <div class="m-card-actions">
        <button class="btn btn-sm btn-primary" onclick="openMailModal(${c.id})">✉️ Mail Taslağı</button>
        <button class="btn btn-sm" onclick="enrichOne(${c.id})">🔄 Tara</button>
        <button class="btn btn-sm" onclick="openEditCompany(${c.id})">✏️ Düzenle</button>
        <button class="btn btn-sm btn-danger" onclick="deleteCompany(${c.id})">🗑️ Sil</button>
      </div>
    </div>
  `).join("");
}

window.toggleFav = async (id) => {
  await api(`/api/companies/${id}/favorite`, { method: "PATCH" });
  await loadCompanies();
};

window.enrichOne = async (id) => {
  showToast("Site taranıyor...");
  try {
    const res = await api(`/api/companies/${id}/enrich`, { method: "POST" });
    if (res.filled?.length) {
      showToast(`Dolduruldu: ${res.filled.join(", ")}`);
    } else if (res.status === "error") {
      showToast("Siteye erişilemedi");
    } else {
      showToast("Yeni eksik bilgi bulunamadı");
    }
    await loadCompanies();
  } catch (err) {
    showToast("Tarama hatası: " + err.message);
  }
};

window.inlineUpdate = async (id, field, value) => {
  await api(`/api/companies/${id}`, {
    method: "PUT",
    body: JSON.stringify({ [field]: value }),
  });
  showToast("Güncellendi");
  await loadCompanies();
};

window.deleteCompany = async (id) => {
  const c = state.companies.find(x => x.id === id);
  if (!confirm(`"${c?.name || "Bu şirket"}" silinsin mi?`)) return;
  await api(`/api/companies/${id}`, { method: "DELETE" });
  showToast("Şirket silindi");
  await loadCompanies();
};

function openAddCompany() {
  $("companyModalTitle").textContent = "Yeni Şirket Ekle";
  $("companyForm").reset();
  $("c_id").value = "";
  $("c_status").value = "Araştırılacak";
  $("c_fit").value = "Orta";
  openModal("companyModal");
}

window.openEditCompany = (id) => {
  const c = state.companies.find(x => x.id === id);
  if (!c) return;
  $("companyModalTitle").textContent = "Şirketi Düzenle";
  $("c_id").value = c.id;
  $("c_name").value = c.name || "";
  $("c_sector").value = c.sector || "";
  $("c_location").value = c.location || "";
  $("c_position").value = c.position || "";
  $("c_email").value = c.email || "";
  $("c_phone").value = c.phone || "";
  $("c_status").value = c.status || "Araştırılacak";
  $("c_fit").value = c.fit || "Orta";
  $("c_applied_date").value = c.applied_date || "";
  $("c_channel").value = c.channel || "";
  $("c_source_url").value = c.source_url || "";
  $("c_linkedin_url").value = c.linkedin_url || "";
  $("c_career_url").value = c.career_url || "";
  $("c_notes").value = c.notes || "";
  $("c_favorite").checked = !!c.is_favorite;
  openModal("companyModal");
};

$("companyForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = $("c_id").value;
  const payload = {
    name: $("c_name").value.trim(),
    sector: $("c_sector").value.trim(),
    location: $("c_location").value.trim(),
    position: $("c_position").value.trim(),
    email: $("c_email").value.trim(),
    phone: $("c_phone").value.trim(),
    status: $("c_status").value,
    fit: $("c_fit").value,
    applied_date: $("c_applied_date").value,
    channel: $("c_channel").value.trim(),
    source_url: $("c_source_url").value.trim(),
    linkedin_url: $("c_linkedin_url").value.trim(),
    career_url: $("c_career_url").value.trim(),
    notes: $("c_notes").value.trim(),
    is_favorite: $("c_favorite").checked,
  };
  if (id) {
    await api(`/api/companies/${id}`, { method: "PUT", body: JSON.stringify(payload) });
    showToast("Şirket güncellendi");
  } else {
    await api("/api/companies", { method: "POST", body: JSON.stringify(payload) });
    showToast("Şirket eklendi");
  }
  closeModal("companyModal");
  await loadCompanies();
});

// Discover Jobs Modal
let lastDiscovered = [];
$("btnDiscover").addEventListener("click", () => {
  openModal("discoverModal");
  runDiscover();
});
$("btnRunDiscover").addEventListener("click", runDiscover);

async function runDiscover() {
  const keyword = $("d_keyword").value.trim() || "yazılım stajyer";
  const location = $("d_location").value.trim() || "İstanbul";
  $("btnRunDiscover").disabled = true;
  $("discoverStatus").textContent = "LinkedIn ve Techcareer ilanları taranıyor...";
  try {
    const data = await api("/api/discover", {
      method: "POST",
      body: JSON.stringify({ keyword, location }),
    });
    lastDiscovered = data.items || [];
    $("discoverQuickLinks").innerHTML = (data.quick_links || []).map(q =>
      `<a class="pill ${q.platform.includes("LinkedIn") ? "pill-li" : ""}" href="${esc(q.url)}" target="_blank" rel="noopener">${esc(q.platform)} ↗</a>`
    ).join("");
    $("discoverStatus").textContent = `${data.count} canlı ilan bulundu.`;
    renderDiscoverResults();
  } catch (err) {
    $("discoverStatus").textContent = "Arama hatası: " + err.message;
  } finally {
    $("btnRunDiscover").disabled = false;
  }
}

function renderDiscoverResults() {
  if (!lastDiscovered.length) {
    $("discoverResults").innerHTML = `<div class="muted">İlan bulunamadı. Farklı bir anahtar kelime dene veya yukarıdaki platform kısayollarını kullan.</div>`;
    return;
  }
  $("discoverResults").innerHTML = lastDiscovered.map((it, idx) => `
    <div class="scrape-card" id="dcard-${idx}">
      <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
        <div>
          <strong>${esc(it.company)}</strong>
          <span class="pill" style="margin-left:6px;">${esc(it.platform)}</span>
          ${it.already_in_db ? `<span class="pill" style="border-color:#16a34a; color:#16a34a;">Tabloda var</span>` : ""}
        </div>
        <button class="btn btn-sm btn-primary" onclick="addDiscoveredJob(${idx})">+ Tabloya Ekle</button>
      </div>
      <div>${esc(it.position)}</div>
      <div class="muted">${esc(it.location || "")}${it.posted_at ? " · " + esc(it.posted_at) : ""}</div>
      <div class="link-pills">
        <a class="pill ${it.platform === "LinkedIn" ? "pill-li" : ""}" href="${esc(it.url)}" target="_blank" rel="noopener">İlanı Aç ↗</a>
      </div>
    </div>
  `).join("");
}

window.addDiscoveredJob = async (idx) => {
  const it = lastDiscovered[idx];
  if (!it) return;
  await api("/api/companies", {
    method: "POST",
    body: JSON.stringify({
      name: it.company,
      location: it.location || "",
      position: it.position || "Yazılım Stajyeri",
      status: "Araştırılacak",
      channel: it.platform,
      fit: "Orta",
      source_url: it.url || "",
      linkedin_url: it.linkedin_url || "",
      career_url: it.career_url || "",
      notes: `${it.platform} üzerinden keşfedildi`,
    }),
  });
  showToast(`${it.company} tabloya eklendi`);
  const card = $(`dcard-${idx}`);
  if (card) card.style.opacity = "0.55";
  await loadCompanies();
};

// Scraper
$("btnScrape").addEventListener("click", () => {
  $("scrapeResults").innerHTML = "";
  $("scrapeStatus").textContent = "";
  openModal("scrapeModal");
});

$("btnRunScrape").addEventListener("click", async () => {
  const urls = $("scrapeUrlsInput").value.split(/\n+/).map(s => s.trim()).filter(Boolean);
  if (!urls.length) return showToast("En az bir URL gir");
  $("btnRunScrape").disabled = true;
  $("scrapeStatus").textContent = `${urls.length} site taranıyor...`;
  try {
    const data = await api("/api/scrape", {
      method: "POST",
      body: JSON.stringify({ urls, auto_add: false }),
    });
    $("scrapeStatus").textContent = `${data.results.length} site tarandı.`;
    renderScrapeResults(data.results);
  } catch (err) {
    $("scrapeStatus").textContent = "Hata: " + err.message;
  } finally {
    $("btnRunScrape").disabled = false;
  }
});

let lastScraped = [];
function renderScrapeResults(results) {
  lastScraped = results;
  $("scrapeResults").innerHTML = results.map((r, idx) => `
    <div class="scrape-card" id="scard-${idx}">
      <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
        <strong>${esc(r.name || r.url)}</strong>
        <button class="btn btn-sm btn-primary" onclick="addScrapedCompany(${idx})">+ Tabloya Ekle</button>
      </div>
      ${r.error ? `<div class="muted" style="color:var(--danger);">${esc(r.error)}</div>` : ""}
      ${r.sector ? `<div class="muted">${esc(r.sector)}</div>` : ""}
      <div class="muted">
        ✉️ E-posta: <strong>${r.emails?.length ? esc(r.emails.join(", ")) : "Bulunamadı"}</strong>
      </div>
      <div class="muted">
        📞 Telefon: <strong>${r.phones?.length ? esc(r.phones.join(", ")) : "Bulunamadı"}</strong>
      </div>
      <div class="link-pills">
        ${r.linkedin_url ? `<a class="pill pill-li" href="${esc(r.linkedin_url)}" target="_blank">LinkedIn</a>` : ""}
        ${r.career_url ? `<a class="pill" href="${esc(r.career_url)}" target="_blank">Kariyer Sayfası</a>` : ""}
        <a class="pill" href="${esc(r.url)}" target="_blank">Kaynak (${r.pages_scanned || 0} sayfa)</a>
        ${Object.entries(r.social_links || {}).filter(([k]) => k !== "linkedin").map(([k, v]) => `<a class="pill" href="${esc(v)}" target="_blank">${esc(k)}</a>`).join("")}
      </div>
    </div>
  `).join("");
}

window.addScrapedCompany = async (idx) => {
  const r = lastScraped[idx];
  if (!r) return;
  await api("/api/companies", {
    method: "POST",
    body: JSON.stringify({
      name: r.name || r.url,
      sector: r.sector || "",
      email: r.emails?.[0] || "",
      phone: r.phones?.[0] || "",
      status: "Araştırıldı",
      channel: r.emails?.length ? "E-posta" : (r.career_url ? "Kariyer sitesi" : "Web"),
      position: "Yazılım Stajyeri",
      fit: "Orta",
      source_url: r.url || "",
      linkedin_url: r.linkedin_url || "",
      career_url: r.career_url || "",
      social_links: r.social_links || {},
      notes: r.emails?.length > 1 ? `Diğer mailler: ${r.emails.slice(1, 4).join(", ")}` : "",
    }),
  });
  showToast(`${r.name} tabloya eklendi`);
  const card = $(`scard-${idx}`);
  if (card) card.style.opacity = "0.55";
  await loadCompanies();
};

// Mail Draft Modal
window.openMailModal = async (companyId) => {
  const c = state.companies.find(x => x.id === companyId);
  if (!c) return;
  state.activeMailCompanyId = companyId;
  $("mailModalTitle").textContent = `✉️ Mail Taslağı — ${c.name}`;
  $("m_position").value = c.position || "Yazılım Stajyeri";
  $("m_use_ai").checked = false;
  openModal("mailModal");
  await generateDraft();
};

function syncMailLinks() {
  const to = $("m_to").value.trim();
  const subject = $("m_subject").value;
  const body = $("m_body").value;
  $("btnOpenMailto").href = `mailto:${encodeURIComponent(to)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  $("btnOpenGmail").href = `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(to)}&su=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}

async function generateDraft() {
  if (!state.activeMailCompanyId) return;
  $("btnRegenerateMail").disabled = true;
  $("btnRegenerateMail").textContent = "Hazırlanıyor...";
  try {
    const data = await api("/api/mail/draft", {
      method: "POST",
      body: JSON.stringify({
        company_id: state.activeMailCompanyId,
        lang: $("m_lang").value,
        tone: $("m_tone").value,
        position: $("m_position").value.trim() || null,
        use_ai: $("m_use_ai").checked,
      }),
    });
    $("m_to").value = data.to || "";
    $("m_subject").value = data.subject || "";
    $("m_body").value = data.body || "";
    $("m_cv_hint").value = data.recommended_cv || "";
    syncMailLinks();
  } catch (err) {
    showToast("Taslak hatası: " + err.message);
  } finally {
    $("btnRegenerateMail").disabled = false;
    $("btnRegenerateMail").textContent = "↻ Yeniden Oluştur";
  }
}

["m_to", "m_subject", "m_body"].forEach(id => $(id).addEventListener("input", syncMailLinks));
$("btnRegenerateMail").addEventListener("click", generateDraft);
$("m_lang").addEventListener("change", generateDraft);
$("m_tone").addEventListener("change", generateDraft);

$("btnCopyMail").addEventListener("click", async () => {
  const text = `Konu: ${$("m_subject").value}\n\n${$("m_body").value}`;
  await navigator.clipboard.writeText(text);
  showToast("Taslak panoya kopyalandı");
});

$("btnMarkDraftReady").addEventListener("click", async () => {
  if (!state.activeMailCompanyId) return;
  const today = new Date().toISOString().slice(0, 10);
  await api(`/api/companies/${state.activeMailCompanyId}`, {
    method: "PUT",
    body: JSON.stringify({ status: "Taslak hazır", applied_date: today, channel: "Gmail taslağı" }),
  });
  showToast('Durum "Taslak hazır" olarak güncellendi');
  await loadCompanies();
});

// Profile, Skills & CVs Modal
$("btnProfile").addEventListener("click", async () => {
  openModal("profileModal");
  const [profile, skills, cvs] = await Promise.all([
    api("/api/profile"),
    api("/api/skills"),
    api("/api/cvs"),
  ]);
  fillProfileForm(profile);
  state.skills = skills;
  renderSkillsEditor();
  renderCvs(cvs);
});

function fillProfileForm(p) {
  ["full_name", "title", "email", "phone", "location", "github", "linkedin", "university", "summary_tr", "summary_en", "rules_note"]
    .forEach(k => { if ($(`p_${k}`)) $(`p_${k}`).value = p[k] || ""; });
}

function renderSkillsEditor() {
  $("skillsList").innerHTML = state.skills.map((s, i) => `
    <div class="skill-row" data-idx="${i}">
      <input class="input" value="${esc(s.name)}" placeholder="Teknoloji" onchange="state.skills[${i}].name=this.value" />
      <input class="input" value="${esc(s.category)}" placeholder="Kategori" onchange="state.skills[${i}].category=this.value" />
      <select class="input" onchange="state.skills[${i}].level=this.value">
        ${state.skillLevels.map(l => `<option value="${l}" ${s.level === l ? "selected" : ""}>${l}</option>`).join("")}
      </select>
      <input class="input" value="${esc(s.detail_note)}" placeholder="Gerçek düzey / proje notu" onchange="state.skills[${i}].detail_note=this.value" />
      <button class="btn btn-sm btn-danger" onclick="removeSkill(${i})">✕</button>
    </div>
  `).join("");
}

window.removeSkill = (idx) => {
  state.skills.splice(idx, 1);
  renderSkillsEditor();
};

$("btnAddSkill").addEventListener("click", () => {
  state.skills.push({ name: "", category: "Programlama", level: "Orta", detail_note: "" });
  renderSkillsEditor();
});

$("btnSaveSkills").addEventListener("click", async () => {
  state.skills = await api("/api/skills", {
    method: "PUT",
    body: JSON.stringify({ skills: state.skills }),
  });
  renderSkillsEditor();
  showToast("Yetkinlik düzeyleri kaydedildi");
});

$("profileForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {};
  ["full_name", "title", "email", "phone", "location", "github", "linkedin", "university", "summary_tr", "summary_en", "rules_note"]
    .forEach(k => { payload[k] = $(`p_${k}`).value.trim(); });
  await api("/api/profile", { method: "PUT", body: JSON.stringify(payload) });
  showToast("Profil kaydedildi");
});

function renderCvs(cvs) {
  $("cvsList").innerHTML = cvs.map(cv => `
    <div class="cv-card">
      <strong>${esc(cv.lang)} — ${esc(cv.filename)}</strong>
      <pre>${esc(cv.extracted_text)}</pre>
    </div>
  `).join("") || `<div class="muted"><code>cvs/</code> klasörüne PDF CV dosyalarınızı ekleyin ve "PDF'leri Yeniden Tara" butonuna basın.</div>`;
}

$("btnRescanCvs").addEventListener("click", async () => {
  const cvs = await api("/api/cvs/rescan", { method: "POST" });
  renderCvs(cvs);
  showToast("PDF CV'ler yeniden okundu");
});

// Tabs
document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach(p => p.classList.add("hidden"));
    btn.classList.add("active");
    $(btn.dataset.tab).classList.remove("hidden");
  });
});

// iPhone modal
$("btnIphone").addEventListener("click", async () => {
  openModal("iphoneModal");
  const info = await api("/api/network-info");
  $("iphoneUrlBox").textContent = info.iphone_url;
});

// Close modals
document.querySelectorAll("[data-close]").forEach(btn => {
  btn.addEventListener("click", () => closeModal(btn.dataset.close));
});
document.querySelectorAll(".modal-backdrop").forEach(bg => {
  bg.addEventListener("click", (e) => { if (e.target === bg) bg.classList.add("hidden"); });
});

// Toolbar events
$("btnAdd").addEventListener("click", openAddCompany);
$("btnEnrichAll").addEventListener("click", async () => {
  const btn = $("btnEnrichAll");
  btn.disabled = true;
  btn.textContent = "🔄 Taranıyor...";
  try {
    const res = await api("/api/companies/enrich-all", { method: "POST" });
    showToast(`${res.total} şirket tarandı, ${res.updated} tanesi güncellendi`);
    await loadCompanies();
  } catch (err) {
    showToast("Toplu tarama hatası: " + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "🔄 Eksikleri Tara";
  }
});
$("btnTheme").addEventListener("click", () => {
  const cur = document.documentElement.getAttribute("data-theme");
  applyTheme(cur === "dark" ? "light" : "dark");
});
$("btnFavFilter").addEventListener("click", () => {
  state.favoriteOnly = !state.favoriteOnly;
  $("btnFavFilter").classList.toggle("active", state.favoriteOnly);
  loadCompanies();
});
let searchTimer;
$("searchInput").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadCompanies, 180);
});
$("statusFilter").addEventListener("change", loadCompanies);
$("fitFilter").addEventListener("change", loadCompanies);

// Boot
(async () => {
  initTheme();
  const health = await api("/api/health");
  if (health.statuses) state.statuses = health.statuses;
  if (health.fits) state.fits = health.fits;
  if (health.skill_levels) state.skillLevels = health.skill_levels;
  populateSelects();
  await loadCompanies();
})();
