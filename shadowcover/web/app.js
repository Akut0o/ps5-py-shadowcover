const $ = (s) => document.querySelector(s);
const state = {
  games: [],
  id: null,
  images: {},
  param: null,
  batch: [],
};

async function api(url, body) {
  const opt = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Editor": "1" },
    body: JSON.stringify(body),
  };
  const r = await fetch(url, opt);
  const ct = r.headers.get("Content-Type") || "";
  if (ct.includes("application/json")) {
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  }
  if (!r.ok) throw new Error(r.statusText);
  return r;
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("#themeBtn").textContent = theme === "light" ? "Dark mode" : "Light mode";
  localStorage.setItem("shadowcover-theme", theme);
}

function confirmWrite(text) {
  return window.confirm(text + "\n\nOriginal files are backed up before anything is written.");
}

function renderStatus(st) {
  const pill = $("#connPill");
  if (st.connected) {
    pill.textContent = st.mock ? "Mock console" : ("Connected " + st.host);
    pill.className = "pill ok";
  } else {
    pill.textContent = "Not connected";
    pill.className = "pill bad";
  }
  const lines = [];
  if (st.api) lines.push(st.api.ok ? ("ShadowMountPlus " + (st.api.shadowmount_version || "reachable")) : ("API: " + (st.api.error || "missing")));
  if (st.ftp) lines.push(st.ftp.ok ? ("FTP: " + (st.ftp.banner || "reachable")) : ("FTP: " + (st.ftp.error || "missing")));
  (st.warnings || []).forEach((w) => lines.push(w));
  if (st.firmware_hint) lines.push(st.firmware_hint);
  $("#statusBox").textContent = lines.join("\n");
  $("#refreshHint").textContent = st.refresh_hint || "";
}

function filteredGames() {
  const q = $("#search").value.trim().toLowerCase();
  const f = $("#filter").value;
  const sort = $("#sort").value;
  let list = state.games.slice();
  if (q) list = list.filter((g) => (g.name || "").toLowerCase().includes(q) || (g.title_id || "").toLowerCase().includes(q));
  if (f === "ps5" || f === "ps4") list = list.filter((g) => g.platform === f);
  if (f === "folder" || f === "image") list = list.filter((g) => g.source_type === f);
  list.sort((a, b) => {
    if (sort === "id") return a.title_id.localeCompare(b.title_id);
    if (sort === "platform") return (a.platform || "").localeCompare(b.platform || "") || (a.name || "").localeCompare(b.name || "");
    return (a.name || "").localeCompare(b.name || "", undefined, { sensitivity: "base" });
  });
  return list;
}

function renderGrid() {
  const grid = $("#grid");
  grid.textContent = "";
  const list = filteredGames();
  if (!list.length) {
    grid.innerHTML = "<p class='muted'>No games match.</p>";
    return;
  }
  for (const g of list) {
    const b = document.createElement("button");
    b.className = "g" + (g.title_id === state.id ? " on" : "");
    b.type = "button";
    const img = document.createElement("img");
    img.src = "/icon?id=" + encodeURIComponent(g.title_id);
    img.alt = "";
    const name = document.createElement("div");
    name.className = "name";
    name.textContent = g.name || g.title_id;
    const id = document.createElement("div");
    id.className = "id";
    id.textContent = g.title_id + " · " + (g.platform || "") + " · " + (g.source_type || "");
    b.append(img, name, id);
    b.onclick = () => openGame(g);
    grid.append(b);
  }
}

async function loadGames() {
  try {
    state.games = await api("/games");
    renderGrid();
  } catch (e) {
    $("#grid").textContent = "Error: " + e.message;
  }
}

function setTile(name, iconUrl, bgUrl) {
  $("#tileName").textContent = name || "";
  if (iconUrl) $("#tileIcon").src = iconUrl;
  if (bgUrl) $("#tileBg").src = bgUrl;
}

