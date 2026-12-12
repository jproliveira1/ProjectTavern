// Página inicial: linha do tempo das rotações e uma coluna por modo.

const DAY = 86400000;

// "2027-01-11" -> milissegundos (UTC), para contar dias sem depender do fuso
const dayMs = (iso) => {
  const [y, m, d] = String(iso).slice(0, 10).split("-").map(Number);
  return Date.UTC(y, m - 1, d);
};
const daysBetween = (fromIso, toIso) => Math.round((dayMs(toIso) - dayMs(fromIso)) / DAY);

// "2027 · Rotação 3" -> "R3"; outros nomes ficam como estão
function rotationLabel(e) {
  const match = /Rota[cç][aã]o\s*(\d+)/i.exec(e.season || "");
  return match ? `R${match[1]}` : e.season;
}

const MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const pct = (value) => `${(value * 100).toFixed(3)}%`;

function timelineHtml(byMode, endgames, today) {
  // da rotação em andamento (ou da próxima) até o fim da última cadastrada
  const relevant = endgames.filter((e) => e.starts_at && (!e.ends_at || daysBetween(e.ends_at, today) <= 45));
  if (!relevant.length) return null;
  const firstIso = [today, ...relevant.map((e) => e.starts_at)].sort()[0];
  const lastIso = relevant.map((e) => e.ends_at || e.starts_at).sort().at(-1);

  const first = new Date(dayMs(firstIso));
  const start = Date.UTC(first.getUTCFullYear(), first.getUTCMonth(), 1);
  const last = new Date(dayMs(lastIso));
  const end = Date.UTC(last.getUTCFullYear(), last.getUTCMonth() + 1, 1);
  const span = end - start;
  const x = (ms) => Math.min(Math.max((ms - start) / span, 0), 1);

  let months = "";
  let ticks = "";
  for (let d = new Date(start); d.getTime() < end; d.setUTCMonth(d.getUTCMonth() + 1)) {
    const m = d.getUTCMonth();
    const showYear = m === 0; // o intervalo completo já aparece no canto do quadro
    months += `<span class="tl-month${showYear ? " year" : ""}" style="left:${pct(x(d.getTime()))}">${MONTHS[m]}${showYear ? ` ${d.getUTCFullYear()}` : ""}</span>`;
    ticks += `<span class="tl-tick" style="--x:${x(d.getTime()).toFixed(5)}"></span>`;
  }

  const rows = byMode
    .map(({ mode, key, list }) => {
      const segs = list
        .filter((e) => e.starts_at && dayMs(e.ends_at || e.starts_at) + DAY > start && dayMs(e.starts_at) < end)
        .sort((a, b) => (a.starts_at < b.starts_at ? -1 : 1))
        .map((e) => {
          const from = x(dayMs(e.starts_at));
          const to = x(dayMs(e.ends_at || e.starts_at) + DAY);
          const status = endgameStatus(e, today);
          const title = `${e.mode}, ${e.season}${e.theme ? `: ${e.theme}` : ""} (${endgamePeriod(e)})`;
          return `<a class="tl-seg ${status}" href="endgame.html?id=${Number(e.id)}" tabindex="-1" title="${escapeHtml(title)}"
                    style="--start:${pct(from)};--len:${pct(to - from)}"><strong>${escapeHtml(rotationLabel(e))}</strong>${
                      e.theme ? `<span>${escapeHtml(e.theme)}</span>` : ""}</a>`;
        })
        .join("");
      return `<div class="tl-row mode-${key}"><span class="tl-label">${escapeHtml(mode)}</span><div class="tl-track">${segs}</div></div>`;
    })
    .join("");

  const todayX = x(dayMs(today));
  return {
    range: `${MONTHS[first.getUTCMonth()]} ${first.getUTCFullYear()} a ${MONTHS[last.getUTCMonth()]} ${last.getUTCFullYear()}`,
    // a linha do tempo repete o que as colunas abaixo já listam, por isso fica fora do leitor de tela e do Tab
    html: `<div class="tl" aria-hidden="true">
        ${ticks}
        <div class="tl-row tl-months"><span></span><div class="tl-track">${months}</div></div>
        ${rows}
        ${todayX > 0 && todayX < 1 ? `<span class="tl-today" style="--x:${todayX.toFixed(5)}"><span>hoje</span></span>` : ""}
      </div>`,
  };
}

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

