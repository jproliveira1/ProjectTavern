/* ===== regras que espelham o backend (mantenha em sincronia com clear_rules.py e routes/clears.py) ===== */
const STARWARD_MODES = ["memory of chaos", "pure fiction", "apocalyptic shadow"];
const REGULAR_TEAMS = 2;
const STARWARD_TEAMS = 3;
const MAX_TEAM_SIZE = 4;
// limites de pontuação de cada modo vêm da API (campo "scoring" do endgame)

const $ = (id) => document.getElementById(id);
const gate = $("gate");
const loadStatus = $("load-status");
const form = $("clear-form");
const endgameSelect = $("endgame");
const starsSelect = $("stars");
const scoreTotal = $("score-total");
const videoInput = $("video");
const VIDEO_ERROR = `O link do vídeo precisa ser um endereço do ${VIDEO_SITES_TEXT} (até 500 caracteres).`;
const starwardInput = $("starward");
const starwardHint = $("starward-hint");
const teamsEl = $("teams");
const errorsBox = $("form-errors");
const submitButton = $("submit");
const successBox = $("success");
const picker = $("picker");
const pickerQ = $("picker-q");
const pickerPath = $("picker-path");
const pickerElements = $("picker-elements");
const pickerStatus = $("picker-status");
const pickerList = $("picker-list");

/* ===== dados do jogo e estado do formulário ===== */

const data = { endgames: [], characters: [], lightCones: [], relicSets: [] };
let characterById = new Map();
let lightConeById = new Map();
let relicSetById = new Map();

const newSlot = () => ({
  characterId: null,
  lightConeId: "",
  eidolon: 0,
  superimposition: 1,
  pieces: 4, // 4 = um conjunto de 4 peças; 2 = dois conjuntos de 2 peças
  relicA: "",
  relicB: "",
  ornament: "",
});
const newState = () => ({
  endgameId: "",
  starward: false,
  nodeScores: Array.from({ length: STARWARD_TEAMS }, () => ""), // texto digitado em cada equipe
  teams: Array.from({ length: STARWARD_TEAMS }, () => Array.from({ length: MAX_TEAM_SIZE }, newSlot)),
});

let state = newState();
let slotErrors = {}; // "equipe-posição" -> mensagens mostradas dentro do próprio slot
let payloadMap = []; // para cada equipe enviada, os índices dos slots que viraram personagens
let pendingFocus = null; // onde devolver o foco depois de redesenhar as equipes
let pickerTarget = null; // slot que o seletor de personagem está preenchendo
let pickerElement = "";

const teamCount = () => (state.starward ? STARWARD_TEAMS : REGULAR_TEAMS);
const selectedEndgame = () => data.endgames.find((e) => String(e.id) === endgameSelect.value);
const scoring = () => selectedEndgame()?.scoring || null;
const parseScore = (text) => {
  const digits = String(text).trim().replace(/[.,\s]/g, ""); // aceita 40.000 ou 40 000
  return /^\d+$/.test(digits) ? Number(digits) : null;
};
const range = (from, to) => Array.from({ length: to - from + 1 }, (_, i) => from + i);
const isTrailblazer = (character) => character.name.startsWith("Trailblazer");
const slotLabel = (t, s) => {
  const character = characterById.get(state.teams[t][s].characterId);
  return `Equipe ${t + 1}, posição ${s + 1}` + (character ? ` (${character.name})` : "");
};

/* ===== desenho das equipes ===== */

function option(value, label, selected) {
  return `<option value="${escapeHtml(String(value))}"${selected ? " selected" : ""}>${escapeHtml(label)}</option>`;
}

function coneOptions(character, selectedId) {
  // um cone só pode ser equipado por personagens do mesmo caminho
  const cones = data.lightCones.filter((c) => c.path === character.path);
  let html = option("", "Sem cone de luz", !selectedId);
  for (const rarity of [5, 4, 3]) {
    const group = cones.filter((c) => c.rarity === rarity);
    if (group.length) {
      html += `<optgroup label="${rarity} estrelas">${group
        .map((c) => option(c.id, c.name, String(c.id) === String(selectedId)))
        .join("")}</optgroup>`;
    }
  }
  return html;
}