async function openGame(g) {
  state.id = g.title_id;
  state.images = {};
  $("#editor").classList.remove("hidden");
  $("#gameTitle").textContent = (g.name || g.title_id);
  $("#gameMeta").textContent = g.title_id + " · " + (g.source_type || "") + " · " + (g.path || "");
  $("#log").textContent = "";
  $("#diff").textContent = "";
  $("#nameAll").value = g.name || "";
  setTile(g.name, "/icon?id=" + g.title_id, "/art?id=" + g.title_id + "&slot=pic0");
  $("#tileIcon").src = "/art?id=" + g.title_id + "&slot=icon0";
  renderGrid();
  await loadParam();
  await loadHistory();
}

function renderLangs(param) {
  const box = $("#langList");
  box.textContent = "";
  $("#defaultLang").value = param.default_language || "en-US";
  const titles = param.titles || {};
  const langs = Object.keys(titles);
  if (!langs.includes($("#defaultLang").value)) langs.unshift($("#defaultLang").value);
  for (const lang of langs) {
    const row = document.createElement("div");
    row.className = "lang-row";
    const lab = document.createElement("span");
    lab.textContent = lang;
    const inp = document.createElement("input");
    inp.type = "text";
    inp.dataset.lang = lang;
    inp.value = titles[lang] || "";
    inp.oninput = () => {
      if ($("#allLangs").checked) return;
      if (lang === $("#defaultLang").value) setTile(inp.value);
    };
    row.append(lab, inp);
    box.append(row);
  }
}

function renderFields(param) {
  const box = $("#fields");
  box.textContent = "";
  const expert = $("#expert").checked;
  for (const f of param.fields || []) {
    const lab = document.createElement("label");
    lab.textContent = f.key;
    const inp = document.createElement("input");
    inp.type = "text";
    inp.value = inp.defaultValue = f.value;
    inp.dataset.path = JSON.stringify(f.path);
    inp.readOnly = f.protected && !expert;
    lab.append(inp);
    box.append(lab);
  }
}

function showValidation(v) {
  const el = $("#validation");
  if (!v) { el.textContent = ""; return; }
  const lines = [];
  (v.errors || []).forEach((e) => lines.push("Error: " + e));
  (v.warnings || []).forEach((w) => lines.push("Warning: " + w));
  el.textContent = lines.join("\n") || "param.json looks usable.";
}

async function loadParam() {
  try {
    const param = await api("/param?id=" + encodeURIComponent(state.id));
    state.param = param;
    $("#nameAll").value = param.title || "";
    setTile(param.title);
    renderLangs(param);
    renderFields(param);
    showValidation(param.validation);
  } catch (e) {
    $("#fields").textContent = "Error: " + e.message;
  }
}

async function loadHistory() {
  const box = $("#history");
  box.textContent = "Loading…";
  try {
    const h = await api("/history?id=" + encodeURIComponent(state.id));
    box.textContent = "";
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = h.original ? "Original backup is stored." : "No original backup yet. The first save will create one.";
    box.append(p);
    for (const item of h.history || []) {
      const row = document.createElement("div");
      row.className = "row";
      const span = document.createElement("span");
      span.textContent = item.id + " · " + (item.reason || "");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "ghost";
      btn.textContent = "Restore this snapshot";
      btn.onclick = async () => {
        if (!confirmWrite("Restore snapshot " + item.id + " for " + state.id + "?")) return;
        try {
          const r = await api("/restore-history", { id: state.id, snapshot: item.id, confirm: true });
          $("#log").textContent = r.msg;
          await loadParam();
          await loadHistory();
          await loadGames();
        } catch (e) { $("#log").textContent = "Error: " + e.message; }
      };
      row.append(span, btn);
      box.append(row);
    }
  } catch (e) {
    box.textContent = "Error: " + e.message;
  }
}

