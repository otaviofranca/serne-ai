// Mensagens do Django aparecem como toast e somem sozinhas
// (o tempo vem do data-bs-delay de cada uma, ver base.html)
document.querySelectorAll(".toast").forEach((el) => {
  bootstrap.Toast.getOrCreateInstance(el).show();
});

// Mostrar/esconder senha (botao do olho no login e no cadastro)
document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const input = document.getElementById(btn.dataset.togglePassword);
    const mostrar = input.type === "password";
    input.type = mostrar ? "text" : "password";
    btn.querySelector("i").className = mostrar ? "bi bi-eye-slash" : "bi bi-eye";
    btn.setAttribute("aria-label", mostrar ? "Esconder senha" : "Mostrar senha");
  });
});

// Indicador de carregamento: forms com data-loading desabilitam o botão
// e mostram uma mensagem enquanto o servidor processa (ex.: resumo pelo LLM).
document.querySelectorAll("form[data-loading]").forEach((form) => {
  form.addEventListener("submit", () => {
    const btn = form.querySelector("button:not([type=button])");
    if (!btn) return;
    btn.disabled = true;
    btn.innerHTML =
      '<span class="spinner-border spinner-border-sm me-2"></span>' + form.dataset.loading;
  });
});

// Lista de documentos: "selecionar todos" + habilitar resumo integrado com 2+ selecionados
const selectAll = document.getElementById("select-all");
const multiBtn = document.getElementById("multi-btn");
const countLabel = document.getElementById("selected-count");

function enabledBoxes() {
  return [...document.querySelectorAll(".doc-checkbox:not(:disabled)")];
}

function updateSelection() {
  const n = enabledBoxes().filter((cb) => cb.checked).length;
  if (multiBtn) multiBtn.disabled = n < 2;
  if (countLabel) {
    countLabel.textContent =
      n < 2 ? "Selecione 2 ou mais documentos." : `${n} documentos selecionados.`;
  }
}

if (selectAll) {
  selectAll.addEventListener("change", () => {
    enabledBoxes().forEach((cb) => (cb.checked = selectAll.checked));
    updateSelection();
  });
}
document.querySelectorAll(".doc-checkbox").forEach((cb) => cb.addEventListener("change", updateSelection));
