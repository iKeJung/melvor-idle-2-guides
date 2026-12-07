"use strict";

const get = (id) => document.getElementById(id);
const whole = new Intl.NumberFormat("en", { maximumFractionDigits: 0 });
const decimal = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });
const signedWhole = new Intl.NumberFormat("en", { maximumFractionDigits: 0, signDisplay: "exceptZero" });
const signedDecimal = new Intl.NumberFormat("en", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const date = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const fields = get("simulation-fields");
const form = get("combat-form");
const hoursInput = get("hours");
const pageSize = 12;
const expandedEncounters = new Set();
let save;
let lastResult;
let leadingEncounter;
let reference;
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

function setMessage(id, message) {
  const element = get(id);
  if (element.textContent !== message) element.textContent = message;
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

function resolveStance(stances, value) {
  return stances.find(([id, name]) => [id, id.split(":").at(-1), name].some(
    (candidate) => candidate.toLowerCase() === value?.toLowerCase(),
  ))?.[0] || value;
}

function updateStances(preferred) {
  const loadout = save.loadouts.find((entry) => entry.id === get("loadout").value);
  const selected = loadout ? [loadout] : save.loadouts;
  const stances = new Map(selected.flatMap((entry) => entry.stances.map((stance) => [stance.id, stance.name])));
  const options = [["", "All stances"]];
  const savedName = loadout && stances.get(loadout.saved_stance);
  if (savedName || !loadout) options.push(["saved", savedName ? `${savedName} (saved)` : "Saved stances only"]);
  options.push(...stances);
  selectOptions(get("stance"), options, resolveStance([...stances], preferred));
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

function resolveLoadout(loadouts, value) {
  if (!value) return "";
  const match = loadouts.find((row) => [row.id, row.name, row.current ? "current" : null].some(
    (candidate) => candidate && candidate.toLowerCase() === value.toLowerCase(),
  ));
  return match ? match.id || "" : value;
}

function setWorkspace(data, previous) {
  save = data;
  get("character-name").textContent = data.character;
  get("save-information").textContent = `${date.format(new Date(data.save_modified_at))} · Build ${data.game_build ?? "unknown"}`;
  const defaults = data.defaults;
  selectOptions(get("skill"), data.skills.map((skill) => [skill, trainingLabel(skill)]), previous?.skill || defaults.skill);
  selectOptions(get("loadout"), [["", "All saved loadouts"], ...data.loadouts.map((row) => [row.id || "", `${row.name}${row.current ? " (current)" : ""}`])], previous?.loadout ?? resolveLoadout(data.loadouts, defaults.loadout));
  updateStances(previous?.stance ?? (defaults.saved_stance ? "saved" : defaults.stance));
  get("target").value = previous?.target ?? defaults.target ?? "";
  hoursInput.value = Number.isNaN(previous?.hours) ? "" : previous?.hours ?? defaults.hours;
  get("samples").value = Number.isNaN(previous?.samples) ? "" : previous?.samples ?? defaults.samples;
  get("prayer").value = (previous?.no_prayer ?? defaults.no_prayer) ? "none" : "both";
  if (!previous && (defaults.no_prayer || defaults.target)) get("more-options").open = true;
}

function validateHours() {
  const hours = hoursInput.valueAsNumber;
  const valid = Number.isFinite(hours) && hours > 0;
  setMessage("hours-error", valid ? "" : "Enter a duration greater than 0 hours.");
  if (valid) hoursInput.removeAttribute("aria-invalid");
  else hoursInput.setAttribute("aria-invalid", "true");
  return valid;
}

function metric(row, report, key = "xp") {
  if (key === "kills") return row.kills_per_hour;
  if (key !== "xp") return row[`${key}_gp_per_hour`];
  return report.skill === "Combat" ? row.combat_xp_per_hour : row.xp_per_hour[report.skill] || 0;
}

function trainingLabel(skill) {
  return skill === "Combat" ? "All primary skills" : skill;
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
  return formatDuration(row.stock_hours);
}

function formatDuration(hours) {
  return hours >= 1 ? `${decimal.format(hours)} h` : `${decimal.format(hours * 60)} min`;
}

function sessionStatus(row, report) {
  if (row.survives_session) return `Fits ${decimal.format(report.hours)} h`;

  const blockers = row.session_blockers ?? [
    row.flags.includes("Death predicted") && "death",
    row.stock_hours != null && row.stock_hours < report.hours && "supplies",
    row.flags.includes("Manual resume required when this enemy spawns") && "manual_resume",
  ];
  const reasons = [];
  if (blockers.includes("death")) reasons.push("Death predicted");
  if (blockers.includes("supplies")) {
    const limitingResource = row.resources.find((resource) => resource.stock_hours === row.stock_hours);
    reasons.push(`${limitingResource?.name ?? "Supplies"} run out in ${suppliesDuration(row)}`);
  }
  if (blockers.includes("manual_resume")) reasons.push("Manual resume required");
  return reasons.join(" · ") || "Does not fit the simulated session";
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
  primary.append(node("strong", formatter.format(metric(row, report, key))), node("span", `${rateLabel(report, key)} estimate`));
  const support = [
    `${whole.format(metric(row, report, key === "xp" ? "net" : "xp"))} ${rateLabel(report, key === "xp" ? "net" : "xp")}`,
  ];
  if (key !== "kills") support.push(`${decimal.format(row.kills_per_hour)} Kills/h`);
  const summary = node("div", undefined, "lead-summary");
  summary.append(
    node("p", sessionStatus(row, report), row.survives_session ? "session-status" : "session-status risk"),
    node("p", support.join(" · ")),
    skillRateList(row),
  );
  const availability = node("div", undefined, "lead-availability");
  availability.append(summary, pinButton(row, report));
  get("leading-result").replaceChildren(target, primary, availability);
}

function pinButton(row, report) {
  const button = node("button", "Pin as reference", "text-button pin-reference");
  button.type = "button";
  button.setAttribute("aria-label", `Pin as reference: ${row.target} · ${setupLabel(row)}`);
  button.setAttribute("aria-controls", "pinned-reference");
  button.addEventListener("click", () => {
    reference = { row, report };
    renderReference();
    get("reference-title").focus();
  });
  return button;
}

function renderReference() {
  get("pinned-reference").hidden = !reference;
  if (!reference) return;

  const { row, report } = reference;
  const current = lastResult?.report;
  const leader = leadingEncounter;
  const comparison = get("reference-comparison");
  get("reference-encounter").textContent = `${row.target} · ${setupLabel(row)}`;
  get("reference-context").textContent = reportContext(report);

  const pinnedXp = metric(row, report);
  const pinnedKills = row.kills_per_hour;
  const baseline = [
    [rateLabel(report), whole.format(pinnedXp)],
    [rateLabel(report, "kills"), decimal.format(pinnedKills)],
    ["Net GP/h", whole.format(row.net_gp_per_hour)],
    ["Supplies last", suppliesDuration(row)],
  ];
  if (!leader || leader === row) {
    let message = "Run another simulation or change the ranking to compare its leader.";
    if (!leader) {
      message = current?.encounters.length ? "Clear the session filter to compare the ranking leader."
        : "Run a simulation with matching encounters to compare results.";
    }
    comparison.replaceChildren(
      comparisonMetrics(baseline),
      node("p", message),
    );
    return;
  }

  const pinnedSupply = row.stock_hours;
  const currentSupply = leader.stock_hours;
  const supplyDelta = currentSupply - pinnedSupply;
  const supplyComparison = currentSupply == null || pinnedSupply == null ? "" :
    ` · ${supplyDelta > 0 ? "+" : supplyDelta < 0 ? "−" : ""}${formatDuration(Math.abs(supplyDelta))}`;
  const xp = metric(leader, current);
  const kills = leader.kills_per_hour;
  const sameSkill = current.skill === report.skill;
  const facts = [
    sameSkill
      ? [rateLabel(report), `${whole.format(pinnedXp)} → ${whole.format(xp)} · Δ ${signedWhole.format(xp - pinnedXp)}`]
      : ["XP/h", `${whole.format(pinnedXp)} (${trainingLabel(report.skill)}) → ${whole.format(xp)} (${trainingLabel(current.skill)})`],
    [rateLabel(report, "kills"), `${decimal.format(pinnedKills)} → ${decimal.format(kills)} · Δ ${signedDecimal.format(kills - pinnedKills)}`],
    ["Net GP/h", `${whole.format(row.net_gp_per_hour)} → ${whole.format(leader.net_gp_per_hour)} · Δ ${signedWhole.format(leader.net_gp_per_hour - row.net_gp_per_hour)}`],
    ["Supplies last", `${suppliesDuration(row)} → ${suppliesDuration(leader)}${supplyComparison}`],
  ];
  const heading = node("p", undefined, "reference-match");
  heading.append("Pinned → ranking leader: ", node("strong", leader.target), ` · ${setupLabel(leader)}`);
  comparison.replaceChildren(heading, comparisonMetrics(facts));
}

function comparisonMetrics(facts) {
  const list = node("dl", undefined, "reference-metrics");
  for (const [label, value] of facts) {
    const entry = node("div");
    entry.append(node("dt", label), node("dd", value));
    list.append(entry);
  }
  return list;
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
  cell.append(pinButton(row, report));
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

function encounterRow(row, report, order, goldMetric, index) {
  const main = node("tr", undefined, "data-row");
  main.setAttribute("role", "row");
  const heading = node("th", undefined, "encounter");
  heading.scope = "row";
  heading.setAttribute("role", "rowheader");
  const button = node("button", row.target, "encounter-button");
  button.type = "button";
  const details = encounterDetails(row, report, index);
  details.hidden = !expandedEncounters.has(row);
  button.setAttribute("aria-expanded", String(!details.hidden));
  button.setAttribute("aria-controls", details.id);
  button.addEventListener("click", () => {
    details.hidden = !details.hidden;
    button.setAttribute("aria-expanded", String(!details.hidden));
    if (details.hidden) expandedEncounters.delete(row);
    else expandedEncounters.add(row);
  });
  const breakdown = skillRateList(row);
  breakdown.classList.add("row-skill-rates");
  heading.append(button, node("span", `${row.area} · ${setupLabel(row)}`, "encounter-meta"), breakdown);
  if (!row.survives_session) heading.append(node("span", sessionStatus(row, report), "encounter-status risk"));
  main.append(
    heading,
    numberCell(rateLabel(report), whole.format(metric(row, report)), order === "xp" ? "active-metric" : ""),
    numberCell(rateLabel(report, "kills"), decimal.format(row.kills_per_hour), order === "kills" ? "active-metric" : ""),
    numberCell(rateLabel(report, goldMetric), whole.format(metric(row, report, goldMetric)), order === goldMetric ? "active-metric" : ""),
    numberCell("Supplies last", suppliesDuration(row)),
  );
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
  get("ranking-rows").replaceChildren(...current.flatMap((row, index) => encounterRow(row, report, order, goldMetric, index)));
  get("visible-count").textContent = `Showing ${whole.format(current.length)} of ${whole.format(rows.length)}${rows.length === all.length ? "" : ` · ${whole.format(all.length)} simulated`}`;
  get("filter-empty").hidden = rows.length > 0;
  get("ranking-table").hidden = rows.length === 0;
  leadingEncounter = rows[0];
  get("leading-result").hidden = !leadingEncounter;
  get("show-more").hidden = current.length >= rows.length;
  if (leadingEncounter) buildLeader(leadingEncounter, report, order);
  renderReference();
}

function reportContext(report) {
  const skill = trainingLabel(report.skill);
  const savedAt = date.format(new Date(report.save_modified_at));
  return `${skill} · ${decimal.format(report.hours)} h · Save ${savedAt}`;
}

function reportOptions(report) {
  const context = [];
  const selection = report.selection ?? {};
  if (selection.loadout) {
    const loadouts = [...new Set(report.setups.map((entry) => entry.loadout))];
    context.push(loadouts.length === 1 ? loadouts[0] : selection.loadout);
  } else context.push("All saved loadouts");
  if (selection.saved_stance) context.push("Saved stances");
  else if (selection.stance) context.push(report.encounters[0]?.stance ?? selection.stance.split(":").at(-1));
  else context.push("All stances");
  if (selection.target) context.push(selection.target);
  context.push(selection.no_prayer ? "Without prayer" : "With and without prayer");
  if (report.sample_limit != null) context.push(`Sample limit ${whole.format(report.sample_limit)}`);
  return context.join(" · ");
}

function updateResultStatus() {
  const report = lastResult?.report;
  const options = selectedOptions();
  const selection = report?.selection ?? {};
  const loadoutId = report?.setups.length === 1 ? report.setups[0].loadout_id : undefined;
  const loadout = selection.loadout && loadoutId ? loadoutId : resolveLoadout(save?.loadouts ?? [], selection.loadout);
  const stances = save?.loadouts.flatMap((entry) => entry.stances.map(({ id, name }) => [id, name])) ?? [];
  const stance = selection.saved_stance ? "saved" : resolveStance(stances, selection.stance) || "";
  const settingsDiffer = report && (options.skill !== report.skill || options.hours !== report.hours ||
    (report.sample_limit != null && options.samples !== report.sample_limit) ||
    options.loadout !== loadout || options.stance !== stance ||
    options.target !== (selection.target ?? "") || options.no_prayer !== Boolean(selection.no_prayer));
  const saveDiffers = report && save && (
    report.save_sha256 && save.save_sha256
      ? report.save_sha256 !== save.save_sha256
      : report.save_modified_at !== save.save_modified_at
  );
  const gameDiffers = report?.game_package_sha256 && save?.game_package_sha256 &&
    report.game_package_sha256 !== save.game_package_sha256;
  const differences = [settingsDiffer && "different settings", saveDiffers && "a different save",
    gameDiffers && "different game data"].filter(Boolean);
  setMessage("result-status", differences.length ? `Ranking uses ${differences.join(", ")}. Run again to update.` : "");
  return differences.length > 0;
}

function updateRunAction() {
  get("run-simulation").textContent = updateResultStatus() ? "Run updated simulation" : "Run simulation";
}

function showResult(bundle, cached = false) {
  lastResult = bundle;
  leadingEncounter = undefined;
  visibleLimit = pageSize;
  expandedEncounters.clear();
  get("leading-result").hidden = true;
  get("result-exports").hidden = !bundle;
  get("model-notes").hidden = !bundle;
  get("result-content").setAttribute("aria-busy", "false");
  document.querySelector(".skeleton").hidden = true;
  const report = bundle?.report;
  get("result-context").hidden = !report;
  get("ranked-results").hidden = !report?.encounters.length;
  get("empty-results").hidden = Boolean(report?.encounters.length);
  if (!report) {
    renderReference();
    get("empty-message").textContent = "Choose a skill and run a simulation to compare unlocked encounters.";
    return;
  }
  get("result-context-summary").replaceChildren(
    node("strong", cached ? "Previous simulation" : "Latest simulation"),
    ` · ${reportContext(report)}`,
  );
  get("result-options").textContent = reportOptions(report);
  get("limitations").replaceChildren(...report.limitations.map((note) => node("li", note)));
  if (!report.encounters.length) {
    renderReference();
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
  setMessage("save-message", initial ? "" : "Reading the most recent autosave…");
  try {
    const data = initial || await request("/api/workspace");
    if (data.error) throw new Error(data.error);
    const sameCharacter = previous?.character_id === data.character_id;
    setWorkspace(data, sameCharacter ? previous : null);
    if (sameCharacter) {
      if (data.last_result?.report.extracted_at !== lastResult?.report.extracted_at) showResult(data.last_result, true);
    } else {
      reference = undefined;
      rankingInitialized = false;
      showResult(data.last_result, true);
    }
    fields.disabled = !data.loadouts.length;
    setMessage("save-message", data.loadouts.length ? "" :
      "Equip a weapon in the game, wait for the autosave, then select Refresh save.");
  } catch (error) {
    if (!lastResult) {
      showResult(null);
      get("empty-message").textContent = "Refresh the save to load your character and available loadouts.";
    }
    if (!save) get("character-name").textContent = "Save unavailable";
    const missingSave = /^(Could not find a Melvor Idle 2 save|no \.sav file under|save file not found)/i.test(error.message);
    setMessage("save-message", missingSave
      ? "No save found. Open your character in Melvor Idle 2, wait for an autosave, then select Refresh save."
      : `Could not refresh the save. ${error.message}`);
  } finally {
    updateRunAction();
    get("refresh-save").disabled = false;
  }
}

get("loadout").addEventListener("change", () => updateStances(get("stance").value));
get("refresh-save").addEventListener("click", () => refresh());
get("clear-reference").addEventListener("click", () => {
  reference = undefined;
  renderReference();
  const destination = leadingEncounter ? get("leading-result").querySelector(".pin-reference") : get("results-title");
  destination.focus();
});
form.addEventListener("input", (event) => {
  if (event.target === hoursInput && hoursInput.hasAttribute("aria-invalid")) validateHours();
  if (event.target.tagName === "INPUT") updateRunAction();
});
form.addEventListener("change", updateRunAction);
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (fields.disabled) return;
  if (!validateHours()) {
    hoursInput.focus();
    return;
  }
  if (!get("samples").validity.valid) get("more-options").open = true;
  if (!form.reportValidity()) return;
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
    setMessage("save-message", "");
    showResult(result);
    get("results-title").focus();
  } catch (error) {
    shownText("run-error", error.message);
  } finally {
    fields.disabled = !save?.loadouts.length;
    get("refresh-save").disabled = false;
    updateRunAction();
    shownText("run-status", "");
    get("result-content").setAttribute("aria-busy", "false");
  }
});

get("only-session").addEventListener("change", () => {
  visibleLimit = pageSize;
  renderRanking();
});
get("rank-by").addEventListener("change", renderRanking);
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
if (initial?.return_to_previous) {
  history.replaceState({ ...history.state, returnToDashboard: true }, "");
}
get("back-to-dashboard").addEventListener("click", (event) => {
  if (!history.state?.returnToDashboard || history.length <= 1 || event.button !== 0 ||
      event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  history.back();
});
refresh(initial);
