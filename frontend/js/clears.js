const PAGE_SIZE = 10;

const $ = (id) => document.getElementById(id);
const endgameSelect = $("endgame");
const usernameInput = $("username");
const kindChips = $("kind-chips");
const sortChips = $("sort-chips");
const sortHint = $("sort-hint");
const status = $("status");
const clearButton = $("clear");
const listEl = $("clears");
const moreButton = $("more");

// Filtros. Ficam também na URL, para o link da página poder ser compartilhado.
const filters = { endgame: "", username: "", starward: "", sort: "" }; // sort: "" = recentes, "best" = ranking
let offset = 0;
let currentUser = null;
let currentRequest = null;

/* ---------- URL <-> filtros ---------- */

function readStateFromUrl() {
  const params = new URLSearchParams(location.search);
  filters.endgame = /^\d+$/.test(params.get("endgame") || "") ? params.get("endgame") : "";
  filters.username = params.get("username") || "";
  filters.starward = ["true", "false"].includes(params.get("starward")) ? params.get("starward") : "";
  filters.sort = params.get("sort") === "best" && filters.endgame ? "best" : "";
}

function writeStateToUrl() {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
  const query = params.toString();
  history.replaceState(null, "", query ? `?${query}` : location.pathname);
}

function syncControls() {
  endgameSelect.value = filters.endgame;
  usernameInput.value = filters.username;
  for (const chip of kindChips.children) {
    chip.setAttribute("aria-pressed", String(chip.dataset.starward === filters.starward));
  }
  // o ranking só faz sentido dentro de um endgame
  for (const chip of sortChips.children) {
    chip.setAttribute("aria-pressed", String(chip.dataset.sort === filters.sort));
    if (chip.dataset.sort === "best") chip.disabled = !filters.endgame;
  }
  sortHint.textContent = !filters.endgame
    ? "Escolha um endgame para ver o ranking."
    : filters.sort === "best" && !filters.starward
      ? "No ranking, os clears Starward vêm antes dos comuns."
      : "";
  clearButton.hidden = !Object.values(filters).some(Boolean);
}

/* ---------- desenho dos cartões ---------- */

// Só links http/https viram <a href>. A API já valida, mas o front-end não confia em quem o alimenta.
// A API já recusa outros sites; a checagem aqui também cobre links salvos antes dessa regra.
function safeVideoUrl(value) {
  try {
    const url = new URL(value);
    return isVideoUrl(url) ? url.href : null;
  } catch {
    return null;
  }
}

function memberHtml(member) {
  const character = member.character;
  const cone = member.light_cone
    ? `<span class="m-cone">${iconImg(iconSrc(member.light_cone.icon), "ico-sm")}${escapeHtml(member.light_cone.name)} <span class="m-tag">S${Number(member.superimposition)}</span></span>`
    : `<span class="m-cone none">Sem cone de luz</span>`;
  const relics = member.relics.length
    ? member.relics
        .map(
          (r) =>
            `<li>${iconImg(iconSrc(r.relic_set.icon), "ico-sm")}<span class="m-tag">${Number(r.pieces)}pc</span> ${escapeHtml(r.relic_set.name)}</li>`
        )
        .join("")
    : `<li class="none">Sem relíquias</li>`;

  return `
    <li class="member el-${escapeHtml(character.element)}">
      ${iconImg(iconSrc(character.icon), "ico-avatar")}
      <div class="m-body">
        <div class="m-head">
          <span class="m-name">${escapeHtml(character.name)}</span>
          <span class="m-tag" title="Eidolon">E${Number(member.eidolon)}</span>
        </div>
        <span class="m-meta">${elementPathHtml(character.element, character.path)}</span>
        ${cone}
        <ul class="m-relics">${relics}</ul>
      </div>
    </li>`;
}

