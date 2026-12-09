const state = {
  view: "practice",
  user: null,
  permissions: {},
  permissionSchema: [],
  selectedVisTab: "announcements",
  chapters: [],
  practiceChapters: [],
  currentChapterId: null,
  practiceChapterNum: null,
  practiceTopic: "",
  showAllExerciseSolutions: true,
  editingPracticeQuestionId: null,
  movingPracticeQuestion: null,
  practiceSourceRef: "",
  sourcesConfig: null,
  mfaChallengeToken: "",
  adminMfaVerified: false,
};

function isAdmin() {
  return Boolean(state.user && state.user.role === "admin");
}

function canTab(tabId) {
  if (isAdmin()) return true;
  return Boolean(state.permissions && state.permissions[tabId] && state.permissions[tabId].visible);
}

function canFeature(tabId, featKey) {
  if (isAdmin()) return true;
  if (!canTab(tabId)) return false;
  const feats = state.permissions[tabId]?.features || {};
  return Boolean(feats[featKey]);
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && !url.startsWith("/api/auth/")) {
    showLoginScreen();
  }
  return data;
}

function esc(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

function openModal(id) {
  document.getElementById(id).classList.remove("hidden");
}
function closeModal(id) {
  document.getElementById(id).classList.add("hidden");
}

function showProgress(text, pct = 100) {
  const banner = document.getElementById("global-progress");
  banner.classList.remove("hidden");
  document.getElementById("global-progress-text").textContent = text;
  document.getElementById("global-progress-fill").style.width = `${pct}%`;
}
function hideProgress() {
  document.getElementById("global-progress").classList.add("hidden");
}

function stripLegacyModelBanner(markup) {
  const wrapper = document.createElement("div");
  wrapper.innerHTML = markup || "";
  const matches = [...wrapper.querySelectorAll("div, p, span")].filter((el) => {
    const text = el.textContent.toLowerCase().replace(/\s+/g, " ");
    return text.includes("according to new book") && text.includes("model question paper 2027 onwards");
  });
  const line = matches.find((el) => ![...el.children].some((child) => matches.includes(child)));
  if (line) line.remove();
  return wrapper.innerHTML;
}

function logicCircuitSvg(id) {
  const inverted = id === "circuit_apb_plus_c";
  const nand = id === "nand_gate";
  if (!inverted && !nand && id !== "circuit_ab_plus_c") return "";
  const title = nand ? "Two input NAND gate" : `Logic circuit for ${inverted ? "A not AND B OR C" : "A AND B OR C"}`;
  if (nand) return `<svg viewBox="0 0 600 190" role="img" aria-label="${title}" xmlns="http://www.w3.org/2000/svg">
    <title>${title}</title><g fill="none" stroke="#0c4a6e" stroke-width="4" stroke-linecap="round" stroke-linejoin="round">
    <path d="M55 58H205M55 122H205M305 90H505"/><path d="M205 48H245A42 42 0 0 1 245 132H205Z" fill="#e0f2fe"/><circle cx="310" cy="90" r="6" fill="#fff"/></g>
    <g fill="#0c4a6e" font-family="Arial,sans-serif" font-size="22" font-weight="700"><text x="20" y="65">A</text><text x="20" y="129">B</text><text x="520" y="98">Y = (A · B)'</text><text x="215" y="98" font-size="16">AND</text></g></svg>`;
  const gateStart = inverted ? 360 : 265;
  const andEnd = inverted ? 450 : 355;
  const orStart = inverted ? 590 : 500;
  const output = inverted ? 760 : 680;
  return `<svg viewBox="0 0 820 220" role="img" aria-label="${title}" xmlns="http://www.w3.org/2000/svg">
    <title>${title}</title>
    <g fill="none" stroke="#0c4a6e" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round">
      ${inverted ? `<path d="M48 67H105M145 67H${gateStart} 82"/><path d="M105 42L145 67L105 92Z" fill="#e0f2fe"/><circle cx="151" cy="67" r="5.5" fill="#fff"/>` : `<path d="M48 82H${gateStart}"/>`}
      <path d="M48 138H${gateStart} 130"/>
      <path d="M${gateStart} 70H${gateStart + 42}A38 38 0 0 1 ${gateStart + 42} 146H${gateStart}Z" fill="#e0f2fe"/>
      <path d="M${andEnd} 108H${orStart - 52}V82H${orStart}"/>
      <path d="M48 184H${orStart - 35}V134H${orStart}"/>
      <path d="M${orStart} 68Q${orStart + 17} 108 ${orStart} 148Q${orStart + 34} 145 ${orStart + 66} 108Q${orStart + 34} 71 ${orStart} 68Z" fill="#e0f2fe"/>
      <path d="M${orStart + 66} 108H${output - 12}"/>
    </g>
    <g fill="#0c4a6e" font-family="Arial,sans-serif" font-size="18" font-weight="700">
      <text x="18" y="73">A</text><text x="18" y="144">B</text><text x="18" y="190">C</text>
      <text x="${gateStart + 10}" y="114" font-size="14">AND</text><text x="${orStart + 16}" y="114" font-size="14">OR</text>
      <text x="${output}" y="114">Y = ${inverted ? "A' · B + C" : "A · B + C"}</text>
    </g></svg>`;
}

function formatRichAnswerHtml(text, fallback = "Refer to textbook solution.") {
  const raw = (text || "").trim();
  if (!raw) return `<div class="muted">${esc(fallback)}</div>`;

  const blocks = [];
  const logicDiagramId = (diagram) => {
    const source = diagram.toLowerCase().replace(/\s/g, "");
    const compact = source.replace(/[^a-z0-9'+]/g, "");
    if (source.includes("nand") && source.includes("a") && source.includes("b")) return "nand_gate";
    if (source.includes("c") && source.includes("or")) {
      if (compact.includes("a'") || source.includes("a’") || source.includes("|>o")) return "circuit_apb_plus_c";
      if (source.includes("and")) return "circuit_ab_plus_c";
    }
    return "";
  };
  const diagRe = /\[Diagram:([A-Za-z0-9_]+)\]|\[Diagram\]\s*([\s\S]*?)\s*\[\/Diagram\]/gi;
  let pos = 0;
  const segs = [];
  for (const m of raw.matchAll(diagRe)) {
    if (m.index > pos) segs.push(["body", raw.slice(pos, m.index)]);
    if (m[1]) segs.push(["diagram_id", m[1].trim()]);
    else segs.push(["diagram", m[2] || ""]);
    pos = m.index + m[0].length;
  }
  if (pos < raw.length) segs.push(["body", raw.slice(pos)]);

  const isPipeRow = (ln) => ln.startsWith("|") && ln.endsWith("|") && (ln.match(/\|/g) || []).length >= 2;
  const splitPipeRow = (ln) => ln.slice(1, -1).split("|").map((c) => c.trim());
  const isDividerRow = (cells) => cells.some((c) => c !== "") && cells.every((c) => c === "" || /^:?-{2,}:?$/.test(c));

  for (const [stype, stxt] of segs) {
    if (stype === "diagram_id") {
      blocks.push(["diagram_id", stxt]);
      continue;
    }
    if (stype === "diagram") {
      if (stxt.trim()) blocks.push([logicDiagramId(stxt) ? "diagram_id" : "diagram", logicDiagramId(stxt) || stxt.replace(/\s+$/, "")]);
      continue;
    }
    let codeBuf = [];
    let tblBuf = [];
    const flushCode = () => {
      if (codeBuf.length) {
        blocks.push(["code", codeBuf.join("\n")]);
        codeBuf = [];
      }
    };
    const flushTbl = () => {
      if (!tblBuf.length) return;
      const cleaned = tblBuf.filter((cells) => !isDividerRow(cells));
      if (cleaned.length) {
        const headers = cleaned[0];
        const rows = cleaned.slice(1).map((r) => {
          const copy = r.slice(0, headers.length);
          while (copy.length < headers.length) copy.push("");
          return copy;
        });
        blocks.push(["table", { headers, rows }]);
      }
      tblBuf = [];
    };

    for (const line of stxt.split(/\r?\n/)) {
      const tr = line.trim();
      if (!tr) {
        flushCode();
        flushTbl();
        continue;
      }
      if (isPipeRow(tr)) {
        flushCode();
        tblBuf.push(splitPipeRow(tr));
        continue;
      }
      flushTbl();
      if (tr.startsWith("###")) {
        flushCode();
        blocks.push(["heading", tr.replace(/^#+\s*/, "")]);
      } else if (line.startsWith("  ") || tr.startsWith("# ")) {
        codeBuf.push(line.replace(/\s+$/, ""));
      } else {
        flushCode();
        blocks.push(["text", tr]);
      }
    }
    flushCode();
    flushTbl();
  }

  return `<div class="rich-sol">${blocks
    .map(([t, v]) => {
      if (t === "heading") return `<div class="rich-sol-h">${esc(v)}</div>`;
      if (t === "diagram_id") {
        const circuitSvg = logicCircuitSvg(v);
        if (circuitSvg) return `<div class="diagram-card circuit-svg">${circuitSvg}</div>`;
        return `<div class="diagram-card"><img src="/api/diagram/${encodeURIComponent(v)}.svg" alt="3D Logic / Concept Diagram" class="diagram-img" loading="lazy" /></div>`;
      }
      if (t === "diagram") {
        return `<div class="diagram-card"><div class="diagram-label">Diagram</div><pre class="diagram-block">${esc(v)}</pre></div>`;
      }
      if (t === "table") {
        const th = v.headers.map((h) => `<th>${esc(h)}</th>`).join("");
        const tb = v.rows.map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("");
        return `<table class="cmp-table"><thead><tr>${th}</tr></thead><tbody>${tb}</tbody></table>`;
      }
      if (t === "code") return `<pre class="code-block">${esc(v)}</pre>`;
      return `<div class="rich-sol-line">${esc(v)}</div>`;
    })
    .join("")}</div>`;
}

function showDownloadToast(url, filename, barId = "") {
  if (barId) {
    const bar = document.getElementById(barId);
    if (bar) {
      bar.classList.remove("hidden");
      bar.innerHTML = `
        <strong>Export Ready: ${esc(filename)}</strong>
        <a class="btn btn-primary btn-sm" href="${esc(url)}" download="${esc(filename)}" target="_blank">Click to Download ${esc(filename)}</a>
      `;
    }
  }
  const old = document.getElementById("export-ready-toast");
  if (old) old.remove();
  const box = document.createElement("div");
  box.id = "export-ready-toast";
  box.className = "export-toast";
  box.innerHTML = `
    <div>
      <strong>Ready: ${esc(filename)}</strong>
      <div class="muted" style="font-size:13px;">File prepared. <a href="${esc(url)}" download="${esc(filename)}" target="_blank" style="color:#0284c7;font-weight:700;">Click here to download</a></div>
    </div>
    <button class="btn btn-sm" onclick="this.parentElement.remove()">Close</button>
  `;
  document.body.appendChild(box);
  setTimeout(() => {
    if (box.parentElement) box.remove();
  }, 20000);
}

async function downloadFileFromPost(url, payload, fallbackName, barId = "") {
  showProgress(`Generating ${fallbackName}...`, 70);
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...payload, as_link: true }),
    });
    const data = await res.json().catch(() => null);
    hideProgress();
    if (!res.ok || !data || !data.ok || !data.url) {
      alert((data && data.error) || "Export failed. Please try again.");
      return;
    }
    const fname = data.filename || fallbackName;
    showDownloadToast(data.url, fname, barId);

    // Trigger file download cleanly across Chrome, Firefox, Edge, and VS Code Simple Browser
    let iframe = document.getElementById("hidden-download-frame");
    if (!iframe) {
      iframe = document.createElement("iframe");
      iframe.id = "hidden-download-frame";
      iframe.style.display = "none";
      document.body.appendChild(iframe);
    }
    iframe.src = data.url;
  } catch (err) {
    hideProgress();
    alert(`Export error: ${err.message || err}`);
  }
}

// =====================================================================
// Authentication, Role Controls & Bootstrap
// =====================================================================
function showLoginScreen() {
  state.user = null;
  document.getElementById("login-screen").classList.remove("hidden");
  document.getElementById("app-shell").classList.add("hidden");
  document.getElementById("login-step-credentials").classList.remove("hidden");
  document.getElementById("login-step-mfa").classList.add("hidden");
  document.getElementById("login-error").classList.add("hidden");
}

function showAppShell() {
  document.getElementById("login-screen").classList.add("hidden");
  document.getElementById("app-shell").classList.remove("hidden");
}

function applyAccessControls() {
  const admin = isAdmin();
  document.querySelectorAll(".admin-only").forEach((el) => {
    el.classList.toggle("hidden", !admin);
  });

  const badge = document.getElementById("auth-user-badge");
  if (badge && state.user) {
    badge.textContent = admin ? `Admin: ${state.user.username}` : `Student: ${state.user.username}`;
  }

  // Sidebar & Tab Visibility
  document.getElementById("nav-announcements").classList.toggle("hidden", !canTab("announcements"));
  document.getElementById("nav-practice").classList.toggle("hidden", !canTab("practice"));
  document.getElementById("nav-test").classList.toggle("hidden", !canTab("test"));
  document.getElementById("sidebar-chapters-section").classList.toggle("hidden", !canTab("chapters"));

  // Practice Upload PDF & Imports & Add Question buttons
  const canUpload = canFeature("practice", "upload_pdf");
  document.getElementById("btn-upload-practice-pdf").classList.toggle("hidden", !canUpload);
  document.getElementById("btn-practice-imports").classList.toggle("hidden", !canUpload);
  if (!canUpload) {
    document.getElementById("practice-imports-panel").classList.add("hidden");
    document.getElementById("prac-upload-result").classList.add("hidden");
  }
  document.getElementById("btn-add-practice").classList.toggle("hidden", !canFeature("practice", "add_questions"));

  // Chapter Controls
  document.getElementById("btn-ch-bookmark").classList.toggle("hidden", !admin);
  document.getElementById("btn-ch-toggle-sols").classList.toggle("hidden", !canFeature("chapters", "view_solutions"));
  const canChExp = canFeature("chapters", "export_files");
  document.getElementById("btn-ch-export-docx").classList.toggle("hidden", !canChExp);
  document.getElementById("btn-ch-export-pdf").classList.toggle("hidden", !canChExp);

  // Test Controls (Answer Key tab & Exports)
  const keyTabBtn = document.querySelector(".tab-btn[data-testtab='key']");
  const canKey = canFeature("test", "show_answer_key");
  if (keyTabBtn) keyTabBtn.classList.toggle("hidden", !canKey);
  if (!canKey) {
    document.getElementById("preview-key").classList.add("hidden");
    document.getElementById("preview-paper").classList.remove("hidden");
    document.querySelectorAll(".tab-btn[data-testtab]").forEach((b) => {
      b.classList.toggle("active", b.dataset.testtab === "paper");
    });
  }
  const canTestExp = canFeature("test", "export_files");
  document.getElementById("btn-test-docx").classList.toggle("hidden", !canTestExp);
  document.getElementById("btn-test-pdf").classList.toggle("hidden", !canTestExp);
}

function firstAllowedView() {
  if (isAdmin()) return state.view || "practice";
  const candidates = ["announcements", "practice", "test", "chapters"];
  if (state.view === "chapter" && canTab("chapters")) return "chapter";
  if (canTab(state.view)) return state.view;
  for (const c of candidates) {
    if (canTab(c)) {
      if (c === "chapters" && state.chapters.length) {
        state.currentChapterId = state.chapters[0].id;
        return "chapter";
      }
      return c;
    }
  }
  return "announcements";
}

async function bootstrap() {
  const me = await api("/api/auth/me");
  if (!me.authenticated) {
    showLoginScreen();
    return;
  }

  state.user = me.user;
  state.permissions = me.permissions || {};
  state.permissionSchema = me.permission_schema || [];
  showAppShell();

  const data = await api("/api/bootstrap");
  state.user = data.user || state.user;
  state.permissions = data.permissions || state.permissions;
  state.permissionSchema = data.permission_schema || state.permissionSchema;
  state.chapters = data.chapters || [];

  try {
    const ptData = await api("/api/practice/topics");
    state.practiceChapters = ptData.chapters || [];
  } catch {
    state.practiceChapters = [];
  }

  if (isAdmin() && data.settings) {
    document.getElementById("chk-daily-scrape").checked = !!data.settings.daily_scrape_enabled;
    updateDailyStatusBanner(data.schedule);

    const pdfSel = document.getElementById("modal-pdf-select");
    pdfSel.innerHTML = `<option value="">-- Choose detected PDF --</option>`;
    (data.pdf_files || []).forEach((p) => {
      const name = p.split(/[\\/]/).pop();
      const opt = document.createElement("option");
      opt.value = p;
      opt.textContent = name;
      pdfSel.appendChild(opt);
    });
    if (data.settings.book_pdf_path) {
      document.getElementById("modal-pdf-path").value = data.settings.book_pdf_path;
    } else if (data.pdf_files && data.pdf_files.length) {
      const book = data.pdf_files.find((p) => !p.toLowerCase().includes("model")) || data.pdf_files[0];
      document.getElementById("modal-pdf-path").value = book;
    }
    document.getElementById("modal-ocr-status").textContent = data.ocr_available
      ? `OCR Ready: ${data.ocr_info}`
      : `OCR Note: ${data.ocr_info}`;

    if (state.chapters.length === 0) {
      openModal("modal-book");
    }
  } else {
    document.getElementById("daily-status-line").textContent = "Sindh Textbook Board (New Book) • Student View";
  }

  renderSidebar(data.new_biek_count || 0, data.announcements_count || 0);
  populateChapterSelectsAndTestTopics();
  applyAccessControls();

  const nextView = firstAllowedView();
  switchView(nextView);
}

function updateDailyStatusBanner(sched) {
  if (!sched) return;
  const line = document.getElementById("daily-status-line");
  const summary = document.getElementById("biek-schedule-summary");
  const statusTxt = sched.is_scraping
    ? `Scraping now: ${sched.live_status}`
    : `Last daily check: ${sched.last_scrape_at} • Next auto-check: ${sched.next_scrape_at}`;
  line.textContent = "Sindh Textbook Board (New Book)";
  if (summary) summary.textContent = `2026 & Old Book items removed automatically. ${statusTxt}`;
}

function renderSidebar(newBiekCount, annCount = 0) {
  const bNew = document.getElementById("badge-biek-new");
  if (newBiekCount > 0 && isAdmin()) {
    bNew.textContent = `NEW: ${newBiekCount}`;
    bNew.classList.remove("hidden");
  } else {
    bNew.classList.add("hidden");
  }

  const bAnn = document.getElementById("badge-announcements");
  if (bAnn) {
    if (annCount > 0) {
      bAnn.textContent = String(annCount);
      bAnn.classList.remove("hidden");
    } else {
      bAnn.classList.add("hidden");
    }
  }

  const chBox = document.getElementById("sidebar-chapters");
  chBox.innerHTML = "";
  if (!state.chapters.length) {
    chBox.innerHTML = `<p class="muted" style="padding:8px;">No chapters loaded yet.</p>`;
    return;
  }
  state.chapters.forEach((ch) => {
    const btn = document.createElement("button");
    btn.className = "sb-btn";
    if (state.view === "chapter" && state.currentChapterId === ch.id) {
      btn.classList.add("active");
    }
    const star = ch.is_bookmarked && isAdmin() ? "★ " : "";
    const count = ch.exercise_count ?? ch.question_count ?? 0;
    btn.innerHTML = `<span>${esc(star + ch.chapter_number + ". " + ch.title)}</span><span class="pill">${count}</span>`;
    btn.onclick = () => {
      state.currentChapterId = ch.id;
      switchView("chapter");
    };
    chBox.appendChild(btn);
  });
}

function populateChapterSelectsAndTestTopics() {
  const apCh = document.getElementById("ap-chapter");
  const mpCh = document.getElementById("mp-chapter");
  apCh.innerHTML = "";
  if (mpCh) mpCh.innerHTML = "";
  const sourceChapters = state.chapters.length
    ? state.chapters
    : state.practiceChapters.map((c) => ({ chapter_number: c.chapter_number, title: c.chapter_title }));

  sourceChapters.forEach((ch) => {
    const optHtml = `<option value="${ch.chapter_number}">Ch ${ch.chapter_number}: ${esc(ch.title)}</option>`;
    apCh.innerHTML += optHtml;
    if (mpCh) mpCh.innerHTML += optHtml;
  });

  // Make a Test: Chapters & Topics tree
  const tree = document.getElementById("test-topics-tree");
  tree.innerHTML = "";
  state.practiceChapters.forEach((ch) => {
    const grp = document.createElement("div");
    grp.className = "test-ch-group";

    const chLabel = document.createElement("label");
    chLabel.className = "toggle-chip";
    chLabel.innerHTML = `<input type="checkbox" class="test-ch-master" data-ch="${ch.chapter_number}" /><span>Ch ${ch.chapter_number}: ${esc(ch.chapter_title)}</span>`;
    grp.appendChild(chLabel);

    (ch.topics || []).forEach((t) => {
      const tLabel = document.createElement("label");
      tLabel.className = "toggle-chip test-topic-indented";
      tLabel.innerHTML = `<input type="checkbox" class="test-topic-chk" data-ch="${ch.chapter_number}" value="${esc(t.topic_name)}" /><span>${esc(t.topic_name)}</span>`;
      grp.appendChild(tLabel);
    });

    const master = grp.querySelector(".test-ch-master");
    master.onchange = () => {
      grp.querySelectorAll(".test-topic-chk").forEach((el) => {
        el.checked = master.checked;
      });
    };

    tree.appendChild(grp);
  });
}

function switchView(viewName) {
  if (!isAdmin()) {
    if (viewName === "biek" || viewName === "admin") viewName = firstAllowedView();
    if (viewName === "chapter" && !canTab("chapters")) viewName = firstAllowedView();
    if (["announcements", "practice", "test"].includes(viewName) && !canTab(viewName)) {
      viewName = firstAllowedView();
    }
  }
  state.view = viewName;
  document.querySelectorAll(".view").forEach((el) => el.classList.add("hidden"));
  const target = document.getElementById(`view-${viewName}`);
  if (target) target.classList.remove("hidden");

  document.querySelectorAll(".sb-btn[data-view]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
  document.querySelectorAll("#sidebar-chapters .sb-btn").forEach((btn, idx) => {
    const ch = state.chapters[idx];
    btn.classList.toggle("active", viewName === "chapter" && ch && ch.id === state.currentChapterId);
  });

  if (viewName === "announcements") loadAnnouncementsView();
  if (viewName === "practice") loadPracticeView();
  if (viewName === "biek" && isAdmin()) loadBiekView();
  if (viewName === "admin" && isAdmin()) loadAdminView();
  if (viewName === "chapter") loadChapterView(state.currentChapterId);
}

// =====================================================================
// Practise Questions (Chapters -> Topics -> Theory & Coding)
// =====================================================================
async function loadPracticeView() {
  const data = await api("/api/practice/topics");
  state.practiceChapters = data.chapters || [];
  const tree = document.getElementById("practice-tree");
  const previousScrollTop = tree.scrollTop;
  tree.innerHTML = "";

  const allBtn = document.createElement("button");
  allBtn.className = `prac-topic-btn ${state.practiceChapterNum === null && !state.practiceSourceRef ? "active" : ""}`;
  allBtn.innerHTML = `<span>All Chapters &amp; Topics</span>`;
  allBtn.onclick = () => {
    state.practiceChapterNum = null;
    state.practiceTopic = "";
    state.practiceSourceRef = "";
    loadPracticeView();
  };
  tree.appendChild(allBtn);

  state.practiceChapters.forEach((ch) => {
    const h = document.createElement("button");
    h.type = "button";
    h.className = `prac-ch-title prac-ch-select ${state.practiceChapterNum === ch.chapter_number && !state.practiceTopic ? "active" : ""}`;
    h.textContent = `Chapter ${ch.chapter_number}: ${ch.chapter_title}`;
    h.onclick = () => {
      state.practiceChapterNum = ch.chapter_number;
      state.practiceTopic = "";
      state.practiceSourceRef = "";
      loadPracticeView();
    };
    tree.appendChild(h);

    if (!ch.topics || ch.topics.length === 0) {
      const p = document.createElement("div");
      p.className = "muted";
      p.textContent = "No topics loaded yet.";
      tree.appendChild(p);
      return;
    }

    ch.topics.forEach((t) => {
      const btn = document.createElement("button");
      const isAct =
        state.practiceChapterNum === ch.chapter_number && state.practiceTopic === t.topic_name;
      btn.className = `prac-topic-btn ${isAct ? "active" : ""}`;
      btn.innerHTML = `
        <span>${esc(t.topic_name)}</span>
        <span class="pill">${t.theory_count}T / ${t.coding_count}C</span>`;
      btn.onclick = () => {
        state.practiceChapterNum = ch.chapter_number;
        state.practiceTopic = t.topic_name;
        state.practiceSourceRef = "";
        loadPracticeView();
      };
      tree.appendChild(btn);
    });
  });

  tree.scrollTop = previousScrollTop;
  await loadPracticeQuestions();
}

async function loadPracticeQuestions() {
  const params = new URLSearchParams();
  if (state.practiceChapterNum !== null) params.set("chapter_number", state.practiceChapterNum);
  if (state.practiceTopic) params.set("topic_name", state.practiceTopic);
  if (state.practiceSourceRef) params.set("source_ref", state.practiceSourceRef);
  params.set("category", document.getElementById("prac-cat-filter").value);
  params.set("question_type", document.getElementById("prac-type-filter").value);
  params.set("q", document.getElementById("prac-search").value);

  const heading = state.practiceSourceRef
    ? `Source: ${state.practiceSourceRef}`
    : state.practiceTopic
      ? `Chapter ${state.practiceChapterNum} — ${state.practiceTopic}`
      : state.practiceChapterNum !== null
        ? `Chapter ${state.practiceChapterNum} — All Topics`
        : "All Chapters & Topics";
  document.getElementById("practice-selected-heading").textContent = heading;
  const clearSource = document.getElementById("btn-clear-practice-source");
  clearSource.classList.toggle("hidden", !state.practiceSourceRef);
  clearSource.onclick = () => {
    state.practiceSourceRef = "";
    loadPracticeView();
  };
  const deleteSource = document.getElementById("btn-delete-practice-source");
  deleteSource.classList.toggle("hidden", !state.practiceSourceRef || !isAdmin());
  deleteSource.onclick = async () => {
    const sourceRef = state.practiceSourceRef;
    if (!sourceRef || !window.confirm(`Delete every question from “${sourceRef}”? This cannot be undone.`)) return;
    const res = await api("/api/practice/source/delete", {
      method: "POST",
      body: JSON.stringify({ source_ref: sourceRef }),
    });
    let deletedCount = Number(res.deleted || 0);
    if (!res.ok && res.error === "Not found") {
      const params = new URLSearchParams({ source_ref: sourceRef, category: "all", question_type: "all" });
      const sourceQuestions = await api(`/api/practice/questions?${params.toString()}`);
      const questions = sourceQuestions.questions || [];
      let results = [];
      for (let i = 0; i < questions.length; i += 12) {
        const batch = questions.slice(i, i + 12);
        results = results.concat(await Promise.all(batch.map((q) =>
          api(`/api/practice/questions/${q.id}/delete`, { method: "POST", body: JSON.stringify({}) })
        )));
      }
      deletedCount = results.filter((item) => item.ok).length;
      res.ok = deletedCount === questions.length;
    }
    if (!res.ok) {
      alert(res.error || "Could not delete questions from this source.");
      return;
    }
    state.practiceSourceRef = "";
    await loadPracticeView();
    alert(`Deleted ${deletedCount} question(s) from ${sourceRef}.`);
  };

  const data = await api(`/api/practice/questions?${params.toString()}`);
  const box = document.getElementById("practice-questions-list");
  box.innerHTML = "";

  if (!data.questions || data.questions.length === 0) {
    box.innerHTML = `<div class="card muted">No practice questions match this selection.</div>`;
    return;
  }

  const allowSol = canFeature("practice", "view_solutions");
  const allowMove = canFeature("practice", "move_questions");
  const allowDel = canFeature("practice", "delete_questions");

  data.questions.forEach((q, idx) => {
    const card = document.createElement("div");
    card.className = "card";
    const catPill = q.category === "Coding" ? "pill-coding" : "pill-theory";
    const optsHtml = (q.options || []).length
      ? `<div class="q-options">${q.options.map((o, i) => `<div><strong>(${String.fromCharCode(97 + i)})</strong> ${esc(o)}</div>`).join("")}</div>`
      : "";

    const ansId = `prac-ans-${q.id}`;
    const rawAns = q.answer_or_code || "";
    const ansBody = allowSol
      ? (q.category === "Coding" && rawAns.includes("\n") && !rawAns.includes("###") && !rawAns.includes("[Diagram")
        ? `<pre class="code-block">${esc(rawAns)}</pre>`
        : `<div class="answer-box"><strong>Solution:</strong>${formatRichAnswerHtml(rawAns, "Refer to textbook notes.")}</div>`)
      : "";

    card.innerHTML = `
      <div class="q-card-head">
        <div>
          <span class="pill ${catPill}">${esc(q.category)}</span>
          <span class="pill">${esc(q.question_type)} &bull; ${q.marks} Marks</span>
          <button class="pill source-ref-btn" type="button" title="Show all questions from this source">${esc(q.source_ref)}</button>
          <span class="muted">Ch ${q.chapter_number} &bull; ${esc(q.topic_name)}</span>
        </div>
        <div class="q-row-actions">
          ${allowMove ? `<button class="btn btn-sm btn-move-practice" type="button">Move</button><button class="btn btn-sm btn-edit-practice" type="button">Edit</button>` : ""}
          ${allowDel ? `<button class="btn btn-sm btn-delete-practice" type="button">Delete</button>` : ""}
          ${allowSol ? `<button class="btn btn-sm" type="button" onclick="document.getElementById('${ansId}').classList.toggle('hidden')">Show / Hide Solution</button>` : ""}
        </div>
      </div>
      <div><strong>Q${idx + 1}.</strong> ${esc(q.question_text)}</div>
      ${optsHtml}
      ${allowSol ? `<div id="${ansId}" class="hidden">${ansBody}</div>` : ""}
    `;
    const moveBtn = card.querySelector(".btn-move-practice");
    if (moveBtn) moveBtn.onclick = () => openPracticeMoveModal(q);
    const editBtn = card.querySelector(".btn-edit-practice");
    if (editBtn) editBtn.onclick = () => openPracticeEditor(q);
    card.querySelector(".source-ref-btn").onclick = () => {
      state.practiceChapterNum = null;
      state.practiceTopic = "";
      state.practiceSourceRef = q.source_ref || "";
      loadPracticeView();
    };
    const delBtn = card.querySelector(".btn-delete-practice");
    if (delBtn) {
      delBtn.onclick = async () => {
        if (!window.confirm("Delete this practice question?")) return;
        const res = await api(`/api/practice/questions/${q.id}/delete`, { method: "POST", body: JSON.stringify({}) });
        if (!res.ok) {
          alert(res.error || "Could not delete this question.");
          return;
        }
        await loadPracticeView();
      };
    }
    box.appendChild(card);
  });
}

function populateTopicOptionsForSelect(selectId, customFieldId, customInputId, chapterNumber, selectedTopic = "") {
  const select = document.getElementById(selectId);
  const customField = document.getElementById(customFieldId);
  const customInput = document.getElementById(customInputId);
  const chapter = state.practiceChapters.find((ch) => Number(ch.chapter_number) === Number(chapterNumber));
  const topics = [...new Set((chapter?.topics || []).map((topic) => topic.topic_name))];
  select.innerHTML = "";
  topics.forEach((topic) => select.add(new Option(topic, topic)));
  select.add(new Option("Custom topic…", "__custom__"));

  if (selectedTopic && !topics.includes(selectedTopic)) {
    select.add(new Option(`${selectedTopic} (current topic)`, selectedTopic));
  }
  if (selectedTopic) select.value = selectedTopic;
  else if (topics.length) select.value = topics[0];
  else select.value = "__custom__";

  const customSelected = select.value === "__custom__";
  customField.classList.toggle("hidden", !customSelected);
  if (customSelected) customInput.value = selectedTopic === "__custom__" ? "" : selectedTopic;
  else customInput.value = "";
}

function populatePracticeTopicOptions(chapterNumber, selectedTopic = "") {
  populateTopicOptionsForSelect("ap-topic", "ap-custom-topic-field", "ap-custom-topic", chapterNumber, selectedTopic);
}

function openPracticeMoveModal(question) {
  state.movingPracticeQuestion = question;
  document.getElementById("mp-question-preview").innerHTML =
    `<strong>Current:</strong> Ch ${question.chapter_number} &bull; ${esc(question.topic_name)}<div class="muted" style="margin-top:4px;">${esc(question.question_text)}</div>`;
  document.getElementById("mp-chapter").value = String(question.chapter_number);
  populateTopicOptionsForSelect("mp-topic", "mp-custom-topic-field", "mp-custom-topic", question.chapter_number, question.topic_name);
  openModal("modal-move-practice");
}

function openPracticeEditor(question) {
  state.editingPracticeQuestionId = question ? question.id : null;
  document.getElementById("practice-modal-title").textContent = question ? "Edit / Reclassify Question" : "Add Practice Question";
  document.getElementById("btn-save-practice").textContent = question ? "Save Changes" : "Save Question";
  const chapterNumber = String(question?.chapter_number ?? state.practiceChapterNum ?? state.chapters[0]?.chapter_number ?? "");
  document.getElementById("ap-chapter").value = chapterNumber;
  populatePracticeTopicOptions(chapterNumber, question?.topic_name || state.practiceTopic || "");
  document.getElementById("ap-category").value = question?.category || "Theory";
  document.getElementById("ap-type").value = question?.question_type || "Short";
  document.getElementById("ap-question").value = question?.question_text || "";
  document.getElementById("ap-answer").value = question?.answer_or_code || "";
  document.getElementById("ap-options").value = (question?.options || []).join("\n");
  openModal("modal-add-practice");
}

async function loadPracticeImports() {
  const list = document.getElementById("practice-imports-list");
  const data = await api("/api/practice/imports");
  const imports = data.imports || [];
  list.innerHTML = "";
  if (!imports.length) {
    list.innerHTML = `<p class="muted">No uploaded practice PDFs are being tracked yet.</p>`;
    return;
  }
  imports.forEach((item) => {
    const card = document.createElement("div");
    card.className = "practice-import-row";
    card.innerHTML = `<div><strong>${esc(item.original_name)}</strong><div class="muted">${item.question_count} extracted questions · Imported ${esc(item.imported_at)}</div></div><button class="btn btn-sm btn-delete-import" type="button">Remove PDF &amp; Questions</button>`;
    card.querySelector(".btn-delete-import").onclick = async () => {
      if (!window.confirm(`Remove ${item.original_name} and all questions imported from it?`)) return;
      const res = await api(`/api/practice/imports/${item.id}/delete`, { method: "POST", body: JSON.stringify({}) });
      if (!res.ok) {
        alert(res.error || "Could not remove this PDF import.");
        return;
      }
      await loadPracticeImports();
      await loadPracticeView();
    };
    list.appendChild(card);
  });
}

// =====================================================================
// Student Announcements (Pushed from BIEK by Admin)
// =====================================================================
async function loadAnnouncementsView() {
  const list = document.getElementById("announcements-list");
  list.innerHTML = `<div class="card muted">Loading announcements...</div>`;
  const data = await api("/api/announcements");
  if (!data.ok) {
    list.innerHTML = `<div class="card muted">${esc(data.error || "Announcements unavailable.")}</div>`;
    return;
  }
  const anns = data.announcements || [];
  const bAnn = document.getElementById("badge-announcements");
  if (bAnn) {
    bAnn.textContent = String(anns.length);
    bAnn.classList.toggle("hidden", anns.length === 0);
  }
  if (!anns.length) {
    list.innerHTML = `<div class="card muted">No BIEK announcements have been published to students yet.</div>`;
    return;
  }
  const allowLinks = canFeature("announcements", "view_links");
  list.innerHTML = "";
  anns.forEach((a) => {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `
      <div class="q-card-head">
        <div>
          <span class="pill pill-accent">${esc(a.category || "BIEK Notice")}</span>
          <strong>${esc(a.title)}</strong>
        </div>
        <span class="muted">${esc(a.published_at || "")}</span>
      </div>
      <div class="muted">${esc(a.summary || a.source_name || "Official BIEK Update")}</div>
      <div class="btn-row" style="margin-top:10px;">
        ${allowLinks && a.url ? `<a class="btn btn-primary" href="${esc(a.url)}" target="_blank">Open Official Link</a>` : ""}
        ${isAdmin() ? `<button class="btn btn-danger-soft btn-del-ann" type="button">Remove from Student Announcements</button>` : ""}
      </div>
    `;
    const delBtn = card.querySelector(".btn-del-ann");
    if (delBtn) {
      delBtn.onclick = async () => {
        const res = await api(`/api/announcements/${a.id}/delete`, { method: "POST", body: JSON.stringify({}) });
        if (!res.ok) {
          alert(res.error || "Could not remove announcement.");
          return;
        }
        await loadAnnouncementsView();
      };
    }
    list.appendChild(card);
  });
}

// =====================================================================
// Latest from BIEK (2027+ New Book Only — Admin)
// =====================================================================
async function loadBiekView() {
  const ed = document.getElementById("biek-edition-filter").value;
  const cat = document.getElementById("biek-cat-filter").value;
  const search = document.getElementById("biek-search").value.trim().toLowerCase();

  const data = await api("/api/biek");
  updateDailyStatusBanner(data.schedule);

  const list = document.getElementById("biek-items-list");
  list.innerHTML = "";

  const filtered = (data.items || []).filter((it) => {
    const eff = it.effective_label;
    if (ed === "new_only" && eff !== "NEW BOOK") return false;
    if (ed === "unseen" && !it.is_new) return false;
    if (cat !== "All" && it.category !== cat) return false;
    if (search && !(it.title + " " + it.url).toLowerCase().includes(search)) return false;
    return true;
  });

  if (!filtered.length) {
    list.innerHTML = `<div class="card muted">No New Book (2027+) items match right now. Click "Check BIEK Now" to refresh.</div>`;
  } else {
    filtered.forEach((it) => {
      const card = document.createElement("div");
      card.className = "card";
      const eff = it.effective_label;
      const badgeCls = eff === "NEW BOOK" ? "pill-new-book" : "pill-unsure";
      const newBadge = it.is_new ? `<span class="pill pill-danger">NEW</span>` : "";
      const pubBadge = it.is_published_to_students ? `<span class="pill pill-accent">In Announcements</span>` : "";
      const isPdf = it.url.toLowerCase().includes(".pdf");

      card.innerHTML = `
        <div class="q-card-head">
          <div>
            ${newBadge}
            ${pubBadge}
            <span class="pill ${badgeCls}">${esc(eff)}</span>
            <strong>${esc(it.title)}</strong>
          </div>
          <select class="ov-select" style="width:auto;" data-id="${it.id}">
            <option value="">Auto (${esc(it.auto_label)})</option>
            <option value="NEW BOOK">NEW BOOK</option>
            <option value="OLD BOOK">OLD BOOK (Hide)</option>
            <option value="UNSURE">UNSURE</option>
          </select>
        </div>
        <div class="muted">${esc(it.source_name)} &bull; ${esc(it.category)} &bull; Year: ${esc(it.detected_year || "2027+")} &bull; ${esc(it.label_reason)}</div>
        <div class="btn-row" style="margin-top:10px;">
          ${isPdf && !it.is_downloaded ? `<button class="btn btn-primary btn-dl-item" data-id="${it.id}">Download &amp; Extract Questions</button>` : ""}
          ${it.is_downloaded ? `<a class="btn btn-primary" href="/api/biek/${it.id}/open-pdf" target="_blank">Open PDF</a>` : ""}
          <a class="btn" href="${esc(it.url)}" target="_blank">Open Source Link</a>
          ${it.is_published_to_students
            ? `<button class="btn btn-unpub-student" data-id="${it.id}">Remove from Announcements</button>`
            : `<button class="btn btn-primary btn-pub-student" data-id="${it.id}">Move to Students</button>`}
          ${it.is_new ? `<button class="btn btn-seen-item" data-id="${it.id}">Mark Seen</button>` : ""}
          <button class="btn btn-danger-soft btn-del-item" data-id="${it.id}">Remove</button>
        </div>
      `;
      const sel = card.querySelector(".ov-select");
      if (it.manual_label) sel.value = it.manual_label;
      sel.onchange = async () => {
        await api(`/api/biek/${it.id}/override`, {
          method: "POST",
          body: JSON.stringify({ label: sel.value || null }),
        });
        await bootstrap();
        loadBiekView();
      };
      const dlBtn = card.querySelector(".btn-dl-item");
      if (dlBtn) {
        dlBtn.onclick = async () => {
          showProgress("Downloading and extracting questions...", 65);
          const res = await api(`/api/biek/${it.id}/download`, { method: "POST" });
          hideProgress();
          alert(res.message);
          await bootstrap();
          loadBiekView();
        };
      }
      const pubBtn = card.querySelector(".btn-pub-student");
      if (pubBtn) {
        pubBtn.onclick = async () => {
          const res = await api(`/api/biek/${it.id}/move-to-students`, { method: "POST", body: JSON.stringify({}) });
          if (!res.ok) {
            alert(res.error || "Could not move announcement to students.");
            return;
          }
          await bootstrap();
          loadBiekView();
        };
      }
      const unpubBtn = card.querySelector(".btn-unpub-student");
      if (unpubBtn) {
        unpubBtn.onclick = async () => {
          await api(`/api/biek/${it.id}/unpublish-students`, { method: "POST", body: JSON.stringify({}) });
          await bootstrap();
          loadBiekView();
        };
      }
      const seenBtn = card.querySelector(".btn-seen-item");
      if (seenBtn) {
        seenBtn.onclick = async () => {
          await api(`/api/biek/${it.id}/seen`, { method: "POST" });
          await bootstrap();
          loadBiekView();
        };
      }
      const delBtn = card.querySelector(".btn-del-item");
      if (delBtn) {
        delBtn.onclick = async () => {
          const res = await api(`/api/biek/${it.id}/delete`, { method: "POST" });
          if (!res.ok) {
            alert(res.error || "Could not remove notification.");
            return;
          }
          await bootstrap();
          loadBiekView();
        };
      }
      list.appendChild(card);
    });
  }

  const logsBox = document.getElementById("scrape-logs-list");
  logsBox.innerHTML = (data.logs || []).length
    ? data.logs
        .map(
          (l) =>
            `<div class="log-row"><strong>${esc(l.run_at)}</strong> [${esc(l.trigger_type)} / ${esc(l.status)}] — ${esc(l.message)}</div>`
        )
        .join("")
    : `<div class="muted">No scrape history recorded yet.</div>`;
}

// =====================================================================
// Admin Settings (Student Visibility Tabs/Features + MFA + Password)
// =====================================================================
async function loadAdminView() {
  if (!isAdmin()) return;
  const data = await api("/api/admin/student-permissions");
  if (data.ok && data.permissions) {
    state.permissions = data.permissions;
    state.permissionSchema = data.schema || state.permissionSchema;
  }
  renderStudentVisibilityUI();
  syncAdminSecurityUI();
}

function renderStudentVisibilityUI() {
  const schema = state.permissionSchema || [];
  const tabsList = document.getElementById("visibility-tabs-list");
  const detailBox = document.getElementById("visibility-tab-detail");
  if (!tabsList || !detailBox || !schema.length) return;

  if (!schema.some((t) => t.tab_id === state.selectedVisTab)) {
    state.selectedVisTab = schema[0].tab_id;
  }

  tabsList.innerHTML = "";
  schema.forEach((tab) => {
    const tState = state.permissions[tab.tab_id] || { visible: false, features: {} };
    const enabledCount = tab.features.filter((f) => Boolean(tState.features && tState.features[f.key])).length;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `vis-tab-btn ${tab.tab_id === state.selectedVisTab ? "active" : ""}`;
    btn.dataset.tabid = tab.tab_id;
    btn.innerHTML = `
      <div>
        <div>${esc(tab.label)}</div>
        <div class="muted" style="font-size:12px;">${enabledCount}/${tab.features.length} features enabled</div>
      </div>
      <span class="pill ${tState.visible ? "pill-accent" : ""}">${tState.visible ? "Visible" : "Hidden"}</span>
    `;
    btn.onclick = () => {
      state.selectedVisTab = tab.tab_id;
      renderStudentVisibilityUI();
    };
    tabsList.appendChild(btn);
  });

  const activeTab = schema.find((t) => t.tab_id === state.selectedVisTab) || schema[0];
  const curTabState = state.permissions[activeTab.tab_id] || { visible: true, features: {} };
  const featRowsHtml = activeTab.features
    .map((f) => {
      const checked = Boolean(curTabState.features && curTabState.features[f.key]);
      return `
        <div class="vis-feature-row">
          <div><strong>${esc(f.label)}</strong></div>
          <label class="vis-switch-label">
            <input type="checkbox" class="vis-feat-chk" data-tab="${esc(activeTab.tab_id)}" data-feat="${esc(f.key)}" ${checked ? "checked" : ""} />
            <span>${checked ? "Allowed" : "Hidden"}</span>
          </label>
        </div>
      `;
    })
    .join("");

  detailBox.innerHTML = `
    <div class="row-between" style="margin-bottom:8px;">
      <div>
        <h3 style="margin:0;">${esc(activeTab.label)}</h3>
        <div class="muted" style="font-size:13px;">${esc(activeTab.description)}</div>
      </div>
      <label class="toggle-chip">
        <input type="checkbox" id="vis-master-tab-chk" ${curTabState.visible ? "checked" : ""} />
        <span><strong>Show Tab to Students</strong></span>
      </label>
    </div>
    <hr style="margin:10px 0;" />
    <strong style="display:block;margin-bottom:8px;">Features Inside “${esc(activeTab.label)}”</strong>
    <div class="cards-stack">${featRowsHtml}</div>
  `;

  const masterChk = document.getElementById("vis-master-tab-chk");
  masterChk.onchange = () => {
    state.permissions[activeTab.tab_id].visible = masterChk.checked;
    renderStudentVisibilityUI();
  };
  detailBox.querySelectorAll(".vis-feat-chk").forEach((chk) => {
    chk.onchange = () => {
      const tid = chk.dataset.tab;
      const fk = chk.dataset.feat;
      state.permissions[tid].features[fk] = chk.checked;
      renderStudentVisibilityUI();
    };
  });
}

function syncAdminSecurityUI() {
  const mfaOn = Boolean(state.user && state.user.mfa_enabled);
  const badge = document.getElementById("mfa-status-badge");
  if (badge) {
    badge.textContent = mfaOn ? "MFA Enabled" : "Not Configured";
    badge.className = `pill ${mfaOn ? "pill-accent" : "pill-danger"}`;
  }
  document.getElementById("mfa-disable-box").classList.toggle("hidden", !mfaOn);

  const warnBox = document.getElementById("cpw-need-mfa-warning");
  const verifyBox = document.getElementById("cpw-step-verify");
  const formBox = document.getElementById("cpw-step-form");

  if (!mfaOn) {
    warnBox.classList.remove("hidden");
    verifyBox.classList.add("hidden");
    formBox.classList.add("hidden");
  } else if (!state.adminMfaVerified) {
    warnBox.classList.add("hidden");
    verifyBox.classList.remove("hidden");
    formBox.classList.add("hidden");
  } else {
    warnBox.classList.add("hidden");
    verifyBox.classList.add("hidden");
    formBox.classList.remove("hidden");
  }
}

// =====================================================================
// Chapter Page (Exercise Questions & Solutions)
// =====================================================================
async function loadChapterView(chapterId) {
  if (!chapterId) return;
  const data = await api(`/api/chapters/${chapterId}`);
  const ch = data.chapter;
  if (!ch) return;

  const exercises = data.exercises || [];
  const allowSol = canFeature("chapters", "view_solutions");
  document.getElementById("ch-heading").textContent = allowSol
    ? `Chapter ${ch.chapter_number}: ${ch.title} — Exercise & Solutions`
    : `Chapter ${ch.chapter_number}: ${ch.title} — Exercises`;
  document.getElementById("ch-meta").textContent = `Book Pages ${ch.page_range || "N/A"} • ${exercises.length} Exercise Questions`;
  document.getElementById("btn-ch-bookmark").textContent = ch.is_bookmarked ? "★ Bookmarked" : "☆ Bookmark";

  const box = document.getElementById("ch-exercises-list");
  box.innerHTML = "";
  if (!exercises.length) {
    box.innerHTML = `<div class="card muted">No exercise questions found for this chapter yet.</div>`;
    return;
  }

  const groups = [
    ["MCQ", "1. Encircle the Correct Answer (MCQs)"],
    ["Short", "2. Fill in the Blanks & Short Descriptive Questions"],
    ["Long", "3. Detailed Answer Questions"],
  ];

  groups.forEach(([qtype, heading]) => {
    const subset = exercises.filter((q) => q.question_type === qtype);
    if (!subset.length) return;

    const secHdr = document.createElement("div");
    secHdr.className = "section-divider";
    secHdr.textContent = `${heading} (${subset.length})`;
    box.appendChild(secHdr);

    subset.forEach((q, idx) => {
      const card = document.createElement("div");
      card.className = "card";
      const optsHtml = (q.options || []).length
        ? `<div class="q-options">${q.options.map((o, i) => `<div><strong>(${String.fromCharCode(97 + i)})</strong> ${esc(o)}</div>`).join("")}</div>`
        : "";
      const solHidden = state.showAllExerciseSolutions ? "" : "hidden";
      const rawAns = q.answer_text || "";
      const solHtml = allowSol
        ? (q.category === "Coding" && rawAns.includes("\n") && !rawAns.includes("###") && !rawAns.includes("[Diagram")
          ? `<pre class="code-block ch-sol-block ${solHidden}">${esc(rawAns)}</pre>`
          : `<div class="answer-box ch-sol-block ${solHidden}"><strong>Solution:</strong>${formatRichAnswerHtml(rawAns, "Solution included in textbook.")}</div>`)
        : "";

      card.innerHTML = `
        <div class="q-card-head">
          <div>
            <span class="pill">${esc(q.question_type)}</span>
            <span class="muted">${esc(q.topic_name || "")}</span>
          </div>
          ${allowSol ? `<button class="btn btn-sm" onclick="this.closest('.card').querySelector('.ch-sol-block').classList.toggle('hidden')">Toggle Solution</button>` : ""}
        </div>
        <div><strong>${idx + 1}.</strong> ${esc(q.question_text)}</div>
        ${optsHtml}
        ${solHtml}
      `;
      box.appendChild(card);
    });
  });
}

// =====================================================================
// Event Listeners
// =====================================================================
document.addEventListener("DOMContentLoaded", () => {
  const menuToggle = document.getElementById("btn-menu-toggle");
  const workspace = document.querySelector(".workspace");
  menuToggle.onclick = () => {
    const closed = workspace.classList.toggle("menu-closed");
    menuToggle.setAttribute("aria-expanded", String(!closed));
    menuToggle.setAttribute("aria-label", closed ? "Open menu" : "Close menu");
  };
  if (window.matchMedia("(max-width: 700px)").matches) {
    workspace.classList.add("menu-closed");
    menuToggle.setAttribute("aria-expanded", "false");
    menuToggle.setAttribute("aria-label", "Open menu");
  }
  document.getElementById("sidebar-menu").addEventListener("click", (e) => {
    if (!window.matchMedia("(max-width: 700px)").matches || !e.target.closest("button")) return;
    workspace.classList.add("menu-closed");
    menuToggle.setAttribute("aria-expanded", "false");
    menuToggle.setAttribute("aria-label", "Open menu");
  });
  const practiceTreeToggle = document.getElementById("btn-practice-tree-toggle");
  const practiceLayout = document.querySelector(".practice-layout");
  practiceTreeToggle.onclick = () => {
    const closed = practiceLayout.classList.toggle("practice-tree-closed");
    practiceTreeToggle.setAttribute("aria-expanded", String(!closed));
    practiceTreeToggle.setAttribute("aria-label", closed ? "Open chapters and topics" : "Close chapters and topics");
  };
  const testTopicsToggle = document.getElementById("btn-test-topics-toggle");
  const testTopicsTree = document.getElementById("test-topics-tree");
  testTopicsToggle.onclick = () => {
    const closed = testTopicsTree.classList.toggle("hidden");
    testTopicsToggle.setAttribute("aria-expanded", String(!closed));
    testTopicsToggle.setAttribute("aria-label", closed ? "Open chapters and topics" : "Close chapters and topics");
  };

  bootstrap();

  // Login Form Submit
  const usernameInput = document.getElementById("login-username");
  const usernameToggle = document.getElementById("btn-toggle-username");
  usernameToggle.onclick = () => {
    const reveal = usernameInput.type === "password";
    usernameInput.type = reveal ? "text" : "password";
    usernameToggle.textContent = reveal ? "Hide" : "Show";
    usernameToggle.setAttribute("aria-label", reveal ? "Hide username" : "Show username");
    usernameToggle.setAttribute("aria-pressed", String(reveal));
  };

  const loginForm = document.getElementById("login-form");
  const showLoginErr = (msg) => {
    const el = document.getElementById("login-error");
    el.textContent = msg;
    el.classList.remove("hidden");
  };
  loginForm.onsubmit = async (e) => {
    e.preventDefault();
    document.getElementById("login-error").classList.add("hidden");
    const username = document.getElementById("login-username").value.trim();
    const password = document.getElementById("login-password").value;
    const res = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    if (!res.ok) {
      showLoginErr(res.error || "Sign in failed.");
      return;
    }
    if (res.mfa_required) {
      state.mfaChallengeToken = res.challenge_token;
      document.getElementById("login-mfa-user").textContent = res.username || username;
      document.getElementById("login-step-credentials").classList.add("hidden");
      document.getElementById("login-step-mfa").classList.remove("hidden");
      document.getElementById("login-mfa-code").value = "";
      document.getElementById("login-mfa-code").focus();
      return;
    }
    document.getElementById("login-password").value = "";
    state.adminMfaVerified = false;
    await bootstrap();
  };

  document.getElementById("btn-login-mfa-back").onclick = () => {
    state.mfaChallengeToken = "";
    document.getElementById("login-step-mfa").classList.add("hidden");
    document.getElementById("login-step-credentials").classList.remove("hidden");
    document.getElementById("login-error").classList.add("hidden");
  };

  document.getElementById("btn-login-mfa-submit").onclick = async () => {
    document.getElementById("login-error").classList.add("hidden");
    const code = document.getElementById("login-mfa-code").value.trim();
    const res = await api("/api/auth/login-mfa", {
      method: "POST",
      body: JSON.stringify({ challenge_token: state.mfaChallengeToken, mfa_code: code }),
    });
    if (!res.ok) {
      showLoginErr(res.error || "Invalid 6-digit MFA code.");
      return;
    }
    state.mfaChallengeToken = "";
    document.getElementById("login-password").value = "";
    state.adminMfaVerified = false;
    await bootstrap();
  };
  document.getElementById("login-mfa-code").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      document.getElementById("btn-login-mfa-submit").click();
    }
  });

  document.getElementById("btn-logout").onclick = async () => {
    await api("/api/auth/logout", { method: "POST", body: JSON.stringify({}) });
    state.adminMfaVerified = false;
    showLoginScreen();
  };

  // Admin Sub-Tabs (Student Visibility vs Authenticator/Password)
  document.querySelectorAll(".tab-btn[data-admintab]").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll(".tab-btn[data-admintab]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("admin-panel-visibility").classList.toggle("hidden", btn.dataset.admintab !== "visibility");
      document.getElementById("admin-panel-security").classList.toggle("hidden", btn.dataset.admintab !== "security");
      if (btn.dataset.admintab === "security") syncAdminSecurityUI();
    };
  });

  // Save Student Visibility Settings
  document.getElementById("btn-save-visibility").onclick = async () => {
    const res = await api("/api/admin/student-permissions", {
      method: "POST",
      body: JSON.stringify({ permissions: state.permissions }),
    });
    if (!res.ok) {
      alert(res.error || "Could not save student visibility settings.");
      return;
    }
    state.permissions = res.permissions || state.permissions;
    document.getElementById("visibility-status-msg").textContent = "Saved! Student tab and feature permissions updated.";
    renderStudentVisibilityUI();
  };

  // Admin Authenticator MFA Setup / Enable / Disable
  document.getElementById("btn-mfa-setup").onclick = async () => {
    const res = await api("/api/auth/mfa/setup", { method: "POST", body: JSON.stringify({}) });
    if (!res.ok) {
      alert(res.error || "Could not initialize Authenticator setup.");
      return;
    }
    document.getElementById("mfa-setup-box").classList.remove("hidden");
    document.getElementById("mfa-qr-container").innerHTML = res.qr_svg || "<span class='muted'>QR ready below</span>";
    document.getElementById("mfa-manual-secret").textContent = res.secret;
    document.getElementById("mfa-enable-code").value = "";
    document.getElementById("mfa-msg").textContent = "Scan the QR code in your Authenticator app, then verify with a 6-digit code.";
  };

  document.getElementById("btn-mfa-enable").onclick = async () => {
    const code = document.getElementById("mfa-enable-code").value.trim();
    const res = await api("/api/auth/mfa/enable", {
      method: "POST",
      body: JSON.stringify({ code }),
    });
    if (!res.ok) {
      document.getElementById("mfa-msg").textContent = res.error || "Verification failed.";
      return;
    }
    state.user.mfa_enabled = true;
    document.getElementById("mfa-setup-box").classList.add("hidden");
    document.getElementById("mfa-msg").textContent = "Authenticator MFA is now ENABLED! Password change & Admin login are now MFA protected.";
    syncAdminSecurityUI();
  };
  document.getElementById("mfa-enable-code").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      document.getElementById("btn-mfa-enable").click();
    }
  });

  document.getElementById("btn-mfa-disable").onclick = async () => {
    const current_password = document.getElementById("mfa-disable-pw").value;
    const mfa_code = document.getElementById("mfa-disable-code").value.trim();
    const res = await api("/api/auth/mfa/disable", {
      method: "POST",
      body: JSON.stringify({ current_password, mfa_code }),
    });
    if (!res.ok) {
      document.getElementById("mfa-msg").textContent = res.error || "Could not disable MFA.";
      return;
    }
    state.user.mfa_enabled = false;
    state.adminMfaVerified = false;
    document.getElementById("mfa-disable-pw").value = "";
    document.getElementById("mfa-disable-code").value = "";
    document.getElementById("mfa-msg").textContent = "Authenticator MFA disabled.";
    syncAdminSecurityUI();
  };

  // Change Admin Password (Step 1: Verify MFA First -> Step 2: Change Password)
  document.getElementById("btn-verify-mfa-step").onclick = async () => {
    const mfa_code = document.getElementById("cpw-mfa-code").value.trim();
    const res = await api("/api/auth/verify-mfa", {
      method: "POST",
      body: JSON.stringify({ mfa_code }),
    });
    if (!res.ok) {
      document.getElementById("cpw-msg").textContent = res.error || "MFA verification failed.";
      return;
    }
    state.adminMfaVerified = true;
    document.getElementById("cpw-msg").textContent = "MFA verified. Now enter your current and new password.";
    syncAdminSecurityUI();
  };

  document.getElementById("btn-change-password").onclick = async () => {
    const current_password = document.getElementById("cpw-current").value;
    const new_password = document.getElementById("cpw-new").value;
    const confirm_pw = document.getElementById("cpw-confirm").value;
    if (new_password !== confirm_pw) {
      document.getElementById("cpw-msg").textContent = "New passwords do not match.";
      return;
    }
    const res = await api("/api/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    });
    if (!res.ok) {
      document.getElementById("cpw-msg").textContent = res.error || "Password update failed.";
      if (res.mfa_required) {
        state.adminMfaVerified = false;
        syncAdminSecurityUI();
      }
      return;
    }
    state.adminMfaVerified = false;
    document.getElementById("cpw-current").value = "";
    document.getElementById("cpw-new").value = "";
    document.getElementById("cpw-confirm").value = "";
    document.getElementById("cpw-mfa-code").value = "";
    document.getElementById("cpw-msg").textContent = res.message || "Admin password updated (salted hash stored).";
    syncAdminSecurityUI();
  };

  document.getElementById("btn-reset-student-pw").onclick = async () => {
    const new_password = document.getElementById("stu-new-pw").value;
    const mfa_code = document.getElementById("stu-mfa-code").value.trim();
    const res = await api("/api/admin/reset-student-password", {
      method: "POST",
      body: JSON.stringify({ new_password, mfa_code }),
    });
    document.getElementById("stu-pw-msg").textContent = res.ok
      ? (res.message || "Student password updated.")
      : (res.error || "Could not update student password.");
    if (res.ok) {
      document.getElementById("stu-new-pw").value = "";
      document.getElementById("stu-mfa-code").value = "";
    }
  };

  // Move Practice Question Modal
  document.getElementById("mp-chapter").onchange = (e) => {
    populateTopicOptionsForSelect("mp-topic", "mp-custom-topic-field", "mp-custom-topic", e.target.value);
  };
  document.getElementById("mp-topic").onchange = (e) => {
    document.getElementById("mp-custom-topic-field").classList.toggle("hidden", e.target.value !== "__custom__");
    if (e.target.value === "__custom__") document.getElementById("mp-custom-topic").focus();
  };
  document.getElementById("btn-confirm-move-practice").onclick = async () => {
    const q = state.movingPracticeQuestion;
    if (!q) return;
    const topicSel = document.getElementById("mp-topic").value;
    const topic_name = topicSel === "__custom__"
      ? document.getElementById("mp-custom-topic").value.trim()
      : topicSel;
    const chapter_number = Number(document.getElementById("mp-chapter").value);
    const res = await api(`/api/practice/questions/${q.id}/move`, {
      method: "POST",
      body: JSON.stringify({ chapter_number, topic_name }),
    });
    if (!res.ok) {
      alert(res.error || "Could not move question.");
      return;
    }
    closeModal("modal-move-practice");
    state.movingPracticeQuestion = null;
    await loadPracticeView();
  };

  document.querySelectorAll(".sb-btn[data-view]").forEach((btn) => {
    btn.onclick = () => switchView(btn.dataset.view);
  });

  document.querySelectorAll(".tab-btn[data-testtab]").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll(".tab-btn[data-testtab]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("preview-paper").classList.toggle("hidden", btn.dataset.testtab !== "paper");
      document.getElementById("preview-key").classList.toggle("hidden", btn.dataset.testtab !== "key");
    };
  });

  document.getElementById("chk-daily-scrape").onchange = async (e) => {
    await api("/api/settings", {
      method: "POST",
      body: JSON.stringify({ daily_scrape_enabled: e.target.checked }),
    });
  };

  document.getElementById("btn-check-now").onclick = async () => {
    showProgress("Checking BIEK website in background...", 50);
    await api("/api/biek/check-now", { method: "POST" });
    const checker = setInterval(async () => {
      const b = await api("/api/bootstrap");
      updateDailyStatusBanner(b.schedule);
      if (!b.schedule.is_scraping) {
        clearInterval(checker);
        hideProgress();
        await bootstrap();
        if (state.view === "biek") loadBiekView();
      }
    }, 1500);
  };

  document.getElementById("btn-mark-all-seen").onclick = async () => {
    await api("/api/biek/mark-all-seen", { method: "POST" });
    await bootstrap();
    loadBiekView();
  };

  // Practice filters
  ["prac-cat-filter", "prac-type-filter"].forEach((id) => {
    document.getElementById(id).onchange = loadPracticeQuestions;
  });
  document.getElementById("prac-search").oninput = loadPracticeQuestions;

  document.getElementById("btn-upload-practice-pdf").onclick = () => {
    document.getElementById("prac-pdf-input").click();
  };
  document.getElementById("prac-pdf-input").onchange = async (e) => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    showProgress(`Extracting questions from ${file.name}...`, 60);
    const resBox = document.getElementById("prac-upload-result");
    try {
      const r = await fetch("/api/practice/upload-pdf", {
        method: "POST",
        headers: {
          "X-Filename": encodeURIComponent(file.name),
          "Content-Type": "application/pdf",
        },
        body: file,
      });
      const res = await r.json();
      hideProgress();
      if (!res.ok) {
        alert(res.error || "Could not extract questions from PDF.");
        return;
      }
      const chSummary = Object.entries(res.by_chapter || {})
        .map(([ch, cnt]) => `${ch}: ${cnt}`)
        .join(" &bull; ");
      resBox.classList.remove("hidden");
      resBox.innerHTML = `
        <div class="row-between">
          <div>
            <strong>PDF Extracted: ${esc(file.name)}</strong>
            <div class="muted">Found ${res.total_extracted} question(s) &rarr; added ${res.added_practice} to Practise Questions &amp; classified into chapters (${chSummary || "General"}).</div>
          </div>
          <button class="btn btn-sm" onclick="this.closest('.card').classList.add('hidden')">Dismiss</button>
        </div>
      `;
      document.getElementById("practice-imports-panel").classList.remove("hidden");
      document.getElementById("btn-practice-imports").setAttribute("aria-expanded", "true");
      await loadPracticeImports();
      await bootstrap();
      loadPracticeView();
    } catch (err) {
      hideProgress();
      alert(`Failed to upload PDF: ${err.message || err}`);
    } finally {
      e.target.value = "";
    }
  };

  document.getElementById("ap-chapter").onchange = (e) => {
    populatePracticeTopicOptions(e.target.value);
  };
  document.getElementById("ap-topic").onchange = (e) => {
    document.getElementById("ap-custom-topic-field").classList.toggle("hidden", e.target.value !== "__custom__");
    if (e.target.value === "__custom__") document.getElementById("ap-custom-topic").focus();
  };
  document.getElementById("btn-add-practice").onclick = () => openPracticeEditor(null);
  document.getElementById("btn-practice-imports").onclick = async () => {
    const panel = document.getElementById("practice-imports-panel");
    const open = panel.classList.toggle("hidden") === false;
    document.getElementById("btn-practice-imports").setAttribute("aria-expanded", String(open));
    if (open) await loadPracticeImports();
  };
  document.getElementById("btn-refresh-practice-imports").onclick = loadPracticeImports;
  document.getElementById("btn-save-practice").onclick = async () => {
    const payload = {
      chapter_number: Number(document.getElementById("ap-chapter").value),
      topic_name: document.getElementById("ap-topic").value === "__custom__"
        ? document.getElementById("ap-custom-topic").value.trim()
        : document.getElementById("ap-topic").value,
      category: document.getElementById("ap-category").value,
      question_type: document.getElementById("ap-type").value,
      question_text: document.getElementById("ap-question").value,
      answer_or_code: document.getElementById("ap-answer").value,
      options: document.getElementById("ap-options").value.split(/\r?\n/).map((x) => x.trim()).filter(Boolean),
    };
    const url = state.editingPracticeQuestionId
      ? `/api/practice/questions/${state.editingPracticeQuestionId}/update`
      : "/api/practice/add";
    const res = await api(url, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      alert(res.error || "Could not save question. It may already exist.");
      return;
    }
    closeModal("modal-add-practice");
    state.editingPracticeQuestionId = null;
    document.getElementById("ap-question").value = "";
    document.getElementById("ap-answer").value = "";
    document.getElementById("ap-options").value = "";
    await loadPracticeView();
  };

  // BIEK filters
  ["biek-edition-filter", "biek-cat-filter"].forEach((id) => {
    document.getElementById(id).onchange = loadBiekView;
  });
  document.getElementById("biek-search").oninput = loadBiekView;

  // Chapter actions
  document.getElementById("btn-ch-bookmark").onclick = async () => {
    if (!state.currentChapterId) return;
    const ch = state.chapters.find((c) => c.id === state.currentChapterId);
    await api(`/api/chapters/${state.currentChapterId}/bookmark`, {
      method: "POST",
      body: JSON.stringify({ bookmarked: !(ch && ch.is_bookmarked) }),
    });
    await bootstrap();
    loadChapterView(state.currentChapterId);
  };

  document.getElementById("btn-ch-toggle-sols").onclick = () => {
    state.showAllExerciseSolutions = !state.showAllExerciseSolutions;
    document.querySelectorAll(".ch-sol-block").forEach((el) => {
      el.classList.toggle("hidden", !state.showAllExerciseSolutions);
    });
  };

  document.getElementById("btn-ch-export-docx").onclick = () => {
    if (!state.currentChapterId) {
      alert("Select a chapter first.");
      return;
    }
    downloadFileFromPost("/api/export/chapter", { chapter_id: state.currentChapterId, format: "docx" }, "Chapter_Exercises.docx", "ch-download-bar");
  };
  document.getElementById("btn-ch-export-pdf").onclick = () => {
    if (!state.currentChapterId) {
      alert("Select a chapter first.");
      return;
    }
    downloadFileFromPost("/api/export/chapter", { chapter_id: state.currentChapterId, format: "pdf" }, "Chapter_Exercises.pdf", "ch-download-bar");
  };

  // Load Book / TOC Modal
  document.getElementById("btn-load-book").onclick = () => openModal("modal-book");
  document.getElementById("modal-pdf-select").onchange = (e) => {
    if (e.target.value) document.getElementById("modal-pdf-path").value = e.target.value;
  };
  document.getElementById("btn-submit-pdf").onclick = async () => {
    const res = await api("/api/book/load-pdf", {
      method: "POST",
      body: JSON.stringify({
        pdf_path: document.getElementById("modal-pdf-path").value,
        extract_full: document.getElementById("modal-extract-full").checked,
      }),
    });
    if (!res.ok) {
      alert(res.error || "Could not load PDF");
      return;
    }
    closeModal("modal-book");
    pollBookImport();
  };

  document.getElementById("btn-submit-toc").onclick = async () => {
    const res = await api("/api/book/load-toc", {
      method: "POST",
      body: JSON.stringify({ toc_text: document.getElementById("modal-toc-text").value }),
    });
    if (!res.ok) {
      alert(res.error || "Could not parse TOC");
      return;
    }
    closeModal("modal-book");
    await bootstrap();
  };

  // Sources Modal
  document.getElementById("btn-sources").onclick = async () => {
    state.sourcesConfig = await api("/api/sources");
    renderSourcesModal();
    openModal("modal-sources");
  };
  document.getElementById("btn-add-source").onclick = () => {
    const name = document.getElementById("src-new-name").value.trim();
    const url = document.getElementById("src-new-url").value.trim();
    if (!name || !url.startsWith("http")) {
      alert("Enter a name and valid http/https URL.");
      return;
    }
    state.sourcesConfig.sources.push({
      id: `custom_${Date.now()}`,
      name,
      base_url: url,
      enabled: true,
      pages: [{ url, category: "Model Paper" }],
    });
    document.getElementById("src-new-name").value = "";
    document.getElementById("src-new-url").value = "";
    renderSourcesModal();
  };
  document.getElementById("btn-save-sources").onclick = async () => {
    await api("/api/sources", {
      method: "POST",
      body: JSON.stringify({ sources: state.sourcesConfig.sources }),
    });
    closeModal("modal-sources");
  };

  // Make a Test (Chapters + Topics -> Model 2027 format)
  document.getElementById("btn-test-all").onclick = () => {
    document.querySelectorAll(".test-ch-master, .test-topic-chk").forEach((el) => (el.checked = true));
  };
  document.getElementById("btn-test-none").onclick = () => {
    document.querySelectorAll(".test-ch-master, .test-topic-chk").forEach((el) => (el.checked = false));
  };

  document.getElementById("btn-generate-test").onclick = async () => {
    const res = await api("/api/test/generate", {
      method: "POST",
      body: JSON.stringify(getTestPayload()),
    });
    if (!res.ok) {
      alert(res.error || "Please select at least one chapter or topic.");
      return;
    }
    document.getElementById("preview-paper").innerHTML = stripLegacyModelBanner(res.paper_html);
    document.getElementById("preview-key").innerHTML = res.key_html;
  };
  document.getElementById("btn-test-docx").onclick = () =>
    downloadFileFromPost("/api/export/test", { ...getTestPayload(), format: "docx" }, "Class_XI_CS_Paper.docx", "test-download-bar");
  document.getElementById("btn-test-pdf").onclick = () =>
    downloadFileFromPost("/api/export/test", { ...getTestPayload(), format: "pdf" }, "Class_XI_CS_Paper.pdf", "test-download-bar");
});

