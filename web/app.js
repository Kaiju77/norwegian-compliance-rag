"use strict";

const byId = id => document.getElementById(id);
const labels = {
  missing: "Mangler", partial: "Delvis", error: "Feil",
  covered: "Dekket", not_applicable: "Gjelder ikke"
};
const order = Object.keys(labels);
let examples = [], running = false, report, asking = false, demo;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function api(path, body) {
  let response, data;
  try {
    response = await fetch("/api/" + path, body ? {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
    } : {});
    data = await response.json();
  } catch {
    throw new Error("Ingen kontakt med den lokale serveren. Kontroller at den kjører.");
  }
  if (!response.ok) throw new Error(data.error);
  return data;
}

const tabs = ["gap", "rules", "ask"];
for (const tab of tabs) {
  byId(tab + "Tab").onclick = () => {
    for (const id of tabs) {
      byId(id).hidden = id !== tab;
      byId(id + "Tab").setAttribute("aria-pressed", String(id === tab));
    }
  };
}

async function start() {
  try {
    const response = await fetch("./demo.json");
    if (response.ok) demo = await response.json();
  } catch {
    // The local server has no snapshot.
  }
  byId("mode").textContent = demo ? "Demo" : "Kjører lokalt";
  if (demo) {
    byId("source").replaceChildren();
    byId("company").hidden = byId("runBar").hidden = byId("meter").hidden = true;
    byId("questionForm").hidden = byId("askIntro").hidden = true;
    byId("banner").hidden = byId("own").hidden = byId("prepared").hidden = false;
    byId("stamp").textContent = demo.model + " · " + demo.date;
    byId("split").onchange = byId("language").onchange = showQuestions;
    showQuestions();
  }
  document.querySelector("main").hidden = false;
  examples = (demo || await api("examples")).examples;
  for (const e of examples) {
    byId("source").add(new Option("Syntetisk eksempel " + e.id + " · " + e.name + " (" + (e.label || "HMS") + ")", e.id));
  }
  if (demo) byId("source").onchange();
  else {
    byId("rulesTab").hidden = byId("sources").hidden = false;
    await refreshRules();
  }
}

function selectedSources() {
  return Array.from(byId("sources").querySelectorAll(":checked"), input => input.value);
}

function updateScores() {
  const example = examples.find(item => item.id === byId("source").value);
  const sources = selectedSources();
  const matches = example && sources.length === 1 && sources[0] === example.framework;
  const preview = byId("exampleScores");
  preview.hidden = !matches;
  preview.textContent = matches ? "Fasit for " + example.label + " · " +
    ["covered", "partial", "missing", "not_applicable"]
      .map(key => labels[key] + " " + (example.counts[key] || 0)).join(" · ") : "";
  byId("scores").hidden = !matches || report?.handbook !== example.id;
}
byId("sources").onchange = updateScores;

byId("source").onchange = () => {
  const e = examples.find(item => item.id === byId("source").value);
  byId("upload").hidden = byId("file").disabled = byId("company").disabled = Boolean(e);
  byId("synthetic").hidden = !e;
  if (demo) {
    byId("report").hidden = false;
    byId("title").textContent = e.name;
    byId("rows").replaceChildren();
    byId("filter").value = "";
    render(e);
    return;
  }
  if (e) {
    for (const input of byId("sources").querySelectorAll("input[type=checkbox]")) {
      input.checked = input.value === e.framework;
    }
  }
  updateScores();
  byId("name").value = e ? e.name : "";
  byId("employees").value = e ? e.employees : "";
  byId("danger").value = e ? (e.special_danger ? "yes" : "no") : "";
};

byId("file").onchange = () => {
  byId("filename").textContent = byId("file").files[0]?.name || "Ingen fil valgt";
};

function readFile(file) {
  if (!file || file.size > 2 * 1024 * 1024) throw new Error("Velg en fil på høyst 2 MB.");
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = () => reject(new Error("Kan ikke lese filen."));
    reader.readAsDataURL(file);
  });
}

function showLaw(box, chunk) {
  box.replaceChildren(element("h3", chunk.citation), element("p", chunk.text, "text"));
  if (/^https:\/\/(www\.)?lovdata\.no\//i.test(chunk.url)) {
    const link = element("a", "Åpne i Lovdata ↗");
    link.href = chunk.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    box.append(link);
  }
}

