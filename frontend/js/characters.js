const RARITIES = [4, 5];

// Estado dos filtros. Ele também vive na URL, então o link da página pode ser compartilhado.
const filters = { q: "", element: "", path: "", rarity: "" };

const form = document.getElementById("filters");
const searchInput = document.getElementById("q");
const pathChips = document.getElementById("path-chips");
const elementChips = document.getElementById("element-chips");
const rarityChips = document.getElementById("rarity-chips");
const roster = document.getElementById("roster");
const status = document.getElementById("status");
const clearButton = document.getElementById("clear");

let currentRequest = null; // permite cancelar uma busca antiga quando chega uma nova

/* ---------- montagem dos controles ---------- */

function buildControls() {
  pathChips.innerHTML = PATHS.map(
    (p) => `<button type="button" class="chip" data-path="${escapeHtml(p)}" aria-pressed="false">${pathIcon(p)}${escapeHtml(p)}</button>`
  ).join("");

  elementChips.innerHTML = ELEMENTS.map(
    (el) => `
      <button type="button" class="chip el-${el}" data-element="${el}" aria-pressed="false">
        <span class="swatch" aria-hidden="true"></span>${elementIcon(el)}${el}
      </button>`
  ).join("");

  rarityChips.innerHTML = RARITIES.map(
    (r) => `<button type="button" class="chip" data-rarity="${r}" aria-pressed="false">${r} estrelas</button>`
  ).join("");
}

function syncControlsWithState() {
  searchInput.value = filters.q;
  for (const chip of pathChips.children) {
    chip.setAttribute("aria-pressed", String(chip.dataset.path === filters.path));
  }
  for (const chip of elementChips.children) {
    chip.setAttribute("aria-pressed", String(chip.dataset.element === filters.element));
  }
  for (const chip of rarityChips.children) {
    chip.setAttribute("aria-pressed", String(chip.dataset.rarity === filters.rarity));
  }
  clearButton.hidden = !Object.values(filters).some(Boolean);
}

/* ---------- URL <-> estado ---------- */

function readStateFromUrl() {
  const params = new URLSearchParams(location.search);
  filters.q = params.get("q") || "";
  filters.path = PATHS.includes(params.get("path")) ? params.get("path") : "";
  filters.element = ELEMENTS.includes(params.get("element")) ? params.get("element") : "";
  filters.rarity = RARITIES.map(String).includes(params.get("rarity")) ? params.get("rarity") : "";
}

function buildQuery() {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value) params.set(key, value);
  }
  return params;
}

function writeStateToUrl() {
  const query = buildQuery().toString();
  history.replaceState(null, "", query ? `?${query}` : location.pathname);
}

/* ---------- busca na API ---------- */

async function loadCharacters() {
  if (currentRequest) currentRequest.abort();
  currentRequest = new AbortController();

  status.classList.remove("error");
  status.textContent = "Carregando personagens…";

  try {
    const response = await fetch(`${API_URL}/characters?${buildQuery()}`, {
      signal: currentRequest.signal,
    });
    if (!response.ok) throw new Error(`Erro ${response.status}`);
    renderRoster(await response.json());
  } catch (error) {
    if (error.name === "AbortError") return; // uma busca mais nova já assumiu
    roster.innerHTML = "";
    status.classList.add("error");
    status.textContent = `Não foi possível carregar os personagens. Verifique se a API está rodando em ${API_URL}.`;
    console.error(error);
  }
}

function renderRoster(characters) {
  if (characters.length === 0) {
    roster.innerHTML = "";
    status.textContent = "Nenhum personagem encontrado. Remova algum filtro ou mude a busca.";
    return;
  }

  status.textContent = characters.length === 1 ? "1 personagem" : `${characters.length} personagens`;
  roster.innerHTML = characters
    .map(
      (c) => `
      <li class="entry el-${escapeHtml(c.element)}">
        ${iconImg(iconSrc(c.icon), "ico-avatar")}
        <span class="entry-name">${escapeHtml(c.name)}</span>
        <span class="entry-meta">${elementPathHtml(c.element, c.path)}</span>
        <span class="stars r${c.rarity}" role="img" aria-label="${c.rarity} estrelas">${"★".repeat(c.rarity)}</span>
      </li>`
    )
    .join("");
}

/* ---------- eventos ---------- */

function update() {
  syncControlsWithState();
  writeStateToUrl();
  loadCharacters();
}

function debounce(fn, delay) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

// espera o usuário parar de digitar para não chamar a API a cada letra
searchInput.addEventListener(
  "input",
  debounce(() => {
    filters.q = searchInput.value.trim();
    update();
  }, 250)
);

pathChips.addEventListener("click", (event) => {
  const chip = event.target.closest("[data-path]");
  if (!chip) return;
  filters.path = filters.path === chip.dataset.path ? "" : chip.dataset.path;
  update();
});

// clicar de novo no botão já ativo remove o filtro
elementChips.addEventListener("click", (event) => {
  const chip = event.target.closest("[data-element]");
  if (!chip) return;
  filters.element = filters.element === chip.dataset.element ? "" : chip.dataset.element;
  update();
});

rarityChips.addEventListener("click", (event) => {
  const chip = event.target.closest("[data-rarity]");
  if (!chip) return;
  filters.rarity = filters.rarity === chip.dataset.rarity ? "" : chip.dataset.rarity;
  update();
});

clearButton.addEventListener("click", () => {
  Object.keys(filters).forEach((key) => (filters[key] = ""));
  update();
  searchInput.focus();
});

form.addEventListener("submit", (event) => event.preventDefault());

/* ---------- início ---------- */

buildControls();
readStateFromUrl();
update();
