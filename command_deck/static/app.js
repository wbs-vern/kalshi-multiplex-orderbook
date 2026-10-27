const statusEl = document.getElementById("status");
const activeEl = document.getElementById("active");
const leaguesEl = document.getElementById("leagues");
const venuesEl = document.getElementById("venues");
const gamesEl = document.getElementById("games");
const filterEl = document.getElementById("filter");

const LEAGUES = [
  ["nhl", "NHL"],
  ["nba", "NBA"],
  ["nfl", "NFL"],
  ["ncaaf", "CFB"],
  ["ncaab", "CBB"],
];

let league = "nhl";
let selected = null;
let started = null;
let games = [];
let favesOnly = false;
const catalogByLeague = {};
const FAV_KEY = "command-deck-favorites";
const seenJobs = new Set();
const starBtn = document.getElementById("starBtn");
const favesBtn = document.getElementById("favesBtn");
const favoritesEl = document.getElementById("favorites");
const bruteBtn = document.getElementById("bruteBtn");
const bruteBtnSports = document.getElementById("bruteBtnSports");
const countEl = document.getElementById("count");
const slipEl = document.getElementById("slippage");
const slipWrap = document.getElementById("slipWrap");
const countYesEl = document.getElementById("countYes");
const countNoEl = document.getElementById("countNo");
const slipYesEl = document.getElementById("slipYes");
const slipNoEl = document.getElementById("slipNo");
const slipYesWrap = document.getElementById("slipYesWrap");
const slipNoWrap = document.getElementById("slipNoWrap");
const demoBtn = document.getElementById("demoBtn");
const stopBtn = document.getElementById("stopBtn");
let bruteForce = false;
let brutePrice = 97;
let MODE = "sports";
let LIVE_OK = false;
let LIVE_ONLY = false;
let KALSHI_ENV = "prod";
let pinnedEvent = "";
let liveMode = false;
let wordPrefix = "";
let wordRows = [];
let pendingWord = null;
let quoteTimer = 0;
let submitting = false;
let heardByTicker = {};
let wordSort = "alpha";
let bidRefreshMs = 5000;
let lastBidPaint = 0;
let includeLetters = false;
let disqualifyMode = false;
const disqualifyBtn = document.getElementById("disqualifyBtn");
const sortBtn = document.getElementById("sortBtn");
const sweepNosBtn = document.getElementById("sweepNosBtn");
let sweepArmed = false;
let sweepTimer = 0;
const venues = { kalshi: true, polymarket: true };
let termWs = null;
let term = null;
let fitAddon = null;

function termLog(line) {
  ensureTerm();
  const text = String(line);
  if (term) {
    for (const part of text.split("\n")) term.writeln(part);
    return;
  }
  const el = document.getElementById("term");
  if (!el) return;
  el.textContent += (el.textContent ? "\n" : "") + text;
}

function setStatus(ok, text) {
  statusEl.textContent = text;
  statusEl.classList.toggle("ok", ok);
  statusEl.classList.toggle("bad", !ok);
}

function setActive() {
  if (started) {
    activeEl.textContent = "live: " + started;
    activeEl.classList.add("on");
  } else if (selected) {
    activeEl.textContent = "selected: " + gameSlugs(selected);
    activeEl.classList.remove("on");
  } else {
    activeEl.textContent = "no game selected";
    activeEl.classList.remove("on");
  }
}

function readStoredFavs() {
  try {
    const raw = JSON.parse(localStorage.getItem(FAV_KEY) || "{}");
    return raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
  } catch {
    return {};
  }
}

let favMap = readStoredFavs();

function leagueFavs() {
  const list = favMap[league];
  return Array.isArray(list) ? list : [];
}

function setLeagueFavs(list) {
  favMap = { ...favMap, [league]: list };
  try {
    localStorage.setItem(FAV_KEY, JSON.stringify(favMap));
  } catch {
    /* memory map still works for this page */
  }
}

function currentFilter() {
  return filterEl.value.trim().toLowerCase();
}

function gameHay(game) {
  return `${game.id} ${game.title} ${game.subtitle} ${game.polymarket || ""}`.toLowerCase();
}

function selectedBackends() {
  const names = [];
  if (venues.kalshi) names.push("kalshi");
  if (venues.polymarket) names.push("polymarket");
  return names.length ? names : ["kalshi", "polymarket"];
}

function backendsCsv() {
  return selectedBackends().join(",");
}

function gameSlugs(game) {
  if (!game) return "";
  const parts = [];
  if (venues.kalshi) parts.push(game.kalshi || game.id);
  if (venues.polymarket && game.polymarket) parts.push(game.polymarket);
  return parts.join(",") || game.id;
}

function gameVenueLine(game) {
  const parts = [];
  if (venues.kalshi) parts.push("kalshi " + (game.kalshi || game.id));
  if (venues.polymarket) {
    parts.push(game.polymarket ? "poly " + game.polymarket : "poly (unmapped)");
  }
  return parts.join(" · ");
}

function renderVenues() {
  if (!venuesEl) return;
  venuesEl.innerHTML = "";
  for (const [id, label] of [["kalshi", "KALSHI"], ["polymarket", "POLYMARKET"]]) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "league" + (venues[id] ? " on" : "");
    btn.textContent = label;
    const lockedOff = MODE === "word" && id === "polymarket";
    if (lockedOff) {
      btn.disabled = true;
      btn.classList.remove("on");
    }
    btn.addEventListener("click", () => {
      if (MODE === "word" && id === "polymarket") {
        termLog("! word trader is kalshi-only for now");
        return;
      }
      const next = !venues[id];
      if (!next && selectedBackends().length === 1 && venues[id]) {
        termLog("! keep at least one venue on");
        return;
      }
      venues[id] = next;
      renderVenues();
      renderGames();
      setActive();
    });
    venuesEl.appendChild(btn);
  }
}

