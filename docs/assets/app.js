// 공통 화면 도우미. 페이지마다 render(market, data) 를 정의하고 RC.start(파일명, render) 를 부른다.
const RC = (() => {
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const fmt = (v, d = 0) => v == null ? "–" : Number(v).toFixed(d);
  const charts = {};
  const ZONES = [[0, 5, "극단적 공포"], [5, 20, "공포"], [20, 80, "중간"], [80, 95, "탐욕"], [95, 100, "극단적 탐욕"]];
  const stageClass = s => (s || "").includes("공포") ? "fear" : (s || "").includes("탐욕") ? "greed" : "";
  const tempColor = v => v == null ? "transparent" : v >= 80 ? css("--greed") : v <= 20 ? css("--fear") : css("--neutral");

  function nav(active) {
    const items = [["index.html", "공통"], ["equity.html", "주식"], ["credit.html", "크레딧"]];
    document.getElementById("nav").innerHTML = `<span class="brand">Risk &amp; Cycle</span>` +
      items.map(([h, t]) => `<a href="${h}" class="${h === active ? "on" : ""}">${t}</a>`).join("");
  }

  function meter(el, v) {
    const cols = [css("--fear"), css("--fear-bg"), css("--grid"), css("--greed-bg"), css("--greed")];
    el.innerHTML = `<div class="zones">${ZONES.map(([a, b], i) =>
      `<span style="width:${b - a}%;background:${cols[i]}"></span>`).join("")}</div>
      ${v == null ? "" : `<div class="pin" style="left:${v}%" aria-label="현재 ${fmt(v)}"></div>`}
      <div class="ticks"><span>← 공포 (0)</span><span>중간</span><span>탐욕 (100) →</span></div>`;
  }

  function thermo(v) {
    return `${fmt(v)}<span class="thermo"><i style="width:${v ?? 0}%;background:${tempColor(v)}"></i></span>`;
  }

  const base = () => ({
    responsive: true, maintainAspectRatio: false, animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: { legend: { display: false }, tooltip: { callbacks: {} } },
    scales: {
      x: { ticks: { color: css("--muted"), maxTicksLimit: innerWidth < 760 ? 4 : 8, maxRotation: 0,
                    callback(v) { const l = this.getLabelForValue(v); return this.chart.data.labels.length < 60 ? l : l.slice(0, 4); } }, grid: { display: false } },
      y: { ticks: { color: css("--muted") }, grid: { color: css("--grid") } },
    },
    elements: { point: { radius: 0, hoverRadius: 4 }, line: { borderWidth: 2, tension: 0 } },
  });

  // 0~100 온도 차트의 공포·탐욕 구간 띠
  const zoneBands = {
    id: "zones",
    beforeDatasetsDraw(c) {
      const { ctx, chartArea: a, scales: { y } } = c;
      const band = (lo, hi, col) => { const t = y.getPixelForValue(hi), b = y.getPixelForValue(lo);
        ctx.fillStyle = col; ctx.fillRect(a.left, t, a.width, b - t); };
      ctx.save();
      band(0, 20, css("--fear-bg")); band(80, 100, css("--greed-bg"));
      ctx.fillStyle = css("--muted"); ctx.font = "11px sans-serif";
      ctx.fillText("탐욕", a.left + 6, y.getPixelForValue(100) + 12);
      ctx.fillText("공포", a.left + 6, y.getPixelForValue(0) - 5);
      ctx.restore();
    },
  };

  function draw(id, cfg) { charts[id]?.destroy(); charts[id] = new Chart(document.getElementById(id), cfg); }

  function tempChart(id, labels, datasets, legend = false) {
    const o = base();
    o.scales.y.min = 0; o.scales.y.max = 100;
    if (legend) o.plugins.legend = { display: true, position: "top", align: "start",
      labels: { color: css("--text"), boxWidth: 14, boxHeight: 2 } };
    o.plugins.tooltip.callbacks.label = c => `${c.dataset.label || "온도"} ${fmt(c.parsed.y)}`;
    draw(id, { type: "line", options: o, plugins: [zoneBands], data: { labels, datasets } });
  }

  function lineChart(id, labels, data, label, color) {
    const o = base();
    o.plugins.tooltip.callbacks.label = c => `${label} ${fmt(c.parsed.y, 2)}`;
    draw(id, { type: "line", options: o, data: { labels, datasets: [{ data, label, borderColor: color, borderWidth: 1.5, spanGaps: true }] } });
  }

  // 지표 표: 행을 누르면 그 아래에 값·온도 추이 그래프가 열린다
  function indicatorTable(el, rows, dates = []) {
    el.innerHTML = `<tr><th>지표 <span class="small">(눌러서 추이 보기)</span></th><th class="hide-m">블록</th><th class="num">최근값</th><th class="num">온도</th></tr>` +
      rows.map((i, n) => `<tr class="ind" data-n="${n}" tabindex="0" aria-expanded="false"><td><span class="caret">▸</span> ${i.name}${i.score ? "" : ' <span class="pill">표시만</span>'}
          <div class="small hide-m">${i.why} · ${i.source}</div></td>
        <td class="hide-m">${i.block}</td>
        <td class="num">${fmt(i.value, 2)} ${i.unit}<div class="small">${i.date}</div></td>
        <td class="num">${i.score ? thermo(i.temp) : "–"}</td></tr>`).join("");
    const toggle = tr => {
      const open = tr.getAttribute("aria-expanded") === "true";
      tr.setAttribute("aria-expanded", !open);
      if (open) { tr.nextElementSibling?.classList.contains("detail") && tr.nextElementSibling.remove(); return; }
      const i = rows[+tr.dataset.n], h = i.hist || {}, id = `${el.id}-${i.key}`;
      const first = (h.value || []).findIndex(v => v != null);
      if (first < 0) return;
      const lab = dates.slice(first), val = h.value.slice(first), tmp = (h.temp || []).slice(first);
      const hasT = i.score && tmp.some(v => v != null);
      const d = document.createElement("tr");
      d.className = "detail";
      d.innerHTML = `<td colspan="4"><div class="small only-m">${i.why} · ${i.source}</div>
        <div class="grid ${hasT ? "g2e" : ""}">
          <div><div class="dlabel">값 (${i.unit || "지수"})</div><div class="chart sm"><canvas id="${id}-v" role="img" aria-label="${i.name} 값 추이"></canvas></div></div>
          ${hasT ? `<div><div class="dlabel">온도 (0–100, 높을수록 탐욕) · 이 지표는 값이 ${i.hot > 0 ? "오를수록" : "내릴수록"} 온도가 올라갑니다</div><div class="chart sm"><canvas id="${id}-t" role="img" aria-label="${i.name} 온도 추이"></canvas></div></div>` : ""}
        </div></td>`;
      tr.after(d);
      lineChart(`${id}-v`, lab, val, i.unit || "값", css("--s1"));
      if (hasT) tempChart(`${id}-t`, lab, [{ data: tmp, label: "온도", borderColor: css("--text"), borderWidth: 1.5 }]);
    };
    el.onclick = e => { const tr = e.target.closest("tr.ind"); tr && toggle(tr); };
    el.onkeydown = e => { const tr = e.target.closest("tr.ind"); if (tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); toggle(tr); } };
  }

  async function start(file, render) {
    nav(location.pathname.split("/").pop() || "index.html");
    const d = await fetch(`data/${file}`).then(r => r.json());
    document.getElementById("demo").hidden = !d.demo;
    document.getElementById("asof").textContent = `갱신 ${d.generated}`;
    const f = document.getElementById("failed");
    if (f) { f.textContent = d.failed?.length ? "수집 실패: " + d.failed.join(" · ") : ""; const c = f.closest(".card"); if (c && !d.failed?.length) c.hidden = true; }
    const tabs = document.getElementById("tabs");
    const markets = Object.keys(d.markets || {});
    if (!markets.length) { render(null, d); return; }
    tabs.innerHTML = markets.map(m => `<button role="tab" data-m="${m}">${m === "US" ? "미국" : "한국"}</button>`).join("");
    const pick = m => { tabs.querySelectorAll("button").forEach(b => b.setAttribute("aria-selected", b.dataset.m === m));
      localStorage.setItem("rc-market", m); render(m, d); };
    tabs.onclick = e => e.target.dataset.m && pick(e.target.dataset.m);
    const saved = localStorage.getItem("rc-market");
    pick(markets.includes(saved) ? saved : markets[0]);
  }

  return { css, fmt, meter, thermo, tempChart, lineChart, indicatorTable, start, stageClass };
})();