// Ícone do cone ou conjunto escolhido, mostrado ao lado do select (select não aceita imagens dentro das opções)
function previewSrc(field, value) {
  if (!value) return null;
  const item = field === "lightConeId" ? lightConeById.get(Number(value)) : relicSetById.get(Number(value));
  return iconSrc(item?.icon);
}

function selectRow(field, value, selectHtml) {
  const src = previewSrc(field, value);
  const image = src
    ? `<img class="ico ico-md" data-preview src="${escapeHtml(src)}" alt="" decoding="async">`
    : `<img class="ico ico-md" data-preview alt="" hidden>`;
  return `<span class="sel-row">${image}${selectHtml}</span>`;
}

function relicOptions(kind, selectedId, emptyLabel) {
  const sets = data.relicSets.filter((s) => s.kind === kind);
  return option("", emptyLabel, !selectedId) + sets.map((s) => option(s.id, s.name, String(s.id) === String(selectedId))).join("");
}

function slotHtml(slot, t, s) {
  const key = `${t}-${s}`;
  const position = s + 1;

  if (!slot.characterId) {
    const label = s === 0 ? "Escolher personagem" : "Adicionar personagem";
    return `
      <li class="slot empty" data-team="${t}" data-slot="${s}">
        <span class="slot-pos">${position}</span>
        <button type="button" class="chip" data-action="pick">${label}</button>
      </li>`;
  }

  const character = characterById.get(slot.characterId);
  const messages = slotErrors[key] || [];
  const name = escapeHtml(character.name);

  const second =
    slot.pieces === 2
      ? `<label class="pick"><span>Segundo conjunto (2 peças)</span>
           ${selectRow("relicB", slot.relicB, `<select data-field="relicB">${relicOptions("relic", slot.relicB, "Nenhum")}</select>`)}</label>`
      : "";

  return `
    <li class="slot filled el-${escapeHtml(character.element)}" data-team="${t}" data-slot="${s}">
      <div class="slot-head">
        <span class="slot-pos">${position}</span>
        ${iconImg(iconSrc(character.icon), "ico-avatar")}
        <button type="button" class="slot-char" data-action="pick" aria-label="Trocar personagem: ${name}">
          <span class="slot-name">${name}</span>
          <span class="slot-meta">${elementPathHtml(character.element, character.path)}</span>
        </button>
        <button type="button" class="link-button" data-action="remove" aria-label="Remover ${name}">Remover</button>
      </div>

      <div class="slot-fields">
        <label class="pick"><span>Cone de luz</span>
          ${selectRow("lightConeId", slot.lightConeId, `<select data-field="lightConeId">${coneOptions(character, slot.lightConeId)}</select>`)}</label>
        <label class="pick"><span>Eidolon</span>
          <select data-field="eidolon">${range(0, 6).map((n) => option(n, `E${n}`, n === slot.eidolon)).join("")}</select></label>
        <label class="pick"><span>Sobreposição</span>
          <select data-field="superimposition"${slot.lightConeId ? "" : " disabled"}>${range(1, 5).map((n) => option(n, `S${n}`, n === slot.superimposition)).join("")}</select></label>

        <fieldset class="relics">
          <legend>Relíquias</legend>
          <div class="seg">
            <label class="chip"><input type="radio" name="pieces-${key}" value="4" data-field="pieces"${slot.pieces === 4 ? " checked" : ""}>Um conjunto de 4 peças</label>
            <label class="chip"><input type="radio" name="pieces-${key}" value="2" data-field="pieces"${slot.pieces === 2 ? " checked" : ""}>Dois conjuntos de 2 peças</label>
          </div>
          <div class="relic-selects">
            <label class="pick"><span>${slot.pieces === 4 ? "Conjunto (4 peças)" : "Primeiro conjunto (2 peças)"}</span>
              ${selectRow("relicA", slot.relicA, `<select data-field="relicA">${relicOptions("relic", slot.relicA, "Nenhum")}</select>`)}</label>
            ${second}
            <label class="pick"><span>Ornamento planar</span>
              ${selectRow("ornament", slot.ornament, `<select data-field="ornament">${relicOptions("ornament", slot.ornament, "Nenhum")}</select>`)}</label>
          </div>
        </fieldset>
      </div>
      <p class="slot-error"${messages.length ? "" : " hidden"}>${messages.map(escapeHtml).join(" ")}</p>
    </li>`;
}

