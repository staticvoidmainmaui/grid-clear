/* grid-clear viewer: runs the exported policy tables live (custom sim, no server). */
(function () {
  "use strict";
  const DATA = window.GRIDCLEAR;
  const $ = (id) => document.getElementById(id);
  const canvas = $("canvas");
  const ctx = canvas.getContext("2d");

  let H = null;        // current house payload
  let C = null;        // current config payload
  let mapImg = null;
  let S = null;        // sim state
  let timer = null;

  // ------------------------------------------------------------------ helpers
  const neighbors = (v) => H.edges.map((e, i) => ({ e, i })).filter(({ e }) => e.u === v || e.v === v)
    .map(({ e, i }) => ({ u: e.u === v ? e.v : e.u, edge: e, idx: i }));
  function bfsPath(a, b) {
    const prev = { [a]: -1 }; const q = [a];
    while (q.length) { const x = q.shift(); if (x === b) break;
      for (const { u } of neighbors(x)) if (!(u in prev)) { prev[u] = x; q.push(u); } }
    if (!(b in prev)) return [a];
    const p = [b]; while (prev[p[p.length - 1]] !== -1) p.push(prev[p[p.length - 1]]); return p.reverse();
  }
  const toward = (v, g) => { const p = bfsPath(v, g); return p.length > 1 ? p[1] : v; };
  function sampleIdx(ws) { let x = rand() * ws.reduce((a, b) => a + b, 0);
    for (let i = 0; i < ws.length; i++) { x -= ws[i]; if (x <= 0) return i; } return ws.length - 1; }
  const P = () => C.params;
  let rand = Math.random;                       // swapped for a seeded RNG while a scenario runs
  function seeded(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  let SC = null;                                // active scenario
  const nm = (v) => H.nodes[v].name;

  // ------------------------------------------------------------------ geometry
  let view = null;     // {x0,y0,x1,y1}
  function computeView() {
    if (H.map) { const [x0, y0, x1, y1] = H.map.extent; view = { x0, y0, x1, y1 }; return; }
    let xs = [], ys = [];
    for (const n of H.nodes) { (n.polygon || [[n.x, n.y]]).forEach(([x, y]) => { xs.push(x); ys.push(y); }); }
    const pad = 0.6;
    view = { x0: Math.min(...xs) - pad, y0: Math.min(...ys) - pad, x1: Math.max(...xs) + pad, y1: Math.max(...ys) + pad };
  }
  function resize() {
    const w = canvas.clientWidth; const aspect = (view.y1 - view.y0) / (view.x1 - view.x0);
    const h = Math.round(w * aspect); const dpr = window.devicePixelRatio || 1;
    canvas.width = w * dpr; canvas.height = h * dpr; canvas.style.height = h + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  const W2C = (x, y) => { const w = canvas.clientWidth, h = canvas.clientHeight;
    // ProcTHOR uses x-z with z growing "down" in top view; AWS uses y up.
    const yy = H.map ? (view.y1 - y) : (y - view.y0);
    return [(x - view.x0) / (view.x1 - view.x0) * w, yy / (view.y1 - view.y0) * h]; };
  const scale = () => canvas.clientWidth / (view.x1 - view.x0);

  // ------------------------------------------------------------------ setup
  function init() {
    DATA.houses.forEach((h, i) => $("house").add(new Option(h.label, i)));
    $("house").onchange = () => loadHouse(+$("house").value);
    $("config").onchange = () => loadConfig(+$("config").value);
    $("policy").onchange = () => { SC = null; reset(); };
    $("shade").onchange = draw;
    $("play").onclick = togglePlay;
    $("step").onclick = () => { step(); render(); };
    $("reset").onclick = () => reset();
    $("speed").oninput = () => { if (timer) { togglePlay(); togglePlay(); } };
    $("fall").onclick = () => { const r = $("fallRoom").value; triggerFall(r === "pi" ? null : +r, true); render(); };
    $("block").onclick = () => { const d = +$("door").value; if (!isNaN(d)) { S.blocked[d] = 10;
      log(`door ${H.edges[d].door} force-blocked for 10 steps`);
      log("⚠ forced block is adversarial and outside the model (L4): the probability-1 guarantee assumes doors block at random", "fall");
      render(); } };
    window.addEventListener("resize", () => { resize(); draw(); });
    loadHouse(0);
  }

  function loadHouse(i) { loadHouseNoReset(i); loadConfig(0); }
  function loadHouseNoReset(i) {
    H = DATA.houses[i];
    mapImg = null;
    if (H.map) { mapImg = new Image(); mapImg.onload = draw; mapImg.src = H.map.png; }
    $("config").innerHTML = "";
    H.configs.forEach((c, k) => $("config").add(new Option(c.label, k)));
    $("fallRoom").innerHTML = "";
    $("fallRoom").add(new Option("room ~ π (random)", "pi"));
    H.nodes.forEach((n, v) => $("fallRoom").add(new Option(`fall in ${n.name}`, v)));
    $("door").innerHTML = "";
    H.edges.forEach((e, k) => { if (e.door) $("door").add(new Option(`${e.door} (${nm(e.u)}–${nm(e.v)})`, k)); });
    computeView(); resize();
    C = H.configs[0];
  }

  function loadConfig(k) { C = H.configs[k]; refreshConfigPanel(); SC = null; reset(); }
  function refreshConfigPanel() {
    const p = P();
    $("modelInfo").textContent = `${C.nPatrol} patrol states · ${C.nResponse} per fall room · solved ${C.solveSeconds}s`;
    $("params").innerHTML = [["B", p.B], ["κ", p.kappa], ["p_u", p.p_u], ["p_r", p.p_r], ["q (doors)", p.q],
      ["blocked cost", p.blocked_cost], ["γ", p.gamma], ["|W|", `${C.Wsize} / ${C.nPatrol}`]]
      .map(([a, b]) => `<span>${a}</span><b>${b}</b>`).join("");
    const names = { dock_wait: "wait at dock", greedy: "greedy, no shield", shield_blind: "shielded, risk-blind", shield_aware: "shielded, risk-aware (ours)" };
    $("metrics").innerHTML = "<tr><th>policy</th><th>stranded</th><th>LTL fail</th><th>resp mean/p95/max</th><th>fetches</th></tr>" +
      C.metrics.map((m) => `<tr class="${m.policy === "shield_aware" ? "ours" : ""}"><td>${names[m.policy]}</td>` +
        `<td>${m.stranded_episodes}</td><td>${m.monitor_violations}</td><td>${m.resp_mean ?? "-"} / ${m.resp_p95 ?? "-"} / ${m.resp_max ?? "-"}</td><td>${m.fetches}</td></tr>`).join("");
  }

  function reset() {
    const p = P();
    S = { t: 0, v: H.dock, b: p.B, rho: 0, mode: "patrol", j: null, ph: 0, recovering: false,
      blocked: {}, resident: H.residentHome, residentFallen: false, trail: [],
      falls: 0, responses: [], fetches: 0, riskAvoided: 0, stranded: false, tFall: 0,
      mon: { M1: "ok", M2: "ok", M3: "ok", M4: "ok" }, pendFall: null, pendDock: false, lastMove: null };
    S.minMS = 1; S.recoveryFall = false; S.everInW = false;
    $("log").innerHTML = "";
    if (SC) {
      rand = seeded(SC.seed);
      if (SC.start) { S.v = SC.start.v; S.b = Math.min(SC.start.b, p.B); }
      S.recovering = !inW(S.v, S.b, 0);
      S.events = SC.events.map((e) => ({ ...e, done: false }));
      log(`scenario "${SC.title}": robot at ${nm(S.v)} with b = ${S.b}${S.recovering ? " (outside W: recovery)" : ""}`);
    } else { rand = Math.random; S.events = []; log(`reset: robot at dock (${nm(H.dock)}) with b = ${p.B}`); }
    render();
  }

  // ------------------------------------------------------------------ dynamics
  function canMove(b) { return b >= 1 && b >= P().blocked_cost; }
  function applyAction(a, recharge) {
    const p = P();
    if (a === S.v) { if (S.v === H.dock && recharge) S.b = Math.min(p.B, S.b + p.kappa); S.lastMove = null; return; }
    const nb = neighbors(S.v).find((x) => x.u === a);
    if (!nb || !canMove(S.b)) { S.lastMove = null; return; }
    const forced = (S.blocked[nb.idx] || 0) > 0;
    if (forced || rand() < nb.edge.q) {
      S.b -= p.blocked_cost; S.lastMove = { blockedEdge: nb.idx };
      log(`move ${nm(S.v)}→${nm(a)} blocked at ${nb.edge.door}${p.blocked_cost ? " (−1 battery)" : ""}`);
    } else { S.trail.push(S.v); S.v = a; S.b -= 1; S.lastMove = null; }
    if (S.trail.length > 12) S.trail.shift();
  }

  function inW(v, b, rho) { return !!C.W[v][b][rho]; }
  function patrolAction() {
    const pol = $("policy").value; const { v, b, rho } = S;
    if (pol === "dock_wait") return v === H.dock ? v : toward(v, H.dock);
    if (pol === "greedy") { if (rho > 0) return toward(v, H.fetch_targets[rho - 1]);
      return b <= 2 ? toward(v, H.dock) : v; }
    const table = pol === "shield_blind" ? C.patrolBlind : C.patrolAware;
    const a = inW(v, b, rho) ? table[v][b][rho] : null;
    return a === null || a === undefined ? toward(v, H.dock) : a;   // outside W: head to dock and recharge
  }
  function responseAction() {
    if ($("policy").value === "greedy") return toward(S.v, S.ph === 0 ? S.j : H.dock);
    const a = C.resp[S.j] ? C.resp[S.j].policy[S.v][S.b][S.ph] : null;
    return a === null || a === undefined ? S.v : a;
  }

  function triggerFall(j, manual) {
    if (S.mode === "response") { log("fall ignored: already responding"); return; }
    if (j === null) j = sampleIdx(H.prior);
    S.mode = "response"; S.j = j; S.ph = S.v === j ? 1 : 0; S.tFall = S.t; S.falls++;
    S.resident = j; S.residentFallen = true; S.pendFall = j;
    if (S.recovering) S.recoveryFall = true;
    if (S.recovering) log("fall during recovery (battery below W): per-fall guarantee not active");
    log(`⚡ FALL in ${nm(j)}${manual ? " (manual)" : ""}: switch to response mode`, "fall");
    if (S.ph === 1) { S.responses.push(0); S.pendFall = null; S.pendDock = true; }
  }

  function monitorStep() {
    if (S.b <= 0 && S.v !== H.dock) S.mon.M1 = "bad";
    if (S.pendFall !== null && S.v === S.pendFall) { S.pendFall = null; S.pendDock = true; }
    if (S.pendDock && S.v === H.dock && S.pendFall === null) S.pendDock = false;
    if (S.mode === "patrol" && !S.recovering && !inW(S.v, S.b, S.rho)) S.mon.M4 = "bad";
  }

  function runEvents() {
    for (const e of S.events) {
      if (e.done) continue;
      const due = e.t === "recovery" ? (S.recovering && S.mode === "patrol") : S.t >= e.t;
      if (!due) continue;
      if (e.kind === "fall") { if (S.mode === "response") continue; e.done = true; triggerFall(e.room, true); }
      if (e.kind === "block") { e.done = true; S.blocked[e.edge] = e.dur; log(`door ${H.edges[e.edge].door} force-blocked for ${e.dur} steps (scripted; adversarial, outside the model: L4)`); }
    }
  }
  function trackGuarantee() {
    const b = Math.max(0, S.b);
    if (S.mode === "response" && C.resp[S.j]) {
      const R = C.resp[S.j];
      if (!R.inR[S.v][b][S.ph]) S.minMS = Math.min(S.minMS, R.maxsat[S.v][b][S.ph]);
    }
    if (inW(S.v, b, S.rho)) S.everInW = true;
  }
  function step() {
    if (S.stranded) return;
    runEvents(); trackGuarantee();
    const p = P();
    for (const k in S.blocked) if (S.blocked[k] > 0) S.blocked[k]--;
    if (S.mode === "patrol") {
      if (S.recovering && inW(S.v, S.b, S.rho)) { S.recovering = false; log("recovered: back inside W", "good"); }
      const rho0 = S.rho;
      applyAction(patrolAction(), true);
      if (rho0 > 0 && S.v === H.fetch_targets[rho0 - 1]) {
        S.fetches++; S.rho = 0;
        log(`fetch delivered at ${nm(S.v)}`, "good");
      }
      if (S.rho === 0 && $("autoReq").checked && rand() < p.p_r) {
        S.rho = 1 + Math.floor(rand() * H.fetch_targets.length);
        log(`fetch request: ${nm(H.fetch_targets[S.rho - 1])}`);
      }
      if (!S.residentFallen && rand() < 0.08) {    // resident wanders, drawn home
        const nbs = neighbors(S.resident).map((x) => x.u);
        S.resident = rand() < 0.5 ? toward(S.resident, H.residentHome) : nbs[Math.floor(rand() * nbs.length)];
      }
      monitorStep();
      if ($("autoFalls").checked && rand() < p.p_u) triggerFall(null, false);
    } else {
      const ph0 = S.ph;
      applyAction(responseAction(), !!p.recharge_during_response);
      if (S.v === S.j) S.ph = 1;
      if (ph0 === 0 && S.ph === 1) { S.responses.push(S.t - S.tFall + 1);
        log(`reached ${nm(S.j)} after ${S.t - S.tFall + 1} steps`, "good"); S.residentFallen = false; }
      monitorStep();
      if (S.ph === 1 && S.v === H.dock) {
        S.mode = "patrol"; S.recovering = !inW(S.v, S.b, S.rho);
        log(`back at dock with b = ${S.b}${S.recovering ? ": recharging (recovery) until inside W" : ""}`);
      }
    }
    if (S.b <= 0 && S.v !== H.dock) { S.stranded = true; S.mon.M1 = "bad"; if (S.pendFall !== null) S.mon.M2 = "bad";
      log(`STRANDED in ${nm(S.v)}: battery empty`, "fall"); if (timer) togglePlay(); }
    trackGuarantee();
    S.t++;
    if (SC && (S.t >= SC.steps || S.stranded)) finishScenario();
  }

  // ------------------------------------------------------------------ rendering
  function plannedPath() {
    if (S.mode !== "response") return [];
    let v = S.v, b = S.b, ph = S.ph; const pts = [v];
    for (let k = 0; k < 40; k++) {
      if (ph === 1 && v === H.dock) break;
      const a = $("policy").value === "greedy" ? toward(v, ph === 0 ? S.j : H.dock)
        : (C.resp[S.j] ? C.resp[S.j].policy[v][b][ph] : null);
      if (a === null || a === undefined) break;
      if (a === v) { if (b <= 0) break; continue; }
      v = a; b -= 1; if (v === S.j) ph = 1; pts.push(v); if (b < 0) break;
    }
    return pts;
  }

  function color(t) {   // 0 green -> 1 red
    const r = Math.round(40 + 200 * t), g = Math.round(170 - 120 * t), b2 = Math.round(80 - 30 * t);
    return `rgb(${r},${g},${b2})`;
  }

  function draw() {
    if (!H) return;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    ctx.clearRect(0, 0, w, h);
    // base map
    if (H.map && mapImg && mapImg.complete) ctx.drawImage(mapImg, 0, 0, w, h);
    else { ctx.fillStyle = "#cfcfcf"; ctx.fillRect(0, 0, w, h); }
    // rooms
    const shade = $("shade").value;
    const mb = C.minBattery.filter((x) => x !== null);
    const lo = Math.min(...mb), hi = Math.max(...mb); const pmax = Math.max(...H.prior);
    H.nodes.forEach((n, v) => {
      let fill = null;
      if (shade === "minb") fill = C.minBattery[v] === null ? "rgba(120,120,120,.45)" : color(hi > lo ? (C.minBattery[v] - lo) / (hi - lo) : 0).replace("rgb", "rgba").replace(")", ",.38)");
      if (shade === "risk") fill = `rgba(209,36,47,${0.08 + 0.55 * H.prior[v] / pmax})`;
      const poly = n.polygon || (n.rect ? [[n.rect[0], n.rect[1]], [n.rect[2], n.rect[1]], [n.rect[2], n.rect[3]], [n.rect[0], n.rect[3]]] : null);
      if (!poly) return;
      ctx.beginPath(); poly.forEach(([x, y], k) => { const [cx, cy] = W2C(x, y); k ? ctx.lineTo(cx, cy) : ctx.moveTo(cx, cy); }); ctx.closePath();
      if (!H.map) { ctx.fillStyle = "#f4f2ec"; ctx.fill(); ctx.strokeStyle = "#555"; ctx.lineWidth = 2; ctx.stroke(); }
      if (fill) { ctx.fillStyle = fill; ctx.fill(); }
      // fall-risk rooms: red outline for the top-3 prior rooms
      const top = [...H.prior].sort((a, b) => b - a)[2];
      if (H.prior[v] >= top) { ctx.strokeStyle = "rgba(209,36,47,.9)"; ctx.lineWidth = 2.5; ctx.setLineDash([6, 4]); ctx.stroke(); ctx.setLineDash([]); }
    });
    // hazards
    ctx.fillStyle = "#b35900";
    for (const hz of H.hazards) { const [x, y] = W2C(hz.x, hz.y);
      ctx.beginPath(); ctx.moveTo(x, y - 5); ctx.lineTo(x - 4.5, y + 3.5); ctx.lineTo(x + 4.5, y + 3.5); ctx.closePath(); ctx.fill(); }
    // edges
    H.edges.forEach((e, k) => {
      const [x0, y0] = W2C(H.nodes[e.u].x, H.nodes[e.u].y), [x1, y1] = W2C(H.nodes[e.v].x, H.nodes[e.v].y);
      const blocked = (S.blocked[k] || 0) > 0 || (S.lastMove && S.lastMove.blockedEdge === k);
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1);
      ctx.strokeStyle = blocked ? "#9a9a9a" : "#333"; ctx.lineWidth = blocked ? 6 : 1.8;
      ctx.setLineDash(e.door && !blocked ? [6, 5] : []); ctx.stroke(); ctx.setLineDash([]);
      if (blocked) { const mx = (x0 + x1) / 2, my = (y0 + y1) / 2; ctx.fillStyle = "#666"; ctx.font = "bold 14px system-ui"; ctx.fillText("✕", mx - 5, my + 5); }
    });
    // response path
    const pp = plannedPath();
    if (pp.length > 1) { ctx.beginPath(); pp.forEach((v, k) => { const [x, y] = W2C(H.nodes[v].x, H.nodes[v].y); k ? ctx.lineTo(x, y) : ctx.moveTo(x, y); });
      ctx.strokeStyle = "rgba(130,80,223,.85)"; ctx.lineWidth = 5; ctx.stroke(); }
    // trail
    if (S.trail.length) { ctx.beginPath(); [...S.trail, S.v].forEach((v, k) => { const [x, y] = W2C(H.nodes[v].x, H.nodes[v].y); k ? ctx.lineTo(x, y) : ctx.moveTo(x, y); });
      ctx.strokeStyle = "rgba(31,111,235,.25)"; ctx.lineWidth = 3; ctx.stroke(); }
    // nodes
    H.nodes.forEach((n, v) => {
      const [x, y] = W2C(n.x, n.y);
      ctx.fillStyle = "#111";
      if (v === H.dock) { ctx.fillRect(x - 7, y - 7, 14, 14); ctx.fillStyle = "#ffd33d"; ctx.font = "11px system-ui"; ctx.fillText("⚡", x - 5, y + 4); }
      else { ctx.beginPath(); ctx.arc(x, y, 4.5, 0, 7); ctx.fill(); }
      const isT = H.fetch_targets.indexOf(v);
      ctx.font = "bold 12px system-ui"; ctx.fillStyle = "#111";
      const lab = n.name + (shade === "minb" ? (C.minBattery[v] === null ? " · ∉W" : ` · b≥${C.minBattery[v]}`) : shade === "risk" ? ` · π=${H.prior[v].toFixed(2)}` : "");
      ctx.fillText(lab, x + 8, y - 8);
      if (S.rho > 0 && H.fetch_targets[S.rho - 1] === v) { ctx.strokeStyle = "#1a7f37"; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(x, y, 11, 0, 7); ctx.stroke(); }
      if (isT >= 0) { ctx.font = "10px system-ui"; ctx.fillStyle = "#1a7f37"; ctx.fillText("fetch", x + 8, y + 14); }
    });
    // resident
    { const n = H.nodes[S.resident]; const [x, y] = W2C(n.x, n.y);
      ctx.fillStyle = S.residentFallen ? "#d1242f" : "#e8890c";
      ctx.beginPath(); ctx.arc(x - 14, y + 10, 8, 0, 7); ctx.fill();
      if (S.residentFallen) { ctx.strokeStyle = "#d1242f"; ctx.lineWidth = 2; const r = 14 + 6 * Math.sin(Date.now() / 150);
        ctx.beginPath(); ctx.arc(x - 14, y + 10, Math.abs(r), 0, 7); ctx.stroke(); ctx.font = "bold 13px system-ui"; ctx.fillText("⚠ fall", x - 34, y + 34); } }
    // robot + battery bar
    { const n = H.nodes[S.v]; const [x, y] = W2C(n.x, n.y); const p = P();
      ctx.fillStyle = S.stranded ? "#555" : "#1f6feb";
      ctx.beginPath(); ctx.arc(x + 12, y + 10, 9, 0, 7); ctx.fill();
      ctx.fillStyle = "#fff"; ctx.fillRect(x - 2, y + 22, 28, 6); ctx.strokeStyle = "#333"; ctx.lineWidth = 1; ctx.strokeRect(x - 2, y + 22, 28, 6);
      ctx.fillStyle = S.b / p.B > 0.4 ? "#1a7f37" : S.b / p.B > 0.2 ? "#bf8700" : "#d1242f"; ctx.fillRect(x - 2, y + 22, 28 * S.b / p.B, 6); }
  }

  function render() {
    draw();
    const p = P();
    $("clock").textContent = `t = ${S.t}`;
    $("mode").innerHTML = S.mode === "response" ? `<span class="bad">RESPONSE → ${nm(S.j)}${S.ph ? " (done, returning to dock)" : ""}</span>`
      : S.recovering ? `<span class="pend">recovery (recharging)</span>` : "patrol";
    $("robot").textContent = `${nm(S.v)}  (v=${S.v}, b=${S.b})`;
    $("batt").style.width = `${100 * S.b / p.B}%`;
    $("batt").style.background = S.b / p.B > 0.4 ? "#1a7f37" : S.b / p.B > 0.2 ? "#bf8700" : "#d1242f";
    $("battTxt").textContent = `battery ${S.b} / ${p.B}`;
    $("wEmpty").hidden = C.Wsize > 0;
    $("req").textContent = S.rho ? `fetch → ${nm(H.fetch_targets[S.rho - 1])}` : "none";
    const w = inW(S.v, Math.max(0, S.b), S.rho);
    $("inW").innerHTML = w ? dot("ok") + "yes, shield active" : dot("bad") + "no";
    // MaxSat / guarantee
    if (S.mode === "response" && C.resp[S.j]) {
      const R = C.resp[S.j]; const inR = R.inR[S.v][S.b][S.ph]; const ms = R.maxsat[S.v][S.b][S.ph];
      $("msLabel").textContent = "Pr(reach fall room, then dock)";
      $("maxsat").innerHTML = inR ? '<span class="ok">1 (almost-sure)</span>' : `<span class="pend">${ms.toFixed(3)} (MaxSat)</span>`;
      $("msHint").textContent = inR ? "Inside R_j: SSP policy inside the almost-sure attractor. Finite expected time, so the robot reaches the room with probability 1."
        : "Outside R_j: Fix 1 MaxSat fallback (γ = 1 value iteration) maximizes the probability of reaching the room.";
    } else {
      let tot = 0, wsum = 0, all1 = true;
      H.nodes.forEach((_, j) => { const R = C.resp[j]; if (!R) return; const ph = S.v === j ? 1 : 0;
        const ms = R.maxsat[S.v][S.b][ph]; tot += H.prior[j] * ms; wsum += H.prior[j]; if (!R.inR[S.v][S.b][ph]) all1 = false; });
      $("msLabel").textContent = "If a fall happened now";
      $("maxsat").innerHTML = all1 ? '<span class="ok">prob. 1 for every room</span>' : `<span class="pend">π-weighted MaxSat ${(tot / wsum).toFixed(3)}</span>`;
      $("msHint").textContent = all1 ? "Every fall room is in its almost-sure attractor from here." : "Some fall rooms cannot be reached with probability 1 from this state: shown is the best achievable probability (Fix 1).";
    }
    // monitors
    const fin = { M1: S.mon.M1, M2: S.pendFall !== null ? "pend" : S.mon.M2, M3: S.pendDock ? "pend" : S.mon.M3, M4: S.mon.M4 };
    const icon = (s) => dot(s === "ok" ? "ok" : s === "pend" ? "run" : "bad", s);
    $("monitors").innerHTML = Object.entries(DATA.specs).map(([k, f]) => `<tr><td>${k}</td><td><code>${f}</code></td><td>${icon(fin[k])}</td></tr>`).join("");
    // stats
    const r = S.responses;
    $("sFalls").textContent = `${S.falls} / ${r.length}`;
    $("sResp").textContent = r.length ? `${(r.reduce((a, b) => a + b, 0) / r.length).toFixed(2)} / ${Math.max(...r)} steps` : "-";
    $("sFetch").textContent = `${S.fetches}`;
    $("sStrand").innerHTML = S.stranded ? '<span class="bad">YES</span>' : '<span class="ok">no</span>';
  }

  function log(msg, cls) {
    const li = document.createElement("li"); li.textContent = `[t=${S ? S.t : 0}] ${msg}`; if (cls) li.className = cls;
    $("log").prepend(li); while ($("log").children.length > 80) $("log").lastChild.remove();
  }

  function togglePlay() {
    if (timer) { clearInterval(timer); timer = null; $("play").textContent = "▶ Play"; return; }
    $("play").textContent = "⏸ Pause";
    timer = setInterval(() => { step(); render(); }, 1000 / +$("speed").value);
  }
  setInterval(() => { if (S && S.residentFallen) draw(); }, 100);   // pulse animation

  // ------------------------------------------------------------------ scenarios
  const PRESETS = window.GRIDCLEAR_SCENARIOS || [];

  function parseScenario(text) {
    const sc = { title: "custom", slide: "", house: 0, config: 0, policy: "shield_aware", start: null,
      random: false, seed: 1, events: [], steps: 30, expect: [], note: "", claim: [], role: "supports" };
    const errs = [];
    for (const line of text.split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("#"))) {
      const r = line.split(/\s+/); const k = r.shift(); const rest = r.join(" ");
      if (k === "title") sc.title = rest; else if (k === "slide") sc.slide = rest; else if (k === "note") sc.note = rest;
      else if (k === "house") sc.house = +r[0]; else if (k === "config") sc.config = +r[0];
      else if (k === "policy") sc.policy = r[0]; else if (k === "random") sc.random = r[0] === "on";
      else if (k === "seed") sc.seed = +r[0]; else if (k === "steps") sc.steps = +r[0];
      else if (k === "start") sc.start = { room: r[0], b: +r[1] };
      else if (k === "at") sc.events.push({ t: r[0] === "recovery" ? "recovery" : +r[0], kind: r[1], arg: r[2], dur: +(r[3] || 8) });
      else if (k === "expect") sc.expect = rest.split(";").map((x) => x.trim()).filter(Boolean);
      else if (k === "claim") sc.claim = r;
      else if (k === "role") sc.role = r[0];
      else errs.push(`unknown line: ${line}`);
    }
    if (!["shield_aware", "shield_blind", "dock_wait", "greedy"].includes(sc.policy)) errs.push(`unknown policy "${sc.policy}"`);
    if (!["supports", "contrast", "limit"].includes(sc.role)) errs.push(`unknown role "${sc.role}" (supports, contrast, limit)`);
    for (const c of sc.claim) if (!CLAIMS[c]) errs.push(`unknown claim "${c}" (${Object.keys(CLAIMS).join(", ")})`);
    return { sc, errs };
  }

  function resolveNames(sc) {
    const errs = [];
    const room = (n) => {
      if (n === "dock") return H.dock;
      if (n === "pi") return null;
      const i = H.nodes.findIndex((x) => x.name === n);
      if (i < 0) errs.push(`no room "${n}" (rooms: ${H.nodes.map((x) => x.name).join(", ")})`);
      return i;
    };
    sc.start = sc.start ? { ...sc.start, v: room(sc.start.room) } : { v: H.dock, b: P().B };
    for (const e of sc.events) {
      if (e.kind === "fall") e.room = room(e.arg);
      else if (e.kind === "block") {
        e.edge = H.edges.findIndex((x) => x.door === e.arg);
        if (e.edge < 0) errs.push(`no door "${e.arg}" (doors: ${H.edges.filter((x) => x.door).map((x) => x.door).join(", ")})`);
      } else errs.push(`unknown event "${e.kind}" (use fall or block)`);
    }
    return errs;
  }

  function loadScenario(text) {
    if (timer) togglePlay();
    const { sc, errs } = parseScenario(text);
    if (sc.house >= DATA.houses.length) errs.push(`house ${sc.house} does not exist (0..${DATA.houses.length - 1})`);
    if (errs.length) { showScenario(sc, errs); return null; }
    $("house").value = String(sc.house); loadHouseNoReset(sc.house);
    if (sc.config >= H.configs.length) { showScenario(sc, [`config ${sc.config} does not exist for this house`]); return null; }
    $("config").value = String(sc.config); C = H.configs[sc.config]; refreshConfigPanel();
    $("policy").value = sc.policy; $("autoFalls").checked = sc.random; $("autoReq").checked = sc.random;
    const e2 = resolveNames(sc);
    if (e2.length) { showScenario(sc, e2); return null; }
    SC = sc; reset(); showScenario(sc, []);
    return sc;
  }

  function checks(sc) {
    const fin = { M1: S.mon.M1, M2: S.pendFall !== null ? "bad" : S.mon.M2, M3: S.pendDock ? "bad" : S.mon.M3, M4: S.mon.M4 };
    return sc.expect.map((x) => {
      let m, ok = false, got = "?";
      if ((m = x.match(/^(M[1-4])\s+(ok|bad)$/))) { got = fin[m[1]]; ok = got === m[2]; }
      else if ((m = x.match(/^stranded\s+(yes|no)$/))) { got = S.stranded ? "yes" : "no"; ok = got === m[1]; }
      else if ((m = x.match(/^answered>=(\d+)$/))) { got = S.responses.length; ok = got >= +m[1]; }
      else if ((m = x.match(/^maxsat([<=])1$/))) { got = S.minMS.toFixed(3); ok = m[1] === "<" ? S.minMS < 1 : S.minMS === 1; }
      else if ((m = x.match(/^recovery=(yes|no)$/))) { got = S.recoveryFall ? "yes" : "no"; ok = got === m[1]; }
      else if ((m = x.match(/^inW=(yes|no)$/))) { got = S.everInW ? "yes" : "no"; ok = got === m[1]; }
      return { x, ok, got };
    });
  }

  // Thesis claims and known limits (same text as gridclear/scenarios.py)
  const CLAIMS = {
    T1: "never stranded (probability 1)",
    T2: "every fall reached, then the dock (probability 1)",
    L1: "probability 1 needs free waiting (blocked try costs battery: W empty, MaxSat only)",
    L2: "eventual response, not a deadline",
    L3: "recovery gap: a fall while recharging below W has no probability-1 guarantee",
    L4: "forced (adversarial) door blocks are outside the model",
  };
  const OBJECTIVES = [["M1", "never stranded"], ["M2", "fall reached"], ["M3", "back to dock"], ["M4", "shield held"], ["G", "guarantee available"]];
  function objectives() {   // robot objectives regardless of expectations: true / false / null (n/a)
    const fell = S.falls > 0;
    const fin = { M1: S.mon.M1, M2: S.pendFall !== null ? "bad" : S.mon.M2, M3: S.pendDock ? "bad" : S.mon.M3, M4: S.mon.M4 };
    return { M1: fin.M1 === "ok", M2: fell ? fin.M2 === "ok" : null, M3: fell ? fin.M3 === "ok" : null, M4: fin.M4 === "ok", G: fell ? S.minMS === 1 : null };
  }
  function meaning(sc, reproduced, obj) {
    const claims = sc.claim.join(" ") || "-";
    const failed = OBJECTIVES.filter(([k]) => obj[k] === false).map(([, n]) => n);
    if (!reproduced) return "Not reproduced: the run did not go as predicted, so this scenario does not evidence its claim.";
    if (sc.role === "contrast") return `Supports ${claims} by contrast: without the shield, the robot fails: ${failed.join(", ") || "no objective"}${S.stranded ? ` (stranded at t=${S.t - 1})` : ""}.`;
    if (sc.role === "limit") {
      const lim = sc.claim.filter((c) => c.startsWith("L")).map((c) => CLAIMS[c]).join("; ") || "known limit";
      return `Documents ${claims}: ${lim}. Outside the thesis' probability-1 guarantee.${S.minMS < 1 ? ` Best achievable probability (MaxSat) ${S.minMS.toFixed(3)}.` : ""}`;
    }
    if (failed.length) return `Reproduced, but objective(s) failed: ${failed.join(", ")}. Does not support ${claims}.`;
    return `Supports ${claims}: the shielded robot met every objective.${S.responses.length ? ` Response took ${Math.max(...S.responses)} steps.` : ""}`;
  }
  function objDots(obj) {
    return `<div class="objs">${OBJECTIVES.map(([k, n]) => `<span>${dot(obj[k] === null ? "idle" : obj[k] ? "ok" : "bad", obj[k] === null ? "not applicable (no fall)" : "")}${n}</span>`).join("")}</div>`;
  }

  function finishScenario() {
    if (timer) togglePlay();
    const res = checks(SC);
    const pass = res.length > 0 && res.every((r) => r.ok);
    const obj = objectives(), mean = meaning(SC, pass, obj);
    $("scResult").innerHTML = `${dot(pass ? "ok" : "bad")}<span class="verdict ${pass ? "ok" : "bad"}">${pass ? "Reproduced" : "Not reproduced"}</span> after ${S.t} steps` +
      checkTable(res.map((r) => [r.ok, `<code>${r.x}</code>`, `got ${r.got}`]));
    $("scObj").innerHTML = objDots(obj);
    $("scMeaning").innerHTML = `<span class="meaning">${mean}</span>`;
    log(`scenario finished: ${pass ? "reproduced" : "NOT reproduced"}`, pass ? "good" : "fall");
    window.__lastScenario = { title: SC.title, claim: SC.claim.join(" "), role: SC.role, policy: SC.policy, pass, res, obj, meaning: mean, steps: S.t };
    SC = null;
  }

  function dot(state, title) { return `<i class="sdot ${state}"${title ? ` title="${title}"` : ""}></i>`; }
  function checkTable(rows) {   // rows: [ok, label html, detail]
    return `<table class="chk">${rows.map(([ok, x, got]) => `<tr><td>${dot(ok ? "ok" : "bad")}</td><td>${x}</td><td class="got">${got || ""}</td></tr>`).join("")}</table>`;
  }

  function showScenario(sc, errs) {
    $("scTitle").textContent = sc.title;
    $("scSlide").textContent = sc.slide || "-";
    $("scClaim").innerHTML = sc.claim.length ? `<span class="claimtxt"><b>${sc.claim.join(" ")}</b> · ${sc.role}<br><small>${sc.claim.map((c) => CLAIMS[c] || c).join("; ")}</small></span>` : `- · ${sc.role}`;
    $("scObj").innerHTML = "-"; $("scMeaning").innerHTML = "-";
    $("scNote").textContent = sc.note || "-";
    $("scExpect").innerHTML = sc.expect.length ? sc.expect.map((x) => `<code>${x}</code>`).join(" ") : "-";
    $("scResult").innerHTML = errs.length
      ? `${dot("bad")}<span class="verdict bad">Cannot load</span>` + checkTable(errs.map((e) => [false, e, ""]))
      : `${dot("idle")}loaded: press Run scenario (or Step)`;
  }

  function runAll() {
    const rows = [];
    for (const t of PRESETS) {
      const sc = loadScenario(t);
      if (!sc) { rows.push([parseScenario(t).sc.title, false, "load error"]); continue; }
      let guard = 0;
      while (SC && guard++ < 3000) step();
      const L = window.__lastScenario;
      rows.push([sc.title, L.pass, L.res.filter((r) => !r.ok).map((r) => `${r.x} (got ${r.got})`).join(", "), L]);
    }
    render();
    const nPass = rows.filter((r) => r[1]).length;
    $("scResult").innerHTML = `${dot(nPass === rows.length ? "ok" : "bad")}<span class="verdict ${nPass === rows.length ? "ok" : "bad"}">All presets: ${nPass}/${rows.length} pass</span>` +
      checkTable(rows.map(([t, p, why, L]) => [p, `${t} <small>${L ? `${L.claim} · ${L.role}` : ""}</small>`, why]));
    $("scObj").innerHTML = `<table class="chk">${rows.filter((r) => r[3]).map(([t, , , L]) => `<tr><td style="width:auto">${t}</td><td>${OBJECTIVES.map(([k, n]) => dot(L.obj[k] === null ? "idle" : L.obj[k] ? "ok" : "bad", n)).join("")}</td></tr>`).join("")}</table>`;
    $("scMeaning").innerHTML = '<span class="meaning">Hover a dot for the objective. Use "Copy table" for the report; <code>python run.py scenarios</code> writes the same table as CSV/LaTeX.</span>';
    $("scTitle").textContent = "Run all presets"; $("scSlide").textContent = "-"; $("scClaim").textContent = "-"; $("scNote").textContent = "Every preset in web/scenarios.js, run in order with its own seed."; $("scExpect").textContent = "-";
    window.__reportRows = rows.filter((r) => r[3]).map((r) => r[3]);
    window.__allResults = rows;
    return rows;
  }

  function reportTable(fmt) {
    const rows = window.__reportRows;
    if (!rows || !rows.length) return null;
    const o = (L) => OBJECTIVES.map(([k]) => (L.obj[k] === null ? "-" : L.obj[k] ? "ok" : "fail"));
    if (fmt === "md") return "| Scenario | Claim | Role | Reproduced | " + OBJECTIVES.map(([, n]) => n).join(" | ") + " | Meaning |\n|" + "---|".repeat(5 + OBJECTIVES.length) + "\n" +
      rows.map((L) => `| ${L.title} | ${L.claim} | ${L.role} | ${L.pass ? "yes" : "no"} | ${o(L).join(" | ")} | ${L.meaning} |`).join("\n");
    const esc = (s) => String(s).replace(/([&%$#_{}])/g, "\\$1");
    return "\\begin{tabular}{lllc" + "c".repeat(OBJECTIVES.length) + "}\n\\toprule\nScenario & Claim & Role & Repr. & " + OBJECTIVES.map(([k]) => k).join(" & ") + " \\\\\n\\midrule\n" +
      rows.map((L) => `${esc(L.title)} & ${L.claim} & ${L.role} & ${L.pass ? "\\checkmark" : "$\\times$"} & ${o(L).map((x) => (x === "ok" ? "\\checkmark" : x === "fail" ? "$\\times$" : "--")).join(" & ")} \\\\`).join("\n") +
      "\n\\bottomrule\n\\end{tabular}";
  }
  function copyReport(fmt) {
    const txt = reportTable(fmt);
    if (!txt) { $("scMeaning").innerHTML = `${dot("bad")}Run all presets first, then copy the table.`; return; }
    navigator.clipboard.writeText(txt).then(() => log(`report table copied (${fmt === "md" ? "Markdown" : "LaTeX"})`, "good"),
      () => { $("scText").value = txt; log("clipboard blocked: table placed in the text box", "fall"); });
    window.__lastReportTable = txt;
  }

  function initScenarios() {
    PRESETS.forEach((t, i) => $("scPreset").add(new Option(`${i + 1}. ${parseScenario(t).sc.title}`, i)));
    $("scPreset").onchange = () => { $("scText").value = PRESETS[+$("scPreset").value]; loadScenario($("scText").value); };
    $("scText").value = PRESETS[0] || "";
    $("scLoad").onclick = () => loadScenario($("scText").value);
    $("scRun").onclick = () => { if (loadScenario($("scText").value)) { $("scResult").innerHTML = `${dot("run")}running…`; togglePlay(); } };
    $("scClear").onclick = () => { SC = null; $("scResult").innerHTML = `${dot("idle")}free play`; reset(); };
    $("scAll").onclick = runAll;
    $("scCopyMd").onclick = () => copyReport("md");
    $("scCopyTex").onclick = () => copyReport("tex");
    $("scPng").onclick = () => { const a = document.createElement("a"); a.href = $("canvas").toDataURL("image/png");
      a.download = `gridclear_map_t${S.t}.png`; document.body.appendChild(a); a.click(); a.remove(); };
    window.__runAll = runAll;
  }

  init();
  initScenarios();
})();
