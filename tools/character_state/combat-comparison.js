"use strict";

const get = (id) => document.getElementById(id);
const whole = new Intl.NumberFormat("en", { maximumFractionDigits: 0 });
const decimal = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });
const date = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const fields = get("simulation-fields");
const form = get("combat-form");
const pageSize = 12;
let save;
let lastResult;
let visibleLimit = pageSize;
let rankingInitialized = false;

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function selectOptions(input, entries, value) {
  input.replaceChildren(...entries.map(([key, label]) => new Option(label, key)));
  if (entries.some(([key]) => key === value)) input.value = value;
}

function shownText(id, value) {
  get(id).textContent = value;
  get(id).hidden = !value;
}

async function request(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("The local server is unreachable. Open the page again from PowerShell.");
  }
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `Request failed (${response.status}).`);
  return payload;
}

function updateStances(preferred) {
  const loadout = save.loadouts.find((entry) => entry.id === get("loadout").value);
  const selected = loadout ? [loadout] : save.loadouts;
  const stances = new Map(selected.flatMap((entry) => entry.stances.map((stance) => [stance.id, stance.name])));
  const options = [["", "All stances"]];
  const savedName = loadout && stances.get(loadout.saved_stance);
  if (savedName || !loadout) options.push(["saved", savedName ? `${savedName} (saved)` : "Saved stances only"]);
  options.push(...stances);
  const canonical = [...stances].find(([key, name]) => [key, key.split(":").at(-1), name].some(
    (candidate) => candidate.toLowerCase() === preferred?.toLowerCase(),
  ));
  selectOptions(get("stance"), options, canonical?.[0] || preferred);
  shownText("loadout-hint", loadout?.weapon || "");
}

function selectedOptions() {
  return {
    character_id: save?.character_id,
    skill: get("skill").value,
    loadout: get("loadout").value,
    stance: get("stance").value,
    target: get("target").value.trim(),
    hours: get("hours").valueAsNumber,
    samples: get("samples").valueAsNumber,
    no_prayer: get("prayer").value === "none",
  };
}

function setWorkspace(data, previous) {
  save = data;
  get("character-name").textContent = data.character;
  get("save-information").textContent = `${date.format(new Date(data.save_modified_at))} · Build ${data.game_build ?? "unknown"}`;
  const defaults = data.defaults;
  const matches = data.loadouts.find((row) => [row.id, row.name, row.current ? "current" : null].some(
    (candidate) => candidate && candidate.toLowerCase() === defaults.loadout?.toLowerCase(),
  ));
  selectOptions(get("skill"), data.skills.map((skill) => [skill, skill === "Combat" ? "All primary skills" : skill]), previous?.skill || defaults.skill);
  selectOptions(get("loadout"), [["", "All saved loadouts"], ...data.loadouts.map((row) => [row.id || "", `${row.name}${row.current ? " (current)" : ""}`])], previous?.loadout ?? matches?.id);
  updateStances(previous?.stance ?? (defaults.saved_stance ? "saved" : defaults.stance));
  get("target").value = previous?.target ?? defaults.target ?? "";
  get("hours").value = previous?.hours || defaults.hours;
  get("samples").value = previous?.samples || defaults.samples;
  get("prayer").value = (previous?.no_prayer ?? defaults.no_prayer) ? "none" : "both";
  if (!previous && (defaults.no_prayer || defaults.target)) get("more-options").open = true;
}

function metric(row, report, key = "xp") {
  if (key === "kills") return row.kills_per_hour;
  if (key !== "xp") return row[`${key}_gp_per_hour`];
  return report.skill === "Combat" ? row.combat_xp_per_hour : row.xp_per_hour[report.skill] || 0;
}

function rateLabel(report, key = "xp") {
  if (key === "kills") return "Kills/h";
  if (key === "net") return "Net GP/h";
  if (key === "gross") return "Gross GP/h";
  return report.skill === "Combat" ? "Primary skill XP/h" : `${report.skill} XP/h`;
}

function setupLabel(row) {
  return [row.loadout, row.stance, ...(row.prayers.length ? row.prayers : ["No prayer"])].join(" · ");
}

