const form = document.getElementById("register-form");
const errorBox = document.getElementById("form-error");
const submitButton = document.getElementById("submit");

const destination = safeNext() || "index.html";
if (getToken()) location.replace(destination); // já está logado

// leva o destino junto ao alternar entre "Entrar" e "Criar conta"
if (safeNext()) document.querySelector(".form-alt a").href += `?next=${safeNext()}`;

function showError(message) {
  errorBox.textContent = message;
  errorBox.hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  errorBox.hidden = true;

  const username = form.username.value.trim();
  const email = form.email.value.trim();
  const password = form.password.value;

  if (password !== form.confirm.value) {
    return showError("As senhas não são iguais.");
  }

  submitButton.disabled = true;
  try {
    const response = await fetch(`${API_URL}/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, email, password }),
    });

    // 409: nome ou e-mail já usados; 429: muitas contas criadas deste IP. A API explica nos dois casos.
    if (response.status === 409 || response.status === 429) return showError((await response.json()).detail);
    if (response.status === 422) {
      return showError("Confira os campos: nome de usuário com letras, números e _, e-mail válido, senha com 8 ou mais caracteres.");
    }
    if (!response.ok) throw new Error(`Erro ${response.status}`);

    // conta criada: já entra com ela
    const result = await login(username, password);
    location.href = result.ok ? destination : "login.html";
  } catch (error) {
    console.error(error);
    showError(`Não foi possível conectar à API em ${API_URL}. Verifique se ela está rodando.`);
  } finally {
    submitButton.disabled = false;
  }
});
