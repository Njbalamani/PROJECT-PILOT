(() => {
  const defaults = {
    color: '#d7dee9',
    font: { family: 'Segoe UI, Inter, sans-serif', size: 11 },
  };
  if (window.Chart) {
    Chart.defaults.color = defaults.color;
    Chart.defaults.font.family = defaults.font.family;
    Chart.defaults.font.size = defaults.font.size;
  }

  window.PPChart = (canvasId, config) => {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !window.Chart) return null;
    const merged = {
      ...config,
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: '#a9b6cc', boxWidth: 12 } },
          tooltip: { backgroundColor: '#101a30', borderColor: 'rgba(212,175,55,.35)', borderWidth: 1 },
          ...(config.options?.plugins || {}),
        },
        scales: {
          x: { grid: { color: 'rgba(255,255,255,.05)' }, ticks: { color: '#8997b0' } },
          y: { grid: { color: 'rgba(255,255,255,.05)' }, ticks: { color: '#8997b0' }, beginAtZero: true },
          ...(config.options?.scales || {}),
        },
        ...(config.options || {}),
      },
    };
    return new Chart(canvas, merged);
  };
})();
