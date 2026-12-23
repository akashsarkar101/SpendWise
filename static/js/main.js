// "See how it works" video modal (landing page).
(function () {
    const openButton = document.getElementById("how-it-works-button");
    const modal = document.getElementById("how-it-works-modal");

    if (!openButton || !modal) return;

    const closeButton = modal.querySelector(".modal-close");
    const video = modal.querySelector(".modal-video iframe");
    const videoSrc = video ? video.dataset.src : "";
    let previousFocus = null;

    function openModal() {
        previousFocus = document.activeElement;

        if (video && videoSrc) {
            video.src = videoSrc;
        }

        modal.hidden = false;
        modal.classList.add("is-open");
        document.body.classList.add("modal-open");
        closeButton.focus();
    }

    function closeModal() {
        modal.classList.remove("is-open");
        modal.hidden = true;
        document.body.classList.remove("modal-open");

        // Reset the iframe so the video stops playing in the background.
        if (video) {
            video.src = "about:blank";
        }

        if (previousFocus && typeof previousFocus.focus === "function") {
            previousFocus.focus();
        }
    }

    openButton.addEventListener("click", openModal);
    closeButton.addEventListener("click", closeModal);

    // Clicking the backdrop (outside the dialog) closes the modal.
    modal.addEventListener("click", function (event) {
        if (event.target === modal) {
            closeModal();
        }
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && modal.classList.contains("is-open")) {
            closeModal();
        }
    });
})();
