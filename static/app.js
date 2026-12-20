/* =========================================================================
   Class XI CS Organiser — Frontend Application & Visual Redesign Helpers
   Preserves all existing API calls, state, auth, RBAC, and DOM IDs.
   ========================================================================= */

const state = {
  view: "",
  serverless: false,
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
  newBiekCount: 0,
  testPapers: [],
  activeTestPaperIndex: 0,
  modelSolutions: [],
  modelSolutionsChapter: 0,
  practiceSearchSeq: 0,
  generatedPracticeQuestions: [],
  generatedAvailableTopics: [],
  studentViewModeDismissed: false,
};

const STUDENT_VIEW_MODE_KEY = "xi_student_view_mode";

function matchesSearchPhrase(text, query) {
  const rawQuery = String(query || "").replace(/\s+/g, " ").trim();
  if (!rawQuery) return true;
  const normText = String(text || "").replace(/\s+/g, " ").trim();
  if (!normText) return false;
  const tokens = rawQuery.split(" ").map((tok) => tok.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  let pattern = tokens.join("\\s+");
  if (/^[a-z0-9]/i.test(rawQuery)) pattern = `(?<![a-z0-9])${pattern}`;
  if (/[a-z0-9]$/i.test(rawQuery)) pattern = `${pattern}(?![a-z0-9])`;
  return new RegExp(pattern, "i").test(normText);
}

function isMobileEnvironmentDetected() {
  const uaMobile = /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini|Mobile/i.test(
    navigator.userAgent || ""
  );
  const narrow = window.matchMedia && window.matchMedia("(max-width: 900px)").matches;
  const coarseTouch = window.matchMedia && window.matchMedia("(pointer: coarse)").matches && window.innerWidth <= 1024;
  return Boolean(uaMobile || narrow || coarseTouch);
}

function getStudentViewModePreference() {
  try {
    const val = localStorage.getItem(STUDENT_VIEW_MODE_KEY);
    if (val === "mobile" || val === "desktop") return val;
  } catch {}
  return "auto";
}

function setStudentViewModePreference(mode) {
  try {
    if (mode === "auto") localStorage.removeItem(STUDENT_VIEW_MODE_KEY);
    else localStorage.setItem(STUDENT_VIEW_MODE_KEY, mode);
  } catch {}
  applyStudentViewMode();
}

function isStudentMobileViewActive() {
  if (isAdmin() || !state.user) return false;
  const pref = getStudentViewModePreference();
  if (pref === "mobile") return true;
  if (pref === "desktop") return false;
  return isMobileEnvironmentDetected();
}

function applyStudentViewMode() {
  const studentMobile = isStudentMobileViewActive();
  const isStudent = Boolean(state.user && !isAdmin());
  document.body.classList.toggle("student-mobile-mode", studentMobile);
  document.body.classList.toggle("student-desktop-override", isStudent && !studentMobile && getStudentViewModePreference() === "desktop");

  const modeBtn = document.getElementById("btn-student-view-mode");
  const modeLbl = document.getElementById("student-view-mode-label");
  if (modeBtn && modeLbl) {
    modeLbl.textContent = studentMobile ? "Desktop View" : "Mobile View";
    modeBtn.title = studentMobile ? "Switch to Desktop layout" : "Switch to Mobile-friendly student view";
  }

  const mnav = document.getElementById("mobile-student-nav");
  if (mnav) {
    mnav.classList.toggle("hidden", !isStudent || !studentMobile);
  }

  const banner = document.getElementById("student-mobile-banner");
  if (banner) {
    const detected = isMobileEnvironmentDetected();
    const shouldShow = isStudent && detected && !state.studentViewModeDismissed;
    banner.classList.toggle("hidden", !shouldShow);
    const txt = document.getElementById("student-mobile-banner-text");
    const act = document.getElementById("btn-student-mobile-action");
    if (txt && act) {
      if (studentMobile) {
        txt.textContent = "Mobile device detected — Mobile-friendly Student View is active.";
        act.textContent = "Use Desktop View";
      } else {
        txt.textContent = "Mobile device detected — Switch to Mobile-Friendly Student View for easier reading & scrolling?";
        act.textContent = "Enable Mobile View";
      }
    }
  }
}

/* ---- Visual Helpers: Quotes, Theme, Study Stats, Toasts & Syntax Highlight ---- */
const MOTIVATIONAL_QUOTES = [
  "Code is like humour. When you have to explain it, it's bad.",
  "First, solve the problem. Then, write the code.",
  "Small progress every day adds up to big results.",
  "Practice doesn't make perfect, perfect practice makes perfect.",
  "Don't watch the clock; do what it does. Keep going.",
  "Every expert was once a beginner.",
  "Learning to code is learning to think.",
];

const STUDY_STATS_KEY = "xi_study_stats_v1";

function getStudyStats() {
  const today = new Date().toISOString().slice(0, 10);
  const defaults = {
    practisedIds: [],
    testsTaken: 0,
    visitedChapters: [],
    lastDate: today,
    streak: 1,
  };
  try {
    const parsed = JSON.parse(localStorage.getItem(STUDY_STATS_KEY) || "null");
    if (!parsed || typeof parsed !== "object") return defaults;
    const merged = { ...defaults, ...parsed };
    if (!Array.isArray(merged.practisedIds)) merged.practisedIds = [];
    if (!Array.isArray(merged.visitedChapters)) merged.visitedChapters = [];
    if (merged.lastDate !== today) {
      const prev = new Date(merged.lastDate);
      const curr = new Date(today);
      const diffDays = Math.round((curr - prev) / 86400000);
      merged.streak = diffDays === 1 ? (Number(merged.streak) || 1) + 1 : 1;
      merged.lastDate = today;
      localStorage.setItem(STUDY_STATS_KEY, JSON.stringify(merged));
    }
    return merged;
  } catch {
    return defaults;
  }
}

function saveStudyStats(stats) {
  try {
    localStorage.setItem(STUDY_STATS_KEY, JSON.stringify(stats));
  } catch {}
}

function recordQuestionPractised(qid, chapterNumber) {
  const stats = getStudyStats();
  const key = String(qid);
  if (!stats.practisedIds.includes(key)) {
    stats.practisedIds.push(key);
  }
  if (chapterNumber && !stats.visitedChapters.includes(Number(chapterNumber))) {
    stats.visitedChapters.push(Number(chapterNumber));
  }
  saveStudyStats(stats);
}

function recordChapterVisited(chapterNumber) {
  if (!chapterNumber) return;
  const stats = getStudyStats();
  const num = Number(chapterNumber);
  if (!stats.visitedChapters.includes(num)) {
    stats.visitedChapters.push(num);
    saveStudyStats(stats);
  }
}

function recordTestTaken() {
  const stats = getStudyStats();
  stats.testsTaken = (Number(stats.testsTaken) || 0) + 1;
  saveStudyStats(stats);
}

function applyTheme(theme) {
  const isDark = theme === "dark";
  document.documentElement.setAttribute("data-theme", isDark ? "dark" : "light");
  try {
    localStorage.setItem("xi_theme", isDark ? "dark" : "light");
  } catch {}
  const moon = document.querySelector("#btn-theme-toggle .theme-icon-moon");
  const sun = document.querySelector("#btn-theme-toggle .theme-icon-sun");
  if (moon && sun) {
    moon.classList.toggle("hidden", isDark);
    sun.classList.toggle("hidden", !isDark);
  }
}

function initThemeToggle() {
  const initial = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  applyTheme(initial);
  const btn = document.getElementById("btn-theme-toggle");
  if (btn) {
    btn.onclick = () => {
      const current = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
      applyTheme(current === "dark" ? "light" : "dark");
    };
  }
}

function initLoginQuoteRotator() {
  const quoteEl = document.getElementById("login-quote-text");
  const cardEl = document.getElementById("login-quote-card");
  if (!quoteEl || !cardEl) return;
  let index = 0;
  setInterval(() => {
    cardEl.classList.add("is-fading");
    setTimeout(() => {
      index = (index + 1) % MOTIVATIONAL_QUOTES.length;
      quoteEl.textContent = `"${MOTIVATIONAL_QUOTES[index]}"`;
      cardEl.classList.remove("is-fading");
    }, 320);
  }, 6000);
}

function showToast(message, variant = "success") {
  const stack = document.getElementById("toast-container");
  if (!stack) return;
  const toast = document.createElement("div");
  toast.className = `app-toast toast-${variant}`;
  toast.innerHTML = `
    <span>${esc(message)}</span>
    <button class="btn btn-sm" type="button" aria-label="Dismiss notification">OK</button>
  `;
  toast.querySelector("button").onclick = () => toast.remove();
  stack.appendChild(toast);
  setTimeout(() => {
    if (toast.parentElement) toast.remove();
  }, 4500);
}

function renderSkeletonCards(container, count = 3) {
  if (!container) return;
  container.innerHTML = Array.from({ length: count })
    .map(
      () => `
      <div class="skeleton-card" aria-hidden="true">
        <div class="skeleton-line w-40"></div>
        <div class="skeleton-line w-90"></div>
        <div class="skeleton-line w-75"></div>
      </div>`
    )
    .join("");
}

function wrapCodeBoxHtml(codeText, langLabel = "Python Code", extraClass = "") {
  const cleanCode = String(codeText || "")
    .replace(/^\s*```[a-zA-Z]*\s*\r?\n?/, "")
    .replace(/\r?\n?\s*```\s*$/, "");
  const cls = ["code-box", extraClass].filter(Boolean).join(" ");
  return `<div class="${cls}"><div class="code-box-head"><span>${esc(langLabel)}</span></div><pre class="code-block">${highlightPythonCode(cleanCode)}</pre></div>`;
}

function highlightPythonCode(rawCode) {
  const escaped = esc(rawCode || "");
  const tokenRe = /(#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:def|class|if|elif|else|for|while|break|continue|pass|return|import|from|as|in|is|not|and|or|True|False|None|try|except|finally|with)\b|\b(?:print|input|range|len|int|float|str|list|dict|set|tuple|sum|min|max|abs|type)\b|\b\d+(?:\.\d+)?\b)/g;
  return escaped.replace(tokenRe, (tok) => {
    if (tok.startsWith("#")) return `<span class="tok-cmt">${tok}</span>`;
    if (tok.startsWith('"') || tok.startsWith("'")) return `<span class="tok-str">${tok}</span>`;
    if (/^\d/.test(tok)) return `<span class="tok-num">${tok}</span>`;
    if (/^(print|input|range|len|int|float|str|list|dict|set|tuple|sum|min|max|abs|type)$/.test(tok)) {
      return `<span class="tok-fn">${tok}</span>`;
    }
    return `<span class="tok-kw">${tok}</span>`;
  });
}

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
  document.body.classList.add("modal-open");
}
function closeModal(id) {
  document.getElementById(id).classList.add("hidden");
  if (!document.querySelector(".modal:not(.hidden)")) {
    document.body.classList.remove("modal-open");
  }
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

function formatInlineRichText(text) {
  let out = esc(text || "");
  out = out.replace(/`([^`]+)`/g, (_, code) => `<code class="inline-code">${code}</code>`);
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  return out;
}

function formatRichAnswerHtml(text, fallback = "", options = {}) {
  const rawInput = (text || "").trim();
  if (!rawInput) return `<div class="muted">${esc(fallback)}</div>`;

  // Normalize repeated wrapper headings (e.g. "### Answer ### Answer ...") and typos in fences
  let raw = rawInput
    .replace(/(?:#{1,3}\s*(?:Answer|Solution)\b[:\s]*){2,}/gi, "### Answer\n\n")
    .replace(/```\s*(?:pyhton|py|python)\b/gi, "```python");

  if (options.stripWrapperHeading) {
    raw = raw.replace(/^\s*#{1,3}\s*(?:Answer|Solution|Program|Comparison)\b[:\s]*(?:\r?\n|$)/i, "").trim();
  }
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
    let codeLang = "Python Code";
    let tblBuf = [];
    const flushCode = () => {
      if (codeBuf.length) {
        const nonblank = codeBuf.filter((line) => line.trim());
        const escapedLineBreaks = nonblank.length > 1 && nonblank.every((line) => /\\\s*$/.test(line));
        const code = escapedLineBreaks
          ? codeBuf.map((line) => line.replace(/\\\s*$/, ""))
          : codeBuf;
        blocks.push(["code", { code: code.join("\n"), lang: codeLang }]);
        codeBuf = [];
        codeLang = "Python Code";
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

    let inFencedCode = false;
    const normalizedLines = stxt.replace(/\|\s+\|/g, "|\n|").split(/\r?\n/);
    for (const line of normalizedLines) {
      const tr = line.trim();
      const singleLineFence = tr.match(/^```([a-zA-Z]*)\s+(.*?)\s*```$/);
      if (singleLineFence) {
        flushCode();
        flushTbl();
        const langTag = (singleLineFence[1] || "").trim().toLowerCase();
        const label = !langTag || langTag.startsWith("py") ? "Python Code" : `${langTag.toUpperCase()} Code`;
        if (singleLineFence[2].trim()) {
          blocks.push(["code", { code: singleLineFence[2].trim(), lang: label }]);
        }
        continue;
      }
      if (tr.startsWith("```")) {
        flushTbl();
        if (inFencedCode) {
          flushCode();
          inFencedCode = false;
        } else {
          flushCode();
          const mOpen = tr.match(/^```([a-zA-Z]*)\s*(.*)$/);
          const langTag = ((mOpen && mOpen[1]) || "").trim().toLowerCase();
          codeLang = !langTag || langTag.startsWith("py") ? "Python Code" : `${langTag.toUpperCase()} Code`;
          const trailing = (mOpen && mOpen[2]) ? mOpen[2].trim() : "";
          if (trailing.endsWith("```")) {
            const single = trailing.slice(0, -3).trim();
            if (single) blocks.push(["code", { code: single, lang: codeLang }]);
            codeLang = "Python Code";
          } else {
            inFencedCode = true;
            if (trailing) codeBuf.push(trailing);
          }
        }
        continue;
      }
      if (inFencedCode) {
        codeBuf.push(line.replace(/\s+$/, ""));
        continue;
      }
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
        const headingTxt = tr.replace(/^#+\s*/, "").trim();
        const last = blocks[blocks.length - 1];
        if (last && last[0] === "heading" && String(last[1]).toLowerCase() === headingTxt.toLowerCase()) {
          continue;
        }
        blocks.push(["heading", headingTxt]);
      } else if (line.startsWith("  ") || tr.startsWith("# ")) {
        codeBuf.push(line.replace(/\s+$/, ""));
      } else {
        flushCode();
        const cleanLine = tr.replace(/```\s*(?:pyhton|python|py)?/gi, "").trim();
        if (cleanLine) blocks.push(["text", cleanLine]);
      }
    }
    if (inFencedCode) flushCode();
    flushCode();
    flushTbl();
  }

  return `<div class="rich-sol">${blocks
    .map(([t, v]) => {
      if (t === "heading") return `<div class="rich-sol-h">${esc(v)}</div>`;
      if (t === "diagram_id") {
        return `<div class="diagram-card"><img src="/api/diagram/${encodeURIComponent(v)}.svg" alt="3D Logic / Concept Diagram" class="diagram-img" loading="lazy" /></div>`;
      }
      if (t === "diagram") {
        return `<div class="diagram-card"><div class="diagram-label">Diagram</div><pre class="diagram-block">${esc(v)}</pre></div>`;
      }
      if (t === "table") {
        const th = v.headers.map((h) => `<th>${esc(h)}</th>`).join("");
        const tb = v.rows.map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("");
        return `<div class="cmp-table-wrap"><table class="cmp-table"><thead><tr>${th}</tr></thead><tbody>${tb}</tbody></table></div>`;
      }
      if (t === "code") {
        const codeTxt = typeof v === "string" ? v : v.code;
        const langLbl = typeof v === "string" ? "Python Code" : (v.lang || "Python Code");
        return wrapCodeBoxHtml(codeTxt, langLbl);
      }
      return `<div class="rich-sol-line">${formatInlineRichText(v)}</div>`;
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
      <div class="muted" style="font-size:13px;">File prepared. <a href="${esc(url)}" download="${esc(filename)}" target="_blank" style="color:var(--primary);font-weight:700;">Click here to download</a></div>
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
      showToast((data && data.error) || "Export failed. Please try again.", "error");
      return;
    }
    const fname = data.filename || fallbackName;
    showDownloadToast(data.url, fname, barId);
    showToast(`Export ready: ${fname}`, "success");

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
    showToast(`Export error: ${err.message || err}`, "error");
  }
}

// =====================================================================
// Authentication, Role Controls & Bootstrap
// =====================================================================
function showLoginScreen() {
  state.user = null;
  state.view = "";
  document.body.classList.remove("student-mobile-mode", "student-desktop-override", "drawer-open", "modal-open");
  document.getElementById("login-screen").classList.remove("hidden");
  document.getElementById("app-shell").classList.add("hidden");
  document.getElementById("login-step-credentials").classList.remove("hidden");
  document.getElementById("login-step-mfa").classList.add("hidden");
  document.getElementById("login-error").classList.add("hidden");
  const succ = document.getElementById("login-success");
  if (succ) succ.classList.add("hidden");
  if (typeof setAuthMode === "function") setAuthMode("signin", true);
}

function setAuthMode(mode = "signin", keepFeedback = false) {
  const loginForm = document.getElementById("login-form");
  const signupForm = document.getElementById("signup-form");
  const resetForm = document.getElementById("student-reset-form");
  const tabSignin = document.getElementById("auth-tab-signin");
  const tabSignup = document.getElementById("auth-tab-signup");
  if (!loginForm || !signupForm || !resetForm) return;

  loginForm.classList.toggle("hidden", mode !== "signin");
  signupForm.classList.toggle("hidden", mode !== "signup");
  resetForm.classList.toggle("hidden", mode !== "reset");

  if (tabSignin) {
    tabSignin.classList.toggle("active", mode !== "signup");
    tabSignin.setAttribute("aria-selected", String(mode !== "signup"));
  }
  if (tabSignup) {
    tabSignup.classList.toggle("active", mode === "signup");
    tabSignup.setAttribute("aria-selected", String(mode === "signup"));
  }

  if (mode === "signin") {
    document.getElementById("login-step-credentials").classList.remove("hidden");
    document.getElementById("login-step-mfa").classList.add("hidden");
  }
  if (!keepFeedback) {
    const err = document.getElementById("login-error");
    const succ = document.getElementById("login-success");
    if (err) err.classList.add("hidden");
    if (succ) succ.classList.add("hidden");
  }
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
  document.querySelectorAll(".student-only").forEach((el) => {
    el.classList.toggle("hidden", admin);
  });

  const badge = document.getElementById("auth-user-badge");
  const avatar = document.getElementById("auth-user-avatar");
  if (badge && state.user) {
    badge.textContent = admin
      ? `Admin: ${state.user.username}`
      : state.user.center_name
        ? `${state.user.username} • ${state.user.center_name}`
        : `Student: ${state.user.username}`;
    if (avatar) {
      avatar.textContent = (state.user.username || (admin ? "A" : "S")).charAt(0).toUpperCase();
    }
  }

  // Sidebar & Tab Visibility
  document.getElementById("nav-announcements").classList.toggle("hidden", !canTab("announcements"));
  document.getElementById("nav-practice").classList.toggle("hidden", !canTab("practice"));
  document.getElementById("nav-test").classList.toggle("hidden", !canTab("test"));
  document.getElementById("nav-model-solutions").classList.toggle("hidden", !canTab("model_solutions"));
  document.getElementById("btn-model-solutions-pdf").classList.toggle("hidden", !canFeature("model_solutions", "download_pdf"));
  document.getElementById("btn-generate-more").classList.toggle("hidden", !canFeature("practice", "add_questions"));
  document.getElementById("sidebar-chapters-section").classList.toggle("hidden", !canTab("chapters"));

  // Practice question entry
  document.getElementById("btn-add-practice").classList.toggle("hidden", !canFeature("practice", "add_questions"));

  // Chapter Controls
  document.getElementById("btn-ch-bookmark").classList.toggle("hidden", !admin);
  document.getElementById("btn-ch-toggle-sols").classList.toggle("hidden", !canFeature("chapters", "view_solutions"));
  document.getElementById("btn-ch-export-docx").classList.toggle("hidden", !admin);
  document.getElementById("btn-ch-export-pdf").classList.toggle("hidden", !canFeature("chapters", "export_pdf"));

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

  // Mobile bottom quick navigation visibility (students only)
  const mAnn = document.getElementById("mnav-announcements");
  const mPrac = document.getElementById("mnav-practice");
  const mTest = document.getElementById("mnav-test");
  const mModel = document.getElementById("mnav-model-solutions");
  if (mAnn) mAnn.classList.toggle("hidden", !canTab("announcements"));
  if (mPrac) mPrac.classList.toggle("hidden", !canTab("practice"));
  if (mTest) mTest.classList.toggle("hidden", !canTab("test"));
  if (mModel) mModel.classList.toggle("hidden", !canTab("model_solutions"));

  applyStudentViewMode();
}

function firstAllowedView() {
  if (isAdmin()) return state.view || "admin";
  if (!state.view) return "dashboard";
  if (state.view === "dashboard") return "dashboard";
  const candidates = ["dashboard", "announcements", "practice", "test", "model_solutions", "chapters"];
  if (state.view === "chapter" && canTab("chapters")) return "chapter";
  if (canTab(state.view)) return state.view;
  for (const c of candidates) {
    if (c === "dashboard") return "dashboard";
    if (canTab(c)) {
      if (c === "chapters" && state.chapters.length) {
        state.currentChapterId = state.chapters[0].id;
        return "chapter";
      }
      return c === "model_solutions" ? "model-solutions" : c;
    }
  }
  return "dashboard";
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
  state.serverless = !!data.serverless;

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

  state.newBiekCount = Number(data.new_biek_count || 0);
  renderSidebar(state.newBiekCount, data.announcements_count || 0);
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

  const progressBadge = document.getElementById("badge-chapters-progress");
  if (progressBadge) {
    const stats = getStudyStats();
    const visited = state.chapters.filter((c) => stats.visitedChapters.includes(Number(c.chapter_number))).length;
    progressBadge.textContent = `${visited}/${state.chapters.length || 6}`;
  }

  const chBox = document.getElementById("sidebar-chapters");
  chBox.innerHTML = "";
  if (!state.chapters.length) {
    chBox.innerHTML = `<p class="muted" style="padding:8px;color:rgba(255,255,255,0.65);">No chapters loaded yet.</p>`;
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
    btn.title = `${ch.chapter_number}. ${ch.title}`;
    btn.innerHTML = `
      <span class="sb-btn-main">
        <span class="sb-icon" aria-hidden="true">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>
        </span>
        <span class="sb-label">${esc(star + ch.chapter_number + ". " + ch.title)}</span>
      </span>
      <span class="pill">${count}</span>`;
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
    const permissionTab = viewName === "model-solutions" ? "model_solutions" : viewName;
    if (["announcements", "practice", "test", "model-solutions"].includes(viewName) && !canTab(permissionTab)) {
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
  document.querySelectorAll("#mobile-student-nav .mnav-btn[data-mview]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.mview === viewName);
  });

  if (isStudentMobileViewActive() || window.matchMedia("(max-width: 900px)").matches) {
    window.scrollTo({ top: 0, behavior: "smooth" });
  } else {
    const ma = document.querySelector(".main-area");
    if (ma) ma.scrollTop = 0;
  }

  if (viewName === "dashboard") loadDashboardView();
  if (viewName === "announcements") loadAnnouncementsView();
  if (viewName === "practice") loadPracticeView();
  if (viewName === "biek" && isAdmin()) loadBiekView();
  if (viewName === "admin" && isAdmin()) loadAdminView();
  if (viewName === "model-solutions") loadModelSolutionsView();
  if (viewName === "chapter") loadChapterView(state.currentChapterId);
}

// =====================================================================
// SECTION 3: STUDENT DASHBOARD (HOME)
// =====================================================================
function getChapterIconSvg(chNum) {
  const icons = {
    1: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="16" height="16" x="4" y="4" rx="2"/><rect width="6" height="6" x="9" y="9" rx="1"/><path d="M15 2v2"/><path d="M15 20v2"/><path d="M2 15h2"/><path d="M2 9h2"/><path d="M20 15h2"/><path d="M20 9h2"/><path d="M9 2v2"/><path d="M9 20v2"/></svg>`,
    2: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="8" height="8" x="3" y="3" rx="2"/><path d="M7 11v4a2 2 0 0 0 2 2h4"/><rect width="8" height="8" x="13" y="13" rx="2"/></svg>`,
    3: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>`,
    4: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5V19A9 3 0 0 0 21 19V5"/><path d="M3 12A9 3 0 0 0 21 12"/></svg>`,
    5: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/></svg>`,
    6: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10"/></svg>`,
  };
  return icons[Number(chNum)] || icons[1];
}

function loadDashboardView() {
  const hr = new Date().getHours();
  const timeWord = hr < 12 ? "Good morning" : hr < 17 ? "Good afternoon" : "Good evening";
  const uname = state.user?.username ? state.user.username.charAt(0).toUpperCase() + state.user.username.slice(1) : "Student";
  document.getElementById("dash-greeting").textContent = `${timeWord}, ${uname}`;

  const dayIndex = Math.floor(Date.now() / 86400000) % MOTIVATIONAL_QUOTES.length;
  document.getElementById("dash-quote").textContent = `"${MOTIVATIONAL_QUOTES[dayIndex]}"`;

  const stats = getStudyStats();
  let totalQuestions = 0;
  const countsByChapter = {};
  (state.practiceChapters || []).forEach((pch) => {
    let tCount = 0;
    let cCount = 0;
    (pch.topics || []).forEach((t) => {
      tCount += Number(t.theory_count || 0);
      cCount += Number(t.coding_count || 0);
    });
    totalQuestions += tCount + cCount;
    countsByChapter[Number(pch.chapter_number)] = { theory: tCount, coding: cCount, total: tCount + cCount };
  });

  const totalChapters = state.chapters.length || state.practiceChapters.length || 6;
  const completedChapters = state.chapters.filter((ch) =>
    stats.visitedChapters.includes(Number(ch.chapter_number))
  ).length;

  document.getElementById("stat-practised").textContent = String(stats.practisedIds.length);
  document.getElementById("stat-practised-sub").textContent = `Out of ${totalQuestions} practice questions`;
  document.getElementById("stat-tests").textContent = String(stats.testsTaken);
  document.getElementById("stat-chapters").textContent = `${completedChapters} / ${totalChapters}`;
  document.getElementById("stat-streak").textContent = `${stats.streak} day${stats.streak === 1 ? "" : "s"}`;

  // Respect Student RBAC on quick action buttons
  document.getElementById("dash-act-test").classList.toggle("hidden", !canTab("test"));
  document.getElementById("dash-act-mcq").classList.toggle("hidden", !canTab("practice"));
  const modelBtn = document.getElementById("dash-act-model");
  modelBtn.classList.toggle("hidden", !canTab("model_solutions") && !canTab("announcements"));
  if (!canTab("model_solutions") && canTab("announcements")) {
    modelBtn.querySelector("span").textContent = "Announcements";
  } else {
    modelBtn.querySelector("span").textContent = "Model Papers";
  }

  const grid = document.getElementById("dash-chapters-grid");
  const chapterList = state.chapters.length
    ? state.chapters
    : (state.practiceChapters || []).map((c) => ({
        id: c.chapter_id,
        chapter_number: c.chapter_number,
        title: c.chapter_title,
        exercise_count: 0,
      }));

  if (!chapterList.length) {
    grid.innerHTML = `<div class="card muted">Chapters are loading or not available yet.</div>`;
    return;
  }

  grid.innerHTML = "";
  chapterList.forEach((ch) => {
    const num = Number(ch.chapter_number);
    const counts = countsByChapter[num] || { theory: 0, coding: 0, total: Number(ch.exercise_count || 0) };
    const isVisited = stats.visitedChapters.includes(num);
    const pct = isVisited ? 100 : counts.total > 0 ? 15 : 0;

    const card = document.createElement("article");
    card.className = "chapter-dash-card";
    card.tabIndex = 0;
    card.setAttribute("role", "button");
    card.innerHTML = `
      <div class="chapter-card-top">
        <span class="chapter-num-badge">Unit ${num}</span>
        <span class="chapter-icon-box" aria-hidden="true">${getChapterIconSvg(num)}</span>
      </div>
      <h4 class="chapter-dash-title">${esc(ch.title)}</h4>
      <div class="chapter-counts-row">
        <span class="pill pill-theory">${counts.theory} Theory</span>
        <span class="pill pill-coding">${counts.coding} Coding</span>
      </div>
      <div class="chapter-progress-wrap">
        <div class="chapter-progress-label">
          <span>${isVisited ? "Reviewed" : "Ready to study"}</span>
          <span>${counts.total} Qs</span>
        </div>
        <div class="chapter-progress-bar">
          <div class="chapter-progress-fill" style="width: ${pct}%;"></div>
        </div>
      </div>
    `;
    const openTarget = () => {
      if (canTab("chapters") && ch.id) {
        state.currentChapterId = ch.id;
        switchView("chapter");
      } else if (canTab("practice")) {
        state.practiceChapterNum = num;
        state.practiceTopic = "";
        switchView("practice");
      }
    };
    card.onclick = openTarget;
    card.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openTarget();
      }
    };
    grid.appendChild(card);
  });
}

// =====================================================================
// Model Paper Solutions & Practise Questions
// =====================================================================
async function loadModelSolutionsView() {
  const status = document.getElementById("model-solutions-status");
  const list = document.getElementById("model-solutions-list");
  status.textContent = "Loading model-paper solutions…";
  renderSkeletonCards(list, 3);
  const data = await api("/api/model-solutions");
  if (!data.ok) {
    status.textContent = data.error || "Could not load model-paper solutions.";
    list.innerHTML = "";
    return;
  }
  state.modelSolutions = data.questions || [];
  populateModelSolutionsChapterFilter();
  renderModelSolutionsList();
}

function populateModelSolutionsChapterFilter() {
  const sel = document.getElementById("model-solutions-chapter-filter");
  if (!sel) return;
  const all = state.modelSolutions || [];
  const countByCh = {};
  all.forEach((q) => {
    const ch = Number(q.chapter_number || 0);
    if (ch > 0) countByCh[ch] = (countByCh[ch] || 0) + 1;
  });
  const current = String(state.modelSolutionsChapter || 0);
  sel.innerHTML = `<option value="0">All Chapters (${all.length})</option>`;
  const chapters = (state.chapters && state.chapters.length)
    ? state.chapters
    : Object.keys(countByCh).sort((a, b) => Number(a) - Number(b)).map((n) => ({ chapter_number: Number(n), title: `Unit ${n}` }));
  chapters.forEach((ch) => {
    const num = Number(ch.chapter_number);
    const cnt = countByCh[num] || 0;
    const opt = document.createElement("option");
    opt.value = String(num);
    opt.textContent = `Chapter ${num}: ${ch.title} (${cnt})`;
    sel.appendChild(opt);
  });
  if (Array.from(sel.options).some((o) => o.value === current)) {
    sel.value = current;
  } else {
    sel.value = "0";
    state.modelSolutionsChapter = 0;
  }
}

function renderModelSolutionsList() {
  const status = document.getElementById("model-solutions-status");
  const list = document.getElementById("model-solutions-list");
  list.innerHTML = "";
  const all = state.modelSolutions || [];
  const chFilter = Number(state.modelSolutionsChapter || 0);
  const questions = chFilter > 0 ? all.filter((q) => Number(q.chapter_number || 0) === chFilter) : all;

  const chLabel = chFilter > 0
    ? `Chapter ${chFilter}`
    : "All Chapters";
  status.textContent = `${questions.length} model-paper question(s) shown for ${chLabel}.`;
  if (!questions.length) {
    list.innerHTML = `<div class="card muted">No model-paper solutions found for ${esc(chLabel)}.</div>`;
    return;
  }

  const groups = [
    ["MCQ", "Multiple Choice Questions"],
    ["Short", "Short Questions"],
    ["Long", "Long Questions (10 Marks)"],
  ];
  groups.forEach(([type, heading]) => {
    const subset = questions.filter((q) => q.question_type === type);
    if (!subset.length) return;
    const divider = document.createElement("div");
    divider.className = "section-divider";
    divider.textContent = `${heading} (${subset.length})`;
    list.appendChild(divider);
    subset.forEach((q, index) => {
      const card = document.createElement("article");
      card.className = "card model-solution-card";
      const optionsHtml = (q.options || []).length
        ? `<div class="q-options">${q.options.map((option, i) => `<div class="mcq-opt-btn" style="cursor:default;"><span class="mcq-opt-letter">${String.fromCharCode(65 + i)}</span><span>${esc(option)}</span></div>`).join("")}</div>`
        : "";
      const chBadge = Number(q.chapter_number || 0) > 0
        ? `<span class="pill pill-accent">Ch ${Number(q.chapter_number)}</span>`
        : "";
      card.innerHTML = `
        <div class="q-card-head">
          <div class="q-meta-tags">
            ${chBadge}
            <span class="pill">${esc(q.question_type)}</span>
            <span class="muted">${esc(q.topic_name || "Model Paper")}</span>
          </div>
          <span class="pill">${q.marks} Mark${q.marks === 1 ? "" : "s"}</span>
        </div>
        <h3 class="model-solution-question">${index + 1}. ${esc(q.question_text)}</h3>
        ${optionsHtml}
        <div class="answer-box"><div class="solution-banner">Solution</div>${formatRichAnswerHtml(q.answer_text || "", "", { stripWrapperHeading: true })}</div>
      `;
      list.appendChild(card);
    });
  });
}

function syncCategorySegmentedControl() {
  const sel = document.getElementById("prac-cat-filter");
  const seg = document.getElementById("prac-cat-segmented");
  if (!sel || !seg) return;
  seg.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.cat === sel.value);
  });
}

function parseCorrectMcqIndex(answerText, options) {
  const ans = String(answerText || "").trim();
  if (!ans || !Array.isArray(options) || !options.length) return -1;
  const letterMatch = ans.match(/(?:^|correct answer:\s*)\(?([a-d])\)?(?:\s|[).:\-]|$)/i);
  if (letterMatch) {
    const idx = letterMatch[1].toLowerCase().charCodeAt(0) - 97;
    if (idx >= 0 && idx < options.length) return idx;
  }
  const clean = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  const ansNorm = clean(ans.replace(/^correct answer:\s*/i, ""));
  return options.findIndex((opt) => {
    const optNorm = clean(opt);
    return optNorm && (ansNorm === optNorm || ansNorm.includes(optNorm));
  });
}

async function loadPracticeView() {
  const data = await api("/api/practice/topics");
  state.practiceChapters = data.chapters || [];
  const tree = document.getElementById("practice-tree");
  const previousScrollTop = tree.scrollTop;
  tree.innerHTML = "";

  const allBtn = document.createElement("button");
  allBtn.className = `prac-topic-btn ${state.practiceChapterNum === null && !state.practiceSourceRef ? "active" : ""}`;
  allBtn.innerHTML = `<span>All Chapters &amp; Topics</span>`;
  const collapseMobilePracticeTree = () => {
    if (isStudentMobileViewActive() || window.matchMedia("(max-width: 960px)").matches) {
      const layout = document.querySelector(".practice-layout");
      const tog = document.getElementById("btn-practice-tree-toggle");
      if (layout) layout.classList.add("practice-tree-closed");
      if (tog) {
        tog.setAttribute("aria-expanded", "false");
        tog.setAttribute("aria-label", "Open chapters and topics");
      }
      const headingRow = document.querySelector(".practice-content");
      if (headingRow) headingRow.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  allBtn.onclick = () => {
    state.practiceChapterNum = null;
    state.practiceTopic = "";
    state.practiceSourceRef = "";
    collapseMobilePracticeTree();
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
      collapseMobilePracticeTree();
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
        <span class="tc-badges">
          <span class="tc-pill tc-theory" title="Theory questions">${t.theory_count}T</span>
          <span class="tc-pill tc-code" title="Coding questions">${t.coding_count}C</span>
        </span>`;
      btn.onclick = () => {
        state.practiceChapterNum = ch.chapter_number;
        state.practiceTopic = t.topic_name;
        state.practiceSourceRef = "";
        collapseMobilePracticeTree();
        loadPracticeView();
      };
      tree.appendChild(btn);
    });
  });

  tree.scrollTop = previousScrollTop;
  await loadPracticeQuestions();
}

async function loadPracticeQuestions() {
  const genPanel = document.getElementById("generated-questions-panel");
  if (genPanel && !(state.generatedPracticeQuestions || []).length) {
    genPanel.classList.add("hidden");
  }
  syncCategorySegmentedControl();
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
  const moreBtn = document.getElementById("btn-generate-more");
  const typeVal = document.getElementById("prac-type-filter").value;
  moreBtn.disabled = state.practiceChapterNum === null || typeVal === "all";
  moreBtn.title = moreBtn.disabled
    ? "Select a Chapter (and optional Topic) + Question Type (MCQ / Short / Long) to generate with OpenAI"
    : `Generate more ${document.getElementById("prac-cat-filter").value === "all" ? "" : document.getElementById("prac-cat-filter").value + " "}${typeVal} questions for Chapter ${state.practiceChapterNum}`;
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
      const p = new URLSearchParams({ source_ref: sourceRef, category: "all", question_type: "all" });
      const sourceQuestions = await api(`/api/practice/questions?${p.toString()}`);
      const questions = sourceQuestions.questions || [];
      let results = [];
      for (let i = 0; i < questions.length; i += 12) {
        const batch = questions.slice(i, i + 12);
        results = results.concat(
          await Promise.all(
            batch.map((q) => api(`/api/practice/questions/${q.id}/delete`, { method: "POST", body: JSON.stringify({}) }))
          )
        );
      }
      deletedCount = results.filter((item) => item.ok).length;
      res.ok = deletedCount === questions.length;
    }
    if (!res.ok) {
      showToast(res.error || "Could not delete questions from this source.", "error");
      return;
    }
    state.practiceSourceRef = "";
    await loadPracticeView();
    showToast(`Deleted ${deletedCount} question(s) from ${sourceRef}.`, "success");
  };

  const box = document.getElementById("practice-questions-list");
  renderSkeletonCards(box, 3);
  const reqSeq = ++state.practiceSearchSeq;

  const data = await api(`/api/practice/questions?${params.toString()}`);
  if (reqSeq !== state.practiceSearchSeq) return;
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
    const isCoding = q.category === "Coding";
    card.className = `card question-card ${isCoding ? "card-coding" : "card-theory"}`;
    const catPill = isCoding ? "pill-coding" : "pill-theory";

    const hasOptions = (q.options || []).length > 0;
    const optsHtml = hasOptions
      ? `<div class="q-options-grid">${q.options
          .map(
            (o, i) => `
          <button type="button" class="mcq-opt-btn" data-opt-idx="${i}">
            <span class="mcq-opt-letter">${String.fromCharCode(65 + i)}</span>
            <span>${esc(o)}</span>
          </button>`
          )
          .join("")}</div><div class="mcq-feedback-msg hidden"></div>`
      : "";

    const ansId = `prac-ans-${q.id}`;
    const rawAns = q.answer_or_code || "";
    const needsAiSolution = !rawAns.trim() || /answer should|refer to textbook|see textbook|textbook notes/i.test(rawAns);
    const canGenerateSolution = isAdmin() || canFeature("practice", "add_questions");
    const ansInner = allowSol
      ? needsAiSolution
        ? `<div class="answer-box"><strong>Solution:</strong><p>${canGenerateSolution ? "No complete solution is saved yet." : "A complete solution has not been generated yet."}</p>${canGenerateSolution ? `<button class="btn btn-sm btn-generate-practice-solution" type="button">Generate AI Solution</button>` : ""}</div>`
        : isCoding && rawAns.includes("\n") && !rawAns.includes("###") && !rawAns.includes("[Diagram") && !rawAns.includes("```")
          ? wrapCodeBoxHtml(rawAns, "Python Code")
          : `<div class="answer-box"><div class="solution-banner">Solution</div>${formatRichAnswerHtml(rawAns, "", { stripWrapperHeading: true })}</div>`
      : "";

    card.innerHTML = `
      <div class="q-card-head">
        <div class="q-meta-tags">
          <span class="pill ${catPill}">${esc(q.category)}</span>
          <span class="pill">${esc(q.question_type)} &bull; ${q.marks} Marks</span>
          <button class="pill source-ref-btn" type="button" title="Show all questions from this source">${esc(q.source_ref)}</button>
          <span class="muted">Ch ${q.chapter_number} &bull; ${esc(q.topic_name)}</span>
        </div>
        <div class="q-row-actions">
          ${
            allowMove
              ? `<button class="btn btn-sm btn-icon btn-move-practice" type="button" aria-label="Move question" data-tooltip="Move">
                   <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>
                 </button>
                 <button class="btn btn-sm btn-icon btn-edit-practice" type="button" aria-label="Edit question" data-tooltip="Edit">
                   <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/></svg>
                 </button>`
              : ""
          }
          ${
            allowDel
              ? `<button class="btn btn-sm btn-icon btn-icon-danger btn-delete-practice" type="button" aria-label="Delete question" data-tooltip="Delete">
                   <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
                 </button>`
              : ""
          }
          ${
            allowSol
              ? `<button class="btn btn-sm btn-toggle-sol" type="button" aria-expanded="false" aria-controls="${ansId}">
                   <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg>
                   <span>Show Solution</span>
                 </button>`
              : ""
          }
        </div>
      </div>
      <div class="q-body-row">
        <span class="q-num-circle">${idx + 1}</span>
        <div class="q-question-text">${esc(q.question_text)}</div>
      </div>
      ${optsHtml}
      ${allowSol ? `<div id="${ansId}" class="sol-collapse"><div class="sol-collapse-inner">${ansInner}</div></div>` : ""}
    `;

    // Interactive MCQ option feedback (green/red when answer key is available)
    if (hasOptions) {
      const optBtns = Array.from(card.querySelectorAll(".mcq-opt-btn"));
      const fbEl = card.querySelector(".mcq-feedback-msg");
      const correctIdx = parseCorrectMcqIndex(rawAns, q.options);
      optBtns.forEach((btn) => {
        btn.onclick = () => {
          const picked = Number(btn.dataset.optIdx);
          optBtns.forEach((b) => b.classList.remove("is-correct", "is-wrong", "is-selected"));
          recordQuestionPractised(q.id, q.chapter_number);
          if (correctIdx >= 0) {
            if (picked === correctIdx) {
              btn.classList.add("is-correct");
              fbEl.textContent = "Correct!";
              fbEl.style.color = "var(--success)";
            } else {
              btn.classList.add("is-wrong");
              optBtns[correctIdx].classList.add("is-correct");
              fbEl.textContent = `Incorrect — correct option is (${String.fromCharCode(65 + correctIdx)}).`;
              fbEl.style.color = "var(--danger)";
            }
          } else {
            btn.classList.add("is-selected");
            fbEl.textContent = "Choice selected (solutions are currently hidden by Admin).";
            fbEl.style.color = "var(--muted)";
          }
          fbEl.classList.remove("hidden");
        };
      });
    }

    const solToggleBtn = card.querySelector(".btn-toggle-sol");
    if (solToggleBtn) {
      solToggleBtn.onclick = () => {
        const panel = document.getElementById(ansId);
        const opening = !panel.classList.contains("is-open");
        panel.classList.toggle("is-open", opening);
        solToggleBtn.setAttribute("aria-expanded", String(opening));
        solToggleBtn.querySelector("span").textContent = opening ? "Hide Solution" : "Show Solution";
        if (opening) recordQuestionPractised(q.id, q.chapter_number);
      };
    }

    const generateSolutionBtn = card.querySelector(".btn-generate-practice-solution");
    if (generateSolutionBtn) {
      generateSolutionBtn.onclick = async () => {
        generateSolutionBtn.disabled = true;
        generateSolutionBtn.textContent = "Generating solution…";
        try {
          const result = await api(`/api/practice/questions/${q.id}/generate-solution`, {
            method: "POST",
            body: JSON.stringify({}),
          });
          if (!result.ok) {
            generateSolutionBtn.disabled = false;
            generateSolutionBtn.textContent = "Retry AI Solution";
            showToast(result.error || "Could not generate a solution.", "error");
            return;
          }
          q.answer_or_code = result.answer_or_code;
          const answerBox = document.querySelector(`#${ansId} .answer-box`);
          answerBox.innerHTML = `<div class="solution-banner">Solution</div>${formatRichAnswerHtml(q.answer_or_code, "", { stripWrapperHeading: true })}`;
          showToast("AI solution generated and saved.", "success");
        } catch (err) {
          generateSolutionBtn.disabled = false;
          generateSolutionBtn.textContent = "Retry AI Solution";
          showToast(`Could not generate a solution: ${err.message || err}`, "error");
        }
      };
    }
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
          showToast(res.error || "Could not delete this question.", "error");
          return;
        }
        await loadPracticeView();
        showToast("Practice question deleted.", "success");
      };
    }
    box.appendChild(card);
  });
}

