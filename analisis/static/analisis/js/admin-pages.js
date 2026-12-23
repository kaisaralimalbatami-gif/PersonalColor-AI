document.addEventListener("DOMContentLoaded", function () {
  const search = document.getElementById("user-search");
  if (search) {
    const list = document.getElementById("users-list");
    const count = document.getElementById("users-count");
    const empty = document.getElementById("users-empty");
    const initialTotal = list.querySelectorAll("[data-user-row]").length;

    function updateUsers() {
      const query = search.value.trim().toLocaleLowerCase("id");
      let visible = 0;
      list.querySelectorAll("[data-user-row]").forEach(function (row) {
        const matches = row.textContent.toLocaleLowerCase("id").includes(query);
        row.hidden = !matches;
        if (matches) visible += 1;
      });
      count.textContent = visible + " dari " + list.querySelectorAll("[data-user-row]").length + " rekaman";
      empty.hidden = visible !== 0;
      if (!query && list.querySelectorAll("[data-user-row]").length === initialTotal) {
        count.textContent = initialTotal + " dari " + initialTotal + " rekaman";
      }
    }

    search.addEventListener("input", updateUsers);
  }

  document.addEventListener("submit", function (event) {
    const form = event.target.closest("[data-confirm-delete]");
    if (form && !window.confirm(form.dataset.confirmDelete)) event.preventDefault();
  });

  const seasonButtons = document.querySelectorAll("[data-season-select]");
  if (seasonButtons.length) {
    function selectSeason(key) {
      seasonButtons.forEach(function (button) {
        const selected = button.dataset.seasonSelect === key;
        button.classList.toggle("is-selected", selected);
        button.setAttribute("aria-pressed", String(selected));
      });
      document.querySelectorAll("[data-reference-season]").forEach(function (section) {
        section.hidden = section.dataset.referenceSeason !== key;
      });
      const url = new URL(window.location.href);
      url.searchParams.set("season", key);
      window.history.replaceState(null, "", url);
    }

    const activeSeason = document.querySelector("[data-reference-season]:not([hidden])");
    if (activeSeason) {
      selectSeason(activeSeason.dataset.referenceSeason);
    }

    seasonButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        selectSeason(button.dataset.seasonSelect);
      });
    });

    document.querySelectorAll("[data-reference-season]").forEach(function (section) {
      section.querySelectorAll("[data-reference-tab]").forEach(function (tab) {
        tab.addEventListener("click", function () {
          const selectedView = tab.dataset.referenceTab;
          section.querySelectorAll("[data-reference-tab]").forEach(function (otherTab) {
            const selected = otherTab === tab;
            otherTab.classList.toggle("is-active", selected);
            otherTab.setAttribute("aria-selected", String(selected));
          });
          section.querySelectorAll("[data-reference-view]").forEach(function (view) {
            view.hidden = view.dataset.referenceView !== selectedView;
          });
        });
      });
    });
  }

  const rangeButtons = document.querySelectorAll("[data-stat-range]");
  if (rangeButtons.length) {
    const chart = document.querySelector("[data-stat-chart]");
    const columns = Array.from(chart.querySelectorAll(".bar-column"));
    const yLabels = Array.from(document.querySelectorAll(".bar-chart__y span"));
    const subtitle = document.querySelector("[data-chart-subtitle]");
    const average = document.querySelector("[data-average]");
    const averageUnit = document.querySelector("[data-average-unit]");
    const title = document.getElementById("trend-title");
    const labels = {
      monthly: ["Okt", "Nov", "Des", "Jan", "Feb", "Mar"],
      daily: ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab"],
    };
    const scaleLabels = {
      monthly: ["1000", "750", "500", "250", "0"],
      daily: ["200", "150", "100", "50", "0"],
    };

    function setRange(range) {
      const maximum = range === "monthly" ? 1000 : 200;
      rangeButtons.forEach(function (button) {
        button.setAttribute("aria-pressed", String(button.dataset.statRange === range));
      });
      columns.forEach(function (column, index) {
        const value = Number(column.dataset[range === "monthly" ? "month" : "day"]);
        column.querySelector("span").textContent = value;
        column.querySelector("i").style.setProperty("--bar-height", (value / maximum * 100) + "%");
        column.querySelector("small").textContent = labels[range][index];
      });
      yLabels.forEach(function (label, index) {
        label.textContent = scaleLabels[range][index];
      });
      chart.setAttribute("aria-label", range === "monthly" ? "Grafik contoh analisis bulanan" : "Grafik contoh analisis harian");
      title.textContent = range === "monthly" ? "Tren analisis bulanan" : "Tren analisis harian";
      subtitle.textContent = range === "monthly" ? "Jumlah foto yang berhasil diproses" : "Jumlah foto yang berhasil diproses setiap hari";
      average.textContent = range === "monthly" ? "692" : "143";
      averageUnit.textContent = range === "monthly" ? "/bulan" : "/hari";
    }

    rangeButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        setRange(button.dataset.statRange);
      });
    });
  }
});
