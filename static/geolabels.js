/* Атласные подписи природной географии для карты эпох (подложка-рельеф без современных подписей):
   моря и озёра, реки, горы, пустыни и степи — то, что было и в прошлом; города и границы не подписываются.
   Координаты — приблизительные точки подписи (центр объекта или участок русла). Три языка. */
(() => {
  const G = [
    // моря и озёра
    ["water", 42.5, 50.8, "Каспий теңізі", "Каспийское море", "Caspian Sea"],
    ["water", 45.4, 59.6, "Арал теңізі", "Аральское море", "Aral Sea"],
    ["water", 46.55, 74.9, "Балқаш көлі", "оз. Балхаш", "Lake Balkhash"],
    ["water", 46.15, 81.75, "Алакөл", "Алаколь", "Alakol"],
    ["water", 42.45, 77.3, "Ыстықкөл", "Иссык-Куль", "Issyk-Kul"],
    ["water", 48.0, 84.0, "Зайсан", "Зайсан", "Zaysan"],
    // реки
    ["river", 45.15, 64.6, "Сырдария", "Сырдарья", "Syr Darya"],
    ["river", 41.3, 61.3, "Әмудария", "Амударья", "Amu Darya"],
    ["river", 44.6, 76.2, "Іле", "Или", "Ili"],
    ["river", 51.5, 77.6, "Ертіс", "Иртыш", "Irtysh"],
    ["river", 53.4, 69.2, "Есіл", "Ишим", "Ishim"],
    ["river", 49.8, 51.6, "Жайық", "Урал", "Ural"],
    ["river", 43.95, 72.9, "Шу", "Чу", "Chu"],
    // горы
    ["mount", 41.9, 79.6, "Тянь-Шань", "Тянь-Шань", "Tian Shan"],
    ["mount", 49.4, 87.0, "Алтай", "Алтай", "Altai"],
    ["mount", 48.9, 66.5, "Ұлытау", "Улытау", "Ulytau"],
    ["mount", 43.7, 69.2, "Қаратау", "Каратау", "Karatau"],
    ["mount", 45.2, 80.4, "Жетісу Алатауы", "Джунгарский Алатау", "Dzungarian Alatau"],
    ["mount", 48.6, 58.6, "Мұғалжар", "Мугалжары", "Mugalzhar"],
    // пустыни и степи
    ["land", 49.4, 73.3, "Сарыарқа", "Сарыарка", "Saryarka"],
    ["land", 42.3, 64.3, "Қызылқұм", "Кызылкум", "Kyzylkum"],
    ["land", 43.6, 56.3, "Үстірт", "Устюрт", "Ustyurt"],
    ["land", 46.1, 69.6, "Бетпақдала", "Бетпак-Дала", "Betpak-Dala"],
    ["land", 44.9, 69.8, "Мойынқұм", "Мойынкум", "Moyynkum"],
    ["land", 46.6, 62.5, "Арал Қарақұмы", "Приаральские Каракумы", "Aral Karakum"],
  ];
  const IDX = { kk: 3, ru: 4, en: 5 };
  let markers = [];
  window.MuraGeo = {
    attach(map, lang) {
      if (!window.L || markers.length) return;
      map.createPane("geo");
      const pane = map.getPane("geo");
      pane.style.zIndex = 350;            // над подложкой и границами, под метками памятников
      pane.style.pointerEvents = "none";
      markers = G.map((g) => L.marker([g[1], g[2]], { pane: "geo", interactive: false, keyboard: false,
        icon: L.divIcon({ className: `geo-label geo-${g[0]}`, html: `<span>${g[IDX[lang] || 4]}</span>`, iconSize: [0, 0] }) }).addTo(map));
    },
    lang(lang) {
      markers.forEach((m, i) => { const el = m.getElement(); if (el) el.querySelector("span").textContent = G[i][IDX[lang] || 4]; });
    },
  };
})();
