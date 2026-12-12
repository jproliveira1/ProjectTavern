const $ = (id) => document.getElementById(id);
const rowsEl = $("endgame-rows");
const listStatus = $("list-status");
const listFilter = $("list-filter");

let endgames = [];
let filter = "";
let editingId = null;

/* ===== API ===== */

// Chamada autenticada. Devolve o JSON (ou null em 204) e lança Error com a mensagem da API.
async function api(path, { method = "GET", body } = {}) {
  const response = await fetch(`${API_URL}${path}`, {
    method,
    headers: { Authorization: `Bearer ${getToken()}`, ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 401) {
    clearToken();
    throw new Error("Sua sessão expirou. Entre novamente.");
  }
  if (response.status === 204) return null;
  const json = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = json?.detail;
    const message = Array.isArray(detail)
      ? detail.map((e) => String(e.msg || "").replace(/^Value error, /, "")).join(" ")
      : detail || `Erro ${response.status}`;
    throw new Error(message);
  }
  return json;
}

function setStatus(el, message, isError = false) {
  el.textContent = message;
  el.classList.toggle("error", isError);
}

/* ===== lista ===== */

function rowHtml(e) {
  if (e.id === editingId) {
    return `
      <tr data-id="${e.id}" class="editing">
        <td>${escapeHtml(e.mode)}</td>
        <td><input type="text" data-edit="season" maxlength="100" value="${escapeHtml(e.season)}" aria-label="Nome da temporada"></td>
        <td><input type="date" data-edit="starts_at" value="${escapeHtml(e.starts_at || "")}" aria-label="Início"></td>
        <td><input type="date" data-edit="ends_at" value="${escapeHtml(e.ends_at || "")}" aria-label="Fim"></td>
        <td class="row-actions">
          <button type="button" class="link-button" data-action="save">Salvar</button>
          <button type="button" class="link-button" data-action="cancel">Cancelar</button>
        </td>
      </tr>`;
  }
  const status = endgameStatus(e);
  const badge = status === "current" ? ' <span class="badge">agora</span>' : "";
  return `
    <tr data-id="${e.id}" class="status-${status}">
      <td>${escapeHtml(e.mode)}${badge}</td>
      <td>${escapeHtml(e.season)}</td>
      <td>${escapeHtml(formatDate(e.starts_at))}</td>
      <td>${escapeHtml(formatDate(e.ends_at))}</td>
      <td class="row-actions">
        <button type="button" class="link-button" data-action="edit">Editar</button>
        <button type="button" class="link-button" data-action="delete">Apagar</button>
      </td>
    </tr>`;
}

function renderList() {
  const today = todayIso();
  // ordem do calendário: o mais antigo primeiro
  const shown = endgames
    .filter((e) => !filter || endgameStatus(e, today) === filter)
    .sort((a, b) => String(a.starts_at).localeCompare(String(b.starts_at)) || a.id - b.id);
  rowsEl.innerHTML = shown.map(rowHtml).join("");
  for (const chip of listFilter.children) chip.setAttribute("aria-pressed", String(chip.dataset.filter === filter));
  if (!listStatus.classList.contains("error")) {
    listStatus.textContent = `${shown.length} ${shown.length === 1 ? "endgame" : "endgames"}`;
  }
}

async function reload() {
  endgames = await api("/endgames");
  renderList();
}

listFilter.addEventListener("click", (event) => {
  const chip = event.target.closest("[data-filter]");
  if (!chip) return;
  filter = chip.dataset.filter;
  renderList();
});

rowsEl.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const row = button.closest("tr");
  const id = Number(row.dataset.id);
  const action = button.dataset.action;
  setStatus(listStatus, "");

  if (action === "edit") {
    editingId = id;
    renderList();
    rowsEl.querySelector(`tr[data-id="${id}"] [data-edit="season"]`)?.focus();
  } else if (action === "cancel") {
    editingId = null;
    renderList();
  } else if (action === "save") {
    const value = (field) => row.querySelector(`[data-edit="${field}"]`).value;
    button.disabled = true;
    try {
      const updated = await api(`/endgames/${id}`, {
        method: "PATCH",
        body: { season: value("season").trim(), starts_at: value("starts_at"), ends_at: value("ends_at") || null },
      });
      endgames = endgames.map((e) => (e.id === id ? updated : e));
      editingId = null;
      renderList();
      setStatus(listStatus, `${updated.mode} (${updated.season}) atualizado.`);
    } catch (error) {
      button.disabled = false;
      setStatus(listStatus, error.message, true);
    }
  } else if (action === "delete") {
    // dois cliques: o primeiro pede confirmação no próprio botão
    if (!button.dataset.armed) {
      button.dataset.armed = "1";
      button.textContent = "Confirmar: apagar";
      setTimeout(() => {
        if (button.isConnected && button.dataset.armed) {
          delete button.dataset.armed;
          button.textContent = "Apagar";
        }
      }, 5000);
      return;
    }
    button.disabled = true;
    try {
      await api(`/endgames/${id}`, { method: "DELETE" });
      endgames = endgames.filter((e) => e.id !== id);
      renderList();
      setStatus(listStatus, "Endgame apagado.");
    } catch (error) {
      button.disabled = false;
      setStatus(listStatus, error.message, true);
    }
  }
});

/* ===== formulários ===== */

$("rotations-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const result = $("rotations-result");
  const submit = event.target.querySelector('[type="submit"]');
  const body = {
    mode: $("rot-mode").value,
    first_start: $("rot-first").value,
    until: $("rot-until").value,
    period_days: Number($("rot-period").value),
  };
  if (!body.first_start || !body.until) return setStatus(result, "Preencha as duas datas.", true);

  submit.disabled = true;
  try {
    const data = await api("/endgames/rotations", { method: "POST", body });
    const created = data.created.length;
    const skipped = data.skipped.length;
    setStatus(
      result,
      `${created} ${created === 1 ? "rotação criada" : "rotações criadas"}` +
        (skipped ? `, ${skipped} já ${skipped === 1 ? "existia" : "existiam"}.` : ".")
    );
    await reload();
  } catch (error) {
    setStatus(result, error.message, true);
  } finally {
    submit.disabled = false;
  }
});