function teamHtml(team, t) {
  const filled = team.filter((slot) => slot.characterId).length;
  const rules = scoring();
  const label = rules ? rules.label : "Pontuação";
  return `
    <section class="team" aria-labelledby="team-${t}-title">
      <div class="team-head">
        <h3 id="team-${t}-title">Equipe ${t + 1}</h3>
        <span class="team-count">${filled} de ${MAX_TEAM_SIZE} personagens</span>
        <label class="team-score">
          <span>${escapeHtml(label)}</span>
          <input type="text" inputmode="numeric" autocomplete="off" data-node="${t}"
                 value="${escapeHtml(state.nodeScores[t])}" aria-describedby="score-hint"
                 aria-label="${escapeHtml(label)} da equipe ${t + 1}">
        </label>
      </div>
      <ul class="slots">${team.map((slot, s) => slotHtml(slot, t, s)).join("")}</ul>
    </section>`;
}

function renderScoreTotal() {
  const rules = scoring();
  const values = state.nodeScores.slice(0, teamCount()).map(parseScore);
  if (!rules || values.some((v) => v === null)) {
    scoreTotal.textContent = "";
    return;
  }
  const total = values.reduce((a, b) => a + b, 0);
  scoreTotal.textContent = `Total: ${formatNumber(total)} ${rules.label.toLowerCase()}`;
}

function updateScoreHint() {
  const rules = scoring();
  $("score-hint").textContent = !rules
    ? "Opcional. Escolha o endgame para ver como ele pontua."
    : rules.better === "lower"
      ? `Opcional. Ciclos usados por cada equipe (${rules.node_min} a ${rules.node_max}). Menos é melhor no ranking.`
      : `Opcional. Pontos de cada equipe (${rules.node_min} a ${formatNumber(rules.node_max)}). Mais é melhor no ranking.`;
}

function renderTeams() {
  teamsEl.innerHTML = state.teams.slice(0, teamCount()).map(teamHtml).join("");
  renderScoreTotal();
  if (pendingFocus) {
    const { t, s, selector } = pendingFocus;
    pendingFocus = null;
    teamsEl.querySelector(`[data-team="${t}"][data-slot="${s}"] ${selector}`)?.focus();
  }
}

/* ===== eventos das equipes (um ouvinte só, para todos os slots) ===== */

teamsEl.addEventListener("click", (event) => {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const slotEl = button.closest(".slot");
  const t = Number(slotEl.dataset.team);
  const s = Number(slotEl.dataset.slot);

  if (button.dataset.action === "pick") {
    openPicker(t, s);
  } else if (button.dataset.action === "remove") {
    state.teams[t][s] = newSlot();
    delete slotErrors[`${t}-${s}`];
    pendingFocus = { t, s, selector: '[data-action="pick"]' };
    renderTeams();
  }
});

teamsEl.addEventListener("input", (event) => {
  const node = event.target.dataset.node;
  if (node === undefined) return;
  state.nodeScores[Number(node)] = event.target.value;
  renderScoreTotal();
});