function collectEdits() {
  const titles = {};
  document.querySelectorAll("#langList input").forEach((inp) => { titles[inp.dataset.lang] = inp.value; });
  const changes = [...document.querySelectorAll("#fields input")]
    .filter((i) => i.value !== i.defaultValue)
    .map((i) => ({ path: JSON.parse(i.dataset.path), value: i.value }));
  const all = $("#allLangs").checked;
  return {
    id: state.id,
    name_all: all ? $("#nameAll").value.trim() : "",
    titles: all ? {} : titles,
    default_language: $("#defaultLang").value.trim(),
    changes,
    images: state.images,
  };
}

async function handleFile(slot, file) {
  if (!file) return;
  const keepDds = $("#keepDds").checked && file.name.toLowerCase().endsWith(".dds");
  const dataUrl = await new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => resolve(fr.result);
    fr.onerror = reject;
    fr.readAsDataURL(file);
  });
  const raw = dataUrl.split(",")[1];
  try {
    const prep = await api("/prepare-image", { slot, data: raw, keep_dds: keepDds });
    const key = keepDds ? slot + ".dds" : slot + ".png";
    state.images[key] = raw;
    const prev = $("#prev-" + slot);
    prev.textContent = "";
    const notes = document.createElement("div");
    notes.className = "muted";
    notes.textContent = (prep.notes || []).join(" · ") || (prep.info.width + "×" + prep.info.height);
    prev.append(notes);
    if (prep.preview) {
      const img = document.createElement("img");
      img.src = "data:image/png;base64," + prep.preview;
      prev.append(img);
      if (slot === "icon0") $("#tileIcon").src = img.src;
      if (slot === "pic0") $("#tileBg").src = img.src;
    }
  } catch (e) {
    $("#prev-" + slot).textContent = "Error: " + e.message;
  }
}

function bindDrop() {
  document.querySelectorAll(".drop").forEach((drop) => {
    const slot = drop.dataset.slot;
    const input = drop.querySelector("input");
    input.onchange = () => handleFile(slot, input.files[0]);
    drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
    drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = (e) => {
      e.preventDefault();
      drop.classList.remove("over");
      handleFile(slot, e.dataTransfer.files[0]);
    };
  });
}

async function refreshStatus() {
  try { renderStatus(await api("/status")); } catch (e) { $("#statusBox").textContent = e.message; }
}

async function loadConfig() {
  const cfg = await api("/config");
  $("#ver").textContent = cfg.version || "";
  const sel = $("#profileSelect");
  sel.innerHTML = "<option value=''>—</option>";
  for (const p of cfg.profiles || []) {
    const o = document.createElement("option");
    o.value = p.name;
    o.textContent = p.name + " (" + p.host + ")";
    sel.append(o);
  }
  if (!localStorage.getItem("shadowcover-theme") && cfg.theme) setTheme(cfg.theme);
  if (cfg.connected_host) $("#host").value = cfg.connected_host;
}

$("#themeBtn").onclick = () => setTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light");
$("#search").oninput = renderGrid;
$("#sort").onchange = renderGrid;
$("#filter").onchange = renderGrid;
$("#reloadBtn").onclick = loadGames;
$("#expert").onchange = () => state.param && renderFields(state.param);
$("#allLangs").onchange = () => {
  $("#nameAll").disabled = !$("#allLangs").checked;
};
$("#nameAll").oninput = () => setTile($("#nameAll").value);

$("#connectBtn").onclick = async () => {
  try {
    const st = await api("/connect", {
      host: $("#host").value.trim(),
      ftp_port: Number($("#ftpPort").value || 2121),
      api_port: Number($("#apiPort").value || 10101),
    });
    renderStatus(st);
    await loadGames();
  } catch (e) { $("#statusBox").textContent = "Error: " + e.message; }
};