function isPhone() {
  const ua = navigator.userAgent || "";
  const mobile = /Android|iPhone|iPod|iPad|Mobile/i.test(ua);
  const coarse = window.matchMedia("(pointer: coarse)").matches;
  const narrow = window.matchMedia("(max-width: 900px)").matches;
  return mobile || (coarse && narrow);
}

function typingInChrome() {
  const el = document.activeElement;
  return Boolean(
    el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable)
  );
}

function applyPhone() {
  const on = isPhone();
  document.documentElement.classList.toggle("phone", on);
  document.body.classList.toggle("phone", on);
  if (term && !typingInChrome()) {
    term.options.fontSize = on ? 11 : 13;
    fitTerm();
  }
}

function applyMode(mode, live, liveOnly, kalshiEnv) {
  MODE = mode === "word" ? "word" : "sports";
  KALSHI_ENV = kalshiEnv === "demo" ? "demo" : "prod";
  LIVE_OK = Boolean(live);
  LIVE_ONLY = Boolean(liveOnly) && LIVE_OK && MODE === "word";
  document.body.classList.toggle("mode-word", MODE === "word");
  document.documentElement.classList.toggle("mode-word", MODE === "word");
  document.body.classList.toggle("live-only", LIVE_ONLY);
  const liveBadge = document.getElementById("liveBadge");
  if (liveBadge) {
    liveBadge.hidden = MODE !== "word";
    liveBadge.textContent = KALSHI_ENV.toUpperCase() + " · " + (LIVE_ONLY ? "LIVE" : "DRY");
    liveBadge.classList.toggle("dry", MODE === "word" && !LIVE_ONLY);
  }
  for (const el of document.querySelectorAll(".word-only")) el.hidden = MODE !== "word";
  for (const el of document.querySelectorAll(".sports-only")) el.hidden = MODE === "word";
  if (demoBtn) demoBtn.hidden = true;
  const startBtn = document.getElementById("startBtn");
  if (MODE === "word") {
    venues.kalshi = true;
    venues.polymarket = false;
    filterEl.placeholder = "filter mentions — try wfc";
    startBtn.textContent = "START";
    startBtn.disabled = false;
    startBtn.title = LIVE_ONLY
      ? (KALSHI_ENV.toUpperCase() + " LIVE orders")
      : (KALSHI_ENV.toUpperCase() + " dry-run");
  } else {
    venues.kalshi = true;
    venues.polymarket = true;
    filterEl.placeholder = "type fl here, then ★";
    startBtn.textContent = "START GAME";
    startBtn.disabled = false;
    startBtn.title = "";
  }
  renderVenues();
}

function visibleGames() {
  const favs = leagueFavs();
  if (favesOnly) {
    if (!favs.length) return [];
    return games.filter((game) => favs.some((token) => gameHay(game).includes(token)));
  }
  const q = currentFilter();
  if (!q) return games;
  return games.filter((game) => gameHay(game).includes(q));
}

function renderFavorites() {
  const favs = leagueFavs();
  const active = currentFilter();
  if (starBtn) starBtn.classList.toggle("on", Boolean(active) && favs.includes(active));
  if (favesBtn) favesBtn.classList.toggle("on", favesOnly);
  if (!favoritesEl) return;
  favoritesEl.innerHTML = "";
  if (!favs.length) {
    const empty = document.createElement("button");
    empty.type = "button";
    empty.className = "league";
    empty.disabled = true;
    empty.textContent = "no favorites yet";
    favoritesEl.appendChild(empty);
    return;
  }
  for (const token of favs) {
    const pick = document.createElement("button");
    pick.type = "button";
    pick.className = "league" + ((favesOnly || active === token) ? " on" : "");
    pick.textContent = "★ " + token;
    pick.addEventListener("click", () => {
      favesOnly = false;
      filterEl.value = token;
      selected = null;
      setActive();
      renderFavorites();
      renderGames();
    });
    const x = document.createElement("button");
    x.type = "button";
    x.className = "league";
    x.textContent = "× " + token;
    x.addEventListener("click", (event) => {
      event.stopPropagation();
      setLeagueFavs(favs.filter((item) => item !== token));
      selected = null;
      setActive();
      renderFavorites();
      renderGames();
    });
    favoritesEl.append(pick, x);
  }
}

function renderLeagues() {
  leaguesEl.innerHTML = "";
  const rows = MODE === "word" ? [["mentions", "MENTIONS"]] : LEAGUES;
  for (const [id, label] of rows) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "league" + (id === league ? " on" : "");
    btn.textContent = label;
    btn.addEventListener("click", () => {
      if (MODE === "word") return;
      league = id;
      selected = null;
      setActive();
      renderLeagues();
      loadGames();
    });
    leaguesEl.appendChild(btn);
  }
}

function renderGames() {
  const shown = visibleGames();
  gamesEl.innerHTML = "";
  if (!shown.length) {
    const empty = document.createElement("div");
    empty.className = "game";
    empty.textContent = favesOnly
      ? "no favorite matches"
      : (MODE === "word" ? "no active mention markets" : "no games");
    gamesEl.appendChild(empty);
    return;
  }
  for (const game of shown) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "game" + (selected && selected.id === game.id ? " on" : "");
    const title = document.createElement("strong");
    title.textContent = game.title;
    const meta = document.createElement("small");
    meta.textContent = [(game.start || ""), game.subtitle || "", gameVenueLine(game)].filter(Boolean).join(" · ");
    btn.append(title, meta);
    btn.addEventListener("click", () => {
      selected = game;
      setActive();
      renderGames();
      termLog("picked " + gameVenueLine(game));
    });
    gamesEl.appendChild(btn);
  }
}

