"use strict";

const get = (id) => document.getElementById(id);

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function stat(name, value) {
  const element = node("div");
  element.append(node("dt", name), node("dd", value));
  return element;
}

function polygons(geometry) {
  return geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
}

function draw(footprint, query) {
  const canvas = get("map");
  const context = canvas.getContext("2d");
  const bounds = [...polygons(footprint), ...polygons(query)].flat(2);
  const lon = bounds.map((point) => point[0]);
  const lat = bounds.map((point) => point[1]);
  const centerLon = (Math.min(...lon) + Math.max(...lon)) / 2;
  const centerLat = (Math.min(...lat) + Math.max(...lat)) / 2;
  const scale = Math.min((canvas.width - 50) / (Math.max(...lon) - Math.min(...lon)),
    (canvas.height - 48) / (Math.max(...lat) - Math.min(...lat)));
  const x = (value) => canvas.width / 2 + (value - centerLon) * scale;
  const y = (value) => canvas.height / 2 - (value - centerLat) * scale;
  context.fillStyle = "#f2f6f8";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.strokeStyle = "#dce5eb";
  context.lineWidth = 1;
  context.beginPath();
  for (let i = 30; i < canvas.width; i += 48) {
    context.moveTo(i, 0);
    context.lineTo(i, canvas.height);
  }
  for (let i = 24; i < canvas.height; i += 48) {
    context.moveTo(0, i);
    context.lineTo(canvas.width, i);
  }
  context.stroke();

  function trace(shape) {
    context.beginPath();
    for (const part of polygons(shape)) {
      for (const ring of part) {
        context.moveTo(x(ring[0][0]), y(ring[0][1]));
        for (const [longitude, latitude] of ring.slice(1)) context.lineTo(x(longitude), y(latitude));
        context.closePath();
      }
    }
  }

  trace(footprint);
  context.fillStyle = "#badfd8";
  context.fill("evenodd");
  context.strokeStyle = "#0f766e";
  context.lineWidth = 2.5;
  context.stroke();

  trace(query);
  context.fillStyle = "rgba(255, 255, 255, 0.72)";
  context.fill("evenodd");
  context.strokeStyle = "#111827";
  context.setLineDash([7, 5]);
  context.stroke();
  context.setLineDash([]);
  context.fillStyle = "#475569";
  context.font = "13px system-ui";
  context.fillText(`${centerLon.toFixed(2)}° longitude, ${centerLat.toFixed(2)}° latitude`, 12, canvas.height - 8);
}

function renderItem(item, result, buttons, index) {
  for (const [i, button] of buttons.entries()) button.setAttribute("aria-pressed", String(i === index));
  draw(item.geometry, result.receipt.query.polygon);
  get("map").setAttribute("aria-label", `Footprint of ${item.item_id} overlaid with the query area`);
  get("evidence-locator").textContent = `Raw page ${item.evidence.page_sha256.slice(0, 16)}… · feature ${item.evidence.feature_index} (zero-based) · revision ${item.revision.slice(0, 16)}…`;
  const source = new URL(item.evidence.source);
  if (source.origin !== "https://earth-search.aws.element84.com") throw new Error("Unexpected citation");
  get("stac-link").href = source.href;
}

function showStep(recorded, step) {
  const actions = [...document.querySelectorAll("[data-step]")];
  for (const [i, button] of actions.entries()) {
    button.setAttribute("aria-pressed", String(i === step));
    button.disabled = i > 1 && step === 0;
  }
  const page = [recorded.page_one, recorded.page_one, recorded.page_two, recorded.latest][step];
  const active = step === 0 ? recorded.before : recorded.after;
  const notes = [
    "Page 1 was read when June was the active capture. Its cursor is bound to June.",
    "June–July is now active. The original June page and its cursor remain valid.",
    "The old cursor returned June page 2. Its receipt matched both the pre-publication page and a replay, and its IDs matched a full scan.",
    "A new search without the old cursor reads the active June–July capture.",
  ];
  get("step-note").textContent = notes[step];
  get("status").replaceChildren(
    stat("Active snapshot", active.snapshot.slice(0, 12)),
    stat("Result snapshot", page.snapshot.slice(0, 12)),
    stat("Page", step === 2 ? "2" : "1"),
    stat("Recorded local query", `${page.ms.toFixed(2)} ms`),
    stat("Candidates examined", page.candidates_examined),
  );
  const buttons = page.items.map((item, index) => {
    const button = node("button", undefined, "scene");
    button.type = "button";
    const cloud = item.cloud === null ? "Cloud unknown" : `${item.cloud.toFixed(2)}% scene cloud`;
    button.append(node("span", item.item_id), node("small", `${item.acquired.slice(0, 10)} UTC · ${cloud}`));
    button.addEventListener("click", () => renderItem(item, page, buttons, index));
    return button;
  });
  get("items").replaceChildren(...buttons);
  renderItem(page.items[0], page, buttons, 0);
  get("receipt").textContent = JSON.stringify(page.receipt, null, 2);
}

function renderBenchmark(benchmark) {
  for (const cohort of benchmark.corpora) {
    const row = node("tr");
    const label = cohort.kind === "real" ? "Earth Search · real" : "Seeded · synthetic";
    const heading = node("th", `${cohort.scenes.toLocaleString()} · ${label}`);
    heading.scope = "row";
    row.append(heading, node("td", `${cohort.methods.indexed.warm.p95_ms.toFixed(2)} ms`),
      node("td", `${cohort.methods.scan.warm.p95_ms.toFixed(2)} ms`),
      node("td", String(cohort.methods.indexed.ordered_disagreements)));
    get("metrics").append(row);
  }
  const falsePositives = benchmark.envelope_counterexample.envelope_false_positives;
  get("oracle").textContent = `A separate synthetic hole test produced ${falsePositives} envelope false positive. Exact refinement removed it and preserved the true boundary touch.`;
}

async function readJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error("Evidence could not load");
  return response.json();
}

async function start() {
  try {
    const [recorded, benchmark] = await Promise.all([readJson("recorded.json"), readJson("benchmark.json")]);
    if (!recorded.verification.same_receipt_before_and_after || !recorded.verification.scan_window_matches
        || recorded.page_two.snapshot !== recorded.before.snapshot || recorded.latest.snapshot !== recorded.after.snapshot) {
      throw new Error("Recorded snapshot continuity failed");
    }
    const {diff} = recorded;
    get("diff").textContent = `${diff.before_count} → ${diff.after_count} local matches · ${diff.added.length} added · ${diff.removed.length} absent · ${diff.changed.length} revision changes`;
    get("added").replaceChildren(...diff.added.map((item) => node("li", item.item_id)));
    renderBenchmark(benchmark);
    showStep(recorded, 0);
    for (const button of document.querySelectorAll("[data-step]")) {
      button.addEventListener("click", () => showStep(recorded, Number(button.dataset.step)));
    }
    get("loading").hidden = true;
    get("contents").hidden = false;
  } catch {
    get("loading").textContent = "Recorded evidence could not load. Reload the page or run the search locally.";
  }
}

start();