$("#scanBtn").onclick = async () => {
  $("#scanMsg").textContent = "Scanning the local /24 for port 10101…";
  try {
    const r = await api("/discover", {});
    $("#scanMsg").textContent = r.hosts.length ? ("Found: " + r.hosts.join(", ")) : "No ShadowMountPlus API found on the local network.";
    if (r.hosts[0] && !$("#host").value) $("#host").value = r.hosts[0];
  } catch (e) { $("#scanMsg").textContent = "Error: " + e.message; }
};

$("#saveProfileBtn").onclick = async () => {
  try {
    await api("/profiles", {
      name: $("#profileName").value.trim() || $("#host").value.trim(),
      host: $("#host").value.trim(),
      ftp_port: Number($("#ftpPort").value || 2121),
      api_port: Number($("#apiPort").value || 10101),
    });
    await loadConfig();
  } catch (e) { $("#statusBox").textContent = "Error: " + e.message; }
};

$("#deleteProfileBtn").onclick = async () => {
  const name = $("#profileSelect").value;
  if (!name) return;
  await api("/profiles/delete", { name });
  await loadConfig();
};

$("#profileSelect").onchange = async () => {
  const cfg = await api("/config");
  const p = (cfg.profiles || []).find((x) => x.name === $("#profileSelect").value);
  if (!p) return;
  $("#host").value = p.host;
  $("#ftpPort").value = p.ftp_port;
  $("#apiPort").value = p.api_port;
  $("#profileName").value = p.name;
};

$("#previewBtn").onclick = async () => {
  try {
    const r = await api("/preview", collectEdits());
    $("#diff").textContent = r.diff || "(no param.json changes)";
    showValidation(r.validation);
  } catch (e) { $("#diff").textContent = "Error: " + e.message; }
};

$("#saveBtn").onclick = async () => {
  if (!state.id) return;
  if (!confirmWrite("Write changes for " + state.id + " to the console?")) return;
  $("#log").textContent = "Working…";
  try {
    const body = collectEdits();
    body.confirm = true;
    const r = await api("/apply", body);
    $("#log").textContent = r.msg + (r.refresh_hint ? "\n\n" + r.refresh_hint : "");
    state.images = {};
    await loadParam();
    await loadHistory();
    await loadGames();
    const g = state.games.find((x) => x.title_id === state.id);
    if (g) {
      $("#gameTitle").textContent = g.name || g.title_id;
      $("#gameMeta").textContent = g.title_id + " · " + (g.source_type || "") + " · " + (g.path || "");
    }
  } catch (e) { $("#log").textContent = "Error: " + e.message; }
};

$("#restoreBtn").onclick = async () => {
  if (!state.id) return;
  if (!confirmWrite("Restore the original files for " + state.id + "? Current files will be snapshotted first.")) return;
  try {
    const r = await api("/restore", { id: state.id, confirm: true });
    $("#log").textContent = r.msg;
    await loadParam();
    await loadHistory();
    await loadGames();
    const g = state.games.find((x) => x.title_id === state.id);
    if (g) {
      $("#gameTitle").textContent = g.name || g.title_id;
      $("#gameMeta").textContent = g.title_id + " · " + (g.source_type || "") + " · " + (g.path || "");
    }
  } catch (e) { $("#log").textContent = "Error: " + e.message; }
};

$("#rescanBtn").onclick = async () => {
  try {
    const r = await api("/rescan", {});
    $("#log").textContent = r.msg;
  } catch (e) { $("#log").textContent = "Error: " + e.message; }
};

$("#backupAllBtn").onclick = async () => {
  $("#libLog").textContent = "Working…";
  try { $("#libLog").textContent = (await api("/backupall", {})).msg; }
  catch (e) { $("#libLog").textContent = "Error: " + e.message; }
};

$("#restoreAllBtn").onclick = async () => {
  if (!confirmWrite("Restore original files for every game that has a backup?")) return;
  $("#libLog").textContent = "Working…";
  try { $("#libLog").textContent = (await api("/restore-all", { confirm: true })).msg; await loadGames(); }
  catch (e) { $("#libLog").textContent = "Error: " + e.message; }
};

