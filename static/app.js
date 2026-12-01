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
    $$("[data-i]").forEach((el) => { const v = t(el.dataset.i); if (el.hasAttribute("data-html")) el.innerHTML = v; else el.textContent = v; });
    $$(".langs button").forEach((b) => b.classList.toggle("on", b.dataset.lang === st.lang));
    setMode(st.mode);
    renderStats(); renderColls(); loadDyk(); renderAbout(); renderEras(); loadDisputes();
    if (map) { eraKey = undefined; loadPlaces(); loadRoutes(); }
    if (st.game) loadGame(true);
    if (st.quest) loadQuest(true);
  }
  $$(".langs button").forEach((b) => b.onclick = () => { st.lang = b.dataset.lang; localStorage.setItem("mura_lang", st.lang); applyLang(); });

  function route() {
    const v = (location.hash || "#ask").slice(1);
    ["ask", "explore", "about"].forEach((x) => $("#view-" + x).classList.toggle("hidden", x !== v));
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
      .map(([n, k]) => `<span><b>${n}</b> ${t(k)}</span>`).join("");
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
      return `<div class="dv"><div class="dv-label">${esc(v.label)}</div>
        ${e ? `<blockquote>${esc(q)}${q.length >= 180 ? "…" : ""}</blockquote>
        <div class="dv-src"><span class="tag tlang">${esc(e.lang.toUpperCase())}</span> ${esc(e.title)} · <a href="${esc(e.url)}" target="_blank" rel="noopener">${esc(t("open_src"))}</a></div>` : ""}</div>`;
    }).join("");
    return `<details class="dispute k-${esc(d.kind)}"${open ? " open" : ""}><summary><span class="dz-tag">${esc(t(d.kind === "namesake" ? "dz_namesake" : "dz_date"))}</span> ${esc(d.title)}</summary>
      <p class="dz-note">${esc(d.note)}</p><div class="dz-versions">${vs}</div></details>`;
  }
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
      $("#dzMore").onclick = (e) => { e.target.disabled = true; e.target.textContent = "⟳ …"; box.style.opacity = ".55"; loadDisputes(true); };
    } catch { box.innerHTML = ""; }
  }

  async function loadDyk() {
    try {
      const d = await (await fetch(`/api/didyouknow?lang=${st.lang}`)).json();
      $("#dyk").innerHTML = `<div class="ic">💡</div><div><b>${t("dyk")}</b><div class="txt">${esc(d.text)}</div>
        <div class="src">${esc(d.explain)}</div></div><button title="↻" aria-label="next">↻</button>`;
      $("#dyk button").onclick = loadDyk;
    } catch { $("#dyk").classList.add("hidden"); }
  }

  // ---------------- поле ввода ----------------
  const qEl = $("#q");
  function setMode(m) {
    st.mode = m;
    $$(".modes button").forEach((b) => b.classList.toggle("on", b.dataset.mode === m));
    qEl.placeholder = t(m === "answer" ? "ph_answer" : "ph_check");
    $("#hint").innerHTML = esc(t(m === "answer" ? "hint_answer" : "hint_check")) +
      (m === "factcheck" ? ` · <a href="#" id="ex">${esc(t("try_example"))}</a>` : "");
    const ex = $("#ex"); if (ex) ex.onclick = (e) => { e.preventDefault(); qEl.value = t("example_check"); grow(); qEl.focus(); };
  }
  $$(".modes button").forEach((b) => b.onclick = () => setMode(b.dataset.mode));
  const grow = () => { qEl.style.height = "auto"; qEl.style.height = Math.min(qEl.scrollHeight, 180) + "px"; };
  qEl.addEventListener("input", grow);
  qEl.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(qEl.value); } });
  $("#send").onclick = () => ask(qEl.value);

  // ---------------- вопрос → потоковый ответ ----------------
  async function ask(q) {
    q = (q || "").trim(); if (!q || st.busy) return;
    if (!st.ready) { st.queued = q; $("#warming").classList.remove("hidden"); return; }
    st.busy = true; $("#send").disabled = true; qEl.value = ""; grow();
    $("#landing").classList.add("hidden"); $("#landing2").classList.add("hidden");
    $("#composer").classList.add("docked");
    const turn = document.createElement("div"); turn.className = "turn";
    const modeTag = st.mode === "factcheck" ? `<small>${esc(t("mode_check").replace(/^\S+\s/, ""))}</small>` : "";
    turn.innerHTML = `<div class="qbubble">${modeTag}${esc(q)}</div>
      <div class="grid2"><div class="left"><div class="thinking"><span class="dots"><span></span><span></span><span></span></span><span class="status">${esc(t("searching"))}</span></div><div class="answer"></div></div><div class="right"></div></div>`;
    $("#thread").appendChild(turn);
    turn.scrollIntoView({ behavior: "smooth", block: "start" });
    const mode = st.mode;
    let text = "";
    try {
      const res = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ q, lang: st.lang, mode, history: mode === "answer" ? st.history.slice(-4) : [] }) });
      const reader = res.body.getReader(); const dec = new TextDecoder(); let buf = "";
      for (;;) {
        const { done, value } = await reader.read(); if (done) break;
        buf += dec.decode(value, { stream: true });
        let i; while ((i = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, i); buf = buf.slice(i + 1); if (!line.trim()) continue;
          const ev = JSON.parse(line);
          if (ev.type === "sources") $(".status", turn).textContent = t("writing", { n: ev.count });
          else if (ev.type === "delta") { $(".thinking", turn)?.remove(); text += ev.text; const a = $(".answer", turn); a.classList.add("typing"); a.innerHTML = decorate(esc(text)); }
          else if (ev.type === "final") renderAnswer(turn, ev.answer, mode);
        }
      }
      if (mode === "answer") st.history.push({ role: "user", content: q }, { role: "assistant", content: text });
    } catch (e) {
      $(".left", turn).innerHTML = `<div class="note">${esc(t("err"))}</div>`;
    }
    st.busy = false; $("#send").disabled = false; qEl.focus();
  }

  const decorate = (html) => html.replace(/\[(SUPPORTED|CONTRADICTED|LEGEND|NOT_FOUND|SUMMARY)\]/g, (_, k) => `<span class="verdict v-${k}">${esc(t("v_" + k))}</span>`);

  function renderAnswer(turn, a, mode) {
    const left = $(".left", turn), right = $(".right", turn);
    $(".thinking", turn)?.remove();
    const ans = $(".answer", turn); ans.classList.remove("typing");
    if (a.no_answer || (!a.segments.length && !a.related.length)) {
      ans.innerHTML = ""; left.insertAdjacentHTML("beforeend", `<div class="note">${esc(t("no_answer"))}</div>`);
      $("#landing2").classList.remove("hidden"); return;
    }
    if (!a.segments.length) {
      ans.innerHTML = "";
      left.insertAdjacentHTML("beforeend", `<div class="note">${esc(t(a.error ? "err" : "offline"))}</div>`);
      right.innerHTML = `<div class="evh">${esc(t("related"))}</div>` + a.related.map((c) => card(c)).join("");
      bindCards(right); return;
    }
    ans.innerHTML = a.segments.map((s) => {
      const cites = s.cites.map((n) => `<button class="cite" data-n="${n}">${n}</button>`).join("");
      const tip = s.unmatched.length ? ` title="${esc(t("verify_bad", { n: 1 }))}: ${esc(s.unmatched.join(", "))}"` : "";
      return `<span class="seg${s.ok ? "" : " bad"}"${tip}>${decorate(esc(s.text))}</span>${cites}`;
    }).join("");
    if (a.disputes && a.disputes.length) left.insertAdjacentHTML("beforeend", a.disputes.map((d) => disputeBlock(d, true)).join(""));
    if (a.verify && a.verify.facts) {
      left.insertAdjacentHTML("beforeend", a.verify.bad
        ? `<div class="check warn">⚠ ${esc(t("verify_bad", { n: a.verify.bad }))}</div>`
        : `<div class="check ok">✓ ${esc(t("verify_ok"))}</div>`);
    }
    addListen(left, a.segments.map((x) => x.text).join(" "), a.lang || st.lang);
    if (mode === "answer" && a.more && a.more.length) {
      left.insertAdjacentHTML("beforeend", `<div class="more"><div class="evh">${esc(t("learn_more"))}</div>${a.more.map((m) =>
        `<button class="chip" data-t="${esc(m.title)}">${m.tier === 1 ? "🏛 " : "📜 "}${esc(m.title)} →</button>`).join("")}</div>`);
      $$(".more .chip", left).forEach((b) => b.onclick = () => ask(t("tell_about", { t: b.dataset.t })));
    }
    if (a.cached) left.insertAdjacentHTML("beforeend", `<div class="hint" style="margin-top:8px">${esc(t("cached"))}</div>`);
    if (a.truncated) left.insertAdjacentHTML("beforeend", `<div class="note">${esc(t("truncated"))}</div>`);
    right.innerHTML = videoBlock(a.video) + `<div class="evh">${esc(t("evidence"))}</div>` + a.evidence.map((c) => card(c)).join("");
    bindCards(right);
    $$(".cite", ans).forEach((b) => b.onclick = () => {
      const el = $(`.ev[data-n="${b.dataset.n}"]`, right); if (!el) return;
      el.scrollIntoView({ behavior: "smooth", block: "center" }); el.classList.add("flash", "open"); setTimeout(() => el.classList.remove("flash"), 1600);
    });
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
      ${c.parallel ? `<div class="par"><span class="tag tlang">${esc(c.parallel.lang.toUpperCase())}</span> ${esc((I18N.parallel || {})[c.parallel.lang] || t("parallel"))}<blockquote>${esc(c.parallel.text)}</blockquote></div>` : ""}
      <div class="full">${highlight(c.text, c.quotes || [])}</div>
      <div class="acts"><button class="tg">${esc(t("open_full"))}</button><a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(t("open_src"))}</a></div>
    </div>`;
  }
  const videoBlock = (v) => v && /^[A-Za-z0-9_-]{11}$/.test(v.youtube) ? `<div class="evh">▶ ${esc(t("video"))}</div>
    <div class="video"><iframe src="https://www.youtube-nocookie.com/embed/${v.youtube}?rel=0" title="video" loading="lazy" allowfullscreen></iframe></div>
    <div class="hint" style="margin:4px 0 14px">${esc(v.credit || "UNESCO")} · <a href="${esc(v.page)}" target="_blank" rel="noopener">${esc(t("open_src"))}</a></div>` : "";
  const bindCards = (root) => $$(".ev .tg", root).forEach((b) => b.onclick = () => b.closest(".ev").classList.toggle("open"));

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
  const fmtRange = (r) => `${fmtYear(r[0])} — ${fmtYear(r[1])}`;
  async function drawEra(year) {
    if (!eraData) eraData = await (await fetch("/static/eras.json?v=2")).json();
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
    const data = borderCache[y] || (borderCache[y] = await (await fetch(`/static/borders/${y}.geojson?v=3`)).json());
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
    map = L.map("map", { scrollWheelZoom: false }).setView([47.5, 67], 4.4);
    // современная карта — для режима «Все эпохи»; рельеф без границ и подписей — для исторических эпох:
    // современные границы и города не должны «подсказывать» карту прошлого
    baseModern = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OpenStreetMap contributors", maxZoom: 12 });
    baseAncient = L.tileLayer("https://tiles.stadiamaps.com/tiles/stamen_terrain_background/{z}/{x}/{y}{r}.png",
      { attribution: "© Stadia Maps © Stamen Design © OpenMapTiles © OpenStreetMap contributors", maxZoom: 12 });
    baseModern.addTo(map);
    layer = L.layerGroup().addTo(map);
    $("#year").oninput = drawPlaces;
    loadPlaces(); loadGame(); loadQuest(); loadRoutes();
  }
  // ---------------- маршрут событий (Ордабасы → Буланты → Аныракай) ----------------
  let routeLayer = null, routeOn = null;
  async function loadRoutes() {
    const routes = await (await fetch(`/api/routes?lang=${st.lang}`)).json();
    $("#routes").innerHTML = routes.map((r) => `<button class="route-btn${routeOn === r.id ? " on" : ""}" data-id="${esc(r.id)}">🧭 ${esc(r.title)}</button>`).join("");
    $$("#routes button").forEach((b) => b.onclick = () => { routeOn = routeOn === b.dataset.id ? null : b.dataset.id; drawRoute(routes); });
    if (routeOn) drawRoute(routes);
  }
  function drawRoute(routes) {
    if (routeLayer) { routeLayer.remove(); routeLayer = null; }
    $$("#routes button").forEach((b) => b.classList.toggle("on", b.dataset.id === routeOn));
    const r = routes.find((x) => x.id === routeOn);
    lg.route = !!(r && r.stops.length); renderLegend();
    if (!r || !r.stops.length) return;
    routeLayer = L.layerGroup();
    const pts = r.stops.map((s) => [s.lat, s.lon]);
    L.polyline(pts, { color: "#B4552F", weight: 3, dashArray: "8 8", opacity: .85 }).addTo(routeLayer);
    r.stops.forEach((s) => {
      const icon = L.divIcon({ className: "route-num", html: `<span>${s.n}</span>`, iconSize: [26, 26] });
      const dz = s.disputes.length ? `<div class="route-dz">⚖ ${s.disputes.map(esc).join("<br>⚖ ")}</div>` : "";
      L.marker([s.lat, s.lon], { icon }).bindPopup(`<b>${s.n}. ${esc(s.date)}</b><br>${esc(s.what)}${dz}
        <div class="route-src">${esc(s.title)} · <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(t("open_src"))}</a></div>`).addTo(routeLayer);
    });
    routeLayer.addTo(map);
    map.fitBounds(L.latLngBounds(pts).pad(0.3));
  }
  function renderEras() {
    $("#eras").innerHTML = ERAS.map((e, i) => `<button data-i="${i}">${esc(e[st.lang])}</button>`).join("");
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
    if (lg.route) rows.push(row('<i class="lg-route">1</i>', esc(t("lg_route"))));
    // легенду можно свернуть: клик по заголовку; выбор запоминается
    const closed = localStorage.getItem("mura_legend") === "closed";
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
      m.bindTooltip(`<b>${esc(p.title)}</b>${p.period_text ? `<br><small>${esc(p.period_text)}</small>` : ""}<br><small>${esc(t("tip_click"))}</small>`);
      m.on("click", () => showPlace(p)); m.addTo(layer);
    });
    updateEraLabel(); renderLegend();
  }
  function showPlace(p) {
    chosen = p.id;
    $("#placePanel").innerHTML = `<div class="place">${p.image ? `<img src="${esc(p.image)}" alt="">` : ""}<div class="body">
      <h3>${esc(p.title)}</h3><div class="meta"><b>${esc(t("region"))}:</b> ${esc(p.region || "—")}<br><b>${esc(t("period"))}:</b> ${esc(p.period ? (p.period[0] === p.period[1] ? fmtYear(p.period[0]) : fmtRange(p.period)) : (p.period_text || "—"))}<br><b>${esc(t("type"))}:</b> ${esc(p.type || "—")}</div>
      ${p.image ? `<div class="hint">${esc(t("photo"))}</div>` : ""}
      <div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap"><button class="btn" id="tell">${esc(t("tell_me"))}</button><a class="btn ghost" href="${esc(p.url)}" target="_blank" rel="noopener">${esc(t("open_src"))}</a></div>
      <div id="placeAns" style="margin-top:14px"></div></div></div>`;
    $("#tell").onclick = async () => {
      const box = $("#placeAns"); box.innerHTML = `<div class="thinking"><span class="dots"><span></span><span></span><span></span></span>${esc(t("searching"))}</div>`;
      const id = p.id; const a = await (await fetch(`/api/place/${encodeURIComponent(id)}?lang=${st.lang}`)).json();
      if (chosen !== id) return;
      box.innerHTML = `<div class="answer" style="font-size:.98rem"></div><div class="right" style="margin-top:12px"></div>`;
      const fake = document.createElement("div"); fake.innerHTML = `<div class="left"></div>`;
      if (a.segments.length) {
        $(".answer", box).innerHTML = a.segments.map((s) => `<span>${esc(s.text)}</span>${s.cites.map((n) => `<span class="cite">${n}</span>`).join("")}`).join("");
        $(".right", box).innerHTML = a.evidence.slice(0, 2).map((c) => card(c)).join(""); bindCards(box);
      } else {
        $(".answer", box).innerHTML = `<div class="note">${esc(t(a.error ? "err" : "offline"))}</div>`;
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
    st.game = { items, i: 0, score: 0, streak: 0, answered: null, t0: Date.now() };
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
        ${it.evidence ? card(it.evidence) : ""}<button class="btn ghost" id="gnext" style="margin-top:6px">${esc(t("g_next"))}</button>`;
      bindCards($("#gbody"));
      $("#gnext").onclick = () => { g.i += 1; g.answered = null; drawGame(); };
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
      const r = await fetch("/api/score", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ game, name, score, total, seconds }) });
      if (!r.ok) return;
      const d = await r.json();
      $(".lb-form", box).outerHTML = `<p class="lb-done">${esc(t("lb_place", { r: d.rank }))}</p>`;
      show(d.top, d.rank);
    };
  }

  // ---------------- квест ----------------
  async function loadQuest(keep) {
    const keepIds = keep && st.quest ? st.quest.tasks.map((x) => x.id) : null;
    const q = await fetchRound("quest", "/api/quest", keepIds);
    st.quest = { ...q, i: 0, score: 0, picked: null, t0: Date.now() };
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
        ${task.evidence ? card(task.evidence) : ""}<button class="btn" id="qNext">${esc(t("g_next"))}</button>`;
      bindCards($("#qres"));
      $("#qNext").onclick = () => { q.i += 1; q.picked = null; drawQuest(); };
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

  applyLang(); route(); loadMeta(); waitReady();
})();