teamsEl.addEventListener("change", (event) => {
  const field = event.target.dataset.field;
  const slotEl = event.target.closest(".slot");
  if (!field || !slotEl) return;

  const t = Number(slotEl.dataset.team);
  const s = Number(slotEl.dataset.slot);
  const slot = state.teams[t][s];
  const value = event.target.value;

  // o usuário mexeu neste slot: a mensagem de erro dele deixa de valer
  delete slotErrors[`${t}-${s}`];
  slotEl.querySelector(".slot-error").hidden = true;

  if (field === "eidolon" || field === "superimposition") {
    slot[field] = Number(value);
  } else if (field === "pieces") {
    slot.pieces = Number(value);
    pendingFocus = { t, s, selector: 'input[data-field="pieces"]:checked' };
    renderTeams(); // muda quantos campos de conjunto aparecem
  } else {
    slot[field] = value;
    const preview = event.target.closest(".sel-row")?.querySelector("[data-preview]");
    if (preview) {
      const src = previewSrc(field, value);
      preview.classList.remove("broken");
      preview.hidden = !src;
      if (src) preview.src = src;
    }
    if (field === "lightConeId") {
      const superimposition = slotEl.querySelector('[data-field="superimposition"]');
      superimposition.disabled = !value;
      if (!value) {
        superimposition.value = "1";
        slot.superimposition = 1;
      }
    }
  }
});

/* ===== seletor de personagem (janela <dialog>) ===== */

function buildPickerControls() {
  pickerPath.innerHTML = option("", "Todos os caminhos", true) + PATHS.map((p) => option(p, p, false)).join("");
  pickerElements.innerHTML = ELEMENTS.map(
    (el) => `<button type="button" class="chip el-${el}" data-element="${el}" aria-pressed="false">
               <span class="swatch" aria-hidden="true"></span>${elementIcon(el)}${el}</button>`
  ).join("");
}

// quem já está em outra posição das equipes visíveis (o slot em edição não conta)
function charactersInUse() {
  const byId = new Map();
  let trailblazerTeam = null;
  state.teams.slice(0, teamCount()).forEach((team, t) => {
    team.forEach((slot, s) => {
      if (!slot.characterId || (t === pickerTarget.t && s === pickerTarget.s)) return;
      byId.set(slot.characterId, t + 1);
      if (isTrailblazer(characterById.get(slot.characterId))) trailblazerTeam = t + 1;
    });
  });
  return { byId, trailblazerTeam };
}

function renderPickerList() {
  const used = charactersInUse();
  const query = pickerQ.value.trim().toLowerCase();
  const list = data.characters.filter(
    (c) =>
      (!query || c.name.toLowerCase().includes(query)) &&
      (!pickerElement || c.element === pickerElement) &&
      (!pickerPath.value || c.path === pickerPath.value)
  );

  pickerStatus.textContent = list.length === 0 ? "Nenhum personagem encontrado." : `${list.length} personagens`;
  pickerList.innerHTML = list
    .map((c) => {
      // todas as versões do Trailblazer são o mesmo personagem para o jogo
      const usedIn = used.byId.get(c.id) ?? (isTrailblazer(c) ? used.trailblazerTeam : null);
      return `
        <li>
          <button type="button" class="pick-item el-${escapeHtml(c.element)}" data-id="${c.id}"${usedIn ? " disabled" : ""}>
            ${iconImg(iconSrc(c.icon), "ico-avatar")}
            <span class="entry-name">${escapeHtml(c.name)}</span>
            <span class="entry-meta">${elementPathHtml(c.element, c.path)}</span>
            <span class="stars r${c.rarity}" role="img" aria-label="${c.rarity} estrelas">${"★".repeat(c.rarity)}</span>
            ${usedIn ? `<span class="pick-used">Já está na equipe ${usedIn}</span>` : ""}
          </button>
        </li>`;
    })
    .join("");
}

function openPicker(t, s) {
  pickerTarget = { t, s };
  $("picker-title").textContent = `Escolher personagem: equipe ${t + 1}, posição ${s + 1}`;
  pickerQ.value = "";
  pickerPath.value = "";
  pickerElement = "";
  for (const chip of pickerElements.children) chip.setAttribute("aria-pressed", "false");
  renderPickerList();
  picker.showModal(); // abre com foco preso na janela; Esc fecha
}

