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
          const url = new URL(window.location.href);
          url.searchParams.set("tab", selectedView);
          window.history.replaceState(null, "", url);
        });
      });
    });
  }

});
