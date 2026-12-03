(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const st = { lang: localStorage.getItem("mura_lang") || "ru", mode: "answer", history: [], busy: false, meta: null, places: [], game: null };
  const t = (k, vars) => { let s = (I18N[k] || {})[st.lang] ?? k; for (const [a, b] of Object.entries(vars || {})) s = s.replace(`{${a}}`, b); return s; };

  // ---------------- язык и навигация ----------------
  function applyLang() {
    document.documentElement.lang = st.lang;
    document.title = t("page_title");
    $("#send").setAttribute("aria-label", t("send_lbl")); $("#send").title = t("send_lbl");
    $$("[data-i]").forEach((el) => { const v = t(el.dataset.i); if (el.hasAttribute("data-html")) el.innerHTML = v; else el.textContent = v; });
    $$(".langs button").forEach((b) => b.classList.toggle("on", b.dataset.lang === st.lang));
    setMode(st.mode);
    renderStats(); renderColls(); loadDyk(); renderAbout(); renderEras(); loadDisputes(); renderLibrary();
    if (map) { eraKey = undefined; loadPlaces().then(() => { const p = chosen && st.places.find((x) => x.id === chosen); if (p) showPlace(p); }); loadRoutes(); if (window.MuraGeo) MuraGeo.lang(st.lang); }
    if (st.game) loadGame(true);
    if (st.quest) loadQuest(true);
  }
  $$(".langs button").forEach((b) => b.onclick = () => { st.lang = b.dataset.lang; localStorage.setItem("mura_lang", st.lang); applyLang(); relangTurns(); });

  // ---------------- ответы при смене языка ----------------
  // Тот же вопрос на другом языке: вопросы коллекций выровнены по позициям, пресеты проверки — по ключу.
  const normQ = (s) => String(s || "").toLowerCase().replace(/ё/g, "е").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
  function sameQuestion(q, mode, lang) {
    const n = normQ(q);
    if (mode === "factcheck") {
      for (const k of ["example_check", "example_exam", "example_post"]) {
        const v = I18N[k] || {};
        if (Object.values(v).some((x) => normQ(x) === n)) return v[lang] || null;
      }
      return null;
    }
    for (const c of (st.meta && st.meta.collections) || []) {
      for (const qs of Object.values(c.questions)) {
        const i = qs.findIndex((x) => normQ(x) === n);
        if (i >= 0) return (c.questions[lang] || [])[i] || null;
      }
    }
    return null;
  }
  // Ответы не на языке сайта: готовый вопрос (демо) — сразу заменяем ответом на новом языке (из кэша);
  // свой вопрос — полоска «Этот ответ на английском · Ответить на русском» (новый запрос — только по нажатию).
  async function relangTurns() {
    for (const turn of $$("#thread .turn")) await relangTurn(turn);
  }
  async function relangTurn(turn, barOnly = false) {
    const old = $(".relang", turn); if (old) old.outerHTML = "";
    const { q, mode, lang } = turn.dataset;
    if (!q || !lang || lang === st.lang || !turn.isConnected) return;
    const same = sameQuestion(q, mode, st.lang);
    if (same && !st.busy && !barOnly) { await ask(same, { replace: turn, mode }); return; }
    // «Ответить на казахском» — тот же вопрос, но ответ строго на языке сайта (force_lang), а не на языке вопроса
    const bar = document.createElement("div"); bar.className = "relang";
    bar.innerHTML = `<span>${esc(t("relang_from_" + lang))}</span> <button class="btn ghost" type="button">${esc(t("relang_btn"))}</button>`;
    $("button", bar).onclick = () => ask(q, { replace: turn, mode, force: true });
    $(".qbubble", turn).after(bar);
  }

  function route() {
    const v = (location.hash || "#ask").slice(1);
    ["ask", "explore", "about"].forEach((x) => $("#view-" + x).classList.toggle("hidden", x !== v));
    const shown = $("#view-" + v); if (shown) { shown.classList.remove("view-in"); void shown.offsetWidth; shown.classList.add("view-in"); }  // мягкое появление раздела
    $$("nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === v));
    if (v === "explore") initExplore();
    window.scrollTo({ top: 0 });
  }
  window.addEventListener("hashchange", route);
  // логотип «Mura AI» — назад к стартовому экрану, как при первом входе: диалог очищается
  function goHome() {
    $("#thread").innerHTML = ""; st.history = [];
    $("#landing").classList.remove("hidden"); $("#landing2").classList.remove("hidden");
    $("#composer").classList.remove("docked");
    qEl.value = ""; grow();
    if (location.hash && location.hash !== "#ask") location.hash = "#ask"; else route();
  }
  $(".logo").addEventListener("click", (e) => { e.preventDefault(); goHome(); });

  // ---------------- главный экран ----------------
  async function loadMeta() {
    st.meta = await (await fetch(`/api/meta?lang=${st.lang}`)).json();
    renderStats(); renderColls();
  }
  function renderStats() {
    const m = st.meta; if (!m) return;
    $("#stats").innerHTML = [[m.stats.sources, "stat_sources"], [m.stats.unesco, "stat_unesco"], [m.stats.places, "stat_places"], [3, "stat_langs"]]
      .map(([n, k]) => `<a href="${k === "stat_places" ? "#explore" : k === "stat_langs" ? "#ask" : "#about"}" class="stat-link" data-k="${k}" title="${esc(t("tip_" + k))}"><b>${n}</b> ${t(k)}</a>`).join("");
    // у каждой цифры — своё: все источники, только ЮНЕСКО, карта памятников, переключатель языков
    $$("#stats .stat-link").forEach((a) => a.onclick = (e) => {
      const k = a.dataset.k;
      if (k === "stat_langs") {
        e.preventDefault(); const l = $(".langs"); l.classList.add("pulse"); setTimeout(() => l.classList.remove("pulse"), 1600); return;
      }
      if (k === "stat_places") { st.allEras = true; setTimeout(() => { if (map) { $("#year").value = 2000; drawPlaces(); } }, 300); return; }
      setTimeout(() => {
        const tier = $("#libTier"), q = $("#libQ");
        if (tier && q) { q.value = ""; tier.value = k === "stat_unesco" ? "1" : ""; tier.dispatchEvent(new Event("change")); }
        $("#libTitle")?.scrollIntoView({ behavior: "smooth" });
      }, 80);
    });
  }
  // библиотека источников: всё, по чему отвечает Mura, с фильтром по названию и уровню
  let libData = null;
  async function renderLibrary() {
    const box = $("#library"); if (!box) return;
    libData = await (await fetch(`/api/sources?lang=${st.lang}`)).json();
    const draw = () => {
      // поиск без учёта регистра и лишних пробелов, по названиям на всех языках и автору; все слова запроса должны найтись
      const words = ($("#libQ")?.value || "").toLowerCase().replace(/ё/g, "е").split(/\s+/).filter(Boolean), tier = $("#libTier")?.value || "";
      const hay = (s) => `${s.title} ${s.names || ""} ${s.author}`.toLowerCase().replace(/ё/g, "е");
      const rows = libData.filter((s) => (!tier || String(s.tier) === tier) && words.every((w) => hay(s).includes(w)));
      $("#libList").innerHTML = rows.map((s) => `<div class="lib-row"><span class="tag t${s.tier}">${esc(t("t" + s.tier))}</span>
        <div class="lib-main"><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a><small>${esc(s.author)} · ${esc(s.license)}</small></div>
        <span class="lib-meta">${s.langs.map((l) => l.toUpperCase()).join(" · ")} · ${s.fragments}</span>
        ${s.has_place ? `<button class="to-map" data-id="${esc(s.id)}" title="${esc(t("on_map"))}">📍</button>` : ""}</div>`).join("")
        + `<p class="hint">${esc(t("lib_count", { n: rows.length, all: libData.length }))}</p>`;
      $$("#libList .to-map").forEach((b) => b.onclick = () => goToPlace(b.dataset.id));
    };
    box.innerHTML = `<div class="lib-filters"><input id="libQ" placeholder="${esc(t("lib_search"))}">
      <select id="libTier"><option value="">${esc(t("lib_all"))}</option>${[1, 2, 3].map((k) => `<option value="${k}">${esc(t("t" + k))}</option>`).join("")}</select></div>
      <div id="libList"></div>`;
    $("#libQ").oninput = draw; $("#libTier").onchange = draw; draw();
  }
  const ICONS = { "building-mosque": "🕌", route: "🐫", book: "📜", tent: "⛺", bow: "🏹" };
  function renderColls() {
    const m = st.meta; if (!m) return;
    $("#colls").innerHTML = m.collections.map((c) => `
      <div class="coll"><div class="ic">${ICONS[c.icon] || "◈"}</div>
        <h3>${esc(c.title[st.lang])}</h3><small>${esc(c.subtitle[st.lang])}</small>
        ${c.questions[st.lang].map((q) => `<button class="q" data-q="${esc(q)}">${esc(q)} →</button>`).join("")}
      </div>`).join("");
    $$("#colls .q").forEach((b) => b.onclick = () => { setMode("answer"); ask(b.dataset.q); });
  }
  // ---------------- спорные точки: где источники расходятся ----------------
  function disputeBlock(d, open) {
    const vs = d.versions.map((v) => {
      const e = v.evidence;
      const q = e ? (e.quotes[0] || "") : "";
      const orig = `${esc(q)}${q.length >= 180 ? "…" : ""}`;
      // фрагмент на другом языке — показываем перевод (издательский или Mura AI), оригинал по кнопке
      const quote = e && e.parallel && e.lang !== st.lang
        ? `<blockquote class="mt">${esc(e.parallel.text)}</blockquote>
           <blockquote class="dv-orig hidden">${orig}</blockquote>
           <button class="dv-tg" type="button" data-l="${esc(e.lang.toUpperCase())}">${esc(t("show_orig"))} (${esc(e.lang.toUpperCase())})</button>`
        : `<blockquote>${orig}</blockquote>`;
      return `<div class="dv"><div class="dv-label">${esc(v.label)}</div>
        ${e ? `${quote}
        <div class="dv-src"><span class="tag tlang">${esc(e.lang.toUpperCase())}</span> ${esc(e.title)} · <a href="${esc(e.url)}" target="_blank" rel="noopener">${esc(t("open_src"))}</a></div>` : ""}</div>`;
    }).join("");
    return `<details class="dispute k-${esc(d.kind)}"${open ? " open" : ""}><summary><span class="dz-tag">${esc(t(d.kind === "namesake" ? "dz_namesake" : "dz_date"))}</span> ${esc(d.title)}</summary>
      <p class="dz-note">${esc(d.note)}</p><div class="dz-scroll"><button class="dz-nav prev" type="button" aria-label="‹" disabled>‹</button><div class="dz-versions">${vs}</div><button class="dz-nav next" type="button" aria-label="›">›</button></div>
      <button class="btn ghost dz-ask" data-q="${esc(d.title)}">💬 ${esc(t("dig_deeper"))}</button></details>`;
  }
  // «Показать оригинал / перевод» в спорных точках (и в ленте, и в ответе) — одним делегированным обработчиком
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest(".dv-tg"); if (!b) return;
    const dv = b.closest(".dv"), tr = $("blockquote.mt", dv), or = $(".dv-orig", dv);
    const showOrig = or.classList.contains("hidden"); or.classList.toggle("hidden", !showOrig); tr.classList.toggle("hidden", showOrig);
    b.textContent = showOrig ? t("show_tr") : `${t("show_orig")} (${b.dataset.l})`;
  });
  // версии спора листаются вбок стрелками (или свайпом), а не уходят вниз
  const dzNavSync = (row) => {
    const w = row.closest(".dz-scroll"); if (!w || !row.clientWidth) return; // ещё не показан — размеров нет
    const max = row.scrollWidth - row.clientWidth;
    w.classList.toggle("dz-fit", max <= 4);
    $(".dz-nav.prev", w).disabled = row.scrollLeft <= 4;
    $(".dz-nav.next", w).disabled = row.scrollLeft >= max - 4;
  };
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest(".dz-nav"); if (!b) return;
    const row = $(".dz-versions", b.closest(".dz-scroll")), card = $(".dv", row);
    const step = card ? card.getBoundingClientRect().width + 10 : row.clientWidth;
    row.scrollBy({ left: b.classList.contains("prev") ? -step : step, behavior: "smooth" });
  });
  document.addEventListener("scroll", (ev) => { if (ev.target.classList && ev.target.classList.contains("dz-versions")) dzNavSync(ev.target); }, true);
  // стрелки пересчитываются, когда блок раскрыли, показали или изменилась ширина окна
  const dzRO = new ResizeObserver((es) => es.forEach((e) => dzNavSync(e.target)));
  new MutationObserver(() => $$(".dz-versions:not([data-ro])").forEach((r) => { r.dataset.ro = "1"; dzRO.observe(r); }))
    .observe(document.body, { childList: true, subtree: true });
  let dzShown = null;
  async function loadDisputes(next) {
    const box = $("#disputes"); if (!box) return;
    try {
      // смена языка — те же споры; «Показать другие» и новый заход — сначала невиденные
      const q = !next && dzShown ? `ids=${dzShown.join(",")}` : `exclude=${getSeen("disputes").join(",")}&n=5`;
      const items = await (await fetch(`/api/disputes?lang=${st.lang}&${q}`)).json();
      box.style.opacity = "";
      dzShown = items.map((d) => d.id);
      markSeen("disputes", dzShown);
      box.innerHTML = items.map((d) => disputeBlock(d, false)).join("") +
        `<button class="btn ghost dz-more" id="dzMore">⟳ ${esc(t("dz_more"))}</button>`;
      $$(".dz-ask", box).forEach((b) => b.onclick = () => askAbout(b.dataset.q));
      $("#dzMore").onclick = (e) => { e.currentTarget.disabled = true; e.currentTarget.textContent = "⟳ …"; box.style.opacity = ".55"; loadDisputes(true); };
    } catch { box.innerHTML = ""; }
  }

  async function loadDyk() {
    try {
      const d = await (await fetch(`/api/didyouknow?lang=${st.lang}`)).json();
      $("#dyk").innerHTML = `<div class="ic">💡</div><div><b>${t("dyk")}</b><div class="txt">${esc(d.text)}</div>
        <div class="src">${esc(d.explain)}</div></div><button title="${esc(t("dyk_next"))}" aria-label="${esc(t("dyk_next"))}">↻</button>`;
      $("#dyk button").onclick = loadDyk;
    } catch { $("#dyk").classList.add("hidden"); return; }
    $("#dyk").classList.remove("hidden");
  }

  // ---------------- поле ввода ----------------
  const qEl = $("#q");
  function setMode(m) {
    st.mode = m;
    $$(".modes button").forEach((b) => b.classList.toggle("on", b.dataset.mode === m));
    qEl.placeholder = t(m === "answer" ? "ph_answer" : "ph_check");
    $("#hint").innerHTML = esc(t(m === "answer" ? "hint_answer" : "hint_check")) +
      (m === "factcheck" ? `<div class="presets">${esc(t("presets"))}: ${[["example_check", "pr_chatgpt"], ["example_exam", "pr_exam"], ["example_post", "pr_post"]]
        .map(([txt, lbl]) => `<button class="preset" data-t="${txt}">${esc(t(lbl))}</button>`).join("")}</div>` : "");
    $$("#hint .preset").forEach((b) => b.onclick = () => { qEl.value = t(b.dataset.t); grow(); qEl.focus(); });
    $("#composer").onmousedown = (e) => { if (!e.target.closest("button, textarea, a")) { e.preventDefault(); qEl.focus(); } };
  }
  $$(".modes button").forEach((b) => b.onclick = () => setMode(b.dataset.mode));
  const grow = () => { qEl.style.height = "auto"; qEl.style.height = Math.min(qEl.scrollHeight, 180) + "px"; };
  qEl.addEventListener("input", grow);
  qEl.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(qEl.value); } });
  $("#send").onclick = () => ask(qEl.value);

  // ---------------- вопрос → потоковый ответ ----------------
  async function ask(q, opts = {}) {
    q = (q || "").trim(); if (!q || st.busy) return;
    if (!st.ready) { st.queued = q; $("#warming").classList.remove("hidden"); return; }
    st.busy = true; $("#send").disabled = true; qEl.value = ""; grow();
    $("#landing").classList.add("hidden"); $("#landing2").classList.add("hidden");
    $("#composer").classList.add("docked");
    const mode = opts.mode || st.mode;
    const turn = document.createElement("div"); turn.className = "turn";
    const modeTag = mode === "factcheck" ? `<small>${esc(t("mode_check").replace(/^\S+\s/, ""))}</small>` : "";
    turn.innerHTML = `<div class="qbubble">${modeTag}${esc(q)}</div>
      <div class="grid2"><div class="left"><div class="thinking"><span class="dots"><span></span><span></span><span></span></span><span class="status">${esc(t("searching"))}</span></div><div class="answer"></div></div><div class="right"></div></div>`;
    turn.dataset.q = q; turn.dataset.mode = mode;
    // ответ на другом языке встаёт на место старого, страница не прыгает
    if (opts.replace && opts.replace.isConnected) opts.replace.replaceWith(turn);
    else { $("#thread").appendChild(turn); turn.scrollIntoView({ behavior: "smooth", block: "start" }); }
    let text = "";
    const follow = opts.replace ? { step() {}, stop() {} } : followText(turn);
    try {
      const res = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ q, lang: st.lang, mode, force_lang: !!opts.force, history: mode === "answer" ? st.history.slice(-4) : [] }) });
      const reader = res.body.getReader(); const dec = new TextDecoder(); let buf = "";
      for (;;) {
        const { done, value } = await reader.read(); if (done) break;
        buf += dec.decode(value, { stream: true });
        let i; while ((i = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, i); buf = buf.slice(i + 1); if (!line.trim()) continue;
          const ev = JSON.parse(line);
          if (ev.type === "sources") $(".status", turn).textContent = t("writing", { n: ev.count });
          else if (ev.type === "delta") { $(".thinking", turn)?.remove(); text += ev.text; const a = $(".answer", turn); a.classList.add("typing"); a.innerHTML = decorate(esc(text)); follow.step(a); }
          else if (ev.type === "final") { turn.dataset.lang = ev.answer.lang || st.lang; renderAnswer(turn, ev.answer, mode); }
        }
      }
      if (mode === "answer" && turn.isConnected && !opts.replace) st.history.push({ role: "user", content: q }, { role: "assistant", content: text });
    } catch (e) {
      $(".left", turn).innerHTML = `<div class="note">${esc(t("err"))}</div>`;
    }
    follow.stop();
    // без автофокуса: поле остаётся узкой полоской и не закрывает ответ; клик по полоске — снова ввод
    st.busy = false; $("#send").disabled = false;
    // ответ пришёл не на языке сайта (вопрос на другом языке или язык сменили, пока он печатался) — сразу предлагаем перевод
    if (turn.dataset.lang && turn.dataset.lang !== st.lang) relangTurn(turn, true);
  }

  // страница идёт за печатающимся текстом: последняя строка ответа держится над полем ввода.
  // Если человек сам прокрутил вверх (колесо, тачпад, клавиши) — больше не тянем, чтобы не мешать читать.
  function followText(turn) {
    let on = true;
    const off = (e) => {
      if (e.type === "wheel" && e.deltaY > 0) return;  // прокрутка вниз — по пути с текстом
      if (e.type === "keydown" && !["ArrowUp", "PageUp", "Home"].includes(e.key)) return;
      on = false;
    };
    const evs = ["wheel", "touchmove", "keydown"];
    evs.forEach((n) => addEventListener(n, off, { passive: true }));
    return {
      step(el) {
        if (!on) return;
        const comp = $("#composer");
        const limit = (comp && comp.classList.contains("docked") ? comp.getBoundingClientRect().top : innerHeight) - 16;
        const over = el.getBoundingClientRect().bottom - limit;
        if (over > 0) window.scrollBy(0, over);
      },
      stop() { evs.forEach((n) => removeEventListener(n, off)); },
    };
  }

  // ---------------- экспорт доказательства ----------------
  const plain = (s) => s.replace(/\[(SUPPORTED|CONTRADICTED|LEGEND|NOT_FOUND|SUMMARY)\]/g, (_, k) => t("v_" + k)).replace(/\*\*/g, "");
  function answerText(q, a) {
    // текст ответа со сносками [n] и списком источников — для конспекта или реферата
    const body = a.segments.map((s) => plain(s.text) + s.cites.map((n) => `[${n}]`).join("")).join("").trim();
    const refs = a.evidence.map((c) => `[${c.n}] ${c.author} — ${c.title}. ${c.url}`).join("\n");
    return `${q}\n\n${body}\n\n${t("evidence")}:\n${refs}\n\nMura AI — ${location.origin}`;
  }
  function wrapLines(ctx, text, maxW, maxLines) {
    const words = text.split(/\s+/); const lines = []; let cur = "";
    for (const w of words) {
      const test = cur ? cur + " " + w : w;
      if (ctx.measureText(test).width > maxW && cur) { lines.push(cur); cur = w; if (lines.length === maxLines) break; } else cur = test;
    }
    if (lines.length < maxLines && cur) lines.push(cur);
    if (lines.length === maxLines && words.join(" ").length > lines.join(" ").length) lines[maxLines - 1] = lines[maxLines - 1].replace(/\s*\S*$/, "") + " …";
    return lines;
  }
  function cardImage(q, a, mode) {
    const W = 1080, P = 64, cv = document.createElement("canvas"); cv.width = W; cv.height = 1350;
    const x = cv.getContext("2d");
    x.fillStyle = "#F7F3EC"; x.fillRect(0, 0, W, cv.height);
    x.fillStyle = "#16302F"; x.fillRect(0, 0, W, 120);
    x.fillStyle = "#C9973B"; x.font = "bold 44px Georgia, serif"; x.fillText("◈ Mura AI", P, 78);
    x.fillStyle = "#E2F1EE"; x.font = "26px sans-serif"; x.textAlign = "right"; x.fillText(t("share_tagline"), W - P, 76); x.textAlign = "left";
    let y = 168;
    // сегменты ответа уже содержат свои пробелы: склеиваем без лишних и убираем пробел перед знаками препинания
    const all = a.segments.map((s) => s.text).join("");
    const tidy = (s) => s.replace(/\s+/g, " ").replace(/\s+([.,!?;:»)])/g, "$1").replace(/([«(])\s+/g, "$1").trim();
    if (mode === "factcheck") {
      // проверка текста: индекс достоверности — плашкой в самом верху карточки
      const n = (tag) => all.split(`[${tag}]`).length - 1;
      const c = { ok: n("SUPPORTED"), bad: n("CONTRADICTED"), leg: n("LEGEND"), nf: n("NOT_FOUND") }, tot = c.ok + c.bad + c.leg + c.nf;
      if (tot) {
        const pct = Math.round(100 * c.ok / tot);
        x.fillStyle = pct >= 70 ? "#E2F1EE" : pct >= 40 ? "#FBF1DC" : "#F9DFDA"; x.fillRect(P, y - 4, W - 2 * P, 132);
        x.fillStyle = pct >= 70 ? "#1F7A73" : pct >= 40 ? "#8A6A1F" : "#A8321F";
        x.font = "bold 46px sans-serif"; x.fillText(`${t("trust_title")}: ${pct}%`, P + 24, y + 52);
        x.fillStyle = "#4B6261"; x.font = "28px sans-serif"; x.fillText(t("trust_detail", c), P + 24, y + 100);
        // полоса: подтверждено / опровергнуто / предание / нет в источниках
        let bx = P + 24; const bw = W - 2 * P - 48;
        [["#2e8b57", c.ok], ["#c0392b", c.bad], ["#e08a1e", c.leg], ["#9aa0a6", c.nf]].forEach(([col, v]) => {
          if (!v) return; x.fillStyle = col; const w = bw * v / tot; x.fillRect(bx, y + 114, w, 8); bx += w;
        });
        y += 164;
      }
    }
    x.fillStyle = "#4B6261"; x.font = "italic 32px Georgia, serif";
    wrapLines(x, tidy(q), W - 2 * P, mode === "factcheck" ? 2 : 3).forEach((l) => { x.fillText(l, P, y + 22); y += 44; });
    y += 40;
    x.fillStyle = "#16302F"; x.font = "34px Georgia, serif";
    wrapLines(x, tidy(plain(all)), W - 2 * P, mode === "factcheck" ? 7 : 9).forEach((l) => { x.fillText(l, P, y); y += 48; });
    y += 16;
    if (a.verify && a.verify.facts) {
      x.fillStyle = a.verify.bad ? "#A8321F" : "#1F7A73"; x.font = "bold 28px sans-serif";
      x.fillText((a.verify.bad ? "⚠ " : "✓ ") + t(a.verify.bad ? "verify_bad" : "verify_ok", { n: a.verify.bad }), P, y); y += 50;
    }
    const ev = a.evidence[0];
    if (ev) {
      const boxTop = y; x.fillStyle = "#FCF7EA"; x.fillRect(P, boxTop, W - 2 * P, 330);
      x.fillStyle = "#C9973B"; x.fillRect(P, boxTop, 8, 330);
      x.fillStyle = "#8A6A1F"; x.font = "bold 24px sans-serif"; x.fillText(`${t("t" + ev.tier).toUpperCase()} · ${t("evidence").toUpperCase()}`, P + 32, boxTop + 46);
      x.fillStyle = "#16302F"; x.font = "italic 30px Georgia, serif"; let yy = boxTop + 96;
      // цитата на языке ответа: перевод издателя или Mura AI, если источник на другом языке; оригинал — по ссылке
      const lang = a.lang || st.lang, tr = ev.lang !== lang && ev.parallel && ev.parallel.lang === lang ? ev.parallel.text : null;
      wrapLines(x, "«" + (tr || ev.quotes[0] || ev.text).trim() + "»", W - 2 * P - 64, 4).forEach((l) => { x.fillText(l, P + 32, yy); yy += 42; });
      x.fillStyle = "#4B6261"; x.font = "24px sans-serif";
      const note = tr ? ` · ${t(ev.parallel.mt ? "card_tr_mt" : "card_tr_pub", { l: ev.lang.toUpperCase() })}` : "";
      wrapLines(x, `${ev.author} — ${ev.title}${note}`, W - 2 * P - 64, 2).forEach((l) => { x.fillText(l, P + 32, yy + 12); yy += 32; });
      y = boxTop + 360;
    }
    x.fillStyle = "#8A9897"; x.font = "22px sans-serif";
    x.fillText(`${t("share_footer")} · ${new Date().toLocaleDateString(st.lang === "en" ? "en-GB" : st.lang === "kk" ? "kk-KZ" : "ru-RU")}`, P, cv.height - 50);
    return cv;
  }
  const inLang = (lg, fn) => { const ui = st.lang; st.lang = lg || ui; try { return fn(); } finally { st.lang = ui; } };
  function shareTools(el, q, a, mode) {
    if (!a.segments.length) return;
    const row = document.createElement("div"); row.className = "share-row";
    row.innerHTML = `<button class="btn ghost" data-act="png">⬇ ${esc(t("share_png"))}</button><button class="btn ghost" data-act="copy">📋 ${esc(t("share_copy"))}</button>`;
    $("[data-act=png]", row).onclick = () => {
      const link = document.createElement("a");
      link.download = "mura-ai-" + Date.now() + ".png"; link.href = inLang(a.lang, () => cardImage(q, a, mode)).toDataURL("image/png"); link.click();
    };
    $("[data-act=copy]", row).onclick = async (e) => {
      const btn = e.currentTarget;
      try { await navigator.clipboard.writeText(inLang(a.lang, () => answerText(q, a))); btn.textContent = "✓ " + inLang(a.lang, () => t("share_copied")); }
      catch { btn.textContent = "✗"; }
      setTimeout(() => { btn.textContent = "📋 " + inLang(a.lang, () => t("share_copy")); }, 1800);
    };
    el.appendChild(row);
  }

  const decorate = (html) => html.replace(/\[(SUPPORTED|CONTRADICTED|LEGEND|NOT_FOUND|SUMMARY)\]/g, (_, k) => `<span class="verdict v-${k}">${esc(t("v_" + k))}</span>`);

  // весь блок ответа (вердикты, индекс достоверности, расхождения, подписи карточек) — на языке ответа,
  // а не интерфейса: спросили по-русски на казахском сайте — и ответ, и подписи к нему по-русски
  function renderAnswer(turn, a, mode) {
    const ui = st.lang;
    // язык ответа помечаем всегда: после смены языка сайта подсказки терминов в нём остаются на языке ответа
    if (a.lang) turn.setAttribute("lang", a.lang);
    if (a.lang && a.lang !== ui) st.lang = a.lang;
    try { renderAnswerIn(turn, a, mode); } finally { st.lang = ui; }
  }
  function renderAnswerIn(turn, a, mode) {
    const left = $(".left", turn), right = $(".right", turn);
    $(".thinking", turn)?.remove();
    const ans = $(".answer", turn); ans.classList.remove("typing");
    if (a.no_answer || (!a.segments.length && !a.related.length)) {
      ans.innerHTML = ""; left.insertAdjacentHTML("beforeend", `<div class="note">${esc(t("no_answer"))}</div>`);
      $("#landing2").classList.remove("hidden"); return;
    }
    if (!a.segments.length) {
      ans.innerHTML = "";
      left.insertAdjacentHTML("beforeend", `<div class="note">${esc(t(a.error && a.error.startsWith("limit") ? a.error : a.error === "connection" ? "err_net" : ["billing", "auth"].includes(a.error) ? "err_unavailable" : a.error ? "err" : "offline"))}</div>`);
      right.innerHTML = `<div class="evh">${esc(t("related"))}</div>` + a.related.map((c) => card(c)).join("");
      bindCards(right); return;
    }
    ans.innerHTML = a.segments.map((s) => {
      const cites = s.cites.map((n) => `<button class="cite" data-n="${n}">${n}</button>`).join("");
      const tip = s.unmatched.length ? ` title="${esc(t("verify_seg"))}: ${esc(s.unmatched.join(", "))}"` : "";
      return `<span class="seg${s.ok ? "" : " bad"}" data-c=",${s.cites.join(",")},"${tip}>${decorate(esc(s.text))}</span>${cites}`;
    }).join("");
    if (a.disputes && a.disputes.length) left.insertAdjacentHTML("beforeend", a.disputes.map((d) => disputeBlock(d, true)).join(""));
    if (mode === "factcheck") {
      // индекс достоверности: доля подтверждённых утверждений среди проверенных
      const all = a.segments.map((s) => s.text).join(" ");
      const n = (tag) => (all.match(new RegExp(`\\[${tag}\\]`, "g")) || []).length;
      const c = { ok: n("SUPPORTED"), bad: n("CONTRADICTED"), leg: n("LEGEND"), nf: n("NOT_FOUND") };
      const total = c.ok + c.bad + c.leg + c.nf;
      if (total) {
        const pct = Math.round((100 * c.ok) / total);
        left.insertAdjacentHTML("afterbegin", `<div class="trust"><div class="trust-top"><b>${esc(t("trust_title"))}: ${pct}%</b>
          <span>${esc(t("trust_detail", { ok: c.ok, bad: c.bad, leg: c.leg, nf: c.nf }))}</span></div>
          <div class="trust-bar">${[["ok", c.ok], ["bad", c.bad], ["leg", c.leg], ["nf", c.nf]].filter(([, v]) => v)
            .map(([k, v]) => `<i class="tb-${k}" style="flex:${v}"></i>`).join("")}</div>
          <small class="trust-how">${esc(t("trust_formula"))}</small></div>`);
      }
    }
    if (a.verify && a.verify.facts) {
      left.insertAdjacentHTML("beforeend", a.verify.bad
        ? `<div class="check warn">⚠ ${esc(t("verify_bad", { n: a.verify.bad }))}</div>`
        : `<div class="check ok">✓ ${esc(t("verify_ok"))}</div>`);
    }
    addListen(left, a.segments.map((x) => x.text).join(" "), a.lang || st.lang);
    shareTools(left, $(".qbubble", turn).lastChild.textContent, a, mode);
    if (mode === "answer" && a.more && a.more.length) {
      left.insertAdjacentHTML("beforeend", `<div class="more"><div class="evh">${esc(t("learn_more"))}</div>${a.more.map((m) =>
        `<button class="chip" data-t="${esc(m.title)}">${m.tier === 1 ? "🏛 " : "📜 "}${esc(m.title)} →</button>`).join("")}</div>`);
      $$(".more .chip", left).forEach((b) => b.onclick = () => ask(t("tell_about", { t: b.dataset.t })));
    }
    if (a.cached) left.insertAdjacentHTML("beforeend", `<div class="hint" style="margin-top:8px">${esc(t("cached"))}</div>`);
    if (a.truncated) left.insertAdjacentHTML("beforeend", `<div class="note">${esc(t("truncated"))}</div>`);
    right.innerHTML = videoBlock(a.video) + `<div class="evh">${esc(t("evidence"))}</div>` + a.evidence.map((c) => card(c)).join("");
    bindCards(right);
    markTerms(ans); $$(".ev > blockquote", right).forEach(markTerms);
    $$(".cite", ans).forEach((b) => b.onclick = () => {
      const el = $(`.ev[data-n="${b.dataset.n}"]`, right); if (!el) return;
      el.scrollIntoView({ behavior: "smooth", block: "center" }); el.classList.add("flash", "open"); setTimeout(() => el.classList.remove("flash"), 1600);
    });
    // доказательный след в обратную сторону: клик по карточке подсвечивает утверждения ответа, которые на неё ссылаются
    $$(".ev[data-n]", right).forEach((card) => card.addEventListener("click", (e) => {
      if (e.target.closest("a, button") || !card.dataset.n) return;
      const segs = $$(`.seg[data-c*=",${card.dataset.n},"]`, ans);
      segs.forEach((sg) => sg.classList.add("trail"));
      if (segs[0] && segs[0].getBoundingClientRect().top < 80) segs[0].scrollIntoView({ behavior: "smooth", block: "center" });
      setTimeout(() => segs.forEach((sg) => sg.classList.remove("trail")), 2200);
    }));
  }

  // ---------------- озвучка (аудиогид) ----------------
  const LOCALES = { kk: ["kk-KZ", "kk"], ru: ["ru-RU", "ru"], en: ["en-US", "en-GB", "en"] };
  function voiceFor(lang) {
    if (!("speechSynthesis" in window)) return null;
    const vs = speechSynthesis.getVoices();
    return vs.find((v) => LOCALES[lang].some((l) => v.lang.toLowerCase().startsWith(l.toLowerCase()))) || null;
  }
  if ("speechSynthesis" in window) speechSynthesis.onvoiceschanged = () => {};
  function addListen(el, text, lang) {
    const v = voiceFor(lang);  // голос — по языку ответа, а не интерфейса
    if (!v || !text.trim()) return;  // нет голоса для языка — не читаем чужим голосом
    const clean = text.replace(/\[(SUPPORTED|CONTRADICTED|LEGEND|NOT_FOUND|SUMMARY)\]/g, "");
    const b = document.createElement("button");
    b.className = "btn ghost listen"; b.textContent = "🔊 " + t("listen");
    b.onclick = () => {
      if (speechSynthesis.speaking) { speechSynthesis.cancel(); b.textContent = "🔊 " + t("listen"); return; }
      const u = new SpeechSynthesisUtterance(clean); u.voice = v; u.lang = v.lang; u.rate = 0.97;
      u.onend = () => { b.textContent = "🔊 " + t("listen"); };
      speechSynthesis.speak(u); b.textContent = "⏹ " + t("stop");
    };
    el.appendChild(b);
  }

  function highlight(text, quotes) {
    let html = esc(text);
    [...quotes].sort((a, b) => b.length - a.length).forEach((q) => { const e = esc(q.trim()); if (e.length >= 8 && html.includes(e)) html = html.replace(e, `<mark>${e}</mark>`); });
    return html;
  }
  function card(c) {
    const quote = c.quotes && c.quotes.length ? c.quotes[0] : c.text.slice(0, 220) + (c.text.length > 220 ? "…" : "");
    return `<div class="ev" data-n="${c.n ?? ""}">
      <div class="top">${c.n ? `<span class="num">${c.n}</span>` : ""}<span class="tag t${c.tier}">${esc(t("t" + c.tier))}</span>
        <span class="tag ${c.type === "legend" ? "tl" : "tf"}">${esc(t(c.type))}</span><span class="tag tlang">${esc(c.lang.toUpperCase())}</span></div>
      <div class="title">${esc(c.title)}</div><div class="author">${esc(c.author)}</div>
      <blockquote>${esc(quote)}</blockquote>
      ${c.parallel ? `<div class="par"><span class="tag tlang">${esc(c.parallel.lang.toUpperCase())}</span> ${esc(c.parallel.mt ? (I18N.mt_label || {})[c.parallel.lang] || "" : (I18N.parallel || {})[c.parallel.lang] || t("parallel"))}<blockquote${c.parallel.mt ? ' class="mt"' : ""}>${esc(c.parallel.text)}</blockquote></div>` : ""}
      ${c.parallel && c.parallel.full
        ? `<div class="full"><div class="full-tr">${highlight(c.parallel.full, c.parallel.full_hl || [])}</div>
            <div class="full-orig hidden">${highlight(c.text, c.quotes || [])}</div>
            <button class="orig-tg" type="button" data-l="${esc(c.lang.toUpperCase())}">${esc(t("show_orig"))} (${esc(c.lang.toUpperCase())})</button></div>`
        : `<div class="full">${highlight(c.text, c.quotes || [])}</div>`}
      <div class="acts"><button class="tg">${esc(t("open_full"))}</button>${c.lang !== st.lang && !c.parallel
        ? `<a class="gtr" href="https://translate.google.com/?sl=${c.lang}&tl=${st.lang}&op=translate&text=${encodeURIComponent((c.quotes && c.quotes[0]) || c.text.slice(0, 1500))}" target="_blank" rel="noopener" title="${esc(t("gtr_tip"))}">${esc(t("gtr"))} ↗</a>` : ""}<a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(t("open_src"))}</a>${c.has_place ? `<button class="to-map" data-id="${esc(c.source_id)}">📍 ${esc(t("on_map"))}</button>` : ""}</div>
    </div>`;
  }
  const videoBlock = (v) => v && /^[A-Za-z0-9_-]{11}$/.test(v.youtube) ? `<div class="evh">▶ ${esc(t("video"))}</div>
    <div class="video"><iframe src="https://www.youtube-nocookie.com/embed/${v.youtube}?rel=0" title="${esc(t("video"))}" loading="lazy" allowfullscreen></iframe></div>
    <div class="hint" style="margin:4px 0 14px">${esc(v.credit || "UNESCO")} · <a href="${esc(v.page)}" target="_blank" rel="noopener">${esc(t("open_src"))}</a></div>` : "";
  const bindCards = (root) => {
    $$(".ev .tg", root).forEach((b) => b.onclick = () => b.closest(".ev").classList.toggle("open"));
    $$(".ev .orig-tg", root).forEach((b) => b.onclick = () => {
      const f = b.closest(".full"); const tr = $(".full-tr", f), or = $(".full-orig", f);
      const showOrig = or.classList.contains("hidden"); or.classList.toggle("hidden", !showOrig); tr.classList.toggle("hidden", showOrig);
      b.textContent = showOrig ? t("show_tr") : `${t("show_orig")} (${b.dataset.l || ""})`.replace(" ()", "");
    });
    $$(".ev .to-map", root).forEach((b) => b.onclick = () => goToPlace(b.dataset.id));
  };
  // из ответа — на карту: «Все эпохи», приближение к памятнику и его карточка
  // плавный переход к памятнику: страница карты проявляется → прокрутка к карте → общий вид →
  // перелёт к памятнику → пульсирующее кольцо на месте и карточка памятника
  async function goToPlace(id) {
    // сначала даём сработать смене раздела (route прокручивает страницу наверх), и только потом едем к карте —
    // иначе, если карта уже загружена, прокрутка к ней тут же отменялась и страница оставалась вверху
    if (location.hash !== "#explore") {
      await new Promise((r) => { addEventListener("hashchange", () => setTimeout(r, 0), { once: true }); location.hash = "#explore"; });
    }
    for (let k = 0; k < 50 && (!map || !st.places.length); k++) await new Promise((r) => setTimeout(r, 100));
    const p = st.places.find((x) => x.id === id); if (!p || !map) return;
    st.allEras = true; $("#year").value = 2000; drawPlaces();
    map.setView([47.5, 67], 4.4, { animate: false });
    const top = $("#map").getBoundingClientRect().top + scrollY - 90;
    window.scrollTo({ top, behavior: "smooth" });
    await new Promise((r) => setTimeout(r, 650));
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) map.setView([p.lat, p.lon], 7); else map.flyTo([p.lat, p.lon], 7, { duration: 1.6 });
    await new Promise((r) => setTimeout(r, reduce ? 50 : 1650));
    pulseAt([p.lat, p.lon]);
    showPlace(p);
  }
  // золотое кольцо, которое несколько раз расходится от точки и исчезает
  function pulseAt(ll) {
    const m = L.marker(ll, { interactive: false, keyboard: false, zIndexOffset: 1000,
      icon: L.divIcon({ className: "place-pulse", html: "<i></i><i></i><b></b>", iconSize: [60, 60] }) }).addTo(map);
    setTimeout(() => m.remove(), 3200);
  }
  // «Углубиться с Mura AI»: тема карточки — вопросом в чат
  function askAbout(q) { location.hash = "#ask"; setMode("answer"); setTimeout(() => ask(q), 50); }

  // ---------------- исследовать: карта ----------------
  let map = null, layer = null, chosen = null, baseModern = null, baseAncient = null, borderLayer = null, borderYear = null;
  // Только эпохи, где границы Cliopatria (Seshat) согласуются с источниками Mura AI
  // (проверка по Отрару, Туркестану, Таразу, Караганде, Атырау). Для -1500, -500, 600, 1000, 1400 набор
  // противоречит научным источникам (напр., 600 г. — Казахстан пуст, хотя Байпаков: Западнотюркский каганат).
  const BORDER_YEARS = [650, 1150, 1400, 1650];  // Cliopatria (Seshat, CC BY 4.0) — только эпохи, согласные с источниками Mura
  // ---- ареал эпохи: памятники каталога Института археологии с узкой датировкой ----
  let eraData = null, eraLayer = null, eraKey = null;
  function hull(pts) {  // выпуклая оболочка (монотонная цепь), точки [lat, lon]
    const p = pts.map((x) => [x[1], x[0]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    if (p.length < 3) return [];
    const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const lo = [], up = [];
    for (const q of p) { while (lo.length >= 2 && cross(lo[lo.length - 2], lo[lo.length - 1], q) <= 0) lo.pop(); lo.push(q); }
    for (const q of p.slice().reverse()) { while (up.length >= 2 && cross(up[up.length - 2], up[up.length - 1], q) <= 0) up.pop(); up.push(q); }
    return lo.slice(0, -1).concat(up.slice(0, -1)).map(([x, y]) => [y, x]);
  }
  // в каталоге встречается обратный порядок; «0» в конце означает «конец не указан» → «с 4000 до н.э.»
  const fmtRange = (r) => {
    if (r[1] === 0 && r[0] < 0) return t("since_year", { y: fmtYear(r[0]) });
    const [a, b] = [...r].sort((x, y) => x - y); return `${fmtYear(a)} — ${fmtYear(b)}`;
  };
  async function drawEra(year) {
    if (!eraData) { try { eraData = await (await fetch("/static/eras.json?v=2")).json(); } catch { return; } }
    let key = null;
    if (year !== null) {
      const keys = Object.keys(eraData.eras).map(Number);
      const k = keys.reduce((a, b) => Math.abs(b - year) < Math.abs(a - year) ? b : a);
      if (Math.abs(k - year) <= 150) key = String(k);
    }
    if (key === eraKey) return;
    eraKey = key;
    if (eraLayer) { map.removeLayer(eraLayer); eraLayer = null; }
    if (key === null) { $("#eraInfo").textContent = ""; lg.finds = 0; lg.area = false; updateEraLabel(); renderLegend(); return; }
    const era = eraData.eras[key];
    eraLayer = L.layerGroup();
    const h = hull(era.points);
    if (h.length) L.polygon(h, { color: "#B4552F", weight: 1.5, dashArray: "2 6", fillColor: "#B4552F", fillOpacity: 0.07, interactive: false }).addTo(eraLayer);
    const catPrefix = { kk: "", ru: "/ru", en: "/en" }[st.lang];
    era.points.forEach(([lat, lon, titles, per, slug]) => {
      const url = `https://archaeology.kz${catPrefix}/heritages/${slug}`;
      const m = L.circleMarker([lat, lon], { radius: 3, stroke: false, fillColor: "#B4552F", fillOpacity: 0.75 });
      m.bindTooltip(`${esc(titles[st.lang] || titles.ru)}<br><small>${esc(fmtRange(per))}</small>`);
      m.on("click", () => window.open(url, "_blank", "noopener"));
      m.addTo(eraLayer);
    });
    eraLayer.addTo(map);
    $("#eraInfo").textContent = t("era_area", { n: era.points.length, r: fmtRange(era.range) });
    lg.finds = era.points.length; lg.area = h.length > 0; updateEraLabel(); renderLegend();
  }
  const borderCache = {};
  const PALETTE = ["#C9973B", "#1F7A73", "#B4552F", "#6B5BA8", "#3F7FB0", "#8A6E3B", "#4E8A3E", "#A0446A"];
  const hue = (s) => PALETTE[[...s].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7) % PALETTE.length];
  const polityName = (n) => { const tr = (window.BORDER_NAMES || {})[n]; return tr && tr[st.lang] ? tr[st.lang] : n; };
  async function drawBorders(year) {
    // ближайший год из набора Cliopatria (650, 1150, 1400, 1650)
    let y = year === null ? null : BORDER_YEARS.reduce((a, b) => Math.abs(b - year) < Math.abs(a - year) ? b : a);
    if (y !== null && Math.abs(y - year) > 160) y = null;  // эпоха «Шёлковый путь» (1000) → границы около 1150  // для этой эпохи надёжных границ нет
    $("#borderInfo").textContent = year === null ? "" : (y === null ? t("no_borders") : `${t("borders_for")} ${fmtYear(y)}`);
    lg.borders = y; renderLegend();
    if (y === borderYear) return;
    borderYear = y;
    if (borderLayer) { map.removeLayer(borderLayer); borderLayer = null; }
    if (y === null) return;
    let data = borderCache[y];
    if (!data) { try { data = borderCache[y] = await (await fetch(`/static/borders/${y}.geojson?v=3`)).json(); } catch { return; } }
    if (borderYear !== y) return;
    borderLayer = L.geoJSON(data, {
      filter: (f) => f.properties.name,
      style: (f) => ({ color: hue(f.properties.name), weight: 2, dashArray: "6 4", fillColor: hue(f.properties.name), fillOpacity: 0.22 }),
      onEachFeature: (f, l) => {
        const n = f.properties.name, tr = polityName(n);
        l.bindTooltip(tr === n ? esc(n) : `${esc(tr)}<br><small>${esc(n)}</small>`, { sticky: true });
      },
    }).addTo(map);
    borderLayer.bringToBack();
    // подписи крупных государств прямо на карте — в центре самой большой части, если она в видимой области
    const view = L.latLngBounds([[35, 44], [56, 90]]);
    const areas = []; borderLayer.eachLayer((l) => areas.push(l));
    areas.forEach((l) => {
      const polys = l.feature.geometry.coordinates;
      let best = null, bestArea = 0;
      polys.forEach((poly) => {
        const b = L.latLngBounds(poly[0].map(([x, y]) => [y, x]));
        const a = (b.getEast() - b.getWest()) * (b.getNorth() - b.getSouth());
        if (a > bestArea) { bestArea = a; best = b; }
      });
      if (!best || bestArea < 25 || !view.contains(best.getCenter())) return;
      L.marker(best.getCenter(), { interactive: false, icon: L.divIcon({ className: "polity-label",
        html: `<span style="color:${hue(l.feature.properties.name)}">${esc(polityName(l.feature.properties.name))}</span>`, iconSize: [160, 20], iconAnchor: [80, 10] }) }).addTo(borderLayer);
    });
  }
  function initExplore() {
    if (map) { setTimeout(() => map.invalidateSize(), 50); return; }
    if (!st.game) loadGame();
    if (!st.quest) loadQuest();
    setPlay(localStorage.getItem("mura_play") || "quest");  // игры не зависят от карты (офлайн)
    if (typeof L === "undefined") { $("#map").innerHTML = `<div class="map-off">🌐 ${esc(t("map_offline"))}</div>`; return; }
    map = L.map("map", { scrollWheelZoom: false }).setView([47.5, 67], 4.4);
    // современная карта — для режима «Все эпохи»; рельеф без границ и подписей — для исторических эпох:
    // современные границы и города не должны «подсказывать» карту прошлого
    baseModern = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OpenStreetMap contributors", maxZoom: 12 });
    baseAncient = L.tileLayer("https://tiles.stadiamaps.com/tiles/stamen_terrain_background/{z}/{x}/{y}{r}.png",
      { attribution: "© Stadia Maps © Stamen Design © OpenMapTiles © OpenStreetMap contributors", maxZoom: 12 });
    baseModern.addTo(map);
    layer = L.layerGroup().addTo(map);
    if (window.MuraGeo) MuraGeo.attach(map, st.lang);  // атласные подписи рек, озёр, гор и пустынь (только на рельефе)
    $("#year").oninput = drawPlaces;
    loadPlaces(); loadRoutes();
  }
  // ---------------- маршрут событий (Ордабасы → Буланты → Аныракай) ----------------
  let routeLayer = null, routeOn = null;
  async function loadRoutes() {
    const routes = await (await fetch(`/api/routes?lang=${st.lang}`)).json();
    $("#routes").innerHTML = `<span class="row-lbl">${esc(t("routes_lbl"))}</span>` + routes.map((r) =>
      `<button class="route-btn${routeOn === r.id ? " on" : ""}" data-id="${esc(r.id)}" title="${esc(r.title)}">${esc(r.short || r.title)}</button>`).join("");
    $$("#routes button").forEach((b) => b.onclick = () => { routeOn = routeOn === b.dataset.id ? null : b.dataset.id; drawRoute(routes); });
    if (routeOn) drawRoute(routes);
  }
  function drawRoute(routes) {
    if (routeLayer) { routeLayer.remove(); routeLayer = null; }
    $$("#routes button").forEach((b) => b.classList.toggle("on", b.dataset.id === routeOn));
    const r = routes.find((x) => x.id === routeOn);
    lg.route = r && r.stops.length ? r.title : false; lg.routeLine = !!r && r.line !== false; lg.routeOrder = r ? r.order : null; renderLegend();
    if (!r || !r.stops.length) return;
    routeLayer = L.layerGroup();
    const pts = r.stops.map((s) => [s.lat, s.lon]);
    if (r.line !== false) {
      // путь — терракотовый пунктир; хронология — золотая точечная линия (порядок во времени, не дорога)
      const time = r.order === "time", col = time ? "#A87B22" : "#B4552F";
      L.polyline(pts, { color: col, weight: time ? 2.5 : 3, dashArray: time ? "1 7" : "8 8", lineCap: "round", opacity: .9 }).addTo(routeLayer);
      // стрелка направления на середине каждого отрезка
      for (let k = 0; k + 1 < pts.length; k++) {
        const a = map.project(pts[k], 6), b = map.project(pts[k + 1], 6);  // фиксированный масштаб: не зависит от анимации приближения
        if (a.distanceTo(b) < 46) continue;  // на коротком отрезке стрелка налезла бы на номера
        const deg = Math.atan2(b.y - a.y, b.x - a.x) * 180 / Math.PI;
        const mid = [(pts[k][0] + pts[k + 1][0]) / 2, (pts[k][1] + pts[k + 1][1]) / 2];
        L.marker(mid, { interactive: false, keyboard: false, icon: L.divIcon({ className: "route-arrow", iconSize: [16, 16],
          html: `<svg viewBox="0 0 16 16" style="transform:rotate(${deg.toFixed(1)}deg)"><path d="M3 3 L13 8 L3 13 L6 8 Z" fill="${col}"/></svg>` }) }).addTo(routeLayer);
      }
    }
    r.stops.forEach((s) => {
      const icon = L.divIcon({ className: "route-num", html: `<span>${s.n}</span>`, iconSize: [26, 26] });
      const dz = s.disputes.length ? `<div class="route-dz">⚖ ${s.disputes.map(esc).join("<br>⚖ ")}</div>` : "";
      L.marker([s.lat, s.lon], { icon }).bindPopup(`<b>${s.n}. ${esc(s.date)}</b><br>${esc(s.what)}${dz}
        <div class="route-src">${esc(s.title)} · <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(t("open_src"))}</a></div>`).addTo(routeLayer);
    });
    routeLayer.addTo(map);
    // маршрут вписывается левее раскрытой легенды (иначе последние точки прячутся под ней);
    // не приближать так, чтобы вокруг стало пусто
    const leg = document.querySelector(".map-legend:not(.closed)"), lw = leg ? leg.offsetWidth + 24 : 24;
    map.fitBounds(L.latLngBounds(pts).pad(0.15), { maxZoom: 7, paddingTopLeft: [40, 30], paddingBottomRight: [lw, 30] });
  }
  function renderEras() {
    $("#eras").innerHTML = `<span class="row-lbl">${esc(t("eras_lbl"))}</span>` + ERAS.map((e, i) => `<button data-i="${i}">${esc(e[st.lang])}</button>`).join("");
    $$("#eras button").forEach((b) => b.onclick = () => { const e = ERAS[+b.dataset.i]; $("#year").value = e.y ?? 2000; st.allEras = e.y === null; drawPlaces(); });
    st.allEras = st.allEras ?? true;
  }
  const fmtYear = (y) => y < 0 ? ({ kk: `б.з.д. ${-y}`, ru: `${-y} до н.э.`, en: `${-y} BCE` })[st.lang] : String(y);
  async function loadPlaces() { st.places = await (await fetch(`/api/places?lang=${st.lang}`)).json(); drawPlaces(); }
  // ---------------- легенда «Как читать карту»: только то, что сейчас на карте ----------------
  const lg = { base: 0, unesco: 0, finds: 0, area: false, borders: null, route: false };
  let legendCtl = null;
  function renderLegend() {
    if (!map) return;
    if (!legendCtl) {
      legendCtl = L.control({ position: "topright" });
      legendCtl.onAdd = () => { const d = L.DomUtil.create("div", "map-legend"); L.DomEvent.disableClickPropagation(d); return d; };
      legendCtl.addTo(map);
    }
    const row = (sym, text) => `<div class="lg-row"><span class="lg-sym">${sym}</span><span>${text}</span></div>`;
    const rows = [];
    if (lg.base) rows.push(row('<i class="lg-dot teal"></i>', esc(t("lg_base", { n: lg.base }))));
    if (lg.unesco) rows.push(row('<i class="lg-dot gold"></i>', esc(t("lg_unesco", { n: lg.unesco }))));
    if (lg.finds) rows.push(row('<i class="lg-dot red"></i>', esc(t("lg_finds", { n: lg.finds }))));
    if (lg.area) rows.push(row('<i class="lg-area"></i>', esc(t("lg_area"))));
    if (lg.borders !== null) rows.push(row('<i class="lg-border"></i>', esc(t("lg_borders", { y: fmtYear(lg.borders) }))));
    if (lg.route) {
      rows.push(row('<i class="lg-route">1</i>', esc(lg.route)));
      if (lg.routeLine) rows.push(lg.routeOrder === "time" ? row('<i class="lg-rtime"></i>', esc(t("lg_route_time"))) : row('<i class="lg-rline"></i>', esc(t("lg_route_line"))));
    }
    // легенду можно свернуть: клик по заголовку; выбор запоминается
    const pref = localStorage.getItem("mura_legend");
    const closed = pref ? pref === "closed" : innerWidth < 640;  // на телефоне по умолчанию свёрнута
    const box = legendCtl.getContainer();
    box.classList.toggle("closed", closed);
    box.innerHTML = `<button class="lg-head" aria-expanded="${!closed}">${esc(t("lg_title"))} <span>${closed ? "▸" : "▾"}</span></button>
      <div class="lg-body">${rows.join("")}</div>`;
    $(".lg-head", box).onclick = () => {
      localStorage.setItem("mura_legend", box.classList.contains("closed") ? "open" : "closed");
      renderLegend();
    };
  }
  function updateEraLabel() {
    const y = +$("#year").value; const all = st.allEras !== false && y >= 2000;
    const yr = $("#year"); yr.style.setProperty("--p", ((y - yr.min) / (yr.max - yr.min) * 100).toFixed(1) + "%");  // золотая заливка шкалы
    const parts = [all ? t("all_eras") : fmtYear(y), t("lbl_base", { n: lg.base + lg.unesco })];
    if (!all && lg.finds) parts.push(t("lbl_finds", { n: lg.finds }));
    $("#eraLabel").textContent = parts.join(" · ");
  }

  function drawPlaces() {
    if (!layer) return;
    const y = +$("#year").value; const all = st.allEras !== false && y >= 2000;
    $$("#eras button").forEach((b) => { const e = ERAS[+b.dataset.i]; b.classList.toggle("on", all ? e.y === null : e.y === y); });
    const shown = st.places.filter((p) => all || !p.period || (p.period[0] <= y && p.period[1] >= y));
    lg.base = shown.filter((p) => p.tier !== 1).length; lg.unesco = shown.filter((p) => p.tier === 1).length;
    const want = all ? baseModern : baseAncient, other = all ? baseAncient : baseModern;
    if (!map.hasLayer(want)) { map.removeLayer(other); want.addTo(map); want.bringToBack(); }
    $("#map").classList.toggle("ancient", !all);
    $("#eraNote").classList.toggle("hidden", all);
    drawBorders(all ? null : y);
    drawEra(all ? null : y);
    layer.clearLayers();
    shown.forEach((p) => {
      const m = L.circleMarker([p.lat, p.lon], { radius: p.tier === 1 ? 9 : 6, color: "#fff", weight: 1.5, fillColor: p.tier === 1 ? "#C9973B" : "#1F7A73", fillOpacity: .9 });
      const per = p.period ? (p.period[0] === p.period[1] ? fmtYear(p.period[0]) : fmtRange(p.period)) : "";
      m.bindTooltip(`<b>${esc(p.title)}</b>${per ? `<br><small>${esc(per)}</small>` : ""}<br><small>${esc(t("tip_click"))}</small>`);
      m.on("click", () => showPlace(p)); m.addTo(layer);
    });
    updateEraLabel(); renderLegend();
  }
  function showPlace(p) {
    chosen = p.id;
    $("#placePanel").innerHTML = `<div class="place">${p.image ? `<img src="${esc(p.image)}" alt="${esc(p.title)}">` : ""}<div class="body">
      <h3>${esc(p.title)}</h3><div class="meta"><b>${esc(t("region"))}:</b> ${esc(p.region || "—")}<br><b>${esc(t("period"))}:</b> ${esc(p.period ? (p.period[0] === p.period[1] ? fmtYear(p.period[0]) : fmtRange(p.period)) : (p.period_text || "—"))}<br><b>${esc(t("type"))}:</b> ${esc(p.type || "—")}</div>
      ${p.image ? `<div class="hint">${esc(t("photo"))}</div>` : ""}
      <div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap"><button class="btn" id="tell">${esc(t("tell_me"))}</button><a class="btn ghost" href="${esc(p.url)}" target="_blank" rel="noopener">${esc(t("open_src"))}</a></div>
      <div id="placeAns" style="margin-top:14px"></div></div></div>`;
    $("#tell").onclick = async () => {
      const box = $("#placeAns"); box.innerHTML = `<div class="thinking"><span class="dots"><span></span><span></span><span></span></span>${esc(t("searching"))}</div>`;
      const id = p.id; let a;
      try {
        const r = await fetch(`/api/place/${encodeURIComponent(id)}?lang=${st.lang}`);
        a = await r.json();
      } catch { a = { segments: [], related: [], error: navigator.onLine === false ? "connection" : "unexpected" }; }  // без вечного «ищу…»
      if (chosen !== id || !box.isConnected) return;
      // панель одной высоты с картой: фото сжимается, панель прокручивается к началу объяснения
      const pl = $("#placePanel .place"); if (pl) pl.classList.add("has-ans");
      if (pl) setTimeout(() => pl.scrollTo({ top: Math.max(0, box.offsetTop - 12), behavior: "smooth" }), 60);
      box.innerHTML = `<div class="answer" style="font-size:.98rem"></div><div class="right" style="margin-top:12px"></div>`;
      a.segments = a.segments || []; a.related = a.related || []; a.evidence = a.evidence || [];
      if (a.segments.length) {
        $(".answer", box).innerHTML = a.segments.map((s) => `<span>${esc(s.text)}</span>${s.cites.map((n) => `<span class="cite">${n}</span>`).join("")}`).join("");
        $(".right", box).innerHTML = a.evidence.slice(0, 2).map((c) => card(c)).join(""); bindCards(box);
      } else {
        $(".answer", box).innerHTML = `<div class="note">${esc(t(a.error && a.error.startsWith("limit") ? a.error : a.error === "connection" ? "err_net" : ["billing", "auth"].includes(a.error) ? "err_unavailable" : a.error ? "err" : "offline"))}</div>`;
        $(".right", box).innerHTML = a.related.slice(0, 2).map((c) => card(c)).join(""); bindCards(box);
      }
    };
  }

  // ---------------- игра ----------------
  // какие вопросы игрок уже видел: следующее прохождение начинается с невиденных; пул исчерпан — сначала
  const seenKey = (g) => `mura_seen_${g}`;
  const getSeen = (g) => (localStorage.getItem(seenKey(g)) || "").split(",").filter(Boolean);
  // порядок «от давних к недавним»: показанные сейчас переезжают в конец
  function markSeen(g, ids) { localStorage.setItem(seenKey(g), [...getSeen(g).filter((x) => !ids.includes(x)), ...ids].join(",")); }
  async function fetchRound(g, url, keepIds) {
    const q = keepIds ? `&ids=${keepIds.join(",")}` : `&exclude=${getSeen(g).join(",")}`;
    let data = await (await fetch(`${url}?lang=${st.lang}${q}`)).json();
    const ids = (Array.isArray(data) ? data : data.tasks).map((x) => x.id);
    if (!keepIds) markSeen(g, ids);
    return data;
  }
  async function loadGame(keep) {
    const keepIds = keep && st.game ? st.game.items.map((x) => x.id) : null;
    const items = await fetchRound("game", "/api/game", keepIds);
    const old = keep && st.game ? st.game : null;
    st.game = old ? { ...old, items } : { items, i: 0, score: 0, streak: 0, answered: null, t0: Date.now() };
    drawGame();
  }
  function drawGame() {
    const g = st.game; const box = $("#game"); if (!g) return;
    if (g.i >= g.items.length) {
      box.innerHTML = `<h2>${esc(t("game_title"))}</h2><div class="claim">${esc(t("g_done", { s: g.score, n: g.items.length }))}</div><button class="btn ghost" id="again">${esc(t("g_again"))}</button><div class="lb" id="lbGame"></div>`;
      $("#again").onclick = () => loadGame();
      lbBlock($("#lbGame"), "myth", g.score, g.items.length, g.t0); return;
    }
    const it = g.items[g.i];
    box.innerHTML = `<h2>🎲 ${esc(t("game_title"))}</h2><div class="sub">${esc(t("game_sub"))}</div>
      <div class="score"><span>${esc(t("g_q"))}: ${g.i + 1}/${g.items.length}</span><span>${esc(t("g_score"))}: ${g.score}</span><span>${esc(t("g_streak"))}: ${g.streak >= 2 ? "🔥 " : ""}${g.streak}</span></div>
      <div class="claim">«${esc(it.claim)}»</div><div id="gbody"></div>`;
    if (g.answered === null) {
      $("#gbody").innerHTML = `<div class="choices">${["fact", "myth", "legend"].map((v) => `<button data-v="${v}">${esc(t("g_" + v))}</button>`).join("")}</div>`;
      $$("#gbody button").forEach((b) => b.onclick = () => {
        g.answered = b.dataset.v; const ok = g.answered === it.verdict; g.score += ok ? 1 : 0; g.streak = ok ? g.streak + 1 : 0; drawGame();
      });
    } else {
      const ok = g.answered === it.verdict;
      $("#gbody").innerHTML = `<div class="verdictbox ${ok ? "ok" : "no"}"><b>${esc(t(ok ? "g_right" : "g_wrong"))}</b> ${esc(it.explain)}</div>
        <div class="next-row"><button class="btn next-btn" id="gnext">${esc(t("g_next"))}</button><button class="btn ghost" id="gask">💬 ${esc(t("dig_deeper"))}</button></div>
        ${it.evidence ? card(it.evidence) : ""}`;
      bindCards($("#gbody"));
      revealResult($("#gbody"));
      $("#gnext").onclick = () => { g.i += 1; g.answered = null; drawGame(); toTop(box); };
      $("#gask").onclick = () => askAbout(it.claim);
    }
  }

  // ---------------- соревнование: таблица лидеров ----------------
  const fmtSec = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  function lbTable(rows, mine) {
    if (!rows.length) return `<p class="hint">${esc(t("lb_empty"))}</p>`;
    return `<table class="lbt"><tr><th>#</th><th>${esc(t("lb_name"))}</th><th>${esc(t("g_score"))}</th><th>⏱</th></tr>${rows.map((r) =>
      `<tr class="${r.rank === mine ? "me" : ""}"><td>${r.rank <= 3 ? ["🥇", "🥈", "🥉"][r.rank - 1] : r.rank}</td><td>${esc(r.name)}</td><td>${r.score}/${r.total}</td><td>${fmtSec(r.seconds)}</td></tr>`).join("")}</table>
      <p class="hint">${esc(t("lb_players", { n: rows[0].players }))}</p>`;
  }
  async function lbBlock(box, game, score, total, t0) {
    const seconds = Math.round((Date.now() - t0) / 1000);
    const show = async (rows, mine) => { $(".lb-rows", box).innerHTML = lbTable(rows, mine); };
    box.innerHTML = `<h3>🏆 ${esc(t("lb_title"))}</h3><p class="hint">${esc(t("lb_rule"))}</p>
      <form class="lb-form"><input maxlength="24" required placeholder="${esc(t("lb_ph"))}" value="${esc(localStorage.getItem("mura_name") || "")}">
      <button class="btn">${esc(t("lb_save"))}</button></form><div class="lb-rows"></div>`;
    try { show(await (await fetch(`/api/leaderboard?game=${game}`)).json()); } catch { /* таблица необязательна */ }
    $(".lb-form", box).onsubmit = async (e) => {
      e.preventDefault();
      const name = $("input", box).value.trim(); if (!name) return;
      localStorage.setItem("mura_name", name);
      let r;
      try {
        r = await fetch("/api/score", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ game, name, score, total, seconds }) });
      } catch { r = null; }
      if (!r || !r.ok) { const f = $(".lb-form", box); if (f && !$(".lb-err", f)) f.insertAdjacentHTML("beforeend", `<small class="lb-err">${esc(t("err_net_short"))}</small>`); return; }
      const d = await r.json();
      $(".lb-form", box).outerHTML = `<p class="lb-done">${esc(t("lb_place", { r: d.rank }))}</p>`;
      show(d.top, d.rank);
    };
  }

  // ---------------- термины: подчёркнутое слово → подсказка с цитатами из источников ----------------
  let TERMS = null;
  const termCache = new Map();
  const loadTerms = async () => {
    try {
      const list = await (await fetch("/api/terms")).json();
      const esc_ = (x) => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      TERMS = list.map((tm) => ({ id: tm.id, rx: new RegExp(`(?<![\\p{L}\\p{N}_])${tm.exclude.map((x) => `(?!${esc_(x)})`).join("")}(?:${
        [...tm.forms].sort((a, b) => b.length - a.length).map(esc_).join("|")})[\\p{L}\\p{N}-]*`, "iu") }));
    } catch { TERMS = []; }
  };
  // подчеркнуть первое вхождение каждого термина в элементе (ответ, цитата), не трогая сноски и вердикты
  function markTerms(root) {
    if (!root || !TERMS || !TERMS.length) return;
    const done = new Set();
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, { acceptNode: (n) =>
      n.parentElement.closest(".verdict, .term, button, a, .cite, mark") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT });
    const nodes = []; while (walk.nextNode()) nodes.push(walk.currentNode);
    for (const node of nodes) {
      let cur = node;
      for (const tm of TERMS) {
        if (done.has(tm.id) || !cur) continue;
        const m = tm.rx.exec(cur.data); if (!m) continue;
        done.add(tm.id);
        const word = cur.splitText(m.index); const rest = word.splitText(m[0].length);
        const span = document.createElement("span");
        span.className = "term"; span.tabIndex = 0; span.dataset.term = tm.id; span.textContent = word.data;
        word.replaceWith(span); cur = rest;
      }
    }
  }
  const tip = document.createElement("div"); tip.className = "term-tip hidden"; tip.setAttribute("role", "tooltip");
  document.body.appendChild(tip);
  let tipFor = null, tipTimer = 0;
  async function showTerm(el) {
    clearTimeout(tipTimer);
    if (tipFor === el && !tip.classList.contains("hidden")) return;
    tipFor = el;
    const lg = el.closest("[lang]:not(html)")?.getAttribute("lang") || st.lang;
    const key = el.dataset.term + "|" + lg;
    if (!termCache.has(key)) termCache.set(key, fetch(`/api/term/${encodeURIComponent(el.dataset.term)}?lang=${lg}`).then((r) => r.json()).catch(() => null));
    const d = await termCache.get(key); if (tipFor !== el || !d) return;
    tip.innerHTML = `<div class="tt-names">${["kk", "ru", "en"].map((l) => `<span><small>${l.toUpperCase()}</small> ${esc(d.names[l])}</span>`).join("")}</div>
      <p class="tt-def">${esc(d.def)}</p>`;
    tip.classList.remove("hidden");
    const r = el.getBoundingClientRect(), w = Math.min(400, innerWidth - 24);
    tip.style.width = w + "px";
    tip.style.left = Math.max(12, Math.min(r.left + scrollX, scrollX + innerWidth - w - 12)) + "px";
    const below = r.bottom + 8 + tip.offsetHeight < innerHeight;
    tip.style.top = (below ? r.bottom + scrollY + 8 : r.top + scrollY - tip.offsetHeight - 8) + "px";
  }
  const hideTerm = (now) => { clearTimeout(tipTimer); tipTimer = setTimeout(() => { tip.classList.add("hidden"); tipFor = null; }, now ? 0 : 250); };
  document.addEventListener("mouseover", (e) => {
    const el = e.target.closest?.(".term");
    if (el) { clearTimeout(tipTimer); tipTimer = setTimeout(() => showTerm(el), 120); }
    else if (e.target.closest?.(".term-tip")) clearTimeout(tipTimer);
  });
  document.addEventListener("mouseout", (e) => { if (e.target.closest?.(".term, .term-tip")) hideTerm(); });
  document.addEventListener("click", (e) => {
    const el = e.target.closest(".term");
    if (el) { e.stopPropagation(); showTerm(el); } else if (!e.target.closest(".term-tip")) hideTerm(true);
  });
  document.addEventListener("focusin", (e) => { if (e.target.classList?.contains("term")) showTerm(e.target); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") hideTerm(true); });
  addEventListener("scroll", () => { if (!tip.classList.contains("hidden") && tipFor && !tip.matches(":hover")) hideTerm(true); }, { passive: true });

  // ---------------- выбор режима игры: квест или «Миф или факт?» ----------------
  function setPlay(m) {
    localStorage.setItem("mura_play", m);
    $$(".play-tabs button").forEach((b) => { const on = b.dataset.play === m; b.classList.toggle("on", on); b.setAttribute("aria-selected", on); });
    $("#quest").classList.toggle("hidden", m !== "quest");
    $("#game").classList.toggle("hidden", m !== "game");
  }
  $$(".play-tabs button").forEach((b) => b.onclick = () => setPlay(b.dataset.play));

  // после ответа вердикт и кнопка «Дальше» должны оказаться на экране без ручной прокрутки
  function revealResult(el) {
    const btn = $(".next-btn", el); if (!btn) return;
    const r = btn.getBoundingClientRect();
    if (r.bottom > innerHeight - 16) window.scrollBy({ top: r.bottom - innerHeight + 120, behavior: "smooth" });
    btn.focus({ preventScroll: true });  // Enter / пробел — следующий вопрос
  }
  // следующий вопрос: если начало блока ушло вверх за экран — вернуть его
  function toTop(box) {
    const r = box.getBoundingClientRect();
    if (r.top < 0 || r.top > innerHeight * 0.4) window.scrollBy({ top: r.top - 70, behavior: "smooth" });
  }

  // ---------------- квест ----------------
  async function loadQuest(keep) {
    const keepIds = keep && st.quest ? st.quest.tasks.map((x) => x.id) : null;
    const q = await fetchRound("quest", "/api/quest", keepIds);
    const old = keep && st.quest ? st.quest : null;
    st.quest = old ? { ...q, i: old.i, score: old.score, picked: old.picked, t0: old.t0 } : { ...q, i: 0, score: 0, picked: null, t0: Date.now() };
    drawQuest();
  }
  function drawQuest() {
    const q = st.quest; const box = $("#quest"); if (!q) return;
    const n = q.tasks.length;
    const stops = q.tasks.map((_, k) => `<span class="stop ${k < q.i ? "done" : k === q.i ? "now" : ""}">${k < q.i ? "✓" : k + 1}</span>`).join('<span class="road"></span>');
    if (q.i >= n) {
      const badge = q.score === n ? "🏆" : q.score >= n - 1 ? "🥇" : "🧭";
      box.innerHTML = `<h2>${esc(q.title)}</h2><div class="stops">${stops}</div>
        <div class="finish"><div class="badge">${badge}</div><b>${esc(t("q_done", { s: q.score, n }))}</b><p>${esc(t(q.score === n ? "q_master" : "q_try"))}</p>
        <button class="btn" id="qAgain">${esc(t("g_again"))}</button></div><div class="lb" id="lbQuest"></div>`;
      $("#qAgain").onclick = () => loadQuest();
      lbBlock($("#lbQuest"), "quest", q.score, n, q.t0); return;
    }
    const task = q.tasks[q.i];
    box.innerHTML = `<h2>🧭 ${esc(q.title)}</h2><div class="sub">${esc(q.intro)}</div><div class="stops">${stops}</div>
      <div class="qtask">${esc(task.question)}</div>
      <div class="qopts">${task.options.map((o, k) => `<button data-k="${k}" class="${q.picked === null ? "" : k === task.answer ? "right" : k === q.picked ? "wrong" : "dim"}">${esc(o)}</button>`).join("")}</div>
      <div id="qres"></div>`;
    if (q.picked === null) {
      $$(".qopts button", box).forEach((b) => b.onclick = () => { q.picked = +b.dataset.k; if (q.picked === task.answer) q.score += 1; drawQuest(); });
    } else {
      const ok = q.picked === task.answer;
      $("#qres").innerHTML = `<div class="verdictbox ${ok ? "ok" : "no"}" style="color:var(--ink)"><b>${esc(t(ok ? "g_right" : "g_wrong"))}</b> ${esc(task.explain)}</div>
        <button class="btn next-btn" id="qNext">${esc(t("g_next"))}</button>${task.evidence ? card(task.evidence) : ""}`;
      bindCards($("#qres"));
      revealResult($("#qres"));
      $("#qNext").onclick = () => { q.i += 1; q.picked = null; drawQuest(); toTop(box); };
    }
  }

  // ---------------- о проекте ----------------
  function renderAbout() {
    $("#steps").innerHTML = STEPS[st.lang].map(([h, p]) => `<div class="step"><b>${esc(h)}</b><p>${esc(p)}</p></div>`).join("");
    $("#tiers").innerHTML = TIERS[st.lang].map(([h, p], i) => `<div class="step"><span class="tag t${i + 1}">${esc(h)}</span><p style="margin-top:10px">${esc(p)}</p></div>`).join("");
  }

  // ---------------- готовность сервера ----------------
  // Пока модель поиска загружается (30–60 с после запуска), показываем это и не отправляем вопрос «в пустоту».
  st.ready = false;
  async function waitReady() {
    for (;;) {
      try {
        const h = await (await fetch("/api/health")).json();
        if (h.ready) break;
      } catch { /* сервер ещё стартует */ }
      $("#warming").classList.remove("hidden");
      await new Promise((r) => setTimeout(r, 1500));
    }
    st.ready = true;
    $("#warming").classList.add("hidden");
    if (st.queued) { const q = st.queued; st.queued = null; ask(q); }
  }

  applyLang(); route(); loadMeta(); waitReady(); loadTerms();
})();
