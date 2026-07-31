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
const analyzeButton = document.querySelector("#analyzeButton");
const analysisPanel = document.querySelector("#analysisPanel");
const analysisTitle = document.querySelector("#analysisTitle");
const analysisStatus = document.querySelector("#analysisStatus");
const sourceTab = document.querySelector("#sourceTab");
const factsTab = document.querySelector("#factsTab");
const scriptTab = document.querySelector("#scriptTab");
const storyboardTab = document.querySelector("#storyboardTab");
const finalTab = document.querySelector("#finalTab");

let currentJobId = "";
let voicePreviewId = "";

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function jsonList(value) {
  try { return JSON.parse(value || "[]"); } catch (_) { return []; }
}

function showAnalysis(bundle) {
  const article = bundle.article || {};
  const project = bundle.project || {};
  analysisTitle.textContent = article.title || project.title || "Dự án bài báo";
  analysisStatus.textContent = project.status === "script_ready" ? "Đã kiểm chứng" : project.status;
  const warnings = bundle.warnings || jsonList(article.warnings_json);
  sourceTab.innerHTML = `
    <dl class="source-grid">
      <dt>Nhà xuất bản</dt><dd>${escapeHtml(article.publisher || "Không rõ")}</dd>
      <dt>Ngày đăng</dt><dd>${escapeHtml(article.published_at || "Không rõ")}</dd>
      <dt>URL</dt><dd><a href="${escapeHtml(article.canonical_url || project.source_url)}" target="_blank" rel="noreferrer">${escapeHtml(article.canonical_url || project.source_url)}</a></dd>
    </dl>
    ${warnings.length ? `<div class="analysis-warning">${warnings.map(escapeHtml).join("<br>")}</div>` : ""}
    <div class="article-body">${escapeHtml(article.body || "").replaceAll("\n", "<br>")}</div>`;
  factsTab.innerHTML = `
    <div class="analysis-table-wrap"><table class="analysis-table">
      <thead><tr><th>Claim</th><th>Trích nguồn</th><th>Độ tin cậy</th><th>Trạng thái</th></tr></thead>
      <tbody>${(bundle.facts || []).map(fact => `<tr>
        <td>${escapeHtml(fact.claim)}</td>
        <td><a href="${escapeHtml(fact.source_url)}" target="_blank" rel="noreferrer">${escapeHtml(fact.source_quote)}</a></td>
        <td>${Math.round(Number(fact.confidence) * 100)}%</td>
        <td>${escapeHtml(fact.verification_status)}</td>
      </tr>`).join("")}</tbody>
    </table></div>`;
  scriptTab.innerHTML = (bundle.script || []).map((sentence, index) => `
    <article class="script-sentence">
      <strong>${index + 1}. ${escapeHtml(sentence.display_text)}</strong>
      <p>${escapeHtml(sentence.speech_text)}</p>
      <small>Facts: ${jsonList(sentence.fact_ids_json).map(escapeHtml).join(", ")} · Audit: ${escapeHtml(sentence.audit_status)}</small>
    </article>`).join("");
  const mediaByScene = new Map();
  for (const item of (bundle.media || [])) {
    if (!mediaByScene.has(item.scene_id) || item.selected) mediaByScene.set(item.scene_id, item);
  }
  const sceneCards = (bundle.scenes || []).map((scene, index) => {
    const queries = jsonList(scene.search_queries_json);
    const media = mediaByScene.get(scene.id);
    const mediaUrl = media ? (media.local_path ? `/project-media/${media.id}` : media.original_url) : "";
    const mediaPreview = !mediaUrl ? '<div class="media-placeholder">Chưa có media</div>'
      : media.media_type === "video"
        ? `<video class="scene-media" src="${escapeHtml(mediaUrl)}" controls></video>`
        : `<img class="scene-media" src="${escapeHtml(mediaUrl)}" alt="${escapeHtml(media.title)}" />`;
    return `<article class="storyboard-card">
      <div class="storyboard-number">${index + 1}</div>
      <div>
        <div class="storyboard-meta">${Number(scene.duration).toFixed(1)} giây · ${escapeHtml(scene.status)}</div>
        <h3>${escapeHtml(scene.overlay_label)} — ${escapeHtml(scene.overlay_headline)}</h3>
        ${mediaPreview}
        <p class="media-source">Điểm: ${media ? Number(media.final_score).toFixed(0) : "—"} · Nguồn: ${escapeHtml(media?.source_domain || "—")} · License: ${escapeHtml(media?.license_name || "—")}</p>
        <p>${escapeHtml(scene.voice_text)}</p>
        <div class="scene-actions">
          <button class="secondary media-search-button" data-project="${escapeHtml(project.id)}" data-scene="${escapeHtml(scene.id)}" type="button">Tìm lại</button>
          <label class="secondary upload-label">Tải ảnh/video lên<input class="media-upload-input" data-project="${escapeHtml(project.id)}" data-scene="${escapeHtml(scene.id)}" type="file" accept="image/jpeg,image/png,image/webp,video/mp4,video/webm,video/quicktime" hidden /></label>
        </div>
        <details><summary>Lời đọc và truy vấn hình ảnh</summary>
          <p><strong>Speech:</strong> ${escapeHtml(scene.speech_text)}</p>
          <p><strong>Subtitle:</strong> ${escapeHtml(scene.subtitle_text)}</p>
          <p><strong>Tìm:</strong> ${queries.map(escapeHtml).join(" · ")}</p>
          <small>Fact IDs: ${jsonList(scene.fact_ids_json).map(escapeHtml).join(", ")}</small>
        </details>
      </div>
    </article>`;
  }).join("");
  storyboardTab.innerHTML = `
    <div class="voice-project-action">
      <button class="primary" id="generateProjectVoice" type="button">Tạo voice OmniVoice cho toàn storyboard</button>
      <span id="projectVoiceStatus">Một giọng và một seed sẽ được giữ cho mọi cảnh.</span>
    </div>
    <form class="pronunciation-editor" id="pronunciationEditor">
      <strong>Lưu cách phát âm cho lần sau</strong>
      <input name="display_text" placeholder="Tên hiển thị, ví dụ: Szoboszlai" required />
      <input name="speech_text" placeholder="Cách đọc cho voice" required />
      <button class="secondary" type="submit">Lưu cách đọc</button>
      <small id="pronunciationMessage"></small>
    </form>${sceneCards}`;
  document.querySelector("#generateProjectVoice").addEventListener("click", async event => {
    const status = document.querySelector("#projectVoiceStatus");
    event.currentTarget.disabled = true;
    status.textContent = "Đang khởi động OmniVoice…";
    try {
      const response = await fetch(`/api/projects/${project.id}/voice`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voice_id: voiceChoice.value })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Không tạo được voice job");
      while (true) {
        await new Promise(resolve => setTimeout(resolve, 2000));
        const job = await fetch(`/api/voice-jobs/${data.voice_job_id}`).then(value => value.json());
        status.textContent = `${job.stage} — ${job.progress || 0}%`;
        if (job.status === "done") {
          status.textContent = `Hoàn tất ${job.result.scene_count} cảnh, ${job.result.duration.toFixed(1)} giây.`;
          const refreshed = await fetch(`/api/projects/${project.id}`).then(value => value.json());
          showAnalysis(refreshed);
          break;
        }
        if (job.status === "error") throw new Error(job.error || job.stage);
      }
    } catch (error) {
      status.textContent = error.message;
      event.currentTarget.disabled = false;
    }
  });
  const selectedMedia = (bundle.media || []).filter(item => item.selected);
  const checks = [
    ["Mọi câu fact đã audit", (bundle.script || []).every(item => item.audit_status === "verified")],
    ["Mọi cảnh có media đã duyệt", selectedMedia.length === (bundle.scenes || []).length],
    ["Không lặp media quá mức", new Set(selectedMedia.map(item => item.local_path || item.original_url)).size >= Math.ceil(selectedMedia.length / 2)],
    ["Voice đã tạo đủ", (bundle.voice_segments || []).length === (bundle.scenes || []).length],
    ["Subtitle đã tạo", (bundle.subtitles || []).length > 0]
  ];
  const canRender = checks.every(item => item[1]);
  finalTab.innerHTML = `
    <div class="final-check-list">${checks.map(item => `<div class="${item[1] ? "check-ok" : "check-error"}">${item[1] ? "✓" : "×"} ${escapeHtml(item[0])}</div>`).join("")}</div>
    <button class="primary" id="renderProjectButton" type="button" ${canRender ? "" : "disabled"}>Render MP4 bằng GPU</button>
    <p id="renderProjectStatus">${canRender ? "Sẵn sàng render 1080×1920." : "Cần xử lý các mục lỗi trước khi render."}</p>
    <a id="projectDownloadLink" class="download" hidden>Tải video MP4</a>`;
  document.querySelector("#renderProjectButton").addEventListener("click", async event => {
    event.currentTarget.disabled = true;
    const status = document.querySelector("#renderProjectStatus");
    status.textContent = "Đang chuẩn bị FFmpeg…";
    try {
      const response = await fetch(`/api/projects/${project.id}/render`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Không tạo được render job");
      while (true) {
        await new Promise(resolve => setTimeout(resolve, 2000));
        const job = await fetch(`/api/render-jobs/${data.render_job_id}`).then(value => value.json());
        status.textContent = `Đang render — ${Math.round(job.progress || 0)}%`;
        if (job.status === "done") {
          status.textContent = "Render hoàn tất, video đã qua ffprobe.";
          const link = document.querySelector("#projectDownloadLink");
          link.href = job.download_url;
          link.hidden = false;
          break;
        }
        if (job.status === "error") throw new Error(job.error_message || "Render thất bại");
      }
    } catch (error) {
      status.textContent = error.message;
      event.currentTarget.disabled = false;
    }
  });
  document.querySelector("#pronunciationEditor").addEventListener("submit", async event => {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const response = await fetch("/api/pronunciations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        language: languageInput.value,
        display_text: values.get("display_text"),
        speech_text: values.get("speech_text")
      })
    });
    const data = await response.json();
    document.querySelector("#pronunciationMessage").textContent =
      response.ok ? "Đã lưu. Các lần tạo speech tiếp theo sẽ dùng cách đọc này." : data.error;
  });
  storyboardTab.querySelectorAll(".media-search-button").forEach(item => {
    item.addEventListener("click", async () => {
      item.disabled = true;
      item.textContent = "Đang tìm…";
      const response = await fetch(`/api/projects/${item.dataset.project}/scenes/${item.dataset.scene}/media/search`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) {
        item.textContent = data.error || "Tìm lỗi";
        item.disabled = false;
        return;
      }
      const refreshed = await fetch(`/api/projects/${item.dataset.project}`).then(value => value.json());
      showAnalysis(refreshed);
    });
  });
  storyboardTab.querySelectorAll(".media-upload-input").forEach(input => {
    input.addEventListener("change", async () => {
      if (!input.files.length) return;
      const body = new FormData();
      body.append("file", input.files[0]);
      const response = await fetch(`/api/projects/${input.dataset.project}/scenes/${input.dataset.scene}/media/upload`, { method: "POST", body });
      const data = await response.json();
      if (!response.ok) {
        window.alert(data.error || "Upload lỗi");
        return;
      }
      const refreshed = await fetch(`/api/projects/${input.dataset.project}`).then(value => value.json());
      showAnalysis(refreshed);
    });
  });
}