async function loadGames(refresh) {
  const cacheKey = MODE === "word" ? "mentions" : league;
  if (refresh) delete catalogByLeague[cacheKey];
  if (!refresh && catalogByLeague[cacheKey]) {
    games = catalogByLeague[cacheKey];
    renderFavorites();
    renderGames();
    if (MODE === "word") focusPinnedEvent();
    return;
  }
  gamesEl.textContent = MODE === "word" ? "scanning Kalshi mentions…" : "loading…";
  const url = MODE === "word"
    ? ("/api/mentions" + (refresh ? "?refresh=1" : ""))
    : "/api/sports/games?league=" + encodeURIComponent(league);
  let tick = 0;
  const timer = MODE === "word"
    ? setInterval(() => {
        tick += 1;
        gamesEl.textContent = "scanning Kalshi mentions… " + tick + "s (can take a minute)";
      }, 1000)
    : 0;
  try {
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "catalog failed");
    games = data.games || [];
    if (!(MODE === "word" && !games.length && data.aborted)) {
      catalogByLeague[cacheKey] = games;
    }
    renderFavorites();
    renderGames();
    if (MODE === "word") {
      focusPinnedEvent();
      termLog(
        "mentions " + games.length
          + (data.cached ? " cache" : "")
          + (data.pinned ? (" pinned=" + data.pinned) : "")
          + " scanned=" + (data.scanned ?? "?")
          + " series=" + (data.series ?? "?")
          + " aborted=" + Boolean(data.aborted)
      );
    }
  } catch (err) {
    games = [];
    renderFavorites();
    renderGames();
    termLog("! " + String(err));
  } finally {
    if (timer) clearInterval(timer);
  }
}

async function refreshHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    setStatus(res.ok && data.ok, data.ok ? "online" : "unhealthy");
  } catch {
    setStatus(false, "offline");
  }
}

async function watchJob(jobId) {
  if (seenJobs.has(jobId)) return;
  seenJobs.add(jobId);
  const deadline = Date.now() + 6 * 60 * 1000;
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 1000));
    try {
      const res = await fetch("/api/jobs/" + encodeURIComponent(jobId));
      if (!res.ok) continue;
      const job = await res.json();
      if (job.status === "done" || job.status === "error") {
        termLog("[" + jobId + "] " + job.status);
        if (job.output) termLog(job.output);
        return;
      }
    } catch {
      /* keep polling */
    }
  }
  termLog("[" + jobId + "] still running");
}

async function runCommand(raw, { echoInput = true } = {}) {
  const command = raw.trim();
  if (!command) return;
  if (echoInput) termLog("$ " + command);
  try {
    const res = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command }),
    });
    const data = await res.json();
    if (!res.ok) {
      termLog("! " + (data.detail || "command failed"));
      return;
    }
    if (data.job_id) {
      termLog(data.output);
      watchJob(data.job_id);
    } else if (command.startsWith("sports list") || command.startsWith("sports play")) {
      termLog(data.output);
    } else {
      termLog(data.output);
    }
  } catch (err) {
    termLog("! " + String(err));
  }
}

function requireGame() {
  if (selected) return selected;
  termLog("! pick a game first");
  return null;
}

const refreshMentionsBtn = document.getElementById("refreshMentionsBtn");
if (refreshMentionsBtn) {
  refreshMentionsBtn.addEventListener("click", async () => {
    if (MODE !== "word") return;
    if (document.body.classList.contains("words-open") && selected) {
      termLog("refreshing orderbook " + selected.id);
      await loadWords(selected, true);
      return;
    }
    termLog("refreshing mention catalog…");
    await loadGames(true);
  });
}

document.getElementById("cacheBtn").addEventListener("click", () => {
  const game = requireGame();
  if (!game) return;
  runCommand("sports cache " + game.id + " " + backendsCsv());
});

document.getElementById("listBtn").addEventListener("click", () => {
  const game = requireGame();
  if (!game) return;
  runCommand("sports list " + game.id + " " + backendsCsv());
});

function runOptions() {
  const count = Math.max(1, Math.min(1000, Number(countEl && countEl.value) || 10));
  const slippage = Math.max(0, Math.min(99, Number(slipEl && slipEl.value) || 10));
  if (countEl) countEl.value = String(count);
  if (slipEl) slipEl.value = String(slippage);
  return { count, brute_force: bruteForce, slippage };
}

function wordOptions() {
  const count_yes = Math.max(1, Math.min(1000, Number(countYesEl && countYesEl.value) || 1));
  const count_no = Math.max(1, Math.min(1000, Number(countNoEl && countNoEl.value) || 1));
  const slippage_yes = Math.max(0, Math.min(99, Number(slipYesEl && slipYesEl.value) || 60));
  const slippage_no = Math.max(0, Math.min(99, Number(slipNoEl && slipNoEl.value) || 60));
  if (countYesEl) countYesEl.value = String(count_yes);
  if (countNoEl) countNoEl.value = String(count_no);
  if (slipYesEl) slipYesEl.value = String(slippage_yes);
  if (slipNoEl) slipNoEl.value = String(slippage_no);
  return {
    count_yes,
    count_no,
    slippage_yes,
    slippage_no,
    brute_force: bruteForce,
    brute_price: bruteForce ? brutePrice : null,
  };
}

function applyEventPin(event) {
  pinnedEvent = String(event || "").trim().toLowerCase();
  if (filterEl) {
    filterEl.hidden = Boolean(pinnedEvent);
    if (pinnedEvent) filterEl.value = pinnedEvent;
  }
}

function focusPinnedEvent() {
  if (!pinnedEvent || !games.length) return;
  selected = games.find((game) => game.id === pinnedEvent) || games[0];
  setActive();
  renderGames();
}

