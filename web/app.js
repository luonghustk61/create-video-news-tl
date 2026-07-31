const form = document.querySelector("#generateForm");
const button = document.querySelector("#submitButton");
const jobPanel = document.querySelector("#jobPanel");
const jobTitle = document.querySelector("#jobTitle");
const jobPercent = document.querySelector("#jobPercent");
const meterBar = document.querySelector("#meterBar");
const log = document.querySelector("#log");
const downloadLink = document.querySelector("#downloadLink");
const saveButton = document.querySelector("#saveButton");
const savePath = document.querySelector("#savePath");
const serverState = document.querySelector("#serverState");
const previewTitle = document.querySelector("#previewTitle");
const headlineInput = document.querySelector("#headline");
const languageInput = document.querySelector("#language");
const voiceLabel = document.querySelector("#voiceLabel");
const previewVoiceButton = document.querySelector("#previewVoiceButton");
const voicePreviewAudio = document.querySelector("#voicePreviewAudio");
const voicePreviewStatus = document.querySelector("#voicePreviewStatus");
const voiceChoice = document.querySelector("#voiceChoice");
const mockPhone = document.querySelector("#mockPhone");
const previewVideo = document.querySelector("#previewVideo");

let currentJobId = "";
let voicePreviewId = "";

function refreshPreviewText() {
  const value = headlineInput.value.trim();
  previewTitle.textContent = value ? value.toUpperCase().slice(0, 34) : "XEM TRƯỚC";
}

function refreshLanguageLabel() {
  voiceLabel.textContent = languageInput.value.startsWith("vi-") ? "Gen giọng tiếng Việt" : "Gen giọng English";
  voicePreviewId = "";
  voicePreviewAudio.hidden = true;
  voicePreviewAudio.removeAttribute("src");
  voicePreviewStatus.textContent = "Nghe thử để khóa đúng một giọng cho toàn bộ video.";
}

