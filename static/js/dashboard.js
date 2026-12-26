document.addEventListener("DOMContentLoaded", function () {

    // Mobile sidebar
    const menuToggle = document.getElementById("menuToggle");
    const sidebar = document.getElementById("sidebar");

    if (menuToggle && sidebar) {
        menuToggle.addEventListener("click", function () {
            sidebar.classList.toggle("open");
        });
    }

    // NGO food search
    const searchInput = document.getElementById("foodSearch");
    const foodCards = document.querySelectorAll(".food-card");
    const noResults = document.getElementById("noSearchResults");

    if (searchInput) {
        searchInput.addEventListener("input", function () {

            const searchValue = this.value.toLowerCase().trim();
            let visibleCount = 0;

            foodCards.forEach(function (card) {

                const content = card.dataset.search || "";

                if (content.includes(searchValue)) {
                    card.style.display = "";
                    visibleCount++;
                } else {
                    card.style.display = "none";
                }

            });

            if (noResults) {
                noResults.hidden = visibleCount !== 0;
            }

        });
    }

    // Calculate approaching food deadlines
    const deadlines = document.querySelectorAll(".deadline");
    const urgentCount = document.getElementById("urgentCount");

    let urgent = 0;

    deadlines.forEach(function (element) {

        const deadlineText = element.dataset.deadline;
        const deadline = new Date(deadlineText.replace(" ", "T"));
        const now = new Date();

        if (!isNaN(deadline.getTime())) {

            const difference = deadline - now;

            if (difference > 0 && difference <= 24 * 60 * 60 * 1000) {
                urgent++;
                element.style.color = "#c77a19";
                element.style.fontWeight = "700";
            }

        }

    });

    if (urgentCount) {
        urgentCount.textContent = urgent;
    }

});