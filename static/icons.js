/* Набор значков Mura AI: линейные, 24×24, толщина 1.6, цвет — currentColor (наследуют цвет текста).
   Нарисованы для проекта; эмодзи в интерфейсе автоматически заменяются этими значками (iconify),
   поэтому тексты переводов не меняются, а новые элементы (ответы, вердикты, всплывающие окна) — тоже со значками. */
(() => {
  const P = {
    chat: '<path d="M4 5h16v11H9.5L4 20z"/><path d="M8 9.5h8M8 12.5h5"/>',
    map: '<path d="M3 6.5l6-2.5 6 2.5 6-2.5v13.5l-6 2.5-6-2.5-6 2.5z"/><path d="M9 4v13.5M15 6.5V20"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.6v.01"/>',
    shield: '<path d="M12 3l8 3v6c0 4.6-3.4 8-8 9-4.6-1-8-4.4-8-9V6z"/><path d="M8.6 12.2l2.4 2.4 4.4-4.8"/>',
    bot: '<rect x="5" y="8" width="14" height="11" rx="2.5"/><path d="M12 4.5V8M9.5 12.8v.01M14.5 12.8v.01M9.5 16h5"/>',
    note: '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 11h7M9 14.5h7M9 18h4"/>',
    phone: '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 17.6h2"/>',
    compass: '<circle cx="12" cy="12" r="9"/><path d="M15.6 8.4l-2.2 5-5 2.2 2.2-5z"/>',
    dice: '<rect x="4.5" y="4.5" width="15" height="15" rx="3"/><path d="M9 9v.01M15 15v.01M12 12v.01M15 9v.01M9 15v.01" stroke-width="2.4"/>',
    check: '<circle cx="12" cy="12" r="9"/><path d="M8 12.4l2.7 2.7L16 9.8"/>',
    cross: '<circle cx="12" cy="12" r="9"/><path d="M9.2 9.2l5.6 5.6M14.8 9.2l-5.6 5.6"/>',
    quill: '<path d="M19.5 4.5C12 5 7 10 6 18.5"/><path d="M19.5 4.5c-.5 6-4.5 10.5-11 11.5M6 18.5L4.5 21"/>',
    question: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1.1.9-1.1 1.6v.6M12 16.9v.01"/>',
    bolt: '<path d="M13 3L5.5 13.5H11l-1 7.5 7.5-10.5H12z"/>',
    mountain: '<path d="M3 19l6-10 4 6 2.5-3.5L21 19z"/><path d="M7.4 11.7l1.6 1.3 1.4-1.2"/>',
    dot: '<circle cx="12" cy="12" r="4"/>',
    mosque: '<path d="M5 20v-7.5C5 9 8 6.5 12 6.5s7 2.5 7 6V20"/><path d="M12 6.5V3.5M3 20h18M10 20v-3.5a2 2 0 0 1 4 0V20"/>',
    sound: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a7.8 7.8 0 0 1 0 11"/>',
    pin: '<path d="M12 21s-6-6-6-10.6a6 6 0 0 1 12 0C18 15 12 21 12 21z"/><circle cx="12" cy="10.2" r="2.2"/>',
    scroll: '<path d="M8 4h10a2 2 0 0 1 2 2v1.5h-4M8 4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h9a2 2 0 0 0 2-2V7.5M8 4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2"/><path d="M12.5 10h4M12.5 13.5h4"/>',
    refresh: '<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 4.5v4.2h-4.2"/>',
    warn: '<path d="M12 4l9 16H3z"/><path d="M12 10v4.2M12 17v.01"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="1.5"/><path d="M15 9V5.5A1.5 1.5 0 0 0 13.5 4h-8A1.5 1.5 0 0 0 4 5.5v8A1.5 1.5 0 0 0 5.5 15H9"/>',
    balance: '<path d="M12 4v16M8 20h8M5 7.5h14M5 7.5l-2.5 6a2.8 2.8 0 0 0 5 0zM19 7.5l-2.5 6a2.8 2.8 0 0 0 5 0z"/>',
    medal: '<circle cx="12" cy="15" r="5"/><path d="M8.6 11.3L6 3.5h4l2 4 2-4h4l-2.6 7.8M12 13v4"/>',
    trophy: '<path d="M8 4h8v5.5a4 4 0 0 1-8 0z"/><path d="M8 6H5a3 3 0 0 0 3 4M16 6h3a3 3 0 0 1-3 4M12 13.5V17M8 20.5h8M10 17h4v3.5h-4z"/>',
    route: '<circle cx="5.5" cy="18" r="2"/><circle cx="18.5" cy="6" r="2"/><path d="M7.5 18c4 0 3-6 6-6s2-6 3-6" stroke-dasharray="2.2 2.4"/>',
    yurt: '<path d="M3 20h18M5 20v-6.5l7-5.5 7 5.5V20M5 13.5h14M12 8V4.5M10 20v-3.5h4V20"/>',
    bow: '<path d="M6 3.5c8.5 2 13 7.5 14.5 15"/><path d="M6 3.5l14.5 15" stroke-dasharray="1.4 1.8"/><path d="M4 20.5L15 9.5M15 9.5h-3.6M15 9.5v3.6"/>',
    lamp: '<path d="M9.2 17.5h5.6M10 20.5h4M12 3a6 6 0 0 0-4 10.4c.7.7 1.2 1.6 1.2 2.6v1.5h5.6V16c0-1 .5-1.9 1.2-2.6A6 6 0 0 0 12 3z"/>',
    download: '<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 20h14"/>',
    column: '<path d="M4 20h16M5 17h14M4.5 8.5h15L12 4z"/><path d="M7 8.5V17M12 8.5V17M17 8.5V17"/>',
    stop: '<rect x="7" y="7" width="10" height="10" rx="1.5"/>',
    play: '<path d="M8 5.5l11 6.5-11 6.5z"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.4 2.5 3.6 5.5 3.6 9s-1.2 6.5-3.6 9c-2.4-2.5-3.6-5.5-3.6-9S9.6 5.5 12 3z"/>',
    flame: '<path d="M12 3c1 3.2 5 5.2 5 10a5 5 0 0 1-10 0c0-2.4 1.3-4 2.5-5 .1 1.9.9 3 2 3.2C11.1 8.5 10.6 5.6 12 3z"/>',
    timer: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.6 2M9.5 3h5"/>',
  };
  // эмодзи интерфейса → значок
  const E = {
    "💬": "chat", "🗺️": "map", "🗺": "map", "ℹ️": "info", "ℹ": "info", "🛡️": "shield", "🛡": "shield", "🤖": "bot",
    "📝": "note", "📱": "phone", "🧭": "compass", "🎲": "dice", "✅": "check", "❌": "cross", "🟠": "quill", "❔": "question",
    "⚡": "bolt", "🏔": "mountain", "🏔️": "mountain", "🔴": "dot", "🕌": "mosque", "🔊": "sound", "📍": "pin", "📜": "scroll",
    "↻": "refresh", "⟳": "refresh", "⚠": "warn", "⚠️": "warn", "📋": "copy", "⚖": "balance", "⚖️": "balance",
    "🥇": "medal", "🥈": "medal", "🥉": "medal", "🏆": "trophy", "🐫": "route", "⛺": "yurt", "🏹": "bow", "💡": "lamp",
    "⬇": "download", "⬇️": "download", "🏛": "column", "🏛️": "column", "⏹": "stop", "▶": "play", "▶️": "play",
    "🌐": "globe", "🔥": "flame", "⏱": "timer", "⏱️": "timer", "🔎": "compass", "📁": "scroll", "📚": "scroll", "🎮": "dice",
  };
  const MEDAL = { "🥇": "m-gold", "🥈": "m-silver", "🥉": "m-bronze" };
  const svg = (name, extra = "") => `<svg class="ico ico-${name}${extra}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name]}</svg>`;
  const keys = Object.keys(E).sort((a, b) => b.length - a.length).map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const RX = new RegExp(`(${keys.join("|")})\\s?`, "gu");
  const SKIP = "script, style, textarea, input, select, option, svg, canvas, code, pre, .leaflet-tile-pane";

  function iconifyNode(node) {
    const text = node.data;
    RX.lastIndex = 0;
    if (!RX.test(text)) return;
    const parent = node.parentElement;
    if (!parent || parent.closest(SKIP) || parent.isContentEditable) return;
    const frag = document.createDocumentFragment();
    let last = 0; RX.lastIndex = 0; let m;
    while ((m = RX.exec(text))) {
      if (m.index > last) frag.append(text.slice(last, m.index));
      const emo = m[1];
      const span = document.createElement("span");
      span.className = "ico-wrap";
      span.innerHTML = svg(E[emo], MEDAL[emo] ? " " + MEDAL[emo] : "");
      frag.append(span, m[0].length > emo.length ? " " : "");
      last = m.index + m[0].length;
    }
    if (last < text.length) frag.append(text.slice(last));
    node.replaceWith(frag);
  }
  function iconify(root) {
    if (!root) return;
    if (root.nodeType === 3) { iconifyNode(root); return; }
    if (root.nodeType !== 1 || root.closest?.(SKIP)) return;
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = []; while (walk.nextNode()) nodes.push(walk.currentNode);
    nodes.forEach(iconifyNode);
  }
  window.MuraIcons = { svg, iconify };
  const start = () => {
    iconify(document.body);
    new MutationObserver((muts) => {
      for (const mu of muts) {
        if (mu.type === "characterData") iconify(mu.target);
        else mu.addedNodes.forEach((n) => iconify(n));
      }
    }).observe(document.body, { childList: true, subtree: true, characterData: true });
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
