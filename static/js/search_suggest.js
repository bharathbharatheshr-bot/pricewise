// search_suggest.js - Fetches up to 5 live autocomplete suggestions from /suggest
document.addEventListener("DOMContentLoaded", function () {
    const form = document.querySelector(".pw-search-form");
    const input = document.getElementById("pw-search-input");
    const list = document.getElementById("pw-suggest-list");
    if (!form || !input || !list) {
        return;
    }

    const maxLen = parseInt(input.getAttribute("maxlength") || "60", 10);
    let timerId = null;
    let activeController = null;

    function hideSuggestions() {
        list.innerHTML = "";
        list.classList.add("d-none");
        input.setAttribute("aria-expanded", "false");
    }

    function renderSuggestions(items) {
        list.innerHTML = "";
        if (!Array.isArray(items) || items.length === 0) {
            hideSuggestions();
            return;
        }

        items.slice(0, 5).forEach(function (name) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "list-group-item list-group-item-action pw-suggest-item";
            btn.setAttribute("role", "option");
            btn.textContent = name;
            btn.addEventListener("click", function () {
                input.value = name;
                hideSuggestions();
                form.submit();
            });
            list.appendChild(btn);
        });

        list.classList.remove("d-none");
        input.setAttribute("aria-expanded", "true");
    }

    input.addEventListener("input", function () {
        const keyword = input.value.trim().slice(0, maxLen);
        if (timerId) {
            clearTimeout(timerId);
        }
        if (!keyword) {
            if (activeController) {
                activeController.abort();
            }
            hideSuggestions();
            return;
        }

        timerId = setTimeout(function () {
            if (activeController) {
                activeController.abort();
            }
            activeController = new AbortController();

            fetch("/suggest?q=" + encodeURIComponent(keyword), {
                signal: activeController.signal
            })
                .then(function (resp) {
                    if (!resp.ok) {
                        return { suggestions: [] };
                    }
                    return resp.json();
                })
                .then(function (data) {
                    renderSuggestions(data.suggestions || []);
                })
                .catch(function (err) {
                    if (err && err.name !== "AbortError") {
                        hideSuggestions();
                    }
                });
        }, 220);
    });

    input.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            hideSuggestions();
        }
    });

    document.addEventListener("click", function (event) {
        if (!form.contains(event.target)) {
            hideSuggestions();
        }
    });
});