function suppliesDuration(row) {
  if (row.stock_hours == null) return "None used";
  if (row.stock_hours >= 1) return `${decimal.format(row.stock_hours)} h`;
  return `${whole.format(row.stock_hours * 60)} min`;
}

function skillRates(row) {
  return save.skills.filter((skill) => skill !== "Combat").map((skill) => [skill, row.xp_per_hour[skill] ?? 0]);
}

function skillRateList(row) {
  const list = node("dl", undefined, "skill-rates");
  list.setAttribute("aria-label", "XP per hour by skill");
  for (const [skill, rate] of skillRates(row)) {
    if (rate <= 0) continue;
    const entry = node("div");
    entry.append(node("dt", skill), node("dd", `${whole.format(rate)} XP/h`));
    list.append(entry);
  }
  return list;
}

function buildLeader(row, report, key) {
  const target = node("div", undefined, "lead-target");
  target.append(node("h3", row.target), node("p", `${row.area} · ${setupLabel(row)}`));
  const primary = node("div", undefined, "lead-rate");
  const formatter = key === "kills" ? decimal : whole;
  primary.append(node("strong", formatter.format(metric(row, report, key))), node("span", rateLabel(report, key)));
  const support = [
    `${whole.format(metric(row, report, key === "xp" ? "net" : "xp"))} ${rateLabel(report, key === "xp" ? "net" : "xp")}`,
  ];
  if (key !== "kills") support.push(`${decimal.format(row.kills_per_hour)} Kills/h`);
  support.push(row.survives_session ? `Fits ${decimal.format(report.hours)} h` : "Check supplies and combat risk");
  const availability = node("div", undefined, "lead-availability");
  availability.append(node("p", support.join(" · ")), skillRateList(row));
  get("leading-result").replaceChildren(target, primary, availability);
}

function factGroup(title, facts) {
  const group = node("div", undefined, "detail-group");
  const list = node("dl");
  for (const [label, value] of facts) {
    const row = node("div");
    row.append(node("dt", label), node("dd", value));
    list.append(row);
  }
  group.append(node("h4", title), list);
  return group;
}

function encounterDetails(row, report, index) {
  const details = node("tr", undefined, "extra-row");
  details.hidden = true;
  details.id = `encounter-details-${index}`;
  details.setAttribute("role", "row");
  const cell = node("td", undefined, "details-cell");
  cell.colSpan = 5;
  cell.setAttribute("role", "cell");
  const grid = node("div", undefined, "details-grid");
  const supplies = row.resources.map((resource) => [resource.name, `${decimal.format(resource.per_hour)}/h · ${whole.format(resource.stock)} saved`]);
  grid.append(factGroup("Supplies", supplies.length ? supplies : [["Estimated use", "None"]]));
  const gp = [["Direct GP/h", row.direct_gp_per_hour], ["Loot value/h", row.loot_gp_per_hour], ["Gross GP/h", row.gross_gp_per_hour]];
  grid.append(factGroup("Gold", gp.map(([label, amount]) => [label, whole.format(amount)])));
  const xp = skillRates(row).map(([skill, rate]) => {
    const hourly = `${whole.format(rate)} XP/h`;
    const projected = `${whole.format(rate * report.hours)} XP in ${decimal.format(report.hours)} h`;
    return [skill, row.survives_session ? `${hourly} · ${projected}` : hourly];
  });
  const experience = factGroup("XP by skill", xp);
  experience.classList.add("skill-detail");
  grid.append(experience);
  cell.append(grid);
  if (row.dungeon) cell.append(node("p", `Dungeon clears/h · ${decimal.format(row.cycles_per_hour)}`, "history-note"));
  const history = !row.dungeon && report.measured_loot_history?.[row.target_id];
  if (history) cell.append(node("p", `Save history · ${whole.format(history.kills)} kills · ${whole.format(history.combat_xp_per_hour)} combat XP/h`, "history-note"));
  if (row.flags.length) {
    const flags = node("ul", undefined, "detail-flags");
    flags.append(...row.flags.map((flag) => node("li", flag)));
    cell.append(flags);
  }
  details.append(cell);
  return details;
}