function clearHtml(clear, rank = null) {
  const video = clear.video_url ? safeVideoUrl(clear.video_url) : null;
  const isOwner = currentUser && currentUser.id === clear.user.id;
  const canDelete = isOwner || currentUser?.is_admin; // admins removem clears de qualquer um (moderação)
  const deleteLabel = isOwner ? "Apagar" : "Remover (moderação)";
  const unit = (clear.endgame.score_label || "pontos").toLowerCase();
  const score = clear.score === null ? "" : `<span class="c-total"><strong>${formatNumber(clear.score)}</strong> ${escapeHtml(unit)} no total</span>`;
  const stars = clear.stars === null ? "" : `<span>${starsHtml(clear.stars)}</span>`;

  const teams = clear.teams
    .map(
      (team, i) => `
      <section class="c-team" aria-label="Equipe ${i + 1}">
        <h3>Equipe ${i + 1}${
          clear.node_scores[i] !== undefined
            ? ` <span class="c-node">${formatNumber(clear.node_scores[i])} ${escapeHtml(unit)}</span>`
            : ""
        }</h3>
        <ul class="members">${team.map(memberHtml).join("")}</ul>
      </section>`
    )
    .join("");

  return `
    <li class="clear-card mode-${modeKey(clear.endgame.mode)}" data-id="${Number(clear.id)}">
      <header class="c-head">
        <div>
          <h2>${escapeHtml(clear.endgame.mode)}${clear.starward ? ' <span class="badge">Starward Mode</span>' : ""}</h2>
          <p class="c-season">${escapeHtml(clear.endgame.season)}</p>
        </div>
        <p class="c-by">por <a href="clears.html?username=${encodeURIComponent(clear.user.username)}">${escapeHtml(clear.user.username)}</a>, ${escapeHtml(formatDate(clear.created_at))}</p>
      </header>
      <p class="c-facts">
        ${rank !== null ? `<span class="c-rank">#${rank}</span>` : ""}
        ${stars}
        ${score}
        ${video ? `<a href="${escapeHtml(video)}" target="_blank" rel="noopener noreferrer">Ver vídeo</a>` : ""}
        ${canDelete ? `<span class="c-owner"><button type="button" class="link-button" data-action="delete" data-label="${deleteLabel}">${deleteLabel}</button></span>` : ""}
      </p>
      <div class="c-teams teams-${clear.teams.length}">${teams}</div>
    </li>`;
}

/* ---------- busca na API ---------- */

function buildQuery() {
  const params = new URLSearchParams({ limit: String(PAGE_SIZE + 1), offset: String(offset) }); // +1: descobre se há mais
  if (filters.endgame) params.set("endgame_id", filters.endgame);
  if (filters.username) params.set("username", filters.username);
  if (filters.starward) params.set("starward", filters.starward);
  if (filters.sort) params.set("sort", filters.sort);
  return params;
}

async function load({ append }) {
  if (currentRequest) currentRequest.abort(); // uma busca nova cancela a antiga
  currentRequest = new AbortController();
  if (!append) {
    offset = 0;
    status.textContent = "Carregando clears…";
  }
  status.classList.remove("error");
  moreButton.disabled = true;

  try {
    const response = await fetch(`${API_URL}/clears?${buildQuery()}`, { signal: currentRequest.signal });
    if (!response.ok) throw new Error(`Erro ${response.status}`);
    const rows = await response.json();
    const hasMore = rows.length > PAGE_SIZE;
    const page = rows.slice(0, PAGE_SIZE);

    if (!append) listEl.innerHTML = "";
    // no ranking, a posição de cada clear aparece no cartão (#1, #2...)
    const ranked = filters.sort === "best";
    listEl.insertAdjacentHTML("beforeend", page.map((c, i) => clearHtml(c, ranked ? offset + i + 1 : null)).join(""));
    offset += page.length;

    const shown = listEl.children.length;
    status.textContent =
      shown === 0
        ? "Nenhum clear encontrado. Remova algum filtro ou envie o primeiro."
        : `${shown} ${shown === 1 ? "clear" : "clears"}${hasMore ? " (há mais)" : ""}`;
    moreButton.hidden = !hasMore;
  } catch (error) {
    if (error.name === "AbortError") return;
    if (!append) listEl.innerHTML = "";
    status.classList.add("error");
    status.textContent = `Não foi possível carregar os clears. Verifique se a API está rodando em ${API_URL}.`;
    moreButton.hidden = true;
    console.error(error);
  } finally {
    moreButton.disabled = false;
  }
}

function update() {
  syncControls();
  writeStateToUrl();
  load({ append: false });
}

/* ---------- eventos ---------- */

function debounce(fn, delay) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

endgameSelect.addEventListener("change", () => {
  filters.endgame = endgameSelect.value;
  if (!filters.endgame) filters.sort = "";
  update();
});

sortChips.addEventListener("click", (event) => {
  const chip = event.target.closest("[data-sort]");
  if (!chip || chip.disabled) return;
  filters.sort = chip.dataset.sort;
  update();
});

usernameInput.addEventListener("input", debounce(() => {
  filters.username = usernameInput.value.trim();
  update();
}, 300));

kindChips.addEventListener("click", (event) => {
  const chip = event.target.closest("[data-starward]");
  if (!chip) return;
  filters.starward = filters.starward === chip.dataset.starward ? "" : chip.dataset.starward;
  update();
});

clearButton.addEventListener("click", () => {
  Object.keys(filters).forEach((key) => (filters[key] = ""));
  update();
  usernameInput.focus();
});

$("filters").addEventListener("submit", (event) => event.preventDefault());
moreButton.addEventListener("click", () => load({ append: true }));

// Apagar em dois cliques (sem janelas de confirm): o primeiro pede confirmação no próprio lugar.
listEl.addEventListener("click", async (event) => {
  const button = event.target.closest('[data-action="delete"]');
  if (!button) return;

  if (!button.dataset.armed) {
    button.dataset.armed = "1";
    button.textContent = "Confirmar: apagar para sempre";
    setTimeout(() => {
      if (button.isConnected && button.dataset.armed) {
        delete button.dataset.armed;
        button.textContent = button.dataset.label;
      }
    }, 5000);
    return;
  }

  const card = button.closest(".clear-card");
  button.disabled = true;
  try {
    const response = await fetch(`${API_URL}/clears/${card.dataset.id}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${getToken()}` },
    });
    if (response.status === 401) { clearToken(); throw new Error("Sua sessão expirou. Entre de novo para apagar."); }
    if (response.status === 403) throw new Error("Você só pode apagar os seus próprios clears.");
    if (!response.ok && response.status !== 404) throw new Error(`Erro ${response.status}`);
    card.remove();
    const shown = listEl.children.length;
    status.textContent = shown === 0 ? "Clear apagado. Nenhum clear nesta página." : `Clear apagado. ${shown} ${shown === 1 ? "clear" : "clears"} na página.`;
    status.classList.remove("error");
    offset = Math.max(0, offset - 1);
  } catch (error) {
    button.disabled = false;
    delete button.dataset.armed;
    button.textContent = button.dataset.label;
    status.classList.add("error");
    status.textContent = error.message.startsWith("Erro") || !error.message ? "Não foi possível apagar o clear." : error.message;
  }
});

/* ---------- início ---------- */

async function init() {
  readStateFromUrl();
  try {
    const [endgames, user] = await Promise.all([
      fetch(`${API_URL}/endgames`).then((r) => { if (!r.ok) throw new Error(); return r.json(); }),
      getCurrentUser(),
    ]);
    currentUser = user;
    // rotações que ainda não começaram não têm clears
    const today = todayIso();
    const started = endgames.filter((e) => endgameStatus(e, today) !== "upcoming");
    endgameSelect.innerHTML =
      `<option value="">Todos os endgames</option>` +
      started.map((e) => `<option value="${Number(e.id)}">${escapeHtml(e.mode)} (${escapeHtml(e.season)})</option>`).join("");
  } catch {
    status.classList.add("error");
    status.textContent = `Não foi possível carregar os dados. Verifique se a API está rodando em ${API_URL}.`;
    return;
  }
  syncControls();
  load({ append: false });
}

init();
