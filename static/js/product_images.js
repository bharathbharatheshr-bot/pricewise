// product_images.js - Falls back to the category icon if a product image fails to load
document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("img[data-fallback-src]").forEach(function (img) {
        img.addEventListener("error", function () {
            const fallback = img.getAttribute("data-fallback-src");
            if (fallback && img.getAttribute("src") !== fallback) {
                img.setAttribute("src", fallback);
                img.classList.remove("pw-product-thumb", "pw-detail-product-img");
                img.classList.add(
                    img.closest(".pw-detail-icon-box")
                        ? "pw-detail-cat-img"
                        : "pw-product-thumb-fallback"
                );
            }
        });
    });
});