function applyTradeDefaults(data) {
  bruteForce = Boolean(data && data.brute_force);
  const price = Number(data && data.brute_price);
  if (Number.isFinite(price) && price >= 1 && price <= 97) brutePrice = Math.round(price);
  const countYes = Number(data && data.count_yes);
  const countNo = Number(data && data.count_no);
  if (countYesEl && Number.isFinite(countYes)) countYesEl.value = String(Math.max(1, Math.min(1000, countYes)));
  if (countNoEl && Number.isFinite(countNo)) countNoEl.value = String(Math.max(1, Math.min(1000, countNo)));
  const yes = Number(data && data.slippage_yes);
  const no = Number(data && data.slippage_no);
  if (slipYesEl && Number.isFinite(yes)) slipYesEl.value = String(Math.max(0, Math.min(99, yes)));
  if (slipNoEl && Number.isFinite(no)) slipNoEl.value = String(Math.max(0, Math.min(99, no)));
  if (slipEl && Number.isFinite(yes)) slipEl.value = String(Math.max(0, Math.min(99, yes)));
  const refresh = Number(data && data.bid_refresh);
  if (Number.isFinite(refresh)) bidRefreshMs = Math.max(0, Math.min(60, refresh)) * 1000;
  includeLetters = Boolean(data && data.include_letters);
  document.body.classList.toggle("include-letters", includeLetters);
  if (!includeLetters) wordPrefix = "";
}

function syncBruteUi() {
  if (bruteBtn) bruteBtn.classList.toggle("on", bruteForce);
  if (bruteBtnSports) bruteBtnSports.classList.toggle("on", bruteForce);
  if (slipWrap) slipWrap.style.display = bruteForce ? "none" : "flex";
  if (slipYesWrap) slipYesWrap.style.display = bruteForce ? "none" : "flex";
  if (slipNoWrap) slipNoWrap.style.display = "flex";
}

function ensureTerm() {
  if (term || typeof Terminal === "undefined") return;
  term = new Terminal({
    convertEol: true,
    fontSize: isPhone() ? 11 : 13,
    theme: { background: "#0a101c", foreground: "#eef3ff" },
  });
  fitAddon = new FitAddon.FitAddon();
  term.loadAddon(fitAddon);
  term.open(document.getElementById("term"));
  fitAddon.fit();
  term.onData((data) => {
    if (termWs && termWs.readyState === WebSocket.OPEN) termWs.send(data);
  });
  window.addEventListener("resize", () => fitTerm());
}

function fitTerm({ focus = false } = {}) {
  if (!fitAddon) return;
  requestAnimationFrame(() => {
    fitAddon.fit();
    if (focus && term && !typingInChrome()) term.focus();
  });
}

function showTermFull(label) {
  document.body.classList.add("term-full");
  const title = document.getElementById("termTitle");
  if (title) title.textContent = label || "trader";
  ensureTerm();
  fitTerm({ focus: true });
  setTimeout(() => fitTerm({ focus: true }), 80);
  setTimeout(() => fitTerm({ focus: true }), 320);
}

function hideTermFull() {
  document.body.classList.remove("term-full");
  fitTerm();
}

function connectTerm() {
  if (termWs) {
    try { termWs.close(); } catch {}
  }
  ensureTerm();
  if (term) {
    term.reset();
    fitTerm();
  }
  const proto = location.protocol === "https:" ? "wss" : "ws";
  termWs = new WebSocket(proto + "://" + location.host + "/api/sports/term");
  termWs.binaryType = "arraybuffer";
  termWs.onmessage = (event) => {
    const chunk = typeof event.data === "string"
      ? event.data
      : new TextDecoder().decode(event.data);
    if (term) term.write(chunk);
    else termLog(chunk);
  };
  termWs.onclose = () => {
    started = null;
    setActive();
    termLog("trader session closed");
  };
}