pickerQ.addEventListener("input", renderPickerList);
pickerPath.addEventListener("change", renderPickerList);
pickerElements.addEventListener("click", (event) => {
  const chip = event.target.closest("[data-element]");
  if (!chip) return;
  pickerElement = pickerElement === chip.dataset.element ? "" : chip.dataset.element;
  for (const other of pickerElements.children) {
    other.setAttribute("aria-pressed", String(other.dataset.element === pickerElement));
  }
  renderPickerList();
});

pickerList.addEventListener("click", (event) => {
  const item = event.target.closest("[data-id]");
  if (!item || item.disabled) return;
  const { t, s } = pickerTarget;
  const id = Number(item.dataset.id);

  if (state.teams[t][s].characterId !== id) {
    state.teams[t][s] = { ...newSlot(), characterId: id }; // personagem novo: recomeça os detalhes
    delete slotErrors[`${t}-${s}`];
  }
  picker.close();
  pendingFocus = { t, s, selector: '[data-action="pick"]' };
  renderTeams();
});

$("picker-close").addEventListener("click", () => picker.close());
// clicar fora da janela (no fundo escurecido) também fecha
picker.addEventListener("click", (event) => {
  if (event.target === picker) picker.close();
});

/* ===== campos gerais: endgame e Starward Mode ===== */

function updateStarwardControl() {
  const endgame = selectedEndgame();
  const supported = endgame && STARWARD_MODES.includes(endgame.mode.toLowerCase());

  starwardInput.disabled = !supported;
  if (!supported && state.starward) {
    state.starward = false;
    starwardInput.checked = false;
    renderTeams();
  }
  starwardHint.textContent = !endgame
    ? "Escolha primeiro o endgame."
    : supported
      ? "Marque se este clear é do Starward Mode: 3 equipes, uma para cada node."
      : "O Starward Mode só existe em Memory of Chaos, Pure Fiction e Apocalyptic Shadow.";
}

endgameSelect.addEventListener("change", () => {
  state.endgameId = endgameSelect.value;
  updateStarwardControl();
  updateScoreHint();
  renderTeams(); // o rótulo da pontuação (ciclos ou pontos) depende do modo
});

starwardInput.addEventListener("change", () => {
  state.starward = starwardInput.checked;
  renderTeams();
});

/* ===== validação, envio e erros ===== */

function validateClient() {
  const errors = [];
  if (!endgameSelect.value) errors.push({ text: "Escolha o endgame." });

  const rules = scoring();
  const typed = state.nodeScores.slice(0, teamCount()).map((v) => v.trim());
  if (typed.some(Boolean)) {
    const label = rules ? rules.label.toLowerCase() : "pontos";
    if (!typed.every(Boolean)) errors.push({ text: "Informe a pontuação de todas as equipes, ou deixe todas em branco." });
    typed.forEach((text, t) => {
      if (!text) return;
      const value = parseScore(text);
      if (value === null) {
        errors.push({ text: `Equipe ${t + 1}: a pontuação precisa ser um número inteiro.` });
      } else if (rules && (value < rules.node_min || value > rules.node_max)) {
        errors.push({ text: `Equipe ${t + 1}: cada equipe soma de ${rules.node_min} a ${formatNumber(rules.node_max)} ${label}.` });
      }
    });
  }

  const url = videoInput.value.trim();
  if (url) {
    let valid = url.length <= 500;
    try {
      valid = valid && isVideoUrl(new URL(url));
    } catch {
      valid = false;
    }
    if (!valid) errors.push({ text: VIDEO_ERROR });
  }

  state.teams.slice(0, teamCount()).forEach((team, t) => {
    if (!team.some((slot) => slot.characterId)) {
      errors.push({ text: `A equipe ${t + 1} precisa de pelo menos um personagem.` });
    }
    team.forEach((slot, s) => {
      if (slot.characterId && slot.pieces === 2 && slot.relicA && slot.relicA === slot.relicB) {
        const message = "Escolha dois conjuntos diferentes, ou use a opção de um conjunto de 4 peças.";
        errors.push({ text: `${slotLabel(t, s)}: ${message}`, key: `${t}-${s}`, inline: message });
      }
    });
  });
  return errors;
}