$("new-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const result = $("new-result");
  const submit = event.target.querySelector('[type="submit"]');
  const body = {
    mode: $("new-mode").value,
    season: $("new-season").value.trim(),
    starts_at: $("new-starts").value,
    ends_at: $("new-ends").value,
  };
  if (!body.season || !body.starts_at || !body.ends_at) return setStatus(result, "Preencha nome, início e fim.", true);

  submit.disabled = true;
  try {
    const created = await api("/endgames", { method: "POST", body });
    setStatus(result, `${created.mode} (${created.season}) cadastrado.`);
    event.target.reset();
    await reload();
  } catch (error) {
    setStatus(result, error.message, true);
  } finally {
    submit.disabled = false;
  }
});

// Ao escolher o início de um endgame avulso, sugere o fim (6 semanas depois, menos um dia)
$("new-starts").addEventListener("change", () => {
  const starts = $("new-starts").value;
  if (!starts || $("new-ends").value) return;
  const end = new Date(`${starts}T00:00:00Z`);
  end.setUTCDate(end.getUTCDate() + 41);
  $("new-ends").value = end.toISOString().slice(0, 10);
});

/* ===== usuários (moderação) ===== */

const userRows = $("user-rows");
const usersStatus = $("users-status");
let currentAdminId = null;

function userRowHtml(u) {
  const situation = u.is_active ? "Ativa" : `<span class="tag-off">Desativada</span>`;
  let action = "";
  if (!u.is_active) {
    action = `<button type="button" class="link-button" data-user="${Number(u.id)}" data-active="true">Reativar</button>`;
  } else if (!u.is_admin && u.id !== currentAdminId) {
    action = `<button type="button" class="link-button" data-user="${Number(u.id)}" data-active="false">Desativar</button>`;
  }
  return `<tr class="${u.is_active ? "" : "inactive"}">
      <td><a href="clears.html?username=${encodeURIComponent(u.username)}">${escapeHtml(u.username)}</a>${u.is_admin ? ' <span class="badge">admin</span>' : ""}</td>
      <td>${escapeHtml(formatDate(u.created_at))}</td>
      <td>${Number(u.clear_count)}</td>
      <td>${situation}</td>
      <td class="row-actions">${action}</td>
    </tr>`;
}

async function loadUsers() {
  const params = new URLSearchParams({ limit: "100" });
  const q = $("users-q").value.trim();
  if (q) params.set("q", q);
  if ($("users-inactive").checked) params.set("inactive_only", "true");
  try {
    const users = await api(`/admin/users?${params}`);
    userRows.innerHTML = users.map(userRowHtml).join("");
    setStatus(usersStatus, users.length ? "" : "Nenhum usuário encontrado.");
  } catch (error) {
    setStatus(usersStatus, error.message, true);
  }
}

let usersTimer;
$("users-q").addEventListener("input", () => {
  clearTimeout(usersTimer);
  usersTimer = setTimeout(loadUsers, 300);
});
$("users-inactive").addEventListener("change", loadUsers);
$("users-search").addEventListener("submit", (event) => event.preventDefault());

// Desativar pede um segundo clique (como apagar um clear); reativar é direto
userRows.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-user]");
  if (!button) return;
  const activate = button.dataset.active === "true";
  if (!activate && !button.dataset.armed) {
    button.dataset.armed = "1";
    button.textContent = "Confirmar desativação";
    setTimeout(() => {
      if (button.isConnected) {
        delete button.dataset.armed;
        button.textContent = "Desativar";
      }
    }, 5000);
    return;
  }
  button.disabled = true;
  try {
    const user = await api(`/admin/users/${button.dataset.user}`, { method: "PATCH", body: { is_active: activate } });
    setStatus(usersStatus, `${user.username} ${activate ? "foi reativado" : "foi desativado"}.`);
    await loadUsers();
  } catch (error) {
    setStatus(usersStatus, error.message, true);
    button.disabled = false;
  }
});

/* ===== início ===== */

function showGate(message) {
  $("load-status").hidden = true;
  $("gate-message").textContent = message;
  $("gate").hidden = false;
}

async function init() {
  if (!getToken()) return showGate("Entre com uma conta de administrador para cadastrar endgames.");
  const user = await getCurrentUser();
  if (!user) {
    if (!getToken()) return showGate("Sua sessão expirou. Entre novamente.");
    setStatus($("load-status"), `Não foi possível falar com a API em ${API_URL}. Verifique se ela está rodando.`, true);
    return;
  }
  if (!user.is_admin) {
    $("load-status").hidden = true;
    $("gate-message").textContent =
      "Esta página é só para administradores. Para tornar uma conta admin, rode no backend: python -m scripts.make_admin SEU_USUARIO";
    $("gate").querySelector(".actions").hidden = true;
    $("gate").hidden = false;
    return;
  }

  try {
    const modes = await api("/endgames/modes");
    const options = modes.map((m) => `<option value="${escapeHtml(m.mode)}">${escapeHtml(m.mode)}</option>`).join("");
    $("rot-mode").innerHTML = options;
    $("new-mode").innerHTML = options;
    currentAdminId = user.id;
    await Promise.all([reload(), loadUsers()]);
  } catch (error) {
    setStatus($("load-status"), error.message, true);
    return;
  }
  $("load-status").hidden = true;
  $("admin").hidden = false;
}

init();
