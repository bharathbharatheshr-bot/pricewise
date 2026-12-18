// price_chart.js - Renders the responsive Chart.js price history line chart
document.addEventListener("DOMContentLoaded", function () {
    const dataElement = document.getElementById("price-history-data");
    const canvas = document.getElementById("priceHistoryChart");
    if (!dataElement || !canvas || typeof Chart === "undefined") {
        return;
    }

    const historyData = JSON.parse(dataElement.textContent);
    const inrFormatter = new Intl.NumberFormat("en-IN", {
        maximumFractionDigits: 0
    });

    new Chart(canvas, {
        type: "line",
        data: {
            labels: historyData.labels,
            datasets: historyData.datasets
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: {
                mode: "index",
                intersect: false
            },
            plugins: {
                legend: {
                    display: true,
                    position: "top",
                    labels: {
                        usePointStyle: true,
                        padding: 16,
                        color: "#17253d"
                    }
                },
                tooltip: {
                    callbacks: {
                        label: function (context) {
                            const val = context.parsed.y;
                            if (val === null || val === undefined) {
                                return context.dataset.label + ": N/A";
                            }
                            return context.dataset.label + ": ₹" + inrFormatter.format(val);
                        }
                    }
                }
            },
            scales: {
                x: {
                    title: {
                        display: true,
                        text: "Date",
                        color: "#0b2e6f",
                        font: {
                            weight: "600"
                        }
                    },
                    grid: {
                        display: false
                    },
                    ticks: {
                        color: "#475569",
                        maxRotation: 45,
                        autoSkip: true
                    }
                },
                y: {
                    title: {
                        display: true,
                        text: "Price (₹)",
                        color: "#0b2e6f",
                        font: {
                            weight: "600"
                        }
                    },
                    grid: {
                        color: "#eaf2ff"
                    },
                    ticks: {
                        color: "#475569",
                        callback: function (value) {
                            return "₹" + inrFormatter.format(value);
                        }
                    }
                }
            }
        }
    });
});
