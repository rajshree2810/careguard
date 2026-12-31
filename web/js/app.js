(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const view = $("#view");
  let D = null;
  const store = {
    get() { try { return JSON.parse(localStorage.getItem("cg_orders") || "{}"); } catch (e) { return mem; } },
    set(o) { try { localStorage.setItem("cg_orders", JSON.stringify(o)); } catch (e) { mem = o; } }
  };
  let mem = {};
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const col = l => (l === "Critical" ? "var(--red)" : l === "Warning" ? "var(--amb)" : "var(--grn)");
  const cyc = n => (n <= 2 ? "Immediately" : n + " cycles");
  const f1 = n => (Math.round(n * 10) / 10).toString();

  function setHead(t, s) { $("#title").textContent = t; $("#subtitle").textContent = s || ""; }
  function nav(k) { document.querySelectorAll("[data-nav]").forEach(a => a.classList.toggle("on", a.dataset.nav === k)); }
  function status(id) { return store.get()[id] || "pending"; }
  function stChip(id) { const s = status(id); return `<span class="chip ${s === "approved" ? "appr" : s === "rejected" ? "rej" : "pend"}">${s === "approved" ? "Approved" : s === "rejected" ? "Rejected" : "Awaiting approval"}</span>`; }

  /* ---------- charts ---------- */
  function rulChart(u, showTrue) {
    const W = 640, H = 260, m = { l: 44, r: 16, t: 14, b: 32 };
    const n = u.curve.length, xs = i => m.l + (i / (n - 1)) * (W - m.l - m.r), ys = v => m.t + (1 - Math.min(Math.max(v, 0), 130) / 130) * (H - m.t - m.b);
    const up = u.curve.map((v, i) => `${xs(i)},${ys(v + 2 * u.curve_sd[i])}`), lo = u.curve.map((v, i) => `${xs(i)},${ys(v - 2 * u.curve_sd[i])}`).reverse();
    const line = u.curve.map((v, i) => `${i ? "L" : "M"}${xs(i)},${ys(v)}`).join("");
    const last = n - 1, cyc = u.rul.cycles_run;
    let g = "";
    [0, 30, 60, 90, 125].forEach(v => g += `<line x1="${m.l}" x2="${W - m.r}" y1="${ys(v)}" y2="${ys(v)}" stroke="#e6edf1"/><text x="${m.l - 8}" y="${ys(v) + 4}" font-size="11" text-anchor="end" fill="#5d7280">${v}</text>`);
    [0, 0.25, 0.5, 0.75, 1].forEach(p => g += `<text x="${xs(p * last)}" y="${H - 10}" font-size="11" text-anchor="middle" fill="#5d7280">${Math.round(p * cyc)}</text>`);
    return `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Predicted remaining useful life over operating cycles">
      <rect x="${m.l}" y="${ys(30)}" width="${W - m.l - m.r}" height="${ys(0) - ys(30)}" fill="#fdeaea" opacity=".6"/>
      <rect x="${m.l}" y="${ys(60)}" width="${W - m.l - m.r}" height="${ys(30) - ys(60)}" fill="#fff4dc" opacity=".7"/>
      ${g}
      <polygon points="${up.concat(lo).join(" ")}" fill="#0e7c86" opacity=".15"/>
      <path d="${line}" fill="none" stroke="#0e7c86" stroke-width="2.5"/>
      <circle cx="${xs(last)}" cy="${ys(u.curve[last])}" r="5" fill="#0e7c86"/>
      ${showTrue ? `<line x1="${xs(last) - 16}" x2="${xs(last) + 12}" y1="${ys(u.true_rul)}" y2="${ys(u.true_rul)}" stroke="#d64545" stroke-width="3"/><text x="${xs(last) - 20}" y="${ys(u.true_rul) - 6}" font-size="11" text-anchor="end" fill="#d64545">true RUL ${f1(u.true_rul)}</text>` : ""}
      <text x="12" y="${H / 2}" font-size="11" fill="#5d7280" transform="rotate(-90 12 ${H / 2})" text-anchor="middle">Remaining useful life (cycles)</text>
      <text x="${W / 2}" y="${H - 0}" font-size="11" fill="#5d7280" text-anchor="middle" dy="0"></text>
    </svg>`;
  }
  function spark(vals, color) {
    const W = 150, H = 38, mn = Math.min(...vals), mx = Math.max(...vals), r = mx - mn || 1;
    const p = vals.map((v, i) => `${i ? "L" : "M"}${(i / (vals.length - 1)) * W},${H - 3 - ((v - mn) / r) * (H - 6)}`).join("");
    return `<svg viewBox="0 0 ${W} ${H}" width="100%"><path d="${p}" fill="none" stroke="${color}" stroke-width="2"/></svg>`;
  }
  const SNAME = { s2: "Temperature 1", s4: "Temperature 2", s7: "Pressure 1", s11: "Pressure 2", s12: "Flow ratio", s15: "Bypass ratio" };

  /* ---------- pages ---------- */
  function home() {
    nav("home"); setHead("Fleet overview", "Assets ranked by predicted failure risk. Click an asset to see the agent's reasoning.");
    const F = D.fleet, c = l => F.filter(x => x.risk.level === l).length;
    const pend = F.filter(x => x.work_order && status(x.asset.id) === "pending").length;
    view.innerHTML = `
      <div class="kpis">
        <div class="kpi"><span>Assets monitored</span><b>${F.length}</b></div>
        <div class="kpi red"><span>Critical</span><b>${c("Critical")}</b></div>
        <div class="kpi amb"><span>Warning</span><b>${c("Warning")}</b></div>
        <div class="kpi grn"><span>Drafts awaiting approval</span><b>${pend}</b></div>
      </div>
      <div class="card"><h2>Priority queue</h2><p class="sub">Risk combines predicted remaining life, uncertainty, device criticality and the strength of matching FDA evidence.</p>
      <table><thead><tr><th>#</th><th>Asset</th><th class="hide-s">Ward</th><th>Status</th><th>Predicted life left</th><th class="hide-s">Risk</th><th>Work order</th></tr></thead><tbody>
      ${F.map((x, i) => `<tr class="row" data-u="${x.unit}"><td class="mut">${i + 1}</td><td><b>${esc(x.asset.id)}</b><br><span class="mut">${esc(x.asset.name)}</span></td><td class="hide-s">${esc(x.asset.ward)}</td>
      <td><span class="chip ${x.risk.level}">${x.risk.level}</span></td><td class="num">${f1(x.rul.pred_rul)} cycles <span class="mut">±${f1(x.rul.sd * 2)}</span></td>
      <td class="hide-s"><div class="bar"><i style="width:${Math.min(x.risk.score * 100, 100)}%;background:${col(x.risk.level)}"></i></div></td>
      <td>${x.work_order ? stChip(x.asset.id) : '<span class="mut">None needed</span>'}</td></tr>`).join("")}
      </tbody></table></div>`;
    view.querySelectorAll("tr.row").forEach(r => r.onclick = () => (location.hash = "#/asset/" + r.dataset.u));
  }

  function asset(unit) {
    nav("home");
    const u = D.fleet.find(x => x.unit == unit); if (!u) return (location.hash = "#/");
    setHead(u.asset.id, u.asset.name + " · " + u.asset.ward);
    const id = u.asset.id;
    view.innerHTML = `
      <a class="crumb" href="#/">← Back to fleet</a>
      <div class="card"><div class="hdr"><div><h2>${esc(u.asset.name)} <span class="chip ${u.risk.level}">${u.risk.level}</span></h2>
        <div class="meta"><span>Predicted life left: <b>${f1(u.rul.pred_rul)} cycles</b> (safe lower bound ${f1(u.rul.low)})</span><span>Cycles run: <b>${u.rul.cycles_run}</b></span><span>Criticality: <b>${"●".repeat(u.asset.criticality)}${"○".repeat(3 - u.asset.criticality)}</b></span></div></div>
        <button class="btn p" id="run">▶ Run agent</button></div></div>
      <div class="grid2">
        <div>
          <div class="card"><div class="hdr"><div><h2>Remaining useful life forecast</h2><p class="sub">Line is the model estimate over time. The shaded band is ±2 standard deviations across a 3-model ensemble.</p></div>
            <label class="toggle"><input type="checkbox" id="tt"> Reveal true RUL (evaluation only)</label></div><div id="chart">${rulChart(u, false)}</div></div>
          <div class="card"><h2>Sensor trends</h2><p class="sub">Selected sensors (C-MAPSS stand-in for device telemetry).</p>
            <div class="spark">${Object.entries(u.sensors).map(([k, v]) => `<div><small>${SNAME[k] || k}</small>${spark(v, "#0e7c86")}</div>`).join("")}</div></div>
        </div>
        <div>
          <div class="card"><h2>Agent reasoning</h2><p class="sub">Each step is a tool call. Press “Run agent” to replay it.</p><div class="steps" id="steps"></div></div>
        </div>
      </div>
      <div id="after"></div>`;
    $("#tt").onchange = e => ($("#chart").innerHTML = rulChart(u, e.target.checked));
    const steps = $("#steps"), after = $("#after");
    const STEXT = {
      get_rul: s => `Forecast: ${f1(s.result.pred_rul)} cycles left (lower bound ${f1(s.result.low)}).`,
      inspect_sensors: s => `Most drifted sensor is ${esc(SNAME[s.result.sensor] || s.result.sensor)} (${s.result.drift_z > 0 ? "+" : ""}${s.result.drift_z} σ). Suspected issue: ${esc(s.result.symptom)}.`,
      search_maude: s => `Found ${s.result.hits.length} similar FDA reports for this device type.`,
      search_manual: s => `Loaded ${s.result.steps.length} checklist steps for “${esc(s.result.symptom)}”.`,
      draft_work_order: s => `Drafted a work order. Service ${s.result.service_within_cycles <= 2 ? "immediately" : "within " + s.result.service_within_cycles + " cycles"}.`
    };
    function stepHtml(s) { return `<div class="step"><div class="t"><code>${s.tool}</code><span class="ok">${s.ok ? "✓ ok" : "✗ failed"}</span></div><p>${STEXT[s.tool](s)}</p></div>`; }
    function final() {
      let h = "";
      const ev = u.trace.find(s => s.tool === "search_maude");
      if (ev) {
        h += `<div class="card"><h2>Similar real-world failures (FDA MAUDE)</h2><p class="sub">Examples only. MAUDE reports cannot give failure rates or compare devices.</p>` +
          ev.result.hits.map(r => `<div class="ev"><b>${esc(r.brand)}</b> <small>· report ${r.id} · ${r.date} · match ${r.score}${r.score < 0.1 ? " (weak match)" : ""}</small><div>${esc(r.text)}</div><div class="tags">${r.problems.map(p => `<span class="tag">${esc(p)}</span>`).join("")}</div></div>`).join("") +
          `<small class="mut">Source: ${esc(D.evidence.source)}</small></div>`;
      }
      if (u.work_order) {
        const w = u.work_order, st = status(id);
        h += `<div class="card wo"><h3>Draft work order · ${esc(w.asset)}</h3>
          <div class="meta"><span>Priority: <b>${w.priority}</b></span><span>Service within: <b>${cyc(w.service_within_cycles)}</b></span><span>Suspected issue: <b>${esc(w.suspected_issue)}</b></span></div>
          <p><b>Tasks</b></p><ul>${w.tasks.map(t => `<li>${esc(t)}</li>`).join("")}</ul>
          <p class="mut">Evidence: ${w.evidence_report_ids.map(i => "MAUDE " + i).join(", ")}</p>
          <div class="warn">The agent only drafts. A biomedical engineer must review and approve before anything is scheduled.</div>
          <p id="actions" style="margin-top:12px">${st === "pending" ? `<button class="btn p" id="ap">Approve</button> <button class="btn d" id="rj">Reject</button>` : `${stChip(id)} <button class="btn g" id="un">Undo</button>`}</p></div>`;
      } else h += `<div class="card"><h2>No action needed</h2><p class="mut">Predicted life is above the warning level, so the agent stopped after the forecast and drafted nothing.</p></div>`;
      after.innerHTML = h;
      const set = v => () => { const o = store.get(); if (v) o[id] = v; else delete o[id]; store.set(o); final(); };
      if ($("#ap")) { $("#ap").onclick = set("approved"); $("#rj").onclick = set("rejected"); }
      if ($("#un")) $("#un").onclick = set(null);
    }
    function show(all) { steps.innerHTML = u.trace.map(stepHtml).join(""); final(); }
    show();
    $("#run").onclick = () => {
      $("#run").disabled = true; steps.innerHTML = ""; after.innerHTML = ""; let i = 0;
      const next = () => { if (i >= u.trace.length) { $("#run").disabled = false; return final(); } steps.insertAdjacentHTML("beforeend", stepHtml(u.trace[i++])); setTimeout(next, 700); };
      next();
    };
  }

  function queue() {
    nav("queue"); setHead("Work orders", "Drafts written by the agent. Nothing is scheduled until an engineer approves.");
    const F = D.fleet.filter(x => x.work_order);
    view.innerHTML = `<div class="card"><table><thead><tr><th>Asset</th><th>Priority</th><th class="hide-s">Suspected issue</th><th>Service within</th><th>Status</th></tr></thead><tbody>` +
      F.map(x => `<tr class="row" data-u="${x.unit}"><td><b>${esc(x.asset.id)}</b><br><span class="mut">${esc(x.asset.name)}</span></td><td><span class="chip ${x.risk.level}">${x.risk.level}</span></td><td class="hide-s">${esc(x.work_order.suspected_issue)}</td><td class="num">${cyc(x.work_order.service_within_cycles)}</td><td>${stChip(x.asset.id)}</td></tr>`).join("") + `</tbody></table></div>`;
    view.querySelectorAll("tr.row").forEach(r => r.onclick = () => (location.hash = "#/asset/" + r.dataset.u));
  }

  function model() {
    nav("model"); setHead("Model and evaluation", "How well the forecasts and the agent perform. Numbers come from running the code in this repo.");
    const M = D.metrics, E = D.agent_eval, subs = Object.keys(M), models = ["Ridge", "XGBoost", "1D-CNN", "LSTM", "LSTM-ensemble(3)"];
    const best = fd => Math.min(...Object.values(M[fd]).map(x => x.rmse));
    const rows = models.filter(m => subs.some(s => M[s][m])).map(m => `<tr><td>${m}</td>${subs.map(s => { const v = M[s][m]; return `<td class="num ${v && v.rmse === best(s) ? "best" : ""}">${v ? v.rmse.toFixed(1) : "-"}</td>`; }).join("")}</tr>`).join("");
    const pct = x => Math.round(x * 100) + "%";
    view.innerHTML = `
      <div class="card"><h2>Remaining-life models on NASA C-MAPSS</h2><p class="sub">Test RMSE in cycles (lower is better). Best per column is highlighted. Window of 30 cycles, life capped at 125.</p>
        <table class="metrics"><thead><tr><th>Model</th>${subs.map(s => `<th>${s}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>
      <div class="grid3">
        <div class="card"><h2>Ranking quality</h2><p class="sub">Does the agent put truly failing assets first? (FD001, 100 engines)</p>
          <div class="big">${pct(E.top10_recall_agent)}</div><p class="mut">of the 10 truly most-at-risk assets are in the agent's top 10</p>
          <p class="mut">Age-based schedule: <b>${pct(E.top10_recall_age_based_schedule)}</b> · Random: <b>${pct(E.top10_recall_random)}</b></p></div>
        <div class="card"><h2>Agent reliability</h2><p class="sub">Across ${E.tool_calls} tool calls on 100 assets</p>
          <div class="big">${pct(E.tool_call_success_rate)}</div><p class="mut">tool calls succeeded</p>
          <p class="mut">Every cited report was retrieved by the agent: <b>${pct(E.groundedness_rate)}</b> (checked by code, true by design)</p></div>
        <div class="card"><h2>Evidence retrieval</h2><p class="sub">${esc(E.retrieval_eval_note)}</p>
          <div class="big">${pct(E.retrieval_p_at_3_tfidf)}</div><p class="mut">precision@3 (TF-IDF)</p>
          <p class="mut">Keyword baseline: <b>${pct(E.retrieval_p_at_3_keyword_baseline)}</b>. No clear gain at this size.</p></div>
      </div>
      <div class="card"><h2>Honest limits</h2><ul>
        <li>On FD001, XGBoost (15.5) beats the LSTM ensemble (20.1) used for the demo fleet. The LSTM wins on the harder FD003 and FD004. The ensemble is used because it gives an uncertainty range.</li>
        <li>C-MAPSS simulates aircraft engines, not medical devices. It is a stand-in for device sensor data, and the asset mapping is simulated.</li>
        <li>MAUDE reports are examples of failure patterns. They cannot be used to estimate rates or compare devices.</li>
        <li>The agent's planner is rule-based in this demo. The tool interface is ready for an LLM planner.</li>
        <li>This is decision support for a demo, not a certified medical tool.</li></ul></div>`;
  }

  function about() {
    nav("about"); setHead("How it works", "From sensor data to a work order a human can approve.");
    view.innerHTML = `<div class="card"><div class="steps">
      <div class="step"><div class="t"><code>1</code> Forecast</div><p>A deep-learning model (LSTM ensemble in PyTorch) reads recent sensor history and predicts remaining useful life with an uncertainty range.</p></div>
      <div class="step"><div class="t"><code>2</code> Inspect</div><p>The agent compares recent sensors with the asset's own early baseline and picks the most drifted one as the suspected issue.</p></div>
      <div class="step"><div class="t"><code>3</code> Find evidence</div><p>It searches real FDA MAUDE malfunction reports for the same device type and returns the closest matches with their report IDs.</p></div>
      <div class="step"><div class="t"><code>4</code> Draft</div><p>It writes a work order: priority, time window, tasks and cited evidence.</p></div>
      <div class="step"><div class="t"><code>5</code> Human decides</div><p>Nothing happens until an engineer clicks Approve or Reject.</p></div></div></div>
      <div class="card"><h2>Tech</h2><p>PyTorch · XGBoost · scikit-learn · tool-calling agent loop · TF-IDF retrieval · openFDA MAUDE · static front end (HTML, CSS, JavaScript).</p></div>`;
  }

  function route() {
    const h = location.hash.replace(/^#\/?/, "").split("/");
    window.scrollTo(0, 0);
    if (h[0] === "asset") asset(h[1]); else if (h[0] === "queue") queue(); else if (h[0] === "model") model(); else if (h[0] === "about") about(); else home();
  }
  fetch("data/demo.json?v=1").then(r => r.json()).then(d => { D = d; route(); window.addEventListener("hashchange", route); })
    .catch(e => (view.innerHTML = `<div class="card">Could not load data: ${esc(e)}</div>`));
  const tick = () => ($("#clock").textContent = new Date().toLocaleString([], { dateStyle: "medium", timeStyle: "short" })); tick(); setInterval(tick, 30000);
})();
