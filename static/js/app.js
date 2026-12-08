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

// Perfil: mostra a foto escolhida antes de salvar
const avatarInput = document.querySelector("[data-avatar-input]");
if (avatarInput) {
  avatarInput.addEventListener("change", () => {
    const arquivo = avatarInput.files[0];
    if (!arquivo || !arquivo.type.startsWith("image/")) return;
    const antigo = document.querySelector("[data-avatar-preview]");
    const img = document.createElement("img");
    img.className = "avatar-preview";
    img.alt = "Prévia da foto";
    img.dataset.avatarPreview = "";
    img.src = URL.createObjectURL(arquivo);
    antigo.replaceWith(img);
  });
}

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
const buttonLabel = document.getElementById("multi-btn-label");
const selectionToolbar = document.getElementById("selection-toolbar");
const selectionHelp = document.getElementById("selection-help");

function enabledBoxes() {
  return [...document.querySelectorAll(".doc-checkbox:not(:disabled)")];
}

function updateSelection() {
  const boxes = enabledBoxes();
  const n = boxes.filter((cb) => cb.checked).length;
  if (selectAll) {
    selectAll.checked = boxes.length > 0 && n === boxes.length;
    selectAll.indeterminate = n > 0 && n < boxes.length;
  }
  if (multiBtn) multiBtn.disabled = n < 2;
  if (selectionToolbar) selectionToolbar.hidden = n < 2;
  if (selectionHelp) {
    selectionHelp.hidden = n >= 2;
    selectionHelp.textContent = n === 1
      ? "Selecione mais 1 documento com texto para gerar um resumo integrado."
      : "Selecione 2 ou mais documentos com texto para gerar um resumo integrado.";
  }
  if (countLabel) countLabel.textContent = `${n} documentos selecionados.`;
  if (buttonLabel) buttonLabel.textContent = `Gerar resumo integrado de ${n} documentos`;
}

if (selectAll) {
  selectAll.addEventListener("change", () => {
    enabledBoxes().forEach((cb) => (cb.checked = selectAll.checked));
    updateSelection();
  });
}
document.querySelectorAll(".doc-checkbox").forEach((cb) => cb.addEventListener("change", updateSelection));
updateSelection();

const deleteDocumentModal = document.getElementById("deleteDocumentModal");
if (deleteDocumentModal) {
  deleteDocumentModal.addEventListener("show.bs.modal", (event) => {
    const trigger = event.relatedTarget;
    deleteDocumentModal.querySelector("#deleteDocumentForm").action = trigger.dataset.deleteUrl;
    deleteDocumentModal.querySelector("[data-delete-document-name]").textContent = trigger.dataset.documentName;
  });
}

document.querySelectorAll("[data-copy-summary]").forEach((button) => {
  button.addEventListener("click", async () => {
    const source = document.querySelector("[data-summary-markdown-source]");
    const status = document.querySelector("[data-copy-status]");

    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(source.value);
      } else {
        const temporaryInput = document.createElement("textarea");
        temporaryInput.value = source.value;
        temporaryInput.setAttribute("readonly", "");
        temporaryInput.setAttribute("aria-hidden", "true");
        temporaryInput.style.position = "fixed";
        temporaryInput.style.opacity = "0";
        document.body.appendChild(temporaryInput);
        temporaryInput.select();
        const copied = document.execCommand("copy");
        temporaryInput.remove();
        if (!copied) throw new Error("Clipboard copy failed");
      }
      status.textContent = "Resumo copiado.";
    } catch {
      status.textContent = "Não foi possível copiar o resumo.";
    }
  });
});