function featureHtml(e, today) {
  const status = endgameStatus(e, today);
  let count = "";
  if (status === "current" && e.ends_at) {
    const left = daysBetween(today, e.ends_at);
    count = left === 0 ? "Termina hoje" : `<strong>${left}</strong> ${left === 1 ? "dia" : "dias"} até o fim`;
  } else if (status === "upcoming") {
    const left = daysBetween(today, e.starts_at);
    count = `<strong>${left}</strong> ${left === 1 ? "dia" : "dias"} para começar`;
  }
  return `
    <a class="feature" href="endgame.html?id=${Number(e.id)}">
      <p class="feature-state">${status === "current" ? "Em andamento" : "Próxima rotação"}</p>
      <h3>${escapeHtml(e.theme || e.season)}</h3>
      <p>${escapeHtml([e.theme ? e.season : "", endgamePeriod(e)].filter(Boolean).join(", "))}</p>
      ${count ? `<p class="feature-count">${count}</p>` : ""}
    </a>`;
}

// "25/01 a 07/03/2027"
function shortPeriod(e) {
  if (!e.ends_at) return formatDate(e.starts_at);
  const start = formatDate(e.starts_at);
  const end = formatDate(e.ends_at);
  return `${start.slice(-4) === end.slice(-4) ? start.slice(0, 5) : start} a ${end}`;
}

function rotationItems(list) {
  return list
    .map(
      (e) => `
      <li><a href="endgame.html?id=${Number(e.id)}">
        <span class="rot-num">${escapeHtml(rotationLabel(e))}</span>
        <span class="rot-name">${escapeHtml(e.theme || "")}</span>
        <span class="rot-date">${escapeHtml(shortPeriod(e))}</span>
      </a></li>`
    )
    .join("");
}

function modeColumnHtml({ mode, key, list }, today) {
  const sorted = [...list].sort((a, b) => (a.starts_at < b.starts_at ? -1 : 1));
  const current = sorted.filter((e) => endgameStatus(e, today) === "current").at(-1);
  const upcoming = sorted.filter((e) => endgameStatus(e, today) === "upcoming");
  const past = sorted.filter((e) => endgameStatus(e, today) === "past").reverse();
  const featured = current || upcoming[0];
  const next = upcoming.filter((e) => e !== featured);

  return `
    <section class="mode-col mode-${key}" aria-labelledby="h-${key}">
      <h2 id="h-${key}">${escapeHtml(mode)}</h2>
      ${featured ? featureHtml(featured, today) : `<p class="status">Nenhuma rotação futura cadastrada.</p>`}
      ${next.length
        ? `<h3 class="list-title">${plural(next.length, "rotação seguinte", "rotações seguintes")}</h3>
           <ul class="rot-list">${rotationItems(next)}</ul>`
        : ""}
      ${past.length
        ? `<details class="past-rotations"><summary>${plural(past.length, "encerrada", "encerradas")}</summary>
             <ul class="rot-list past">${rotationItems(past)}</ul></details>`
        : ""}
    </section>`;
}

async function loadEndgames() {
  const status = document.getElementById("status");
  try {
    const response = await fetch(`${API_URL}/endgames`);
    if (!response.ok) throw new Error(`Erro ${response.status}`);
    const endgames = await response.json();

    if (endgames.length === 0) {
      status.textContent = "Nenhum endgame cadastrado ainda.";
      return;
    }

    const today = todayIso();
    const rank = (mode) => (MODE_ORDER.includes(mode) ? MODE_ORDER.indexOf(mode) : 99);
    const modes = [...new Set(endgames.map((e) => e.mode))].sort((a, b) => rank(a) - rank(b));
    const byMode = modes.map((mode) => ({ mode, key: modeKey(mode), list: endgames.filter((e) => e.mode === mode) }));

    const timeline = timelineHtml(byMode, endgames, today);
    if (timeline) {
      document.getElementById("timeline").innerHTML = timeline.html;
      document.getElementById("board-range").textContent = timeline.range;
      document.getElementById("board").hidden = false;
    }
    document.getElementById("modes").innerHTML = byMode.map((m) => modeColumnHtml(m, today)).join("");
    status.hidden = true;
  } catch (error) {
    status.classList.add("error");
    status.textContent =
      "Não foi possível carregar os endgames. Verifique se a API está rodando em " + API_URL + ".";
    console.error(error);
  }
}

loadEndgames();