document.querySelectorAll(".analysis-tab").forEach(tab => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".analysis-tab").forEach(item => item.classList.toggle("active", item === tab));
    sourceTab.hidden = tab.dataset.tab !== "source";
    factsTab.hidden = tab.dataset.tab !== "facts";
    scriptTab.hidden = tab.dataset.tab !== "script";
    storyboardTab.hidden = tab.dataset.tab !== "storyboard";
    finalTab.hidden = tab.dataset.tab !== "final";
  });
});

analyzeButton.addEventListener("click", async () => {
  const url = document.querySelector("#url").value.trim();
  if (!url) {
    document.querySelector("#url").reportValidity();
    return;
  }
  analysisPanel.hidden = false;
  analysisStatus.textContent = "Đang xử lý";
  sourceTab.innerHTML = "<p>Đang tải bài báo, trích facts và kiểm tra từng câu… Lần đầu Ollama có thể mất vài phút.</p>";
  factsTab.innerHTML = "";
  scriptTab.innerHTML = "";
  storyboardTab.innerHTML = "";
  finalTab.innerHTML = "";
  analyzeButton.disabled = true;
  try {
    const response = await fetch("/api/projects/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url,
        duration: document.querySelector("#duration").value,
        pace: document.querySelector("#pace").value,
        language: languageInput.value,
        mode: "auto_safe"
      })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Không phân tích được bài báo");
    showAnalysis(data);
  } catch (error) {
    analysisStatus.textContent = "Lỗi";
    sourceTab.innerHTML = `<div class="analysis-warning">${escapeHtml(error.message)}</div>`;
  } finally {
    analyzeButton.disabled = false;
  }
});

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
    let currentGroup = null;
    let groupElement = voiceChoice;
    for (const voice of data.voices) {
      const groupName = voice.engine === "omnivoice"
        ? "OmniVoice local"
        : voice.locale?.startsWith("en-")
          ? `English — ${voice.region || voice.locale}`
          : "Tiếng Việt — Neural";
      if (groupName !== currentGroup) {
        currentGroup = groupName;
        groupElement = document.createElement("optgroup");
        groupElement.label = groupName;
        voiceChoice.appendChild(groupElement);
      }
      const option = document.createElement("option");
      option.value = voice.id;
      const gender = voice.gender === "Female" ? "Nữ" : voice.gender === "Male" ? "Nam" : voice.gender;
      option.textContent = `${voice.name} — ${gender}${voice.region ? ` — ${voice.region}` : ""}`;
      groupElement.appendChild(option);
    }
    voicePreviewStatus.textContent = data.voices.length
      ? `${data.message || `Có ${data.voices.length} giọng tự nhiên.`} Chọn một giọng rồi bấm Nghe thử voice.`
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
