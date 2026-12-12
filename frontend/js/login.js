const form = document.getElementById("login-form");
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
  submitButton.disabled = true;

  try {
    const result = await login(form.username.value.trim(), form.password.value);
    if (!result.ok) return showError(result.message);
    location.href = destination;
  } catch (error) {
    console.error(error);
    showError(`Não foi possível conectar à API em ${API_URL}. Verifique se ela está rodando.`);
  } finally {
    submitButton.disabled = false;
  }
});