function finding(f) {
  const row = element("details", null, "finding " + f.status);
  row.dataset.status = f.status;
  const summary = element("summary");
  const badge = element("span", labels[f.status], "badge");
  const description = element("span", f.requirement);
  description.append(element("small", f.citation));
  if (f.expected && f.expected !== f.status) {
    description.append(element("strong", "Fasit: " + labels[f.expected], "expected"));
  }
  summary.append(badge, description);
  const panel = element("div", null, "columns detail");
  const law = element("div");
  law.append(element("h3", f.citation));
  for (const excerpt of f.law_text) law.append(element("blockquote", excerpt));
  const full = element("div", "Henter kildetekst …");
  law.append(full);
  const book = element("div");
  book.append(element("h3", "Vurdering"), element("p", f.error || f.reason, "text"));
  for (const flag of f.flags) {
    book.append(element("p", flag === "no valid passage cited" ? "Ingen gyldige utdrag ble oppgitt." : flag, "warning"));
  }
  if (f.dropped.length) book.append(element("p", "Ukjente utdrag utelatt: " + f.dropped.join(", "), "warning"));
  for (const p of f.passages) {
    const title = p.heading.startsWith(p.id + " ") ? p.heading : (p.id + " " + p.heading).trim();
    book.append(element("h3", "Håndbok · " + title), element("p", p.text, "text"));
  }
  panel.append(law, book);
  row.append(summary, panel);
  row.ontoggle = async () => {
    if (!row.open || full.dataset.loaded) return;
    full.dataset.loaded = "true";
    try {
      showLaw(full, demo ? demo.chunks[f.chunk_id] : await api("chunk/" + encodeURIComponent(f.chunk_id)));
    } catch (e) {
      full.textContent = e.message;
      delete full.dataset.loaded;
    }
  };
  return row;
}

for (const status of order) byId("filter").add(new Option(labels[status], status));
function filterRows() {
  const filter = byId("filter").value;
  for (const row of byId("rows").children) row.hidden = Boolean(filter && row.dataset.status !== filter);
  byId("empty").hidden = running || Boolean(document.querySelector(".finding:not([hidden])"));
}
byId("filter").onchange = filterRows;

function render(job) {
  const rows = byId("rows");
  for (const f of job.findings.slice(rows.childElementCount)) {
    const next = Array.from(rows.children).find(row => order.indexOf(row.dataset.status) > order.indexOf(f.status));
    rows.insertBefore(finding(f), next || null);
  }
  filterRows();
  byId("counts").replaceChildren();
  for (const status of order) {
    const count = job.findings.filter(f => f.status === status).length;
    if (status === "error" && !count) continue;
    const item = element("div", labels[status], status);
    item.prepend(element("b", count));
    byId("counts").append(item);
  }
  if (demo) {
    const yes = flag => flag ? "ja" : "nei";
    byId("progress").textContent = (job.sector ? job.sector + " · " : "") + job.employees + " ansatte · "
      + (job.framework === "personvern"
        ? "Kameraovervåking: " + yes(job.uses_cameras) + " · Overføring utenfor EØS: " + yes(job.third_country)
        : "Særlig fare for liv eller helse: " + yes(job.special_danger));
  } else {
    const prefix = {queued: "I kø", running: "Analyserer", done: "Ferdig", error: "Avbrutt"};
    byId("progress").textContent = prefix[job.status] + " · " + job.progress + " av " + job.total + " krav";
    byId("meter").max = job.total;
    byId("meter").value = job.progress;
  }
  if (job.scores) {
    const percent = n => n.toLocaleString("nb-NO", {style: "percent", maximumFractionDigits: 1});
    byId("scores").textContent = "Andel riktige vurderinger: " + percent(job.scores.accuracy)
      + " · Andel avvik funnet: " + percent(job.scores.gap_recall);
  }
}

function waiting() {
  byId("wait").textContent = !asking ? "" : running ?
    "Gapanalysen pågår. Spørsmålet venter på tur." : "Søker i lovene …";
}

