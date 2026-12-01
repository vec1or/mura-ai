/* Лёгкое движение Mura AI: звёзды над степью, плавное появление разделов, объём карточек при наведении.
   Всё отключается при «уменьшить движение» в системе и не мешает работе страницы без JS. */
(() => {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const fine = matchMedia("(hover: hover) and (pointer: fine)").matches;

  // звёзды над степью — в каждом герое; позиции случайные, но редкие и мелкие
  function sky(hero) {
    if (hero.querySelector(".sky")) return;
    const s = document.createElement("div"); s.className = "sky"; s.setAttribute("aria-hidden", "true");
    for (let i = 0; i < 26; i++) {
      const d = document.createElement("i");
      d.style.left = (Math.random() * 100).toFixed(2) + "%";
      d.style.top = (Math.random() * 62).toFixed(2) + "%";
      d.style.setProperty("--s", (1 + Math.random() * 1.6).toFixed(2) + "px");
      d.style.animationDelay = (-Math.random() * 7).toFixed(2) + "s";
      d.style.animationDuration = (4 + Math.random() * 5).toFixed(2) + "s";
      s.appendChild(d);
    }
    hero.prepend(s);
  }
  document.querySelectorAll(".hero").forEach(sky);

  if (reduce) return;
  document.documentElement.classList.add("motion");

  // плавное появление разделов при прокрутке (один раз)
  const io = new IntersectionObserver((es) => es.forEach((e) => {
    if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
  }), { rootMargin: "0px 0px -8% 0px", threshold: .08 });
  const watch = () => document.querySelectorAll("h2.sect, #colls, #disputes, .dyk, .steps, .play-tabs, .slider, .explore-grid, #library")
    .forEach((el) => { if (!el.classList.contains("rv")) { el.classList.add("rv"); io.observe(el); } });
  watch();
  // контент «О проекте» и «Исследовать» показывается позже — проверяем при смене раздела
  addEventListener("hashchange", () => setTimeout(watch, 50));

  // объём: карточка слегка поворачивается за курсором (до 5°) — только мышь, не тач
  if (!fine) return;
  const MAX = 5;
  document.addEventListener("pointermove", (e) => {
    const card = e.target.closest?.(".coll, .step");
    document.querySelectorAll(".tilt").forEach((c) => { if (c !== card) { c.classList.remove("tilt"); c.style.transform = ""; } });
    if (!card) return;
    const r = card.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
    card.classList.add("tilt");
    card.style.transform = `perspective(900px) rotateX(${(-y * MAX).toFixed(2)}deg) rotateY(${(x * MAX).toFixed(2)}deg) translateY(-3px)`;
    card.style.setProperty("--gx", ((x + .5) * 100).toFixed(1) + "%");
    card.style.setProperty("--gy", ((y + .5) * 100).toFixed(1) + "%");
  }, { passive: true });
  document.addEventListener("pointerleave", () => document.querySelectorAll(".tilt").forEach((c) => { c.classList.remove("tilt"); c.style.transform = ""; }));
})();