function relicsPayload(slot) {
  const relics = [];
  if (slot.relicA) relics.push({ relic_set_id: Number(slot.relicA), pieces: slot.pieces });
  if (slot.pieces === 2 && slot.relicB) relics.push({ relic_set_id: Number(slot.relicB), pieces: 2 });
  if (slot.ornament) relics.push({ relic_set_id: Number(slot.ornament), pieces: 2 });
  return relics;
}

function buildPayload() {
  payloadMap = [];
  const teams = state.teams.slice(0, teamCount()).map((team) => {
    const members = [];
    const indexes = [];
    team.forEach((slot, s) => {
      if (!slot.characterId) return; // posições vazias não são enviadas
      indexes.push(s);
      members.push({
        character_id: slot.characterId,
        light_cone_id: slot.lightConeId ? Number(slot.lightConeId) : null,
        eidolon: slot.eidolon,
        superimposition: slot.lightConeId ? slot.superimposition : 1,
        relics: relicsPayload(slot),
      });
    });
    payloadMap.push(indexes);
    return members;
  });

  const scores = state.nodeScores.slice(0, teamCount()).map(parseScore);
  return {
    endgame_id: Number(endgameSelect.value),
    starward: state.starward,
    node_scores: scores.every((v) => v !== null) ? scores : null,
    stars: starsSelect.value === "" ? null : Number(starsSelect.value),
    video_url: videoInput.value.trim() || null,
    teams,
  };
}

// Converte os erros 422 da API em frases para a pessoa, apontando a equipe e a posição.
function translateServerErrors(detail) {
  if (!Array.isArray(detail)) return [{ text: String(detail || "Erro desconhecido.") }];
  return detail.map((e) => {
    const loc = Array.isArray(e.loc) ? e.loc.slice(1) : []; // tira o "body"
    let message = String(e.msg || "Dado inválido.").replace(/^Value error, /, "");

    if (loc[0] === "teams" && Number.isInteger(loc[1]) && Number.isInteger(loc[2])) {
      const t = loc[1];
      const s = payloadMap[t]?.[loc[2]]; // posição no envio -> posição no formulário
      if (s !== undefined) {
        return { text: `${slotLabel(t, s)}: ${message}`, key: `${t}-${s}`, inline: message };
      }
    }
    if (loc[0] === "video_url") message = VIDEO_ERROR;
    if (loc[0] === "node_scores" && Number.isInteger(loc[1])) message = `Equipe ${loc[1] + 1}: ${message}`;
    return { text: message };
  });
}

function showErrors(errors) {
  slotErrors = {};
  for (const error of errors) {
    if (error.key) (slotErrors[error.key] ||= []).push(error.inline);
  }
  errorsBox.innerHTML = `<p>Corrija os pontos abaixo antes de enviar:</p>
    <ul>${errors.map((e) => `<li>${escapeHtml(e.text)}</li>`).join("")}</ul>`;
  errorsBox.hidden = false;
  renderTeams(); // mostra as mensagens dentro dos slots
  errorsBox.focus();
}

function clearErrors() {
  errorsBox.hidden = true;
  errorsBox.innerHTML = "";
}

function showGate(message) {
  form.hidden = true;
  loadStatus.hidden = true;
  $("gate-message").textContent = message;
  gate.hidden = false;
}

function showSuccess(clear) {
  const teams = clear.teams
    .map(
      (team, i) =>
        `<li><strong>Equipe ${i + 1}:</strong> ${team.map((m) => escapeHtml(m.character.name)).join(", ")}</li>`
    )
    .join("");
  successBox.innerHTML = `
    <h2>Clear enviado</h2>
    <p>${escapeHtml(clear.endgame.mode)} (${escapeHtml(clear.endgame.season)})${clear.starward ? ", Starward Mode" : ""}.
       ${clear.score !== null ? `Total: ${formatNumber(clear.score)} ${escapeHtml((clear.endgame.score_label || "pontos").toLowerCase())}.` : ""}
       ${starsHtml(clear.stars)}</p>
    <ul class="success-teams">${teams}</ul>
    <div class="actions">
      <button type="button" class="button" id="again">Enviar outro clear</button>
      <a href="index.html">Voltar aos endgames</a>
    </div>`;
  form.hidden = true;
  successBox.hidden = false;
  successBox.focus();
  $("again").addEventListener("click", resetForm);
}

