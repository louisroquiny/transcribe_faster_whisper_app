const form = document.querySelector("#upload-form");
const dropZone = document.querySelector("#drop-zone");
const fileInput = document.querySelector("#file-input");
const fileName = document.querySelector("#file-name");
const startButton = document.querySelector("#start-button");
const progressCard = document.querySelector("#progress-card");
const progressBar = document.querySelector("#progress-bar");
const percentLabel = document.querySelector("#percent-label");
const statusLabel = document.querySelector("#status-label");
const stepLabel = document.querySelector("#step-label");
const elapsedLabel = document.querySelector("#elapsed-label");
const etaLabel = document.querySelector("#eta-label");
const errorBox = document.querySelector("#error-box");
const downloads = document.querySelector("#downloads");

const labels = {
  txt: "Texte brut",
  timestamp_txt: "Texte timestampé",
  srt: "SRT",
  vtt: "VTT",
  json: "JSON",
};

["dragenter", "dragover"].forEach((eventName) => {
  dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropZone.classList.add("dragover");
  });
});

["dragleave", "drop"].forEach((eventName) => {
  dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropZone.classList.remove("dragover");
  });
});

dropZone.addEventListener("drop", (event) => {
  const file = event.dataTransfer.files[0];
  if (!file) return;
  fileInput.files = event.dataTransfer.files;
  fileName.textContent = file.name;
});

fileInput.addEventListener("change", () => {
  fileName.textContent = fileInput.files[0]?.name || "";
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!fileInput.files[0]) return;

  startButton.disabled = true;
  progressCard.classList.remove("hidden");
  downloads.classList.add("hidden");
  errorBox.classList.add("hidden");

  const data = new FormData(form);
  const response = await fetch("/api/jobs", { method: "POST", body: data });
  const payload = await response.json();
  poll(payload.job_id);
});

async function poll(jobId) {
  const response = await fetch(`/api/jobs/${jobId}`);
  const job = await response.json();

  progressBar.style.width = `${job.progress || 0}%`;
  percentLabel.textContent = `${job.progress || 0}%`;
  statusLabel.textContent = job.status;
  stepLabel.textContent = job.current_step || "-";
  elapsedLabel.textContent = job.elapsed || "0:00:00";
  etaLabel.textContent = job.eta || "?";

  if (job.status === "done") {
    startButton.disabled = false;
    renderDownloads(jobId, job.downloads);
    return;
  }

  if (job.status === "error") {
    startButton.disabled = false;
    errorBox.textContent = job.error || "Erreur inconnue";
    errorBox.classList.remove("hidden");
    return;
  }

  setTimeout(() => poll(jobId), 1500);
}

function renderDownloads(jobId, files) {
  downloads.innerHTML = "";
  Object.keys(files).forEach((kind) => {
    const link = document.createElement("a");
    link.href = `/api/jobs/${jobId}/download/${kind}`;
    link.className = "download-link";
    link.textContent = labels[kind] || kind;
    downloads.appendChild(link);
  });
  downloads.classList.remove("hidden");
}
