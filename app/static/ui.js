const palette = [
  "#087f81",
  "#466bc1",
  "#e49c44",
  "#8466ab",
  "#75b8d1",
  "#ce5663",
  "#846343",
  "#4c9876",
  "#6554cf",
  "#71849b",
];
document
  .querySelectorAll(".ring i")
  .forEach((el, i) => (el.style.background = palette[i]));
document.querySelectorAll("canvas").forEach((canvas) => {
  const { labels, series, kind, unit } = JSON.parse(canvas.dataset.config);
  const ring = kind === "doughnut",
    horizontal = kind === "horizontal",
    line = kind === "line";
  const datasets = Object.entries(series).map(([label, data], i) => ({
    label,
    data,
    borderColor: ring ? "white" : palette[i],
    borderWidth: line || ring ? 2 : 0,
    backgroundColor: ring ? palette : line ? palette[i] + "16" : palette[i],
    fill: line && Object.keys(series).length === 1,
    tension: 0.22,
    pointRadius: labels.length > 20 ? 0 : 3,
    maxBarThickness: 28,
    borderRadius: line || ring ? 0 : 3,
  }));
  const valueAxis = {
    beginAtZero: !line,
    grid: { color: "#edf1f5" },
    ticks: {
      callback: (v) =>
        (unit === "$" ? "$" : "") +
        Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 2 }).format(v),
    },
  };
  const category = {
    grid: { display: false },
    ticks: { maxRotation: 0, maxTicksLimit: 8 },
  };
  new Chart(canvas, {
    type: horizontal ? "bar" : kind,
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      indexAxis: horizontal ? "y" : "x",
      plugins: {
        legend: {
          display: datasets.length > 1,
          position: "bottom",
          labels: { usePointStyle: true, boxHeight: 7 },
        },
      },
      scales: ring
        ? {}
        : {
            x: horizontal ? valueAxis : category,
            y: horizontal ? category : valueAxis,
          },
      ...(ring ? { cutout: "70%" } : {}),
    },
  });
});
document.querySelectorAll("th button").forEach((button) => {
  button.onclick = () => {
    const body = button.closest("table").tBodies[0],
      index = button.parentNode.cellIndex;
    const value = (row) =>
      row.cells[index]?.innerText.replaceAll(",", "") || "";
    button.desc = !button.desc;
    [...body.rows]
      .sort((a, b) => {
        const x = value(a),
          y = value(b);
        return (
          (button.desc ? -1 : 1) *
          (isNaN(x) || isNaN(y) ? x.localeCompare(y) : Number(x) - Number(y))
        );
      })
      .forEach((row) => body.append(row));
  };
});
document
  .querySelectorAll("form")
  .forEach((f) =>
    f.addEventListener(
      "submit",
      () => (f.querySelector("button").textContent = "Loading…"),
    ),
  );

if (document.querySelector("#live")) {
  const el = (id) => document.getElementById(id);
  let cursor = 0,
    timer,
    version = 0;
  function pause() {
    clearTimeout(timer);
    version++;
  }
  async function render(playing = false) {
    const current = version;
    const params = new URLSearchParams(
      new FormData(document.querySelector("form")),
    );
    params.set("cursor", cursor);
    try {
      const response = await fetch("/api/replay?" + params);
      const data = await response.json();
      if (current !== version) return;
      if (!response.ok) throw Error();
      if (!data.length) {
        el("clock").textContent = "End of selection";
        return;
      }
      el("clock").textContent = data[0].timestamp.replace("T", " ") + " UTC";
      el("live").replaceChildren();
      for (const row of data) {
        const tr = el("live").insertRow();
        for (const value of [
          row.name,
          row.meter_id,
          row.volume + " " + row.unit,
          row.flag,
        ])
          tr.insertCell().textContent = value;
      }
      if (playing)
        timer = setTimeout(() => {
          cursor++;
          render(true);
        }, 1000);
    } catch {
      el("clock").textContent = "Replay unavailable";
    }
  }
  el("play").onclick = () => {
    pause();
    render(true);
  };
  el("pause").onclick = pause;
  el("reset").onclick = () => {
    pause();
    cursor = 0;
    render();
  };
  render();
}