$("#importBackup").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const dataUrl = await new Promise((resolve) => { const fr = new FileReader(); fr.onload = () => resolve(fr.result); fr.readAsDataURL(file); });
  try { $("#libLog").textContent = (await api("/import-backup", { zip: dataUrl.split(",")[1] })).msg; }
  catch (err) { $("#libLog").textContent = "Error: " + err.message; }
  e.target.value = "";
};

$("#importCsv").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const text = await file.text();
  try {
    const r = await api("/import-csv", { csv: text });
    state.batch = r.rows || [];
    const box = $("#batchRows");
    box.textContent = "";
    state.batch.forEach((row, i) => {
      const lab = document.createElement("label");
      lab.textContent = row.title_id;
      const inp = document.createElement("input");
      inp.value = row.title_name;
      inp.oninput = () => { state.batch[i].title_name = inp.value; };
      lab.append(inp);
      box.append(lab);
    });
    $("#batchBox").classList.toggle("hidden", !state.batch.length);
    $("#libLog").textContent = state.batch.length + " CSV row(s) loaded.";
  } catch (err) { $("#libLog").textContent = "Error: " + err.message; }
  e.target.value = "";
};

$("#batchApplyBtn").onclick = async () => {
  if (!confirmWrite("Apply " + state.batch.length + " batch rename(s) to the console?")) return;
  try { $("#libLog").textContent = (await api("/batch", { items: state.batch, confirm: true })).msg; await loadGames(); }
  catch (e) { $("#libLog").textContent = "Error: " + e.message; }
};

$("#importPack").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  if (!confirmWrite("Import this cover pack and write matching titles/artwork to the console?")) { e.target.value = ""; return; }
  const dataUrl = await new Promise((resolve) => { const fr = new FileReader(); fr.onload = () => resolve(fr.result); fr.readAsDataURL(file); });
  try { $("#libLog").textContent = (await api("/import-pack", { zip: dataUrl.split(",")[1], confirm: true })).msg; await loadGames(); }
  catch (err) { $("#libLog").textContent = "Error: " + err.message; }
  e.target.value = "";
};

$("#sgdbSearch").onclick = async () => {
  const key = $("#sgdbKey").value.trim();
  if (key) await api("/config/key", { steamgriddb_key: key });
  const q = $("#sgdbQuery").value.trim() || state.id || "";
  $("#sgdbResults").textContent = "Searching…";
  try {
    const r = await api("/sgdb/search", { q });
    const box = $("#sgdbResults");
    box.textContent = "";
    if (!r.results.length) { box.textContent = "No matches."; return; }
    for (const item of r.results) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "ghost";
      b.textContent = item.name;
      b.onclick = async () => {
        const art = await api("/sgdb/art", { id: item.id });
        box.textContent = "";
        const add = (list, slot) => {
          (list || []).forEach((im) => {
            const img = document.createElement("img");
            img.src = im.thumb;
            img.title = slot;
            img.onclick = async () => {
              const dl = await api("/sgdb/download", { url: im.url, slot });
              state.images[slot + ".png"] = dl.data;
              const prev = $("#prev-" + slot);
              prev.textContent = "";
              const p = document.createElement("img");
              p.src = "data:image/png;base64," + dl.preview;
              prev.append(p);
              if (slot === "icon0") $("#tileIcon").src = p.src;
              if (slot === "pic0") $("#tileBg").src = p.src;
            };
            box.append(img);
          });
        };
        add(art.icons, "icon0");
        add(art.heroes, "pic0");
        add(art.grids, "pic1");
      };
      box.append(b);
    }
  } catch (e) { $("#sgdbResults").textContent = "Error: " + e.message; }
};

bindDrop();
setTheme(localStorage.getItem("shadowcover-theme") || "dark");
loadConfig().then(refreshStatus).then(loadGames).catch((e) => { $("#statusBox").textContent = e.message; });