function numberCell(label, value, className) {
  const cell = node("td", undefined, `number ${className || ""}`.trim());
  cell.setAttribute("role", "cell");
  const mobileLabel = node("span", label, "mobile-label");
  mobileLabel.setAttribute("aria-hidden", "true");
  cell.append(mobileLabel, document.createTextNode(value));
  return cell;
}

function encounterRow(row, report, goldMetric, index) {
  const main = node("tr", undefined, "data-row");
  main.setAttribute("role", "row");
  const heading = node("th", undefined, "encounter");
  heading.scope = "row";
  heading.setAttribute("role", "rowheader");
  const button = node("button", row.target, "encounter-button");
  button.type = "button";
  button.setAttribute("aria-expanded", "false");
  const details = encounterDetails(row, report, index);
  button.setAttribute("aria-controls", details.id);
  button.addEventListener("click", () => {
    details.hidden = !details.hidden;
    button.setAttribute("aria-expanded", String(!details.hidden));
  });
  const breakdown = skillRateList(row);
  breakdown.classList.add("row-skill-rates");
  heading.append(button, node("span", `${row.area} · ${setupLabel(row)}`, "encounter-meta"), breakdown);
  const supplies = numberCell("Supplies last", suppliesDuration(row));
  if (!row.survives_session) supplies.append(node("span", "Outside session", "risk"));
  main.append(heading, numberCell(rateLabel(report), whole.format(metric(row, report)), "row-xp"),
    numberCell(rateLabel(report, "kills"), decimal.format(row.kills_per_hour), "row-kills"),
    numberCell(rateLabel(report, goldMetric), whole.format(metric(row, report, goldMetric))), supplies);
  return [main, details];
}

function renderRanking() {
  const report = lastResult.report;
  const order = get("rank-by").value;
  const goldMetric = order === "gross" ? "gross" : "net";
  const all = report.encounters;
  const rows = all.filter((row) => !get("only-session").checked || row.survives_session);
  rows.sort((a, b) => metric(b, report, order) - metric(a, report, order) || metric(b, report) - metric(a, report));
  const current = rows.slice(0, visibleLimit);
  get("xp-column").textContent = rateLabel(report);
  get("gp-column").textContent = rateLabel(report, goldMetric);
  get("xp-column").setAttribute("aria-sort", order === "xp" ? "descending" : "none");
  get("kills-column").setAttribute("aria-sort", order === "kills" ? "descending" : "none");
  get("gp-column").setAttribute("aria-sort", order === "net" || order === "gross" ? "descending" : "none");
  get("ranking-rows").replaceChildren(...current.flatMap((row, index) => encounterRow(row, report, goldMetric, index)));
  get("visible-count").textContent = `Showing ${whole.format(current.length)} of ${whole.format(rows.length)}${rows.length === all.length ? "" : ` · ${whole.format(all.length)} simulated`}`;
  get("filter-empty").hidden = rows.length > 0;
  get("ranking-table").hidden = rows.length === 0;
  get("leading-result").hidden = rows.length === 0;
  get("show-more").hidden = current.length >= rows.length;
  if (rows.length) buildLeader(rows[0], report, order);
}

function reportContext(report, cached) {
  const context = [cached ? "Last report" : "Simulated", rateLabel(report), `${decimal.format(report.hours)} h`];
  const selection = report.selection;
  if (selection?.loadout) {
    const loadouts = [...new Set(report.setups.map((entry) => entry.loadout))];
    context.push(loadouts.length === 1 ? loadouts[0] : selection.loadout);
  }
  if (selection?.saved_stance) context.push("Saved stances");
  if (selection?.stance) {
    const stance = report.encounters.find((row) => row.stance_id === selection.stance);
    context.push(stance ? stance.stance : selection.stance.split(":").at(-1));
  }
  if (selection?.target) context.push(selection.target);
  if (selection?.no_prayer) context.push("Without prayer");
  context.push(`Save ${date.format(new Date(report.save_modified_at))}`);
  return context.join(" · ");
}