function renderGeneratedQuestions() {
  const panel = document.getElementById("generated-questions-panel");
  const questions = state.generatedPracticeQuestions || [];
  if (!questions.length) {
    panel.classList.add("hidden");
    panel.innerHTML = "";
    return;
  }
  const chObj = state.practiceChapters.find((c) => Number(c.chapter_number) === Number(state.practiceChapterNum));
  const chapterTopics = (state.generatedAvailableTopics && state.generatedAvailableTopics.length)
    ? state.generatedAvailableTopics
    : (chObj?.topics || []).map((t) => t.topic_name);

  panel.classList.remove("hidden");
  panel.innerHTML = `
    <div class="row-between" style="gap:10px;margin-bottom:10px;">
      <div>
        <strong>AI-Generated Questions — Chapter ${state.practiceChapterNum}${state.practiceTopic ? ` (${esc(state.practiceTopic)})` : ""}</strong>
        <div class="muted" style="font-size:13px;">Review, edit any text/options/solution, delete unwanted items, then click <strong>Save Selected Questions</strong>.</div>
      </div>
      <div class="btn-row">
        <button class="btn btn-sm" id="btn-clear-generated" type="button">Discard All</button>
        <button class="btn btn-sm btn-primary" id="btn-add-generated" type="button">Save Selected Questions</button>
      </div>
    </div>
    <div class="cards-stack" id="generated-cards-stack"></div>
  `;

  const stack = document.getElementById("generated-cards-stack");
  questions.forEach((q, idx) => {
    const card = document.createElement("div");
    card.className = "card gen-review-card";
    const topicsSet = new Set(chapterTopics);
    if (q.topic_name) topicsSet.add(q.topic_name);
    const topicOptionsHtml = [...topicsSet]
      .map((tp) => `<option value="${esc(tp)}" ${tp === (q.topic_name || state.practiceTopic) ? "selected" : ""}>${esc(tp)}</option>`)
      .join("");
    const currentLetterMatch = String(q.answer_or_code || "").match(/^\s*\(?([a-d])\)?/i);
    const currentLetter = currentLetterMatch ? currentLetterMatch[1].toLowerCase() : "a";

    const mcqBlock = q.question_type === "MCQ"
      ? `
        <div class="gen-mcq-grid">
          ${[0, 1, 2, 3].map((optIdx) => `
            <label>Option ${String.fromCharCode(65 + optIdx)}
              <input type="text" class="gen-opt-input" data-opt-idx="${optIdx}" value="${esc((q.options || [])[optIdx] || "")}" />
            </label>
          `).join("")}
        </div>
        <label>Correct Option
          <select class="gen-correct-opt">
            ${["a", "b", "c", "d"].map((ltr, i) => `<option value="${ltr}" ${ltr === currentLetter ? "selected" : ""}>Option ${String.fromCharCode(65 + i)}</option>`).join("")}
          </select>
        </label>`
      : "";

    card.innerHTML = `
      <div class="row-between" style="gap:8px;margin-bottom:8px;">
        <label class="toggle-chip" style="flex-direction:row;align-items:center;gap:8px;cursor:pointer;">
          <input type="checkbox" class="gen-include-chk" data-generated="${idx}" checked />
          <span class="pill">${esc(q.question_type)} &bull; ${q.marks} Marks</span>
          <strong>Generated #${idx + 1}</strong>
        </label>
        <button class="btn btn-sm btn-danger-soft gen-del-btn" type="button">Delete</button>
      </div>
      <div class="grid-2" style="margin-bottom:8px;">
        <label>Topic
          <select class="gen-topic-select">${topicOptionsHtml}</select>
        </label>
        <label>Category
          <select class="gen-cat-select">
            <option value="Theory" ${q.category === "Theory" ? "selected" : ""}>Theory</option>
            <option value="Coding" ${q.category === "Coding" ? "selected" : ""}>Coding</option>
          </select>
        </label>
      </div>
      <label style="margin-bottom:8px;">Question Text (editable)
        <textarea class="gen-qtext-input" rows="2">${esc(q.question_text || "")}</textarea>
      </label>
      ${mcqBlock}
      <label style="margin-bottom:6px;">Answer / Solution (editable)
        <textarea class="gen-ans-input" rows="${q.question_type === "Long" ? 6 : 3}">${esc(q.answer_or_code || "")}</textarea>
      </label>
      <details>
        <summary>Preview formatted solution</summary>
        <div class="gen-preview-sol" style="margin-top:8px;">${formatRichAnswerHtml(q.answer_or_code || "", "")}</div>
      </details>
    `;

    card.querySelector(".gen-topic-select").onchange = (e) => { q.topic_name = e.target.value; };
    card.querySelector(".gen-cat-select").onchange = (e) => { q.category = e.target.value; };
    card.querySelector(".gen-qtext-input").oninput = (e) => { q.question_text = e.target.value; };
    const ansArea = card.querySelector(".gen-ans-input");
    const prevEl = card.querySelector(".gen-preview-sol");
    ansArea.oninput = (e) => {
      q.answer_or_code = e.target.value;
      prevEl.innerHTML = formatRichAnswerHtml(q.answer_or_code, "");
    };
    const syncMcqAns = () => {
      const opts = Array.from(card.querySelectorAll(".gen-opt-input")).map((el) => el.value.trim());
      q.options = opts;
      const selEl = card.querySelector(".gen-correct-opt");
      if (selEl) {
        const idxL = selEl.value.charCodeAt(0) - 97;
        const txt = opts[idxL] || "";
        q.answer_or_code = `(${selEl.value}) ${txt}`;
        ansArea.value = q.answer_or_code;
        prevEl.innerHTML = formatRichAnswerHtml(q.answer_or_code, "");
      }
    };
    card.querySelectorAll(".gen-opt-input").forEach((inp) => { inp.oninput = syncMcqAns; });
    const corrSel = card.querySelector(".gen-correct-opt");
    if (corrSel) corrSel.onchange = syncMcqAns;

    card.querySelector(".gen-del-btn").onclick = () => {
      state.generatedPracticeQuestions.splice(idx, 1);
      renderGeneratedQuestions();
      showToast("Generated question removed from draft.", "info");
    };
    stack.appendChild(card);
  });

  document.getElementById("btn-clear-generated").onclick = () => {
    state.generatedPracticeQuestions = [];
    renderGeneratedQuestions();
  };

  document.getElementById("btn-add-generated").onclick = async () => {
    const saveBtn = document.getElementById("btn-add-generated");
    const selectedIndices = Array.from(stack.querySelectorAll(".gen-include-chk:checked"))
      .map((el) => Number(el.dataset.generated));
    if (!selectedIndices.length) {
      showToast("Select at least one generated question to save.", "error");
      return;
    }
    const itemsToSave = selectedIndices.map((idx) => state.generatedPracticeQuestions[idx]).filter(Boolean);
    for (let i = 0; i < itemsToSave.length; i++) {
      const item = itemsToSave[i];
      if (!String(item.question_text || "").trim()) {
        showToast(`Question #${selectedIndices[i] + 1} text cannot be empty.`, "error");
        return;
      }
      if (item.question_type === "MCQ" && (item.options || []).filter((o) => String(o).trim()).length < 2) {
        showToast(`MCQ #${selectedIndices[i] + 1} needs at least 2 options.`, "error");
        return;
      }
    }
    saveBtn.disabled = true;
    saveBtn.textContent = "Saving…";
    let added = 0;
    const keptUnsaved = [];
    try {
      for (let idx = 0; idx < state.generatedPracticeQuestions.length; idx++) {
        const q = state.generatedPracticeQuestions[idx];
        if (!selectedIndices.includes(idx)) {
          keptUnsaved.push(q);
          continue;
        }
        const topicName = String(q.topic_name || state.practiceTopic || chapterTopics[0] || "General Practice").trim();
        const result = await api("/api/practice/add", {
          method: "POST",
          body: JSON.stringify({
            chapter_number: Number(state.practiceChapterNum),
            topic_name: topicName,
            category: q.category || "Theory",
            question_type: q.question_type,
            marks: q.marks,
            question_text: String(q.question_text || "").trim(),
            options: q.question_type === "MCQ" ? (q.options || []).map((o) => String(o).trim()).filter(Boolean) : [],
            answer_or_code: String(q.answer_or_code || "").trim(),
          }),
        });
        if (result.ok) {
          added++;
        } else {
          keptUnsaved.push(q);
        }
      }
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = "Save Selected Questions";
    }
    state.generatedPracticeQuestions = keptUnsaved;
    renderGeneratedQuestions();
    await loadPracticeView();
    if (added > 0) {
      showToast(`Saved ${added} generated question(s) into Practise Questions.`, "success");
    } else {
      showToast("Could not save (duplicate or invalid question).", "error");
    }
  };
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
  document.getElementById("btn-save-practice").textContent = question ? "Save Changes" : "Save Questions";
  const chapterNumber = String(question?.chapter_number ?? state.practiceChapterNum ?? state.chapters[0]?.chapter_number ?? "");
  document.getElementById("ap-chapter").value = chapterNumber;
  populatePracticeTopicOptions(chapterNumber, question?.topic_name || state.practiceTopic || "");
  document.getElementById("ap-category").value = question?.category || "Theory";
  document.getElementById("ap-type").value = question?.question_type || "Short";
  document.getElementById("ap-question-rows").innerHTML = "";
  addPracticeQuestionRow(question);
  document.getElementById("btn-add-question-row").classList.toggle("hidden", Boolean(question));
  document.getElementById("ap-type").onchange = togglePracticeMcqOptions;
  togglePracticeMcqOptions();
  openModal("modal-add-practice");
}