byId("analysis").onsubmit = async event => {
  event.preventDefault();
  if (demo) return;
  byId("run").disabled = true;
  byId("actions").hidden = true;
  byId("gapError").textContent = "";
  try {
    const example = byId("source").value;
    const company = {name: byId("name").value.trim(), employees: byId("employees").valueAsNumber,
                     special_danger: byId("danger").value === "yes"};
    const file = byId("file").files[0];
    if (!example && !file) throw new Error("Velg en håndbok.");
    if (!example && (!company.name || !byId("analysis").checkValidity())) {
      throw new Error("Fyll ut navn, antall ansatte (heltall) og om det er særlig fare for liv eller helse.");
    }
    const body = example ? {example} : {company, filename: file.name, file: await readFile(file)};
    body.sources = selectedSources();
    const {job} = await api("gap", body);
    running = true;
    report = null;
    byId("report").hidden = false;
    byId("progress").textContent = "Starter analysen …";
    byId("counts").replaceChildren();
    byId("meter").value = 0;
    byId("title").textContent = (example ? "Syntetisk eksempel " + example + " · " : "") + company.name;
    byId("rows").replaceChildren();
    byId("filter").value = byId("scores").textContent = "";
    byId("report").scrollIntoView();
    while (running) {
      const data = await api("gap/" + job);
      render(data);
      if (data.status === "error") throw new Error(data.error);
      if (data.status === "done") {
        report = data.report;
        updateScores();
        break;
      }
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
  } catch (e) {
    byId("gapError").textContent = e.message;
    byId("gapError").scrollIntoView({block: "nearest"});
  } finally {
    running = false;
    byId("actions").hidden = !report;
    byId("run").disabled = false;
    waiting();
    filterRows();
  }
};

function download(data, filename) {
  const link = element("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(data)], {type: "application/json"}));
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
byId("download").onclick = () => download(report, "gapanalyse.json");
byId("print").onclick = () => window.print();

async function refreshRules(newDoc) {
  const sources = await api("rules");
  const checked = new Set(Array.from(byId("choices").querySelectorAll(":checked"), c => c.value));
  byId("choices").replaceChildren();
  byId("approved").replaceChildren(sources.length ? "" : "Ingen godkjente lister ennå.");
  for (const {doc, title, count} of sources) {
    const label = element("label");
    const input = element("input");
    input.type = "checkbox";
    input.value = doc;
    input.checked = checked.has(doc) || doc === newDoc;
    label.append(input, title + " · " + count + " krav");
    byId("choices").append(label);
    const row = element("div", null, "bar");
    const button = element("button", "Last ned liste");
    button.onclick = async () => {
      try {
        download(await api("rules/" + encodeURIComponent(doc)), doc + ".json");
      } catch (e) {
        byId("ruleError").textContent = e.message;
      }
    };
    row.append(element("strong", label.textContent), button);
    byId("approved").append(row);
  }
  updateScores();
}

function editClause([cid, point, heading, text], items) {
  const section = element("details");
  section.open = Boolean(items.length);
  const summary = element("summary");
  const panel = element("div", null, "detail");
  const rows = element("div");
  const add = element("button", "Legg til krav i " + point);
  add.type = "button";
  panel.append(element("p", text, "text"), rows, add);
  section.append(summary, panel);
  function count() {
    summary.textContent = point + " " + heading + " · " + rows.childElementCount + " krav";
  }
  function append(item) {
    const row = element("div", null, "duty");
    row.dataset.cid = cid;
    function field(name, title, value) {
      const label = element("label", title);
      const input = element("textarea");
      input.name = name;
      input.value = value;
      label.append(input);
      row.append(label);
      return input;
    }
    const duty = field("requirement", "Krav", item.requirement || "");
    duty.required = true;
    field("evidence", "Søkeord i håndboken · ett per linje", (item.evidence || []).join("\n"));
    const quote = field("quote", "Ordrett sitat · valgfritt", item.law_text?.[0] || "");
    if (item.suggested_quote) {
      row.append(element("p", "Modellens sitat finnes ikke i punktet og er utelatt: " +
                         item.suggested_quote, "warning"));
    }
    const warning = element("p", null, "warning");
    quote.oninput = () => {
      const invalid = quote.value && (!quote.value.trim() || !text.includes(quote.value));
      warning.textContent = invalid ? "Sitatet finnes ikke i punktet." :
        quote.value ? "" : "Uten bekreftet sitat";
      quote.setCustomValidity(invalid ? warning.textContent : "");
    };
    quote.oninput();
    const remove = element("button", "Slett krav");
    remove.type = "button";
    remove.onclick = () => { row.remove(); count(); };
    row.append(warning, remove);
    rows.append(row);
    count();
    return duty;
  }
  items.forEach(append);
  add.onclick = () => append({}).focus();
  count();
  return section;
}

function endReview() {
  byId("review").hidden = true;
  byId("clauses").replaceChildren();
  byId("ruleFiles").disabled = false;
  byId("ruleError").textContent = byId("ruleStatus").textContent = "";
}
byId("cancelReview").onclick = endReview;

async function approved(result) {
  endReview();
  byId("ruleStatus").textContent = result.title + " er godkjent og valgt under Gapanalyse.";
  await refreshRules(result.doc);
  byId("ruleStatus").scrollIntoView({block: "center"});
}

async function loadRules(event) {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = "";
  byId("ruleFiles").disabled = true;
  byId("ruleError").textContent = "";
  const status = byId("ruleStatus");
  try {
    if (event.target.id === "listFile") {
      status.textContent = "Leser listen …";
      if (file.size > 3 * 1024 * 1024) throw new Error("Listen er for stor.");
      const data = JSON.parse(await file.text());
      if (!data || Array.isArray(data) || typeof data !== "object") throw new SyntaxError();
      await approved(await api("rules/import", data));
      return;
    }
    status.textContent = "Henter krav fra " + file.name + " … Dette kan ta noen minutter.";
    const result = await api("rules/upload", {filename: file.name, file: await readFile(file)});
    const groups = new Map(result.clauses.map(([id]) => [id, []]));
    for (const item of result.requirements) groups.get(item.chunk_id).push(item);
    byId("review").dataset.draft = result.draft;
    byId("reviewTitle").textContent = result.title + " · " + groups.size + " punkter";
    byId("clauses").replaceChildren(...result.clauses.map(c => editClause(c, groups.get(c[0]))));
    byId("review").hidden = false;
    status.textContent = "Fant " + result.requirements.length + " krav.";
    byId("review").scrollIntoView();
  } catch (e) {
    endReview();
    byId("ruleError").textContent = e instanceof SyntaxError ? "Ugyldig JSON-liste." : e.message;
  }
}
byId("ruleFile").onchange = byId("listFile").onchange = loadRules;
byId("review").onsubmit = async event => {
  event.preventDefault();
  const draft = event.currentTarget.dataset.draft;
  const requirements = Array.from(document.querySelectorAll(".duty"), row => ({
    chunk_id: row.dataset.cid,
    requirement: row.querySelector("[name=requirement]").value,
    evidence: row.querySelector("[name=evidence]").value.split("\n"),
    quote: row.querySelector("[name=quote]").value
  }));
  byId("approve").disabled = byId("cancelReview").disabled = true;
  try {
    await approved(await api("rules/approve", {draft, requirements}));
  } catch (e) {
    byId("ruleError").textContent = e.message;
  } finally {
    byId("approve").disabled = byId("cancelReview").disabled = false;
  }
};

const NOT_COVERED = {
  nb: "Kildene dekker ikke spørsmålet.",
  nn: "Kjeldene dekkjer ikkje spørsmålet.",
  en: "The sources do not cover this question.",
};

function showAnswer(answer, result) {
  const refusal = NOT_COVERED[result.language] || NOT_COVERED.nb;
  answer.append(element("p", result.not_covered ? refusal : result.answer, "text"));
  showSources(answer, result.citations);
  if (result.see_also && result.see_also.length) {
    answer.append(element("p", "Se også", "see-also"));
    showSources(answer, result.see_also);
  }
}

function showSources(answer, sources) {
  for (const source of sources) {
    const citation = demo ? demo.chunks[source] : source;
    const row = element("details");
    const box = element("div", null, "detail");
    showLaw(box, citation);
    row.append(element("summary", citation.citation), box);
    answer.append(row);
  }
}

function showQuestions() {
  const split = byId("split").value, language = byId("language").value;
  const list = byId("questions");
  list.replaceChildren();
  for (const q of demo.questions) {
    if ((split && q.split !== split) || (language && q.language !== language)) continue;
    const row = element("details");
    const panel = element("div", null, "detail");
    row.append(element("summary", q.id + " · " + q.question), panel);
    row.ontoggle = () => {
      if (!row.open || panel.childElementCount) return;
      panel.append(element("h3", "Modellsvar"));
      showAnswer(panel, q);
      const verdict = q.hit === null
        ? (q.not_covered ? "Riktig avvist" : "Feil – burde vært avvist")
        : (q.hit ? "Kildetreff" : "Ingen kildetreff");
      panel.append(element("h3", "Fasit"), element("p", q.reference, "text"), element("strong", verdict));
    };
    list.append(row);
  }
  byId("questionCount").textContent = list.childElementCount + " spørsmål";
}

byId("questionForm").onsubmit = async event => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button");
  asking = button.disabled = true;
  waiting();
  byId("askError").textContent = "";
  const answer = byId("answer");
  answer.replaceChildren();
  const question = byId("question").value;
  try {
    const result = await api("ask", {question});
    answer.append(element("h2", result.question));
    showAnswer(answer, result);
  } catch (e) {
    byId("askError").textContent = e.message;
  } finally {
    asking = button.disabled = false;
    waiting();
  }
};

start().catch(e => {
  document.querySelector("main").hidden = false;
  byId("gapError").textContent = e.message;
});
