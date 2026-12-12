// Código compartilhado por todas as páginas.
// A API fica em /api, no mesmo endereço do site (é ela que serve estas páginas).
// Exceção: front aberto à parte com "python -m http.server 5500", que chama a API na porta 8000.
const API_URL = location.port === "5500" ? `http://${location.hostname}:8000/api` : "/api";

// Evita que texto vindo do banco seja interpretado como HTML (proteção contra XSS).
// Também troca aspas, para ser seguro dentro de atributos como value="...".
function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML.replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

// Valores usados em mais de uma página (nomes iguais aos que a API devolve)
const ELEMENTS = ["Physical", "Fire", "Ice", "Lightning", "Wind", "Quantum", "Imaginary"];
const PATHS = [
  "Destruction", "The Hunt", "Erudition", "Harmony", "Nihility",
  "Preservation", "Abundance", "Remembrance", "Elation",
];

// Página para onde voltar depois do login (?next=submit.html). Só aceita nomes de página do
// próprio site; qualquer outra coisa é ignorada, para ninguém usar o login para redirecionar a outro site.
function safeNext() {
  const next = new URLSearchParams(location.search).get("next") || "";
  return /^[a-z-]+\.html$/.test(next) ? next : null;
}

// Sites aceitos no link do vídeo de um clear (subdomínios valem, ex.: www.youtube.com).
// Mantenha igual a VIDEO_HOSTS em backend/app/routes/clears.py.
const VIDEO_HOSTS = ["youtube.com", "youtu.be", "bilibili.com", "b23.tv", "twitch.tv"];
const VIDEO_SITES_TEXT = "YouTube, Bilibili ou Twitch";

function isVideoUrl(url) {
  const host = url.hostname.toLowerCase().replace(/\.$/, "");
  return ["http:", "https:"].includes(url.protocol) && VIDEO_HOSTS.some((h) => host === h || host.endsWith(`.${h}`));
}

/* ===== ícones ===== */

// Os ícones ficam em frontend/assets/, baixados por backend/scripts/download_icons.py.
// Eles são decorativos: o nome sempre aparece em texto ao lado, então alt="" e,
// se uma imagem não existir, ela some (ver o ouvinte de erro no fim desta seção).
const ICON_ROOT = "assets/";

// Mesma regra de slug() em backend/scripts/download_icons.py: "The Hunt" -> "the-hunt"
function slug(name) {
  return String(name).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
}

// Ícone vindo da API (ex.: "icon/character/1001.png") -> endereço no site. Só aceita o formato esperado.
function iconSrc(icon) {
  return /^icon\/(character|light_cone|relic|monster)\/[A-Za-z0-9_-]+\.png$/.test(icon || "")
    ? `${ICON_ROOT}${icon.replace(/\.png$/, ".webp")}`
    : null;
}

function iconImg(src, sizeClass) {
  if (!src) return "";
  return `<img class="ico ${sizeClass}" src="${escapeHtml(src)}" alt="" loading="lazy" decoding="async">`;
}

// Caminhos e elementos são poucos e fixos: o arquivo é achado pelo nome, sem consultar o banco.
const elementIcon = (name, sizeClass = "ico-sm") => iconImg(`${ICON_ROOT}icon/element/${slug(name)}.webp`, sizeClass);
// Os ícones de caminho são glifos brancos: a classe ico-path os escurece no fundo claro do site.
const pathIcon = (name, sizeClass = "ico-sm") => iconImg(`${ICON_ROOT}icon/path/${slug(name)}.webp`, `${sizeClass} ico-path`);

// "Fire" + "Destruction" -> [ícone] Fire, [ícone] Destruction
function elementPathHtml(element, path) {
  return `${elementIcon(element)}${escapeHtml(element)}, ${pathIcon(path)}${escapeHtml(path)}`;
}

// Imagem que falha ao carregar (arquivo ausente) é escondida. O evento "error" não borbulha,
// por isso o ouvinte usa a fase de captura (true).
document.addEventListener(
  "error",
  (event) => {
    const el = event.target;
    if (el instanceof HTMLImageElement && el.classList.contains("ico")) el.classList.add("broken");
  },
  true
);

/* ===== endgames: datas e pontuação ===== */

// Ordem dos modos nas páginas e a classe que dá a cor de cada um (ver .mode-* no CSS)
const MODE_ORDER = ["Memory of Chaos", "Pure Fiction", "Apocalyptic Shadow"];
const MODE_KEYS = { "Memory of Chaos": "moc", "Pure Fiction": "pf", "Apocalyptic Shadow": "as" };
const modeKey = (mode) => MODE_KEYS[mode] || "other";