function addPracticeQuestionRow(question = null) {
  const list = document.getElementById("ap-question-rows");
  const row = document.createElement("div");
  row.className = "card practice-question-entry";
  row.innerHTML = `
    <div class="row-between"><strong class="ap-row-title"></strong><button class="btn btn-sm ap-remove-row" type="button">Remove</button></div>
    <label>Question
      <textarea class="ap-row-question" rows="3" placeholder="Enter question..."></textarea>
    </label>
    <label>Model Solution or Python Code <span class="label-hint">(leave blank for OpenAI auto-answer)</span>
      <textarea class="ap-row-answer" rows="4" placeholder="Enter solution/code, or leave blank to auto-generate with OpenAI..."></textarea>
    </label>
    <div class="ap-mcq-options hidden">
      <label>MCQ options (one per line)
        <textarea class="ap-row-options" rows="4" placeholder="Option A&#10;Option B&#10;Option C&#10;Option D"></textarea>
      </label>
    </div>`;
  row.querySelector(".ap-row-question").value = question?.question_text || "";
  row.querySelector(".ap-row-answer").value = question?.answer_or_code || "";
  row.querySelector(".ap-row-options").value = (question?.options || []).join("\n");
  row.querySelector(".ap-remove-row").onclick = () => {
    if (list.children.length > 1) {
      row.remove();
      renumberPracticeQuestionRows();
    }
  };
  list.appendChild(row);
  renumberPracticeQuestionRows();
  togglePracticeMcqOptions();
}