function renderSourcesModal() {
  const list = document.getElementById("sources-list");
  list.innerHTML = "";
  (state.sourcesConfig.sources || []).forEach((src, idx) => {
    const row = document.createElement("div");
    row.className = "card";
    row.innerHTML = `
      <label class="toggle-chip">
        <input type="checkbox" ${src.enabled ? "checked" : ""} />
        <span><strong>${esc(src.name)}</strong> (${esc(src.base_url)})</span>
      </label>
    `;
    row.querySelector("input").onchange = (e) => {
      state.sourcesConfig.sources[idx].enabled = e.target.checked;
    };
    list.appendChild(row);
  });
}

function getTestPayload() {
  const topics = Array.from(document.querySelectorAll(".test-topic-chk:checked")).map((el) => ({
    chapter_number: Number(el.dataset.ch),
    topic_name: el.value,
  }));
  const chapter_numbers = Array.from(document.querySelectorAll(".test-ch-master:checked")).map((el) =>
    Number(el.dataset.ch)
  );
  return {
    institute: document.getElementById("test-institute").value,
    title: document.getElementById("test-title").value,
    teacher_name: document.getElementById("test-teacher").value,
    topics,
    chapter_numbers,
    shuffle: document.getElementById("test-shuffle").checked,
  };
}

function pollBookImport() {
  showProgress("Reading textbook PDF...", 5);
  const timer = setInterval(async () => {
    const st = await api("/api/book/import-status");
    showProgress(st.message, st.percent);
    if (!st.running) {
      clearInterval(timer);
      hideProgress();
      if (st.last_error) alert(st.last_error);
      await bootstrap();
    }
  }, 1000);
}