function showResult(bundle, cached = false) {
  lastResult = bundle;
  get("result-exports").hidden = !bundle;
  get("model-notes").hidden = !bundle;
  get("result-content").setAttribute("aria-busy", "false");
  document.querySelector(".skeleton").hidden = true;
  const report = bundle?.report;
  get("ranked-results").hidden = !report?.encounters.length;
  get("empty-results").hidden = Boolean(report?.encounters.length);
  if (!report) {
    shownText("result-context", "");
    get("empty-message").textContent = "Choose a skill and run a simulation to compare unlocked encounters.";
    return;
  }
  shownText("result-context", reportContext(report, cached));
  get("limitations").replaceChildren(...report.limitations.map((note) => node("li", note)));
  if (!report.encounters.length) {
    get("empty-message").textContent = "No encounters matched. Try a different stance, skill, or target.";
    return;
  }
  if (!rankingInitialized) {
    get("only-session").checked = report.encounters.some((row) => row.survives_session);
    rankingInitialized = true;
  }
  renderRanking();
}

async function refresh(initial) {
  const previous = save && selectedOptions();
  fields.disabled = true;
  get("refresh-save").disabled = true;
  shownText("run-error", "");
  shownText("run-status", previous ? "Reading the most recent autosave…" : "");
  try {
    const data = initial || await request("/api/workspace");
    if (data.error) throw new Error(data.error);
    const sameCharacter = previous?.character_id === data.character_id;
    setWorkspace(data, sameCharacter ? previous : null);
    if (sameCharacter) {
      if (data.last_result?.report.extracted_at !== lastResult?.report.extracted_at) showResult(data.last_result, true);
    } else {
      showResult(data.last_result, true);
    }
    fields.disabled = !data.loadouts.length;
    if (!data.loadouts.length) shownText("run-error", "Equip a weapon in the game, wait for the autosave, then refresh.");
  } catch (error) {
    if (!lastResult) {
      showResult(null);
      get("empty-message").textContent = "Refresh the save to load your character and available loadouts.";
    }
    if (!save) get("character-name").textContent = "Save unavailable";
    shownText("run-error", error.message);
  } finally {
    shownText("run-status", "");
    get("refresh-save").disabled = false;
  }
}

get("loadout").addEventListener("change", () => updateStances(get("stance").value));
get("refresh-save").addEventListener("click", () => refresh());
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const selected = selectedOptions();
  fields.disabled = true;
  get("refresh-save").disabled = true;
  get("run-simulation").textContent = "Simulating…";
  get("result-content").setAttribute("aria-busy", "true");
  shownText("run-error", "");
  shownText("run-status", "Reading the latest save and simulating encounters…");
  try {
    const result = await request("/api/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(selected),
    });
    setWorkspace(result.workspace, selected);
    showResult(result);
    get("results-title").focus();
  } catch (error) {
    shownText("run-error", error.message);
  } finally {
    fields.disabled = !save?.loadouts.length;
    get("refresh-save").disabled = false;
    get("run-simulation").textContent = "Run simulation";
    shownText("run-status", "");
    get("result-content").setAttribute("aria-busy", "false");
  }
});

for (const id of ["only-session", "rank-by"]) {
  get(id).addEventListener("change", () => {
    visibleLimit = pageSize;
    renderRanking();
  });
}
get("show-skill-xp").addEventListener("change", (event) => {
  get("ranking-table").toggleAttribute("data-skill-xp", event.target.checked);
});
get("show-more").addEventListener("click", () => {
  const previous = visibleLimit;
  visibleLimit += pageSize;
  renderRanking();
  get("ranking-rows").querySelectorAll(".encounter-button")[previous]?.focus();
});

function download(contents, format, mime) {
  const url = URL.createObjectURL(new Blob([contents], { type: mime }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `combat.${format}`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

get("download-csv").addEventListener("click", () => download(lastResult.csv, "csv", "text/csv"));
get("download-json").addEventListener("click", () => download(JSON.stringify(lastResult.report, null, 2), "json", "application/json"));
const initialState = get("initial-state");
let initial;
try {
  initial = JSON.parse(initialState.textContent);
} catch {
  // Retry from the API if the server did not include a starting state.
}
initialState.remove();
refresh(initial);