async function startSports() {
  const game = requireGame();
  if (!game) return;
  const opts = runOptions();
  const res = await fetch("/api/sports/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ game: game.id, backends: backendsCsv(), ...opts }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "start failed");
  started = game.id;
  setActive();
  termLog("started " + (data.slugs || game.id));
  termLog((data.argv || []).join(" "));
  termLog("tracking " + game.title);
  showTermFull(game.title || game.id);
  connectTerm();
}

async function startWord(live) {
  const game = requireGame();
  if (!game) return;
  const opts = wordOptions();
  const res = await fetch("/api/word/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ market: game.id, live: Boolean(live), ...opts }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "start failed");
  started = game.id;
  setActive();
  termLog((live ? "live " : "demo ") + (data.market || game.id));
  termLog((data.argv || []).join(" "));
  showTermFull(game.title || game.id);
  connectTerm();
}

function setLiveMode(on) {
  if (LIVE_ONLY) on = true;
  liveMode = Boolean(on) && LIVE_OK;
  if (demoBtn) demoBtn.classList.toggle("on", !LIVE_ONLY && !liveMode);
  const startBtn = document.getElementById("startBtn");
  if (startBtn) startBtn.classList.toggle("on", liveMode);
  termLog(liveMode ? "LIVE orders" : "DEMO — shows what would be submitted");
}

function startPhonePad(live) {
  const game = requireGame();
  if (!game) return;
  setLiveMode(Boolean(live) && LIVE_OK);
  loadWords(game, true);
}

document.getElementById("startBtn").addEventListener("click", async () => {
  try {
    if (MODE === "word") {
      if (isPhone()) startPhonePad(LIVE_ONLY);
      else await startWord(LIVE_ONLY);
    } else {
      await startSports();
    }
  } catch (err) {
    termLog("! " + String(err));
  }
});

if (demoBtn) demoBtn.addEventListener("click", async () => {
  try {
    if (MODE === "word" && isPhone()) startPhonePad(false);
    else await startWord(false);
  } catch (err) {
    termLog("! " + String(err));
  }
});

async function stopTrader() {
  closeWordPad();
  await fetch("/api/sports/stop", { method: "POST" }).catch(() => {});
  started = null;
  selected = null;
  setActive();
  if (termWs) try { termWs.close(); } catch {}
  hideTermFull();
  if (MODE === "word") setLiveMode(LIVE_ONLY);
  if (MODE === "word") focusPinnedEvent();
  else renderGames();
  termLog(
    pinnedEvent
      ? ("stopped — pinned " + pinnedEvent + (LIVE_ONLY ? ", tap START" : ", tap DEMO"))
      : (LIVE_ONLY ? "stopped — pick a mention, then START (LIVE)" : "stopped — pick a mention, then DEMO")
  );
}
stopBtn.addEventListener("click", stopTrader);
const termStopBtn = document.getElementById("termStopBtn");
if (termStopBtn) termStopBtn.addEventListener("click", stopTrader);
const termBackBtn = document.getElementById("termBackBtn");
if (termBackBtn) termBackBtn.addEventListener("click", hideTermFull);

function toggleBrute() {
  bruteForce = !bruteForce;
  syncBruteUi();
}
if (bruteBtn) bruteBtn.addEventListener("click", toggleBrute);
if (bruteBtnSports) bruteBtnSports.addEventListener("click", toggleBrute);

if (starBtn) starBtn.addEventListener("click", () => {
  const token = currentFilter();
  if (!token || token.split(/\s+/).length > 2) {
    termLog("! type fl in the filter box (top), then ★");
    return;
  }
  filterEl.value = token;
  const favs = leagueFavs();
  if (favs.includes(token)) {
    setLeagueFavs(favs.filter((item) => item !== token));
    termLog("unstarred " + token);
  } else {
    setLeagueFavs([...favs, token]);
    termLog("favorited " + token + " — chip is under Favorites");
  }
  selected = null;
  setActive();
  renderFavorites();
  renderGames();
});

favesBtn.addEventListener("click", () => {
  favesOnly = !favesOnly;
  selected = null;
  setActive();
  renderFavorites();
  renderGames();
});

let filterTimer = 0;
filterEl.addEventListener("input", () => {
  favesOnly = false;
  clearTimeout(filterTimer);
  filterTimer = setTimeout(() => {
    renderFavorites();
    renderGames();
  }, 180);
});

applyPhone();
window.addEventListener("resize", applyPhone);

async function boot() {
  applyPhone();
  try {
    const res = await fetch("/api/meta");
    const data = await res.json();
    applyMode(data.mode || "sports", data.live, data.live_only, data.kalshi_env);
    applyTradeDefaults(data);
    applyEventPin(data.event);
  } catch {
    applyMode("sports", false, false, "prod");
  }
  renderLeagues();
  renderVenues();
  refreshHealth();
  loadGames();
  ensureTerm();
  syncBruteUi();
  if (MODE === "word") setLiveMode(LIVE_ONLY);
  termLog(
    MODE === "word"
      ? (KALSHI_ENV.toUpperCase() + (LIVE_ONLY ? " LIVE" : " DRY")
        + (pinnedEvent ? (" · pinned " + pinnedEvent) : "")
        + " — tap START"
        + (LIVE_ONLY ? "; SUBMIT YES is a real order" : "; SUBMIT YES is a dry-run"))
      : "filter, pick a game, then CACHE / LIST / START GAME"
  );
}
boot();

const wordPad = document.getElementById("wordPad");
const letterRow = document.getElementById("letterRow");
const wordList = document.getElementById("wordList");
const wordPrefixEl = document.getElementById("wordPrefix");
const submitRow = document.getElementById("submitRow");
const submitYes = document.getElementById("submitYes");
const yesConfirm = document.getElementById("yesConfirm");
const yesConfirmSend = document.getElementById("yesConfirmSend");
const yesConfirmCancel = document.getElementById("yesConfirmCancel");
const orderStatus = document.getElementById("orderStatus");
let overlayKind = "";

function setOrderStatus(text, log) {
  if (orderStatus) orderStatus.textContent = text;
  const padOpen = document.body.classList.contains("words-open");
  if (log === true || (log !== false && !padOpen)) termLog(text);
}

function stopQuotePoll() {
  if (quoteTimer) clearInterval(quoteTimer);
  quoteTimer = 0;
}

function rowGone(row) {
  return Boolean(row && row.gone);
}

function applyWordsPayload(data, noteDropped) {
  const rows = data && data.words ? data.words : [];
  const prevCount = wordRows.length;
  wordRows = rows;
  let lost = false;
  if (pendingWord && rowGone(rows.find((row) => String(row.ticker || "").toUpperCase() === String(pendingWord.ticker || "").toUpperCase()) || pendingWord)) {
    pendingWord = null;
    closeYesConfirm();
    lost = true;
  }
  const dropped = (data && data.dropped) || [];
  const now = Date.now();
  const due = lastBidPaint === 0 || bidRefreshMs === 0 || now - lastBidPaint >= bidRefreshMs;
  if (lost || dropped.length || rows.length !== prevCount || due) {
    lastBidPaint = now;
    renderWordPad();
  }
  if (noteDropped && dropped.length) {
    const bits = dropped.map((row) => {
      const name = row.word || row.ticker;
      const cents = row.yes_cents;
      if (row.reason === "no_1") return name + " NO YES=" + (cents ?? 1) + "c";
      return name + " YES=" + (cents ?? 99) + "c";
    });
    setOrderStatus("done " + bits.join(", ") + " — grayed, still on pad");
  }
}

async function refreshQuote() {
  if (submitting || !selected || !pendingWord) return;
  try {
    const res = await fetch(
      "/api/mentions/" + encodeURIComponent(selected.id)
      + "/quote?ticker=" + encodeURIComponent(pendingWord.ticker)
    );
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "quote failed");
    if (orderStatus) {
      const extra = pendingWord && rowNeed(pendingWord) >= 2
        ? (pendingWord.word + " " + rowHeard(pendingWord) + "/" + rowNeed(pendingWord) + "\n")
        : "";
      orderStatus.textContent = extra + data.line;
    }
  } catch (err) {
    if (orderStatus) orderStatus.textContent = "! " + String(err);
  }
}

let pruneFails = 0;

async function refreshPad() {
  if (!selected) return;
  try {
    const res = await fetch(
      "/api/mentions/" + encodeURIComponent(selected.id) + "/prune"
      + (wordPrefix ? ("?prefix=" + encodeURIComponent(wordPrefix)) : "")
    );
    const data = await res.json();
    if (!res.ok) {
      pruneFails += 1;
      const detail = apiDetail(data, "prune failed");
      if (/0 active|no active|no markets/i.test(detail)) {
        stopQuotePoll();
        setOrderStatus(detail);
        return;
      }
      setOrderStatus("! " + detail + " — retrying", pruneFails === 1);
      return;
    }
    pruneFails = 0;
    if (data.empty) {
      stopQuotePoll();
      applyWordsPayload(data, false);
      setOrderStatus(data.detail || "no active markets (ended?)");
      return;
    }
    applyWordsPayload(data, true);
  } catch (err) {
    pruneFails += 1;
    setOrderStatus("! " + String(err) + " — retrying", pruneFails === 1);
    return;
  }
  if (pendingWord) await refreshQuote();
}

function startQuotePoll() {
  if (quoteTimer) return;
  pruneFails = 0;
  refreshPad();
  quoteTimer = setInterval(refreshPad, 500);
}

function closeYesConfirm() {
  overlayKind = "";
  if (yesConfirm) yesConfirm.hidden = true;
}

function openYesConfirm(row) {
  disarmSweep();
  overlayKind = "yes";
  pendingWord = row;
  if (yesConfirmSend) yesConfirmSend.textContent = "send " + padDisplayWord(row.word) + " yes";
  if (yesConfirm) yesConfirm.hidden = false;
  renderWordPad();
}

function openSweepConfirm() {
  pendingWord = null;
  overlayKind = "sweep";
  if (yesConfirmSend) yesConfirmSend.textContent = "sweep nos";
  if (yesConfirm) yesConfirm.hidden = false;
  renderWordPad();
}

function closeWordPad() {
  stopQuotePoll();
  document.body.classList.remove("words-open");
  if (wordPad) wordPad.hidden = true;
  closeYesConfirm();
  wordPrefix = "";
  wordRows = [];
  pendingWord = null;
  lastBidPaint = 0;
  heardByTicker = {};
  disqualifyMode = false;
  if (disqualifyBtn) disqualifyBtn.classList.remove("on");
  disarmSweep();
  fetch("/api/word/stop", { method: "POST" }).catch(() => {});
}

function showWordPad() {
  document.body.classList.add("words-open");
  if (wordPad) wordPad.hidden = false;
}

function apiDetail(data, fallback) {
  const detail = data && data.detail;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail) && detail[0]) return detail[0].msg || String(detail[0]);
  return fallback;
}