// "2027-01-11" -> "11/01/2027"
function formatDate(isoText) {
  const [year, month, day] = String(isoText || "").slice(0, 10).split("-");
  return year && month && day ? `${day}/${month}/${year}` : "";
}

// Data de hoje no fuso do navegador, no formato da API (AAAA-MM-DD), para comparar como texto
function todayIso() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

// "current" (em andamento), "upcoming" (ainda não começou) ou "past" (encerrado)
function endgameStatus(endgame, today = todayIso()) {
  if (endgame.starts_at && endgame.starts_at > today) return "upcoming";
  if (endgame.ends_at && endgame.ends_at < today) return "past";
  return "current";
}

function endgamePeriod(endgame) {
  if (!endgame.starts_at) return "";
  return endgame.ends_at
    ? `${formatDate(endgame.starts_at)} a ${formatDate(endgame.ends_at)}`
    : `desde ${formatDate(endgame.starts_at)}`;
}

// "1234" -> "1.234"
const formatNumber = (value) => Number(value).toLocaleString("pt-BR");

// ★★☆ para 2 de 3 estrelas
function starsHtml(stars) {
  if (stars === null || stars === undefined) return "";
  const n = Number(stars);
  return `<span class="stars-earned" role="img" aria-label="${n} de 3 estrelas">${"★".repeat(n)}<span class="star-off">${"★".repeat(3 - n)}</span></span>`;
}

/* ===== autenticação ===== */

const TOKEN_KEY = "tavern_token";

function getToken() {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
}
function setToken(token) {
  try { localStorage.setItem(TOKEN_KEY, token); } catch { /* armazenamento bloqueado */ }
}
function clearToken() {
  try { localStorage.removeItem(TOKEN_KEY); } catch { /* armazenamento bloqueado */ }
}

// Pede um token à API. O formato de formulário (e não JSON) é o padrão OAuth2 que o FastAPI espera.
async function login(username, password) {
  const response = await fetch(`${API_URL}/auth/login`, {
    method: "POST",
    body: new URLSearchParams({ username, password }),
  });
  if (response.status === 401) return { ok: false, message: "Usuário ou senha incorretos." };
  // 403: conta desativada pela moderação; 429: muitas tentativas seguidas. A API explica nos dois.
  if (response.status === 403 || response.status === 429) return { ok: false, message: (await response.json()).detail };
  if (!response.ok) throw new Error(`Erro ${response.status}`);
  setToken((await response.json()).access_token);
  return { ok: true };
}

// Devolve o usuário logado ou null. Se o token expirou, ele é descartado.
async function getCurrentUser() {
  const token = getToken();
  if (!token) return null;
  try {
    const response = await fetch(`${API_URL}/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (response.status === 401) {
      clearToken();
      return null;
    }
    return response.ok ? await response.json() : null;
  } catch {
    return null; // API fora do ar: mantém o token e tenta de novo na próxima página
  }
}

// Acrescenta "Entrar" ou "nome + Sair" no fim do menu, num bloco próprio (fica no pé do menu lateral).
async function renderAuthNav() {
  const nav = document.querySelector(".topbar");
  if (!nav) return;
  const box = document.createElement("div");
  box.className = "nav-account";
  nav.append(box);

  const loginLink = () => {
    const current = location.pathname.endsWith("login.html") ? ' aria-current="page"' : "";
    box.insertAdjacentHTML("beforeend", `<a href="login.html"${current}>Entrar</a>`);
  };

  if (!getToken()) return loginLink(); // sem token, nem precisa perguntar à API

  const user = await getCurrentUser();
  if (!user) return loginLink();

  if (user.is_admin) {
    const current = location.pathname.endsWith("admin.html") ? ' aria-current="page"' : "";
    // Admin é uma página do site: fica junto dos outros links, não no bloco da conta
    box.insertAdjacentHTML("beforebegin", `<a href="admin.html"${current}>Admin</a>`);
  }
  box.insertAdjacentHTML(
    "beforeend",
    `<a class="nav-user" href="account.html"${location.pathname.endsWith("account.html") ? ' aria-current="page"' : ""}
        title="Minha conta">${escapeHtml(user.username)}</a>
     <button type="button" class="link-button" id="logout">Sair</button>`
  );
  document.getElementById("logout").addEventListener("click", () => {
    clearToken();
    location.href = "index.html";
  });
}

renderAuthNav();
