document.querySelectorAll("[data-upload-form]").forEach((form) => {
  const fileInput = form.querySelector('input[type="file"]');
  const dropzone = form.querySelector("[data-upload-dropzone]");
  const fileInfo = form.querySelector("[data-upload-file-info]");
  const fileName = form.querySelector("[data-upload-file-name]");
  const fileSize = form.querySelector("[data-upload-file-size]");
  const errorBox = form.querySelector("#upload-error");
  const progress = form.querySelector("[data-upload-progress]");
  const progressBar = form.querySelector("[data-upload-progress-bar]");
  const status = form.querySelector("[data-upload-status]");
  const submitButton = form.querySelector("[data-upload-submit]");
  const changeFileButton = form.querySelector("[data-change-file]");
  const maxSize = Number(fileInput.dataset.maxSize) || 50 * 1024 * 1024;

  function clearError() {
    errorBox.replaceChildren();
    errorBox.hidden = true;
    fileInput.removeAttribute("aria-invalid");
  }

  function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = false;
    fileInput.setAttribute("aria-invalid", "true");
  }

  function formatFileSize(bytes) {
    if (bytes < 1024) return `${bytes} bytes`;
    const megabytes = bytes / (1024 * 1024);
    if (megabytes >= 1) return `${new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 }).format(megabytes)} MB`;
    return `${new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 }).format(bytes / 1024)} KB`;
  }

  function validateFile(file) {
    if (!file.name.toLowerCase().endsWith(".pdf")) return "Selecione um arquivo com extensão .pdf.";
    if (file.type && file.type !== "application/pdf") return "Selecione um arquivo PDF válido.";
    if (file.size > maxSize) return "O arquivo ultrapassa o limite de 50 MB.";
    if (file.size === 0) return "O arquivo está vazio.";
    return "";
  }

  function displaySelectedFile(file) {
    clearError();
    fileName.textContent = file.name;
    fileSize.textContent = `(${formatFileSize(file.size)})`;
    fileInfo.hidden = false;
  }

  function handleSelectedFile(file) {
    if (!file) {
      fileInfo.hidden = true;
      return;
    }

    const error = validateFile(file);
    if (error) {
      fileInput.value = "";
      fileInfo.hidden = true;
      showError(error);
      return;
    }

    displaySelectedFile(file);
  }

  fileInput.addEventListener("change", () => handleSelectedFile(fileInput.files[0]));

  changeFileButton.addEventListener("click", () => fileInput.click());

  ["dragenter", "dragover"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.add("is-dragover");
    });
  });

  ["dragleave", "drop"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.remove("is-dragover");
    });
  });

  dropzone.addEventListener("drop", (event) => {
    const file = event.dataTransfer.files[0];
    if (!file) return;

    const transfer = new DataTransfer();
    transfer.items.add(file);
    fileInput.files = transfer.files;
    handleSelectedFile(file);
  });

  form.addEventListener("submit", (event) => {
    const file = fileInput.files[0];
    const error = file ? validateFile(file) : "Selecione um arquivo PDF.";
    if (error) {
      event.preventDefault();
      showError(error);
      return;
    }

    event.preventDefault();
    clearError();
    progress.hidden = false;
    status.hidden = false;
    status.textContent = "Enviando arquivo...";
    progress.setAttribute("aria-valuenow", "0");
    progressBar.style.width = "0%";
    submitButton.disabled = true;

    const request = new XMLHttpRequest();
    request.open(form.method || "POST", form.action || window.location.href);
    request.upload.onprogress = (progressEvent) => {
      if (!progressEvent.lengthComputable) return;
      const percent = Math.round((progressEvent.loaded / progressEvent.total) * 100);
      progress.setAttribute("aria-valuenow", String(percent));
      progressBar.style.width = `${percent}%`;
      progressBar.textContent = `${percent}%`;
    };

    request.onload = () => {
      const responseUrl = request.responseURL || window.location.href;
      const uploadUrl = new URL(form.action || window.location.href, window.location.href);
      if (request.status >= 200 && request.status < 400 && new URL(responseUrl).pathname !== uploadUrl.pathname) {
        status.textContent = "Upload concluído. Abrindo o documento...";
        window.location.assign(responseUrl);
        return;
      }

      const responseDocument = new DOMParser().parseFromString(request.responseText, "text/html");
      const serverErrors = [...responseDocument.querySelectorAll("[data-upload-server-error]")]
        .map((errorElement) => errorElement.textContent.trim())
        .filter(Boolean);
      progress.hidden = true;
      status.hidden = true;
      submitButton.disabled = false;
      showError(serverErrors.join(" ") || "O servidor não aceitou o arquivo. Confira o PDF e tente novamente.");
    };

    request.onerror = () => {
      progress.hidden = true;
      status.hidden = true;
      submitButton.disabled = false;
      showError("Não foi possível enviar o arquivo. Verifique sua conexão e tente novamente.");
    };

    request.send(new FormData(form));
  });
});