function filteredRows() {
  const needle = includeLetters ? wordPrefix.toLowerCase() : "";
  const rows = needle
    ? wordRows.filter((row) => row.word.toLowerCase().startsWith(needle))
    : wordRows.slice();
  const alpha = (a, b) => String(a.word || "").localeCompare(String(b.word || ""), undefined, { sensitivity: "base" });
  if (wordSort === "yes") {
    const live = rows.filter((row) => !rowGone(row)).sort((a, b) => {
      const left = Number.isFinite(Number(a.yes_ask)) ? Number(a.yes_ask) : -1;
      const right = Number.isFinite(Number(b.yes_ask)) ? Number(b.yes_ask) : -1;
      if (right !== left) return right - left;
      return alpha(a, b);
    });
    let i = 0;
    return rows.map((row) => (rowGone(row) ? row : live[i++]));
  }
  rows.sort(alpha);
  return rows;
}

function rowNeed(row) {
  return Math.max(1, Number(row && row.need) || 1);
}

function rowHeard(row) {
  if (!row || !row.ticker) return 0;
  return heardByTicker[row.ticker] || 0;
}

function rowAsk(row) {
  const ask = Number(row && row.yes_ask);
  return Number.isFinite(ask) ? String(Math.round(ask)) : "";
}

function padDisplayWord(word) {
  let text = String(word || "").trim();
  if (/event does not qualify/i.test(text)) return "DNQ";
  text = text.replace(/\s*\(\s*(\d+)\s*\+\s*times?\s*\)\s*$/i, "($1+)");
  text = text.replace(/\s*\/\s*/g, "/");
  if (/^AI\/Artificial Intelligence$/i.test(text)) return "Ai/Art Int";
  text = text.replace(/Artificial Intelligence/gi, "Art Int");
  return text;
}

function rowLabel(row) {
  const need = rowNeed(row);
  const ask = rowAsk(row);
  let text = padDisplayWord(row.word);
  if (need >= 2) text += rowHeard(row) + "/" + need;
  if (ask) text += "  " + ask;
  return text;
}

function rowWide(row) {
  return padDisplayWord(row && row.word).length >= 24;
}

function nextLetterButtons(rows) {
  const seen = new Set();
  const letters = [];
  const n = wordPrefix.length;
  for (const row of rows) {
    if (rowGone(row)) continue;
    const word = row.word || "";
    if (word.length <= n) continue;
    const ch = word[n].toUpperCase();
    if (!/[A-Z0-9]/.test(ch) || seen.has(ch)) continue;
    seen.add(ch);
    letters.push(ch);
  }
  return letters.sort();
}