function resetForm() {
  state = newState();
  slotErrors = {};
  form.reset();
  endgameSelect.value = "";
  starwardInput.checked = false;
  updateStarwardControl();
  updateScoreHint();
  clearErrors();
  renderTeams();
  successBox.hidden = true;
  form.hidden = false;
  endgameSelect.focus();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearErrors();
  state.endgameId = endgameSelect.value;

  const problems = validateClient();
  if (problems.length) return showErrors(problems);

  submitButton.disabled = true;
  try {
    const response = await fetch(`${API_URL}/clears`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` },
      body: JSON.stringify(buildPayload()),
    });

    if (response.status === 401) {
      clearToken();
      return showGate("Sua sessão expirou. Entre novamente para enviar o clear (o que você preencheu será perdido).");
    }
    if (response.status === 422) return showErrors(translateServerErrors((await response.json()).detail));
    if (response.status === 429) return showErrors([{ text: (await response.json()).detail }]);
    if (!response.ok) throw new Error(`Erro ${response.status}`);
    showSuccess(await response.json());
  } catch (error) {
    console.error(error);
    showErrors([{ text: `Não foi possível conectar à API em ${API_URL}. Verifique se ela está rodando e tente de novo.` }]);
  } finally {
    submitButton.disabled = false;
  }
});

/* ===== início ===== */

async function init() {
  if (!getToken()) return showGate("Você precisa entrar para enviar um clear.");

  const user = await getCurrentUser();
  if (!user) {
    // token descartado = expirou; token mantido = a API não respondeu
    if (!getToken()) return showGate("Sua sessão expirou. Entre novamente.");
    loadStatus.classList.add("error");
    loadStatus.textContent = `Não foi possível falar com a API em ${API_URL}. Verifique se ela está rodando.`;
    return;
  }

  try {
    const load = (path) =>
      fetch(`${API_URL}/${path}`).then((response) => {
        if (!response.ok) throw new Error(`Erro ${response.status} em /${path}`);
        return response.json();
      });
    [data.endgames, data.characters, data.lightCones, data.relicSets] = await Promise.all([
      load("endgames"), load("characters"), load("light-cones"), load("relic-sets"),
    ]);
  } catch (error) {
    console.error(error);
    loadStatus.classList.add("error");
    loadStatus.textContent = `Não foi possível carregar os dados do jogo. Verifique se a API está rodando em ${API_URL}.`;
    return;
  }

  // só dá para enviar clear de endgame que já começou; os em andamento aparecem primeiro
  const today = todayIso();
  const current = data.endgames.filter((e) => endgameStatus(e, today) === "current");
  const past = data.endgames.filter((e) => endgameStatus(e, today) === "past");
  data.endgames = [...current, ...past];
  if (data.endgames.length === 0) {
    loadStatus.textContent = "Nenhum endgame começou ainda, então ainda não dá para enviar clears.";
    return;
  }

  characterById = new Map(data.characters.map((c) => [c.id, c]));
  lightConeById = new Map(data.lightCones.map((c) => [c.id, c]));
  relicSetById = new Map(data.relicSets.map((r) => [r.id, r]));
  const endgameOption = (e) => option(e.id, `${e.mode} (${e.season})${e.starts_at ? `, ${endgamePeriod(e)}` : ""}`, false);
  endgameSelect.innerHTML =
    option("", "Escolha o endgame", true) +
    (current.length ? `<optgroup label="Em andamento">${current.map(endgameOption).join("")}</optgroup>` : "") +
    (past.length ? `<optgroup label="Encerrados">${past.map(endgameOption).join("")}</optgroup>` : "");

  buildPickerControls();
  updateStarwardControl();
  updateScoreHint();
  renderTeams();
  loadStatus.hidden = true;
  form.hidden = false;
}

init();