function renumberPracticeQuestionRows() {
  const rows = Array.from(document.querySelectorAll("#ap-question-rows .practice-question-entry"));
  rows.forEach((row, index) => {
    row.querySelector(".ap-row-title").textContent = `Question ${index + 1}`;
    row.querySelector(".ap-remove-row").classList.toggle("hidden", rows.length === 1 || Boolean(state.editingPracticeQuestionId));
  });
}

function togglePracticeMcqOptions() {
  const showOptions = document.getElementById("ap-type").value === "MCQ";
  document.querySelectorAll("#ap-question-rows .ap-mcq-options").forEach((field) => {
    field.classList.toggle("hidden", !showOptions);
  });
}

// =====================================================================
// Student Announcements (Pushed from BIEK by Admin)
// =====================================================================
async function loadAnnouncementsView() {
  const list = document.getElementById("announcements-list");
  renderSkeletonCards(list, 2);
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
        <div class="q-meta-tags">
          <span class="pill pill-accent">${esc(a.category || "BIEK Notice")}</span>
          <strong>${esc(a.title)}</strong>
        </div>
        <span class="muted">${esc(a.published_at || "")}</span>
      </div>
      <div class="muted">${esc(a.summary || a.source_name || "Official BIEK Update")}</div>
      <div class="btn-row" style="margin-top:10px;">
        ${a.pdf_url ? `<a class="btn btn-primary" href="${esc(a.pdf_url)}" target="_blank">Open PDF</a>` : ""}
        ${allowLinks && a.url ? `<a class="btn" href="${esc(a.url)}" target="_blank">Open Official Link</a>` : ""}
        ${isAdmin() ? `<button class="btn btn-danger-soft btn-del-ann" type="button">Remove from Student Announcements</button>` : ""}
      </div>
    `;
    const delBtn = card.querySelector(".btn-del-ann");
    if (delBtn) {
      delBtn.onclick = async () => {
        const res = await api(`/api/announcements/${a.id}/delete`, { method: "POST", body: JSON.stringify({}) });
        if (!res.ok) {
          showToast(res.error || "Could not remove announcement.", "error");
          return;
        }
        await loadAnnouncementsView();
        showToast("Announcement removed.", "success");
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

  const list = document.getElementById("biek-items-list");
  renderSkeletonCards(list, 2);

  const data = await api("/api/biek");
  updateDailyStatusBanner(data.schedule);

  list.innerHTML = "";

  const filtered = (data.items || []).filter((it) => {
    const eff = it.effective_label;
    if (ed === "new_only" && eff !== "NEW BOOK") return false;
    if (ed === "unseen" && !it.is_new) return false;
    if (cat !== "All" && it.category !== cat) return false;
    if (search && !matchesSearchPhrase(`${it.title || ""} ${it.url || ""}`, search)) return false;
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
          <div class="q-meta-tags">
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
        showToast("Label updated.", "success");
      };
      const dlBtn = card.querySelector(".btn-dl-item");
      if (dlBtn) {
        dlBtn.onclick = async () => {
          showProgress("Downloading and extracting questions...", 65);
          const res = await api(`/api/biek/${it.id}/download`, { method: "POST" });
          hideProgress();
          showToast(res.message || "PDF processed.", res.ok ? "success" : "error");
          await bootstrap();
          loadBiekView();
        };
      }
      const pubBtn = card.querySelector(".btn-pub-student");
      if (pubBtn) {
        pubBtn.onclick = async () => {
          const res = await api(`/api/biek/${it.id}/move-to-students`, { method: "POST", body: JSON.stringify({}) });
          if (!res.ok) {
            showToast(res.error || "Could not move announcement to students.", "error");
            return;
          }
          await bootstrap();
          loadBiekView();
          showToast("Published to Student Announcements.", "success");
        };
      }
      const unpubBtn = card.querySelector(".btn-unpub-student");
      if (unpubBtn) {
        unpubBtn.onclick = async () => {
          await api(`/api/biek/${it.id}/unpublish-students`, { method: "POST", body: JSON.stringify({}) });
          await bootstrap();
          loadBiekView();
          showToast("Removed from Student Announcements.", "success");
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
            showToast(res.error || "Could not remove notification.", "error");
            return;
          }
          await bootstrap();
          loadBiekView();
          showToast("BIEK item removed.", "success");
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
// SECTION 5: ADMIN DASHBOARD (OVERVIEW, TABLE, VISIBILITY & MFA)
// =====================================================================
async function loadAdminView() {
  if (!isAdmin()) return;
  const [permRes, biekRes, annRes] = await Promise.all([
    api("/api/admin/student-permissions"),
    api("/api/biek").catch(() => ({ items: [], new_count: 0 })),
    api("/api/announcements").catch(() => ({ announcements: [] })),
  ]);

  if (permRes.ok && permRes.permissions) {
    state.permissions = permRes.permissions;
    state.permissionSchema = permRes.schema || state.permissionSchema;
  }

  // Update Admin Overview Cards
  const schema = state.permissionSchema || [];
  const visibleTabs = schema.filter((t) => Boolean(state.permissions?.[t.tab_id]?.visible)).length;
  document.getElementById("adm-stat-students").textContent = `${visibleTabs} / ${schema.length || 5}`;

  let totalQuestions = 0;
  (state.practiceChapters || []).forEach((ch) => {
    (ch.topics || []).forEach((t) => {
      totalQuestions += Number(t.total_count || 0);
    });
  });
  document.getElementById("adm-stat-questions").textContent = String(totalQuestions);

  const anns = annRes.announcements || [];
  document.getElementById("adm-stat-announcements").textContent = String(anns.length);

  const biekItems = biekRes.items || [];
  const newCount = Number(biekRes.new_count || 0);
  document.getElementById("adm-stat-biek").textContent = String(biekItems.length);
  document.getElementById("adm-stat-biek-sub").textContent = `${newCount} unseen New Book update(s)`;

  // Populate Zebra-Striped BIEK Overview Table
  const tbody = document.getElementById("adm-overview-table-body");
  if (tbody) {
    if (!biekItems.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="muted">No New Book (2027+) BIEK updates recorded yet.</td></tr>`;
    } else {
      tbody.innerHTML = "";
      biekItems.slice(0, 10).forEach((it) => {
        const tr = document.createElement("tr");
        const eff = it.effective_label || "NEW BOOK";
        const statusCls = eff === "NEW BOOK" ? "pill-new-book" : "pill-unsure";
        tr.innerHTML = `
          <td><strong>${esc(it.title)}</strong></td>
          <td>${esc(it.category || "Notice")}</td>
          <td><span class="pill ${statusCls}">${esc(eff)}</span></td>
          <td><span class="pill ${it.is_published_to_students ? "pill-accent" : ""}">${it.is_published_to_students ? "Published" : "Admin Only"}</span></td>
          <td>
            <div class="btn-row">
              <a class="btn btn-sm btn-icon" href="${esc(it.url)}" target="_blank" aria-label="Open link" data-tooltip="Open">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" x2="21" y1="14" y2="3"/></svg>
              </a>
              <button class="btn btn-sm btn-icon btn-adm-toggle-ann" type="button" aria-label="${it.is_published_to_students ? "Remove from students" : "Publish to students"}" data-tooltip="${it.is_published_to_students ? "Unpublish" : "Publish"}">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/></svg>
              </button>
            </div>
          </td>
        `;
        tr.querySelector(".btn-adm-toggle-ann").onclick = async () => {
          const endpoint = it.is_published_to_students
            ? `/api/biek/${it.id}/unpublish-students`
            : `/api/biek/${it.id}/move-to-students`;
          const res = await api(endpoint, { method: "POST", body: JSON.stringify({}) });
          if (res.ok) {
            showToast(
              it.is_published_to_students ? "Removed from Student Announcements." : "Published to Student Announcements.",
              "success"
            );
            loadAdminView();
          }
        };
        tbody.appendChild(tr);
      });
    }
  }

  renderStudentVisibilityUI();
  syncAdminSecurityUI();
  loadAdminStudents();
}