function renderWordPad() {
  const rows = filteredRows();
  if (wordPrefixEl) {
    if (disqualifyMode) {
      wordPrefixEl.hidden = false;
      wordPrefixEl.textContent = wordPrefix ? ("disqualify mode · " + wordPrefix) : "disqualify mode";
    } else if (includeLetters) {
      wordPrefixEl.hidden = false;
      wordPrefixEl.textContent = wordPrefix ? ("prefix " + wordPrefix) : (rows.length + " words");
    } else {
      wordPrefixEl.hidden = true;
    }
  }
  if (disqualifyBtn) disqualifyBtn.classList.toggle("on", disqualifyMode);
  if (letterRow) letterRow.hidden = !includeLetters;
  const letterBack = document.getElementById("letterBack");
  const letterClear = document.getElementById("letterClear");
  if (letterBack) letterBack.hidden = !includeLetters;
  if (letterClear) letterClear.hidden = !includeLetters;
  if (sortBtn) {
    sortBtn.textContent = wordSort === "yes" ? "YES↓" : "A-Z";
    sortBtn.classList.toggle("on", wordSort === "yes");
  }
  if (letterRow) {
    letterRow.innerHTML = "";
    if (includeLetters) for (const ch of nextLetterButtons(rows)) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "league letter";
      btn.textContent = ch;
      btn.addEventListener("click", () => {
        wordPrefix += ch;
        pendingWord = null;
        renderWordPad();
      });
      letterRow.appendChild(btn);
    }
  }
  if (wordList) {
    wordList.innerHTML = "";
    for (const row of rows) {
      const btn = document.createElement("button");
      btn.type = "button";
      const gone = rowGone(row);
      btn.className = "league"
        + (rowWide(row) ? " wide" : "")
        + (gone ? " gone" : "")
        + (pendingWord && pendingWord.ticker === row.ticker ? " on" : "");
      btn.disabled = gone;
      btn.textContent = rowLabel(row);
      btn.addEventListener("click", () => {
        if (gone) return;
        if (overlayKind === "sweep" || sweepArmed) {
          closeYesConfirm();
          disarmSweep();
          setOrderStatus("SWEEP NOS cancelled");
        }
        if (disqualifyMode) {
          disqualifyWord(row);
          return;
        }
        openYesConfirm(row);
      });
      wordList.appendChild(btn);
    }
  }
  if (submitRow) submitRow.hidden = true;
  if (yesConfirmSend && yesConfirm && !yesConfirm.hidden) {
    if (overlayKind === "sweep") yesConfirmSend.textContent = "sweep nos";
    else if (pendingWord) yesConfirmSend.textContent = "send " + padDisplayWord(pendingWord.word) + " yes";
  }
}

async function loadWords(game, refreshBooks) {
  if (!game) return;
  const keepPad = Boolean(refreshBooks) && document.body.classList.contains("words-open");
  showWordPad();
  stopQuotePoll();
  lastBidPaint = 0;
  if (!keepPad) {
    wordPrefix = "";
    pendingWord = null;
    wordRows = [];
    heardByTicker = {};
    wordSort = "alpha";
    disqualifyMode = false;
    if (disqualifyBtn) disqualifyBtn.classList.remove("on");
    disarmSweep();
    renderWordPad();
  }
  setOrderStatus(
    refreshBooks
      ? ("refreshing orderbook " + game.id + " …")
      : ("loading words for " + game.id + " …")
  );
  try {
    const res = await fetch(
      "/api/mentions/" + encodeURIComponent(game.id) + "/words"
      + (refreshBooks ? "?refresh=1" : "")
    );
    const data = await res.json();
    if (!res.ok) throw new Error(apiDetail(data, "words failed"));
    if (data.empty) {
      applyWordsPayload(data, false);
      setOrderStatus(data.detail || "no active markets (ended?)");
      return;
    }
    applyWordsPayload(data, false);
    const ws = "WS " + (data.ws_ready ?? "?") + "/" + (data.ws_total ?? "?");
    const auth = data.auth ? (" · " + data.auth) : "";
    const err = data.ws_error ? (" · " + data.ws_error) : "";
    setOrderStatus(wordRows.length + " words · " + ws + auth + err + " · tap a letter or a word");
    startQuotePoll();
  } catch (err) {
    stopQuotePoll();
    setOrderStatus("! " + String(err));
  }
}

