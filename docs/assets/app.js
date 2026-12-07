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

  // stages = [[경계, 이름], ...] (진자 원점수 단계). 없으면 백분위 기본 구간
  const zonesOf = stages => stages ? stages.map(([c], i) => [i ? stages[i - 1][0] : 0, Math.min(c, 100)]) : ZONES;
  function meter(el, v, stages) {
    const cols = [css("--fear"), css("--fear-bg"), css("--grid"), css("--greed-bg"), css("--greed")];
    el.innerHTML = `<div class="zones">${zonesOf(stages).map(([a, b], i) =>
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
                    callback(v) { const l = this.getLabelForValue(v); return (this.max - this.min) < 60 ? l : l.slice(0, 4); } }, grid: { display: false } },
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
      const [f, g] = c.options.plugins.zoneCut || [20, 80];
      band(0, f, css("--fear-bg")); band(g, 100, css("--greed-bg"));
      ctx.fillStyle = css("--muted"); ctx.font = "11px sans-serif";
      ctx.fillText("탐욕", a.left + 6, y.getPixelForValue(100) + 12);
      ctx.fillText("공포", a.left + 6, y.getPixelForValue(0) - 5);
      ctx.restore();
    },
  };

  function draw(id, cfg) {
    charts[id]?.destroy();
    const el = document.getElementById(id);
    charts[id] = new Chart(el, cfg);
    el.classList.add("zoomable"); el.title = "누르면 크게 보기";
    el.onclick = () => openZoom(cfg, el.getAttribute("aria-label") || "");
  }

  // ---------------------------------------------------------------- 크게 보기 + 구간 확대
  let big = null;
  function openZoom(cfg, title) {
    let dlg = document.getElementById("zoomDlg");
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.id = "zoomDlg";
      dlg.innerHTML = `<div class="zhead"><b id="zTitle"></b><button class="zclose" aria-label="닫기">✕</button></div>
        <div class="zbtns"><button data-y="5">5년</button><button data-y="10">10년</button><button data-y="20">20년</button><button data-y="0">전체</button></div>
        <div class="zchart"><canvas id="zCanvas"></canvas></div>
        <p class="small" id="zHelp"></p>`;
      document.body.append(dlg);
      dlg.querySelector(".zclose").onclick = () => dlg.close();
      dlg.addEventListener("click", e => { if (e.target === dlg) dlg.close(); });
      dlg.addEventListener("close", () => { big?.destroy(); big = null; });
      dlg.querySelector(".zbtns").onclick = e => {
        const y = e.target.dataset.y; if (y == null || !big) return;
        const n = big.data.labels.length;
        if (+y === 0) big.resetZoom(); else big.zoomScale("x", { min: Math.max(0, n - 12 * y), max: n - 1 }, "default");
      };
    }
    const touch = matchMedia("(pointer: coarse)").matches;
    dlg.querySelector("#zTitle").textContent = title;
    dlg.querySelector("#zHelp").textContent = touch
      ? "두 손가락으로 벌리면 확대, 한 손가락으로 끌면 좌우 이동. 위 버튼으로 기간 선택."
      : "보고 싶은 구간을 마우스로 끌어 선택하면 확대. 휠로 확대·축소, Shift+끌기로 좌우 이동. 위 버튼으로 기간 선택.";
    dlg.showModal();
    const o = base();
    o.scales.x.ticks.maxTicksLimit = innerWidth < 760 ? 5 : 12;
    o.scales.y = { ...o.scales.y, ...cfg.options.scales.y };
    o.plugins.legend = cfg.options.plugins.legend;
    o.plugins.tooltip = cfg.options.plugins.tooltip;
    o.plugins.zoom = {
      limits: { x: { minRange: 6 } },
      zoom: { mode: "x", wheel: { enabled: !touch }, pinch: { enabled: true },
              drag: { enabled: !touch, backgroundColor: "rgba(120,120,120,.15)" } },
      pan: { enabled: true, mode: "x", modifierKey: touch ? null : "shift" },
    };
    big = new Chart(document.getElementById("zCanvas"), {
      type: "line", options: o, plugins: cfg.plugins || [],
      data: { labels: cfg.data.labels, datasets: cfg.data.datasets.map(d => ({ ...d })) },
    });
  }

  function tempChart(id, labels, datasets, legend = false, cut = null) {
    const o = base();
    o.scales.y.min = 0; o.scales.y.max = 100;
    if (cut) o.plugins.zoneCut = cut;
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
      const c = i.calc, up = i.hot > 0;
      const calc = `<div class="calc"><b>온도 산식</b><ol>
        <li>값 = ${i.formula}. 매월 마지막 관측값을 씁니다(분기 지표는 새 값이 나올 때까지 최대 6개월 유지).</li>
        ${i.lags?.length ? `<li>발표 시차 반영: ${i.lags.join(", ")}. 날짜는 기준 기간이 아니라 처음 발표된 달입니다(과거 계산에 미래 정보가 섞이지 않도록).</li>` : ""}
        ${c ? `<li>백분위 = 지금 값 ${fmt(i.value, 2)}${i.unit}이 과거 ${c.n}개월(${c.from}~${c.to}) 중 몇 개월보다 높은가.
          ${c.below}개월보다 높음${c.equal ? ` (값이 같은 ${c.equal}개월은 절반만 셈)` : ""} → (${c.below}${c.equal ? ` + 0.5×${c.equal}` : ""}) ÷ ${c.n} × 100 = <b>${fmt(c.pct, 1)}</b></li>
        <li>온도 = ${up ? `백분위 그대로 (값이 오를수록 탐욕 쪽)` : `100 − 백분위 (값이 내릴수록 탐욕 쪽)`} = <b>${fmt(c.temp, 1)}</b></li>`
        : i.score ? `<li>이력이 60개월이 안 돼 아직 온도를 계산하지 않습니다.</li>` : `<li>표시용 지표라 온도를 계산하지 않습니다(점수에 미반영).</li>`}
        </ol><span class="small">과거 그래프의 온도도 매달 그 시점까지의 데이터만으로 같은 방식으로 계산했습니다(최소 60개월). 블록 온도 = 같은 블록 지표 온도의 평균.</span></div>`;
      d.innerHTML = `<td colspan="4"><div class="small only-m">${i.why} · ${i.source}</div>${calc}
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

  // 두 시계열 겹쳐 보기: 축을 하나로 두기 위해 각 선을 기간 내 최저=0·최고=100 으로 맞춘다
  function overlay(id, labels, sets) {
    const o = base();
    o.scales.y.min = 0; o.scales.y.max = 100;
    o.scales.y.ticks.callback = v => v === 0 ? "최저" : v === 100 ? "최고" : "";
    o.plugins.legend = { display: true, position: "top", align: "start", labels: { color: css("--text"), boxWidth: 14, boxHeight: 2 } };
    o.plugins.tooltip.callbacks.label = c => { const d = c.dataset, v = d.raw[c.dataIndex];
      return `${d.label}: ${v == null ? "–" : fmt(v, d.digits)}${d.unit ? " " + d.unit : ""}`; };
    draw(id, { type: "line", options: o, data: { labels, datasets: sets.map(x => ({
      label: x.label, data: x.norm, raw: x.raw, unit: x.unit, digits: x.digits, borderColor: x.color, borderWidth: 2, spanGaps: true })) } });
  }

  // 여러 선, 축 범위 지정 (예: 상관계수 −1~1). x 라벨이 날짜가 아닐 때 사용
  function multiLine(id, labels, sets, yMin, yMax, xTitle) {
    const o = base();
    o.scales.x.ticks.callback = function (v) { return this.getLabelForValue(v); };
    o.scales.x.ticks.maxTicksLimit = 12;
    o.scales.x.title = { display: !!xTitle, text: xTitle, color: css("--muted") };
    o.scales.y.min = yMin; o.scales.y.max = yMax;
    o.scales.y.grid.color = c => c.tick.value === 0 ? css("--muted") : css("--grid");
    o.plugins.legend = { display: true, position: "top", align: "start", labels: { color: css("--text"), boxWidth: 14, boxHeight: 2 } };
    o.plugins.tooltip.callbacks.title = c => `${c[0].label}개월 뒤`;
    o.plugins.tooltip.callbacks.label = c => `${c.dataset.label} ${fmt(c.parsed.y, 2)}`;
    o.elements.point.radius = 2;
    draw(id, { type: "line", options: o, data: { labels, datasets: sets.map(x => ({ ...x, borderWidth: 2, spanGaps: true })) } });
  }

  // 블록 온도 → 고유 온도 → 페이지 점수(백분위) 계산 과정을 실제 숫자로
  function calcCard(el, c, ownLabel) {
    if (!c || !c.blocks) { el.innerHTML = ""; return; }
    const f1 = v => v == null ? "–" : fmt(v, 1);
    const used = c.blocks.filter(b => b.value != null);
    const rows = c.blocks.map(b => {
      const ms = b.members.filter(x => x.temp != null);
      const expr = ms.length > 1 ? `(${ms.map(x => f1(x.temp)).join(" + ")}) ÷ ${ms.length}` : ms.length ? f1(ms[0].temp) : "자료 없음";
      return `<tr><td><b>${b.name}</b></td>
        <td>${b.members.map(x => `${x.name} <b>${f1(x.temp)}</b>`).join("<br>")}</td>
        <td class="num">${expr}<div><b>= ${f1(b.value)}</b></div></td></tr>`;
    }).join("");
    const p = c.pct;
    el.innerHTML = `<p class="small">기준월 ${c.date}. 지표 온도(0–100)는 아래 지표 표에서 줄을 누르면 산식을 볼 수 있습니다. 표시만 하는 지표(HY·IG OAS 등)는 계산에 들어가지 않습니다.</p>
      <div class="scroll"><table><tr><th>블록</th><th>구성 지표 · 온도</th><th class="num">블록 온도 = 평균</th></tr>${rows}</table></div>
      <ol class="calc">
        <li>${ownLabel} = 블록 온도의 평균 = (${used.map(b => f1(b.value)).join(" + ")}) ÷ ${used.length} = <b>${f1(c.own)}</b> (원점수)</li>
        ${p ? `<li>페이지 점수(백분위) = 원점수 ${f1(c.own)}가 과거 ${p.n}개월(${p.from}~${p.to}) 중 ${p.below}개월보다 높음 → ${p.below}${p.equal ? ` + 0.5×${p.equal}` : ""} ÷ ${p.n} × 100 = <b>${f1(p.pct)}</b></li>` : ""}
      </ol>`;
  }

  return { overlay, calcCard, multiLine, css, fmt, meter, thermo, tempChart, lineChart, indicatorTable, start, stageClass };
})();