async function loadAdminStudents() {
  if (!isAdmin()) return;
  const tbody = document.getElementById("adm-students-table-body");
  if (!tbody) return;
  const res = await api("/api/admin/students").catch(() => ({ ok: false, students: [] }));
  if (!res.ok) {
    tbody.innerHTML = `<tr><td colspan="6" class="muted">${esc(res.error || "Could not load student accounts.")}</td></tr>`;
    return;
  }
  const students = res.students || [];
  if (!students.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="muted">No student accounts registered yet. Students can sign up on the login screen.</td></tr>`;
    return;
  }
  tbody.innerHTML = "";
  students.forEach((s) => {
    const tr = document.createElement("tr");
    const isBuiltIn = s.username === "student" && !s.has_security_code;
    tr.innerHTML = `
      <td><strong>${esc(s.username)}</strong></td>
      <td>${esc(s.center_name || "Default / Shared")}</td>
      <td><span class="pill pill-accent">${esc(s.role || "student")}</span></td>
      <td><span class="pill">No MFA</span></td>
      <td>${esc((s.created_at || "").slice(0, 19).replace("T", " "))}</td>
      <td>
        <button class="btn btn-sm btn-icon btn-danger-hover btn-delete-student" type="button" aria-label="Remove student ${esc(s.username)}" data-tooltip="${isBuiltIn ? "Remove account" : "Remove student"}">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/><line x1="10" x2="10" y1="11" y2="17"/><line x1="14" x2="14" y1="11" y2="17"/></svg>
        </button>
      </td>
    `;
    tr.querySelector(".btn-delete-student").onclick = async () => {
      if (!window.confirm(`Remove student "${s.username}"? They will immediately lose portal access.`)) return;
      const delRes = await api(`/api/admin/students/${s.id}/delete`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      if (!delRes.ok) {
        showToast(delRes.error || "Could not remove student account.", "error");
        return;
      }
      showToast(delRes.message || `Removed student ${s.username}.`, "success");
      loadAdminStudents();
    };
    tbody.appendChild(tr);
  });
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
      <label class="toggle-chip toggle-switch-chip">
        <input type="checkbox" id="vis-master-tab-chk" ${curTabState.visible ? "checked" : ""} />
        <span class="switch-slider" aria-hidden="true"></span>
        <span><strong>Show Tab to Students</strong></span>
      </label>
    </div>
    <hr style="margin:10px 0;border:0;border-top:1px solid var(--border);" />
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
    badge.className = `pill ${mfaOn ? "pill-new-book" : "pill-danger"}`;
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
  const box = document.getElementById("ch-exercises-list");
  renderSkeletonCards(box, 3);

  const data = await api(`/api/chapters/${chapterId}`);
  const ch = data.chapter;
  if (!ch) return;

  recordChapterVisited(ch.chapter_number);
  renderSidebar(state.newBiekCount, Number(document.getElementById("badge-announcements")?.textContent || 0));

  const exercises = data.exercises || [];
  const allowSol = canFeature("chapters", "view_solutions");
  document.getElementById("ch-heading").textContent = allowSol
    ? `Chapter ${ch.chapter_number}: ${ch.title} — Exercise & Solutions`
    : `Chapter ${ch.chapter_number}: ${ch.title} — Exercises`;
  document.getElementById("ch-meta").textContent = `Book Pages ${ch.page_range || "N/A"} • ${exercises.length} Exercise Questions`;
  document.getElementById("btn-ch-bookmark").textContent = ch.is_bookmarked ? "★ Bookmarked" : "☆ Bookmark";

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
      const isCoding = q.category === "Coding";
      card.className = `card question-card ${isCoding ? "card-coding" : "card-theory"}`;
      const optsHtml = (q.options || []).length
        ? `<div class="q-options">${q.options.map((o, i) => `<div class="mcq-opt-btn" style="cursor:default;"><span class="mcq-opt-letter">${String.fromCharCode(65 + i)}</span><span>${esc(o)}</span></div>`).join("")}</div>`
        : "";
      const solHidden = state.showAllExerciseSolutions ? "" : "hidden";
      const rawAns = q.answer_text || "";
      const solHtml = allowSol
        ? isCoding && rawAns.includes("\n") && !rawAns.includes("###") && !rawAns.includes("[Diagram") && !rawAns.includes("```")
          ? wrapCodeBoxHtml(rawAns, "Python Code", `ch-sol-block ${solHidden}`)
          : `<div class="answer-box ch-sol-block ${solHidden}"><div class="solution-banner">Solution</div>${formatRichAnswerHtml(rawAns, "", { stripWrapperHeading: true })}</div>`
        : "";

      card.innerHTML = `
        <div class="q-card-head">
          <div class="q-meta-tags">
            <span class="pill">${esc(q.question_type)}</span>
            <span class="muted">${esc(q.topic_name || "")}</span>
          </div>
          ${allowSol ? `<button class="btn btn-sm" onclick="this.closest('.card').querySelector('.ch-sol-block').classList.toggle('hidden')">Toggle Solution</button>` : ""}
        </div>
        <div class="q-body-row">
          <span class="q-num-circle">${idx + 1}</span>
          <div class="q-question-text">${esc(q.question_text)}</div>
        </div>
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
  initThemeToggle();
  initLoginQuoteRotator();

  // Admin Tools Dropdown
  const toolsBtn = document.getElementById("btn-admin-tools");
  const toolsMenu = document.getElementById("admin-tools-menu");
  if (toolsBtn && toolsMenu) {
    toolsBtn.onclick = (e) => {
      e.stopPropagation();
      const isOpen = !toolsMenu.classList.contains("hidden");
      toolsMenu.classList.toggle("hidden", isOpen);
      toolsBtn.setAttribute("aria-expanded", String(!isOpen));
    };
    toolsMenu.addEventListener("click", () => {
      toolsMenu.classList.add("hidden");
      toolsBtn.setAttribute("aria-expanded", "false");
    });
    document.addEventListener("click", (e) => {
      if (!toolsMenu.contains(e.target) && !toolsBtn.contains(e.target)) {
        toolsMenu.classList.add("hidden");
        toolsBtn.setAttribute("aria-expanded", "false");
      }
    });
  }

  // Sidebar Collapse / Mobile Slide-In Drawer
  const menuToggle = document.getElementById("btn-menu-toggle");
  const workspace = document.querySelector(".workspace");
  const backdrop = document.getElementById("sidebar-backdrop");
  const syncSidebarState = () => {
    const closed = workspace.classList.contains("menu-closed");
    const drawerMode = window.matchMedia("(max-width: 900px)").matches || isStudentMobileViewActive();
    menuToggle.setAttribute("aria-expanded", String(!closed));
    menuToggle.setAttribute("aria-label", closed ? "Open menu" : "Close menu");
    if (backdrop) backdrop.classList.toggle("hidden", closed || !drawerMode);
    document.body.classList.toggle("drawer-open", drawerMode && !closed);
  };
  menuToggle.onclick = () => {
    workspace.classList.toggle("menu-closed");
    syncSidebarState();
  };
  if (backdrop) {
    backdrop.onclick = () => {
      workspace.classList.add("menu-closed");
      syncSidebarState();
    };
  }
  if (window.matchMedia("(max-width: 900px)").matches || isStudentMobileViewActive()) {
    workspace.classList.add("menu-closed");
  }
  syncSidebarState();
  window.addEventListener("resize", () => {
    applyStudentViewMode();
    syncSidebarState();
  });

  document.getElementById("sidebar-menu").addEventListener("click", (e) => {
    if (!(window.matchMedia("(max-width: 900px)").matches || isStudentMobileViewActive()) || !e.target.closest("button")) return;
    workspace.classList.add("menu-closed");
    syncSidebarState();
  });

  // Student Mobile View Mode & Bottom Navigation
  const btnStudentMode = document.getElementById("btn-student-view-mode");
  if (btnStudentMode) {
    btnStudentMode.onclick = () => {
      setStudentViewModePreference(isStudentMobileViewActive() ? "desktop" : "mobile");
      syncSidebarState();
      showToast(isStudentMobileViewActive() ? "Switched to Mobile View." : "Switched to Desktop View.", "info");
    };
  }
  const btnMobileBannerAction = document.getElementById("btn-student-mobile-action");
  if (btnMobileBannerAction) {
    btnMobileBannerAction.onclick = () => {
      setStudentViewModePreference(isStudentMobileViewActive() ? "desktop" : "mobile");
      state.studentViewModeDismissed = true;
      applyStudentViewMode();
      syncSidebarState();
    };
  }
  const btnMobileBannerDismiss = document.getElementById("btn-student-mobile-dismiss");
  if (btnMobileBannerDismiss) {
    btnMobileBannerDismiss.onclick = () => {
      state.studentViewModeDismissed = true;
      applyStudentViewMode();
    };
  }
  document.querySelectorAll("#mobile-student-nav .mnav-btn[data-mview]").forEach((btn) => {
    btn.onclick = () => switchView(btn.dataset.mview);
  });
  const mnavMenuBtn = document.getElementById("mnav-menu");
  if (mnavMenuBtn) {
    mnavMenuBtn.onclick = () => {
      workspace.classList.toggle("menu-closed");
      syncSidebarState();
    };
  }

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

  // Student Dashboard Quick Actions
  document.getElementById("dash-act-test").onclick = () => switchView("test");
  document.getElementById("dash-act-mcq").onclick = () => {
    document.getElementById("prac-type-filter").value = "MCQ";
    switchView("practice");
  };
  document.getElementById("dash-act-model").onclick = () => {
    switchView(canTab("model_solutions") ? "model-solutions" : "announcements");
  };
  document.getElementById("btn-adm-open-biek").onclick = () => switchView("biek");

  // Practice Category Segmented Control Sync
  document.querySelectorAll("#prac-cat-segmented .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      const sel = document.getElementById("prac-cat-filter");
      sel.value = btn.dataset.cat;
      loadPracticeQuestions();
    };
  });

  bootstrap();

  // Login Form Eye Toggles & Submit
  const wireEyeToggle = (inputId, btnId, showLbl, hideLbl) => {
    const input = document.getElementById(inputId);
    const btn = document.getElementById(btnId);
    if (!input || !btn) return;
    btn.onclick = () => {
      const reveal = input.type === "password";
      input.type = reveal ? "text" : "password";
      btn.setAttribute("aria-label", reveal ? hideLbl : showLbl);
      btn.setAttribute("aria-pressed", String(reveal));
      const openIcon = btn.querySelector(".icon-eye-open");
      const closedIcon = btn.querySelector(".icon-eye-closed");
      if (openIcon && closedIcon) {
        openIcon.classList.toggle("hidden", reveal);
        closedIcon.classList.toggle("hidden", !reveal);
      }
    };
  };
  wireEyeToggle("login-username", "btn-toggle-username", "Show username", "Hide username");
  wireEyeToggle("login-password", "btn-toggle-password", "Show password", "Hide password");
  wireEyeToggle("signup-password", "btn-toggle-signup-pw", "Show password", "Hide password");
  wireEyeToggle("signup-security-code", "btn-toggle-signup-sec", "Show security code", "Hide security code");
  wireEyeToggle("reset-security-code", "btn-toggle-reset-sec", "Show security code", "Hide security code");
  wireEyeToggle("reset-new-password", "btn-toggle-reset-pw", "Show password", "Hide password");

  const loginForm = document.getElementById("login-form");
  const signupForm = document.getElementById("signup-form");
  const studentResetForm = document.getElementById("student-reset-form");
  const showLoginErr = (msg) => {
    const succ = document.getElementById("login-success");
    if (succ) succ.classList.add("hidden");
    const el = document.getElementById("login-error");
    el.textContent = msg;
    el.classList.remove("hidden");
  };
  const showLoginSuccess = (msg) => {
    const err = document.getElementById("login-error");
    if (err) err.classList.add("hidden");
    const el = document.getElementById("login-success");
    if (el) {
      el.textContent = msg;
      el.classList.remove("hidden");
    }
  };

  document.getElementById("auth-tab-signin").onclick = () => setAuthMode("signin");
  document.getElementById("auth-tab-signup").onclick = () => setAuthMode("signup");
  document.getElementById("btn-open-student-reset").onclick = () => {
    const typedUser = document.getElementById("login-username").value.trim();
    if (typedUser) document.getElementById("reset-username").value = typedUser;
    setAuthMode("reset");
  };
  document.getElementById("btn-reset-back").onclick = () => setAuthMode("signin");

  if (signupForm) {
    signupForm.onsubmit = async (e) => {
      e.preventDefault();
      document.getElementById("login-error").classList.add("hidden");
      const btn = document.getElementById("btn-signup-submit");
      const spinner = btn.querySelector(".btn-spinner");
      const labelSpan = btn.querySelector(".btn-label");
      btn.disabled = true;
      if (spinner) spinner.classList.remove("hidden");
      if (labelSpan) labelSpan.textContent = "Creating account...";
      try {
        const username = document.getElementById("signup-username").value.trim();
        const center_name = document.getElementById("signup-center").value.trim();
        const password = document.getElementById("signup-password").value;
        const security_code = document.getElementById("signup-security-code").value.trim();
        const res = await api("/api/auth/signup", {
          method: "POST",
          body: JSON.stringify({ username, center_name, password, security_code }),
        });
        if (!res.ok) {
          showLoginErr(res.error || "Could not create student account.");
          return;
        }
        signupForm.reset();
        document.getElementById("login-username").value = username;
        document.getElementById("login-password").value = "";
        setAuthMode("signin", false);
        document.getElementById("login-password").focus();
        showToast("Account created! Please sign in.", "success");
      } finally {
        btn.disabled = false;
        if (spinner) spinner.classList.add("hidden");
        if (labelSpan) labelSpan.textContent = "Create Student Account";
      }
    };
  }

  if (studentResetForm) {
    studentResetForm.onsubmit = async (e) => {
      e.preventDefault();
      document.getElementById("login-error").classList.add("hidden");
      const username = document.getElementById("reset-username").value.trim();
      const security_code = document.getElementById("reset-security-code").value.trim();
      const new_password = document.getElementById("reset-new-password").value;
      const confirm_password = document.getElementById("reset-confirm-password").value;
      if (new_password !== confirm_password) {
        showLoginErr("New password and confirmation do not match.");
        return;
      }
      const btn = document.getElementById("btn-student-reset-submit");
      const spinner = btn.querySelector(".btn-spinner");
      const labelSpan = btn.querySelector(".btn-label");
      btn.disabled = true;
      if (spinner) spinner.classList.remove("hidden");
      if (labelSpan) labelSpan.textContent = "Updating...";
      try {
        const res = await api("/api/auth/student-reset-password", {
          method: "POST",
          body: JSON.stringify({ username, security_code, new_password, confirm_password }),
        });
        if (!res.ok) {
          showLoginErr(res.error || "Could not reset password. Verify your security code.");
          return;
        }
        studentResetForm.reset();
        document.getElementById("login-username").value = username;
        document.getElementById("login-password").value = "";
        setAuthMode("signin", true);
        showLoginSuccess(res.message || "Password updated! Please sign in with your new password.");
      } finally {
        btn.disabled = false;
        if (spinner) spinner.classList.add("hidden");
        if (labelSpan) labelSpan.textContent = "Update Password";
      }
    };
  }
  loginForm.onsubmit = async (e) => {
    e.preventDefault();
    document.getElementById("login-error").classList.add("hidden");
    const submitBtn = document.getElementById("btn-login-submit");
    const spinner = submitBtn.querySelector(".btn-spinner");
    const labelSpan = submitBtn.querySelector(".btn-label");
    submitBtn.disabled = true;
    if (spinner) spinner.classList.remove("hidden");
    if (labelSpan) labelSpan.textContent = "Signing in...";

    try {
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
    } finally {
      submitBtn.disabled = false;
      if (spinner) spinner.classList.add("hidden");
      if (labelSpan) labelSpan.textContent = "Sign In";
    }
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

  // Logged-in Student Password Change (Security Code only — NO MFA)
  const btnStudentChangePw = document.getElementById("btn-student-change-pw");
  if (btnStudentChangePw) {
    btnStudentChangePw.onclick = () => {
      document.getElementById("spw-security-code").value = "";
      document.getElementById("spw-new-password").value = "";
      document.getElementById("spw-confirm-password").value = "";
      document.getElementById("spw-msg").textContent = "";
      openModal("modal-student-password");
    };
  }
  const btnSaveStudentPw = document.getElementById("btn-save-student-password");
  if (btnSaveStudentPw) {
    btnSaveStudentPw.onclick = async () => {
      const security_code = document.getElementById("spw-security-code").value.trim();
      const new_password = document.getElementById("spw-new-password").value;
      const confirm_password = document.getElementById("spw-confirm-password").value;
      const msgEl = document.getElementById("spw-msg");
      if (new_password !== confirm_password) {
        msgEl.textContent = "New password and confirmation do not match.";
        return;
      }
      const res = await api("/api/auth/student-reset-password", {
        method: "POST",
        body: JSON.stringify({
          username: state.user?.username || "",
          security_code,
          new_password,
          confirm_password,
        }),
      });
      if (!res.ok) {
        msgEl.textContent = res.error || "Could not update password.";
        return;
      }
      closeModal("modal-student-password");
      showToast(res.message || "Password updated using your security code.", "success");
    };
  }

  const btnRefreshStudents = document.getElementById("btn-refresh-students");
  if (btnRefreshStudents) {
    btnRefreshStudents.onclick = () => loadAdminStudents();
  }

  // Admin Sub-Tabs (Student Visibility vs Registered Students vs Authenticator/Password)
  document.querySelectorAll(".tab-btn[data-admintab]").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll(".tab-btn[data-admintab]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const tab = btn.dataset.admintab;
      document.getElementById("admin-panel-visibility").classList.toggle("hidden", tab !== "visibility");
      const studentsPanel = document.getElementById("admin-panel-students");
      if (studentsPanel) studentsPanel.classList.toggle("hidden", tab !== "students");
      document.getElementById("admin-panel-security").classList.toggle("hidden", tab !== "security");
      if (tab === "students") loadAdminStudents();
      if (tab === "security") syncAdminSecurityUI();
    };
  });

  // Save Student Visibility Settings
  document.getElementById("btn-save-visibility").onclick = async () => {
    const res = await api("/api/admin/student-permissions", {
      method: "POST",
      body: JSON.stringify({ permissions: state.permissions }),
    });
    if (!res.ok) {
      showToast(res.error || "Could not save student visibility settings.", "error");
      return;
    }
    state.permissions = res.permissions || state.permissions;
    document.getElementById("visibility-status-msg").textContent = "Saved! Student tab and feature permissions updated.";
    renderStudentVisibilityUI();
    loadAdminView();
    showToast("Student visibility permissions saved.", "success");
  };

  // Admin Authenticator MFA Setup / Enable / Disable
  document.getElementById("btn-mfa-setup").onclick = async () => {
    const res = await api("/api/auth/mfa/setup", { method: "POST", body: JSON.stringify({}) });
    if (!res.ok) {
      showToast(res.error || "Could not initialize Authenticator setup.", "error");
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
    showToast("Authenticator MFA enabled.", "success");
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
    showToast("Authenticator MFA disabled.", "info");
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
    showToast("Admin password updated securely.", "success");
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
      showToast(res.error || "Could not move question.", "error");
      return;
    }
    closeModal("modal-move-practice");
    state.movingPracticeQuestion = null;
    await loadPracticeView();
    showToast("Question moved successfully.", "success");
  };

  document.querySelectorAll(".sb-btn[data-view]").forEach((btn) => {
    btn.onclick = () => switchView(btn.dataset.view);
  });

  document.querySelectorAll(".tab-btn[data-testtab]").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll(".tab-btn[data-testtab]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      document.querySelectorAll(".tab-btn[data-testtab]").forEach((b) => {
        b.setAttribute("aria-selected", String(b === btn));
      });
      document.getElementById("preview-paper").classList.toggle("hidden", btn.dataset.testtab !== "paper");
      document.getElementById("preview-key").classList.toggle("hidden", btn.dataset.testtab !== "key");
    };
  });

  document.getElementById("chk-daily-scrape").onchange = async (e) => {
    await api("/api/settings", {
      method: "POST",
      body: JSON.stringify({ daily_scrape_enabled: e.target.checked }),
    });
    showToast(`Daily auto-scrape ${e.target.checked ? "enabled" : "paused"}.`, "success");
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
        showToast("BIEK check finished.", "success");
      }
    }, 1500);
  };

  document.getElementById("btn-mark-all-seen").onclick = async () => {
    await api("/api/biek/mark-all-seen", { method: "POST" });
    await bootstrap();
    loadBiekView();
    showToast("All BIEK updates marked as seen.", "success");
  };

  // Practice filters
  ["prac-cat-filter", "prac-type-filter"].forEach((id) => {
    document.getElementById(id).onchange = loadPracticeQuestions;
  });
  let practiceSearchTimer = null;
  document.getElementById("prac-search").oninput = () => {
    clearTimeout(practiceSearchTimer);
    practiceSearchTimer = setTimeout(loadPracticeQuestions, 180);
  };
  document.getElementById("btn-generate-more").onclick = async () => {
    if (state.practiceChapterNum === null) {
      showToast("Select a Chapter first to generate questions.", "error");
      return;
    }
    const type = document.getElementById("prac-type-filter").value;
    if (type === "all") {
      showToast("Select MCQ, Short, or Long filter first.", "error");
      return;
    }
    const category = document.getElementById("prac-cat-filter").value;
    const button = document.getElementById("btn-generate-more");
    const btnLabel = button.querySelector("span") || button;
    button.disabled = true;
    btnLabel.textContent = "AI is preparing questions…";
    try {
      const result = await api("/api/practice/generate-more", {
        method: "POST",
        body: JSON.stringify({
          chapter_number: Number(state.practiceChapterNum),
          topic_name: state.practiceTopic || "",
          category,
          question_type: type,
        }),
      });
      if (!result.ok) {
        showToast(result.error || "Could not generate questions.", "error");
        return;
      }
      state.generatedPracticeQuestions = result.questions || [];
      state.generatedAvailableTopics = result.available_topics || [];
      renderGeneratedQuestions();
      const gp = document.getElementById("generated-questions-panel");
      if (gp) gp.scrollIntoView({ behavior: "smooth", block: "nearest" });
      showToast(`Generated ${state.generatedPracticeQuestions.length} question(s). Edit or save below.`, "success");
    } catch (err) {
      showToast(`Could not generate questions: ${err.message || err}`, "error");
    } finally {
      button.disabled = state.practiceChapterNum === null || document.getElementById("prac-type-filter").value === "all";
      btnLabel.textContent = "Generate more questions";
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
  document.getElementById("btn-add-question-row").onclick = () => addPracticeQuestionRow();
  document.getElementById("btn-save-practice").onclick = async () => {
    const chapter_number = Number(document.getElementById("ap-chapter").value);
    const topicSelect = document.getElementById("ap-topic").value;
    const topic_name = topicSelect === "__custom__"
      ? document.getElementById("ap-custom-topic").value.trim()
      : topicSelect;
    const category = document.getElementById("ap-category").value;
    const question_type = document.getElementById("ap-type").value;
    const entries = Array.from(document.querySelectorAll("#ap-question-rows .practice-question-entry")).map((el) => ({
      el,
      question_text: el.querySelector(".ap-row-question").value.trim(),
      answer_or_code: el.querySelector(".ap-row-answer").value.trim(),
      options: question_type === "MCQ"
        ? el.querySelector(".ap-row-options").value.split(/\r?\n/).map((x) => x.trim()).filter(Boolean)
        : [],
    }));
    if (!Number.isFinite(chapter_number) || !topic_name) {
      showToast("Select a chapter and topic first.", "error");
      return;
    }
    const blankIndex = entries.findIndex((entry) => !entry.question_text);
    if (blankIndex >= 0) {
      showToast(`Enter the text for Question ${blankIndex + 1}.`, "error");
      entries[blankIndex].el.querySelector(".ap-row-question").focus();
      return;
    }
    if (question_type === "MCQ") {
      const invalidIndex = entries.findIndex((entry) => entry.options.length < 2);
      if (invalidIndex >= 0) {
        showToast(`Add at least two options for MCQ Question ${invalidIndex + 1}.`, "error");
        entries[invalidIndex].el.querySelector(".ap-row-options").focus();
        return;
      }
    }

    const saveButton = document.getElementById("btn-save-practice");
    saveButton.disabled = true;
    saveButton.textContent = entries.some((x) => !x.answer_or_code)
      ? "Saving & Generating Answers…"
      : "Saving…";
    let added = 0;
    let aiCount = 0;
    let lastAiWarning = "";
    const failures = [];
    try {
      for (const [index, entry] of entries.entries()) {
        const payload = {
          chapter_number,
          topic_name,
          category,
          question_type,
          question_text: entry.question_text,
          answer_or_code: entry.answer_or_code,
          options: entry.options,
          marks: question_type === "MCQ" ? 1 : question_type === "Long" ? 10 : 3,
        };
        const url = state.editingPracticeQuestionId
          ? `/api/practice/questions/${state.editingPracticeQuestionId}/update`
          : "/api/practice/add";
        const res = await api(url, { method: "POST", body: JSON.stringify(payload) });
        if (res.ok) {
          added++;
          if (res.ai_generated) aiCount++;
          if (res.ai_warning) lastAiWarning = res.ai_warning;
          entry.saved = true;
        } else {
          failures.push(`Question ${index + 1}: ${res.error || "already exists or could not be saved"}`);
        }
      }
    } catch (err) {
      failures.push(err.message || "Connection error while saving.");
    } finally {
      saveButton.disabled = false;
      saveButton.textContent = state.editingPracticeQuestionId ? "Save Changes" : "Save Questions";
    }

    if (added === entries.length && failures.length === 0) {
      closeModal("modal-add-practice");
      state.editingPracticeQuestionId = null;
      await loadPracticeView();
      if (aiCount > 0) {
        showToast(`Saved ${added} question(s) with ${aiCount} OpenAI answer(s) using saved criteria.`, "success");
      } else if (lastAiWarning) {
        showToast(`Saved ${added} question(s). OpenAI note: ${lastAiWarning}`, "info");
      } else {
        showToast(`Saved ${added} question(s).`, "success");
      }
      return;
    }
    if (added > 0) {
      entries.filter((entry) => entry.saved).forEach((entry) => entry.el.remove());
      renumberPracticeQuestionRows();
      await loadPracticeView();
    }
    showToast(`${added} question(s) saved. ${failures[0] || "Check remaining items."}`, "error");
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
    showToast("Chapter bookmark updated.", "success");
  };

  document.getElementById("btn-ch-toggle-sols").onclick = () => {
    state.showAllExerciseSolutions = !state.showAllExerciseSolutions;
    document.querySelectorAll(".ch-sol-block").forEach((el) => {
      el.classList.toggle("hidden", !state.showAllExerciseSolutions);
    });
  };

  document.getElementById("btn-ch-export-docx").onclick = () => {
    if (!state.currentChapterId) {
      showToast("Select a chapter first.", "error");
      return;
    }
    downloadFileFromPost("/api/export/chapter", { chapter_id: state.currentChapterId, format: "docx" }, "Chapter_Exercises.docx", "ch-download-bar");
  };
  document.getElementById("btn-ch-export-pdf").onclick = () => {
    if (!state.currentChapterId) {
      showToast("Select a chapter first.", "error");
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
      showToast(res.error || "Could not load PDF", "error");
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
      showToast(res.error || "Could not parse TOC", "error");
      return;
    }
    closeModal("modal-book");
    await bootstrap();
    showToast("Chapters built from Table of Contents.", "success");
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
      showToast("Enter a name and valid http/https URL.", "error");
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
    showToast("Scraper sources saved.", "success");
  };

  // Model Paper Solutions Chapter Filter & PDF Download
  const msChapterSel = document.getElementById("model-solutions-chapter-filter");
  if (msChapterSel) {
    msChapterSel.onchange = () => {
      state.modelSolutionsChapter = Number(msChapterSel.value || 0);
      renderModelSolutionsList();
    };
  }
  document.getElementById("btn-model-solutions-pdf").onclick = () => {
    const chNum = Number(state.modelSolutionsChapter || 0);
    const fname = chNum > 0 ? `Model_Paper_Solutions_Ch${chNum}.pdf` : "Model_Paper_Solutions.pdf";
    downloadFileFromPost(
      "/api/export/model-solutions",
      { format: "pdf", chapter_number: chNum },
      fname,
    );
  };

  document.getElementById("btn-test-all").onclick = () => {
    document.querySelectorAll(".test-ch-master, .test-topic-chk").forEach((el) => (el.checked = true));
  };
  document.getElementById("btn-test-none").onclick = () => {
    document.querySelectorAll(".test-ch-master, .test-topic-chk").forEach((el) => (el.checked = false));
  };

  document.getElementById("btn-generate-test").onclick = async () => {
    const generateButton = document.getElementById("btn-generate-test");
    generateButton.disabled = true;
    generateButton.textContent = "Generating papers…";
    let res;
    try {
      res = await api("/api/test/generate", {
        method: "POST",
        body: JSON.stringify(getTestPayload()),
      });
    } catch (err) {
      showToast(`Could not generate the paper: ${err.message || err}`, "error");
      return;
    } finally {
      generateButton.disabled = false;
      generateButton.textContent = "Generate Paper";
    }
    if (!res.ok) {
      showToast(res.error || "Please select at least one chapter or topic.", "error");
      return;
    }
    state.testPapers = res.papers || [{
      paper_html: res.paper_html,
      key_html: res.key_html,
      total_marks: res.total_marks,
    }];
    state.activeTestPaperIndex = 0;
    recordTestTaken();
    renderGeneratedPapers(res.can_view_key);
    if (isStudentMobileViewActive() || window.matchMedia("(max-width: 960px)").matches) {
      const previewEl = document.getElementById("generated-papers-nav") || document.querySelector(".test-preview");
      if (previewEl) previewEl.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    showToast(`Generated ${state.testPapers.length} paper(s) cleanly.`, "success");
  };
  document.getElementById("btn-test-docx").onclick = () =>
    downloadFileFromPost("/api/export/test", { ...getTestPayload(), paper_index: state.activeTestPaperIndex, format: "docx" }, `Class_XI_CS_Paper_${String(state.activeTestPaperIndex + 1).padStart(2, "0")}.docx`, "test-download-bar");
  document.getElementById("btn-test-pdf").onclick = () =>
    downloadFileFromPost("/api/export/test", { ...getTestPayload(), paper_index: state.activeTestPaperIndex, format: "pdf" }, `Class_XI_CS_Paper_${String(state.activeTestPaperIndex + 1).padStart(2, "0")}.pdf`, "test-download-bar");
});

function renderGeneratedPapers(canViewKey = canFeature("test", "show_answer_key")) {
  const papers = state.testPapers || [];
  const nav = document.getElementById("generated-papers-nav");
  const tabs = document.getElementById("generated-paper-tabs");
  const downloads = document.getElementById("generated-paper-downloads");
  nav.classList.toggle("hidden", papers.length === 0);
  tabs.innerHTML = "";
  downloads.innerHTML = "";
  const canExport = canFeature("test", "export_files");

  papers.forEach((paper, index) => {
    const tab = document.createElement("button");
    tab.type = "button";
    tab.className = `tab-btn${index === state.activeTestPaperIndex ? " active" : ""}`;
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", String(index === state.activeTestPaperIndex));
    tab.textContent = `Paper ${index + 1}`;
    tab.onclick = () => {
      state.activeTestPaperIndex = index;
      renderGeneratedPapers(canViewKey);
    };
    tabs.appendChild(tab);

    const download = document.createElement("button");
    download.type = "button";
    download.className = "btn btn-sm";
    download.textContent = `Download Paper ${index + 1} PDF`;
    download.classList.toggle("hidden", !canExport);
    download.onclick = () => downloadFileFromPost(
      "/api/export/test",
      { ...getTestPayload(), paper_index: index, format: "pdf" },
      `Class_XI_CS_Paper_${String(index + 1).padStart(2, "0")}.pdf`,
      "test-download-bar",
    );
    downloads.appendChild(download);
  });

  const active = papers[state.activeTestPaperIndex];
  if (!active) return;
  document.getElementById("preview-paper").innerHTML = stripLegacyModelBanner(active.paper_html || "");
  document.getElementById("preview-key").innerHTML = canViewKey
    ? (active.key_html || "<p class=\"muted\">No answer key is available for this paper.</p>")
    : "";
  const selectedView = document.querySelector(".tab-btn[data-testtab].active")?.dataset.testtab || "paper";
  document.getElementById("preview-paper").classList.toggle("hidden", selectedView !== "paper");
  document.getElementById("preview-key").classList.toggle("hidden", selectedView !== "key" || !canViewKey);
  document.getElementById("tab-test-paper").textContent = `Paper ${state.activeTestPaperIndex + 1} (${active.total_marks || 75} Marks)`;
}

function renderSourcesModal() {
  const list = document.getElementById("sources-list");
  list.innerHTML = "";
  (state.sourcesConfig.sources || []).forEach((src, idx) => {
    const row = document.createElement("div");
    row.className = "card";
    row.innerHTML = `
      <label class="toggle-chip toggle-switch-chip">
        <input type="checkbox" ${src.enabled ? "checked" : ""} />
        <span class="switch-slider" aria-hidden="true"></span>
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
  const sources = Array.from(document.querySelectorAll(".test-source-chk:checked")).map((el) => el.value);
  return {
    institute: document.getElementById("test-institute").value,
    title: document.getElementById("test-title").value,
    teacher_name: document.getElementById("test-teacher").value,
    paper_count: Number(document.getElementById("test-paper-count").value || 1),
    topics,
    chapter_numbers,
    sources: sources.length ? sources : ["exercise", "practice", "model_paper"],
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
      if (st.last_error) showToast(st.last_error, "error");
      await bootstrap();
    }
  }, 1000);
}