async function loadVoices() {
  voiceChoice.disabled = true;
  voiceChoice.innerHTML = '<option>Đang tải danh sách giọng...</option>';
  try {
    const response = await fetch(`/api/voices?locale=${encodeURIComponent(languageInput.value)}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Không tải được danh sách voice");
    voiceChoice.innerHTML = "";
    for (const voice of data.voices) {
      const option = document.createElement("option");
      option.value = voice.id;
      const gender = voice.gender === "Female" ? "Nữ" : voice.gender === "Male" ? "Nam" : voice.gender;
      option.textContent = `${voice.name} — ${gender}`;
      voiceChoice.appendChild(option);
    }
    voicePreviewStatus.textContent = data.voices.length
      ? `Có ${data.voices.length} giọng tự nhiên. Chọn một giọng rồi nghe thử.`
      : "Quốc gia này chưa có voice khả dụng.";
  } catch (error) {
    voiceChoice.innerHTML = "<option>Không tải được voice</option>";
    voicePreviewStatus.textContent = error.message;
  } finally {
    voiceChoice.disabled = false;
  }
}

function resetPreviewState() {
  currentJobId = "";
  previewVideo.hidden = true;
  previewVideo.removeAttribute("src");
  previewVideo.load();
  mockPhone.hidden = false;
  saveButton.hidden = true;
  downloadLink.hidden = true;
  savePath.hidden = true;
  savePath.textContent = "";
}

headlineInput.addEventListener("input", refreshPreviewText);
languageInput.addEventListener("change", () => { refreshLanguageLabel(); loadVoices(); });
voiceChoice.addEventListener("change", refreshLanguageLabel);
refreshLanguageLabel();
loadVoices();

previewVoiceButton.addEventListener("click", async () => {
  previewVoiceButton.disabled = true;
  previewVoiceButton.textContent = "Đang tạo voice...";
  voicePreviewStatus.textContent = "Lần đầu có thể lâu vì cần nạp model vào GPU.";
  try {
    const response = await fetch("/api/voice-preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ locale: languageInput.value, voice_id: voiceChoice.value })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Không tạo được voice nghe thử");
    voicePreviewId = data.voice_preview_id;
    voicePreviewAudio.src = `${data.audio_url}?t=${Date.now()}`;
    voicePreviewAudio.hidden = false;
    voicePreviewAudio.load();
    await voicePreviewAudio.play().catch(() => {});
    voicePreviewStatus.textContent = data.message;
    previewVoiceButton.textContent = "Tạo giọng khác";
  } catch (error) {
    voicePreviewStatus.textContent = error.message;
    previewVoiceButton.textContent = "Thử lại voice";
  } finally {
    previewVoiceButton.disabled = false;
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  button.disabled = true;
  serverState.textContent = "Rendering";
  resetPreviewState();
  jobPanel.hidden = false;
  log.textContent = "";
  meterBar.style.width = "0%";
  jobPercent.textContent = "0%";
  jobTitle.textContent = "Đang nhận job";

  const payload = {
    url: form.url.value.trim(),
    duration: form.duration.value,
    pace: form.pace.value,
    locale: form.language.value,
    language: form.language.value.startsWith("vi-") ? "vi" : "en",
    voice_id: voiceChoice.value,
    style: form.style.value,
    voice_preview_id: voicePreviewId,
    headline: form.headline.value.trim(),
    voice: form.voice.checked,
    websearch: form.websearch.checked
  };

  try {
    const response = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Không tạo được job");
    currentJobId = data.job_id;
    pollJob(data.job_id);
  } catch (error) {
    button.disabled = false;
    serverState.textContent = "Error";
    jobTitle.textContent = "Có lỗi";
    log.textContent = error.message;
  }
});

saveButton.addEventListener("click", async () => {
  if (!currentJobId) return;
  saveButton.disabled = true;
  saveButton.textContent = "Đang lưu...";
  try {
    const response = await fetch(`/api/jobs/${currentJobId}/save`, { method: "POST" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Không lưu được video");
    savePath.textContent = `Đã lưu tại: ${data.saved_path}`;
    savePath.hidden = false;
    downloadLink.href = data.download_url;
    downloadLink.hidden = false;
    saveButton.hidden = true;
  } catch (error) {
    savePath.textContent = error.message;
    savePath.hidden = false;
  } finally {
    saveButton.disabled = false;
    saveButton.textContent = "Save video";
  }
});

async function pollJob(jobId) {
  const timer = setInterval(async () => {
    try {
      const response = await fetch(`/api/jobs/${jobId}`);
      const job = await response.json();
      if (!response.ok) throw new Error(job.error || "Không đọc được trạng thái");

      const percent = Math.max(0, Math.min(100, Math.round(job.progress || 0)));
      meterBar.style.width = `${percent}%`;
      jobPercent.textContent = `${percent}%`;
      jobTitle.textContent = job.stage || "Đang xử lý";
      log.textContent = (job.messages || []).join("\n");
      log.scrollTop = log.scrollHeight;

      if (job.status === "preview") {
        clearInterval(timer);
        button.disabled = false;
        serverState.textContent = "Preview";
        mockPhone.hidden = true;
        previewVideo.hidden = false;
        previewVideo.src = `${job.preview_url}?t=${Date.now()}`;
        previewVideo.load();
        saveButton.hidden = false;
      }

      if (job.status === "saved") {
        clearInterval(timer);
        button.disabled = false;
        serverState.textContent = "Ready";
      }

      if (job.status === "error") {
        clearInterval(timer);
        button.disabled = false;
        serverState.textContent = "Error";
      }
    } catch (error) {
      clearInterval(timer);
      button.disabled = false;
      serverState.textContent = "Error";
      jobTitle.textContent = "Có lỗi";
      log.textContent += `\n${error.message}`;
    }
  }, 1200);
}