async function disqualifyWord(row) {
  if (!selected || !row) return;
  try {
    const res = await fetch("/api/word/disqualify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ market: selected.id, ticker: row.ticker }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "disqualify failed");
    disqualifyMode = false;
    pendingWord = null;
    applyWordsPayload(data, false);
    renderWordPad();
    setOrderStatus(
      "disqualified " + (data.word || row.word)
      + " · " + ((data.words || wordRows).length) + " left · tap YES"
    );
  } catch (err) {
    setOrderStatus("! " + String(err));
  }
}

function disarmSweep() {
  sweepArmed = false;
  if (sweepTimer) clearTimeout(sweepTimer);
  sweepTimer = 0;
  if (sweepNosBtn) {
    sweepNosBtn.classList.remove("on");
    sweepNosBtn.textContent = "SWEEP NOS";
  }
}

async function armSweepNos() {
  if (!selected) return;
  const res = await fetch(
    "/api/mentions/" + encodeURIComponent(selected.id) + "/end-preview"
  );
  const data = await res.json();
  if (!res.ok) throw new Error(apiDetail(data, "end preview failed"));
  const n = Number(data.count) || 0;
  const names = (data.candidates || []).map((row) => row.word).join(", ");
  const skipped = (data.skipped || []).length;
  if (n < 1) {
    closeYesConfirm();
    disarmSweep();
    setOrderStatus("SWEEP NOS: nothing left (skipped " + skipped + ")");
    return;
  }
  sweepArmed = true;
  if (sweepNosBtn) sweepNosBtn.classList.add("on");
  openSweepConfirm();
  const opts = wordOptions();
  setOrderStatus(
    "SWEEP NOS — sweep nos or cancel · BUY NO x" + opts.count_no
    + (liveMode ? " LIVE" : " DEMO")
    + " on: " + names
    + (skipped ? (" (skipped " + skipped + ")") : "")
  );
}

async function confirmSweepNos() {
  if (!selected) return;
  const opts = wordOptions();
  submitting = true;
  setOrderStatus((liveMode ? "LIVE " : "DEMO ") + "SWEEP NOS…");
  try {
    const res = await fetch("/api/word/sweep-nos", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        market: selected.id,
        live: liveMode,
        count_no: opts.count_no,
        slippage_no: opts.slippage_no,
        confirm: true,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(apiDetail(data, "sweep failed"));
    applyWordsPayload(data, false);
    setOrderStatus(
      (data.live ? "LIVE " : "DEMO ") + (data.status || "swept")
      + (data.orders && data.orders.length
        ? ("\n" + data.orders.map((row) => row.word + " " + row.status).join("\n"))
        : "")
    );
  } finally {
    submitting = false;
    closeYesConfirm();
    disarmSweep();
  }
}

if (sweepNosBtn) {
  sweepNosBtn.addEventListener("click", async () => {
    if (submitting) return;
    if (overlayKind === "sweep") return;
    try {
      await armSweepNos();
    } catch (err) {
      closeYesConfirm();
      disarmSweep();
      setOrderStatus("! " + String(err));
    }
  });
}

if (sortBtn) {
  sortBtn.addEventListener("click", () => {
    wordSort = wordSort === "yes" ? "alpha" : "yes";
    lastBidPaint = 0;
    renderWordPad();
  });
}

if (disqualifyBtn) {
  disqualifyBtn.addEventListener("click", () => {
    closeYesConfirm();
    disarmSweep();
    disqualifyMode = !disqualifyMode;
    pendingWord = null;
    renderWordPad();
    setOrderStatus(
      disqualifyMode
        ? "disqualify mode — tap a word to remove it (no YES/NO)"
        : "tap a letter or a word"
    );
  });
}

if (document.getElementById("wordsBackBtn")) {
  document.getElementById("wordsBackBtn").addEventListener("click", closeWordPad);
}
if (document.getElementById("letterBack")) {
  document.getElementById("letterBack").addEventListener("click", () => {
    wordPrefix = wordPrefix.slice(0, -1);
    pendingWord = null;
    closeYesConfirm();
    renderWordPad();
  });
}
if (document.getElementById("letterClear")) {
  document.getElementById("letterClear").addEventListener("click", () => {
    wordPrefix = "";
    pendingWord = null;
    closeYesConfirm();
    renderWordPad();
  });
}
async function sendPendingYes() {
  if (!selected || !pendingWord || submitting) return;
  const target = pendingWord;
  const need = rowNeed(target);
  const heard = rowHeard(target) + 1;
  heardByTicker[target.ticker] = heard;
  renderWordPad();
  if (need >= 2 && heard < need) {
    closeYesConfirm();
    pendingWord = null;
    setOrderStatus(padDisplayWord(target.word) + heard + "/" + need + " — tap again on each mention");
    return;
  }
  if (need >= 2 && heard > need) {
    closeYesConfirm();
    pendingWord = null;
    setOrderStatus(padDisplayWord(target.word) + " already " + need + "/" + need);
    return;
  }
  const opts = wordOptions();
  if (yesConfirmSend) yesConfirmSend.disabled = true;
  submitting = true;
  setOrderStatus(
    (liveMode ? "LIVE " : "DEMO ") + "BUY YES " + target.word
    + " x" + opts.count_yes
    + (opts.brute_force ? (" brute " + (opts.brute_price || brutePrice) + "c") : " slip " + opts.slippage_yes + "c")
  );
  try {
    const res = await fetch("/api/word/buy", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        market: selected.id,
        ticker: target.ticker,
        live: liveMode,
        brute_force: opts.brute_force,
        brute_price: opts.brute_price,
        count_yes: opts.count_yes,
        slippage_yes: opts.slippage_yes,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "buy failed");
    const fill = data.filled_count == null ? "?" : data.filled_count;
    if (Array.isArray(data.words)) applyWordsPayload(data, false);
    else {
      wordRows = wordRows.map((row) => (
        row.ticker === target.ticker ? { ...row, gone: true, reason: "heard" } : row
      ));
      pendingWord = null;
      renderWordPad();
    }
    closeYesConfirm();
    pendingWord = null;
    setOrderStatus(
      (data.live ? "LIVE " : "DEMO ") + data.status
      + "\nfilled " + fill + " / " + data.count
      + (data.book ? ("\n" + data.book) : "")
      + "\ngrayed " + padDisplayWord(target.word)
    );
  } catch (err) {
    setOrderStatus("! " + String(err));
  } finally {
    submitting = false;
    if (yesConfirmSend) yesConfirmSend.disabled = false;
  }
}

if (yesConfirmSend) {
  yesConfirmSend.addEventListener("click", () => {
    if (overlayKind === "sweep") confirmSweepNos();
    else sendPendingYes();
  });
}
if (yesConfirmCancel) {
  yesConfirmCancel.addEventListener("click", () => {
    closeYesConfirm();
    pendingWord = null;
    disarmSweep();
    renderWordPad();
  });
}
