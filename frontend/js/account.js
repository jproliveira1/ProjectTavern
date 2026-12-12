const $ = (id) => document.getElementById(id);

// Chamada autenticada que devolve a resposta crua (cada formulário trata os códigos do seu jeito)
function authFetch(path, method, body) {
  return fetch(`${API_URL}${path}`, {
    method,
    headers: { Authorization: `Bearer ${getToken()}`, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// Texto do erro que a API mandou (string ou lista de erros de validação)
async function apiMessage(response) {
  const detail = (await response.json().catch(() => null))?.detail;
  if (Array.isArray(detail)) return detail.map((e) => String(e.msg || "").replace(/^Value error, /, "")).join(" ");
  return detail || `Erro ${response.status}`;
}

function showError(box, message) {
  box.textContent = message;
  box.hidden = !message;
}

function sessionExpired() {
  clearToken();
  location.href = "login.html?next=account.html";
}

/* ===== trocar senha ===== */

$("password-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorBox = $("password-error");
  const okBox = $("password-ok");
  const current = $("current-password").value;
  const next = $("new-password").value;
  showError(errorBox, "");
  okBox.textContent = "";

  if (!current) return showError(errorBox, "Digite a sua senha atual.");
  if (next.length < 8) return showError(errorBox, "A nova senha precisa ter 8 ou mais caracteres.");
  if (next !== $("new-password-2").value) return showError(errorBox, "As novas senhas não são iguais.");
  if (next === current) return showError(errorBox, "A nova senha precisa ser diferente da atual.");

  const button = event.submitter;
  button.disabled = true;
  try {
    const response = await authFetch("/auth/password", "POST", { current_password: current, new_password: next });
    if (response.status === 401) return sessionExpired();
    if (!response.ok) return showError(errorBox, await apiMessage(response));
    setToken((await response.json()).access_token); // o token antigo deixou de valer
    event.target.reset();
    okBox.textContent = "Senha trocada. Os outros aparelhos saíram da conta.";
  } catch {
    showError(errorBox, `Não foi possível conectar à API em ${API_URL}.`);
  } finally {
    button.disabled = false;
  }
});

/* ===== apagar conta ===== */

$("delete-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorBox = $("delete-error");
  showError(errorBox, "");
  const password = $("delete-password").value;
  if (!password) return showError(errorBox, "Digite a sua senha para confirmar.");
  if (!$("delete-confirm").checked) return showError(errorBox, "Marque a confirmação para apagar a conta.");

  const button = event.submitter;
  button.disabled = true;
  try {
    const response = await authFetch("/auth/me", "DELETE", { password });
    if (response.status === 401) return sessionExpired();
    if (!response.ok) return showError(errorBox, await apiMessage(response));
    clearToken();
    location.href = "index.html";
  } catch {
    showError(errorBox, `Não foi possível conectar à API em ${API_URL}.`);
  } finally {
    button.disabled = false;
  }
});

/* ===== início ===== */

async function init() {
  if (!getToken()) {
    $("load-status").hidden = true;
    $("gate").hidden = false;
    return;
  }
  const user = await getCurrentUser();
  if (!user) {
    if (!getToken()) return sessionExpired();
    $("load-status").textContent = `Não foi possível falar com a API em ${API_URL}. Verifique se ela está rodando.`;
    $("load-status").classList.add("error");
    return;
  }
  $("acc-username").textContent = user.username;
  $("acc-email").textContent = user.email;
  $("acc-created").textContent = formatDate(user.created_at);
  $("acc-clears").href = `clears.html?username=${encodeURIComponent(user.username)}`;
  $("load-status").hidden = true;
  $("account").hidden = false;
}

init();
