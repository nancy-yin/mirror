let userId = localStorage.getItem("mirror-user-id");
if (!userId) { userId = crypto.randomUUID(); localStorage.setItem("mirror-user-id", userId); }
let conversationId = crypto.randomUUID();
let currentIntent = "heard";
let companionName = "Mirror";
let ageGroup = "unknown";
let pendingAttachments = [];
let mediaRecorder = null;
let recordingStream = null;
let speechRecognition = null;
let speechTranscript = "";
let latestOrganizableMessage = "";

const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (character) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#039;"}[character]));
const attachmentHtml = (attachment) => attachment.kind === "image"
  ? '<img class="image-attachment" src="' + escapeHtml(attachment.url) + '" alt="用户分享的图片">'
  : '<audio class="audio-attachment" controls preload="metadata" src="' + escapeHtml(attachment.url) + '"></audio>';

function scrollChatToLatest() { const chat = $("#chat"); chat.scrollTop = chat.scrollHeight; }
function setCompanion(profile) {
  companionName = profile.companion_name;
  ageGroup = profile.age_group || "unknown";
  $("#companion-title").textContent = companionName;
  $("#profile-button").textContent = companionName.slice(0, 1);
  $("#rename-input").value = companionName;
  document.title = companionName + " · Mirror";
}
async function loadProfile() {
  const response = await fetch("/api/profile?user_id=" + encodeURIComponent(userId));
  const data = await response.json();
  if (data.profile) { setCompanion(data.profile); $("#welcome").classList.add("hidden"); $("#app").classList.remove("hidden"); }
}
async function saveName(name, nextAgeGroup = ageGroup) {
  const response = await fetch("/api/profile", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({user_id:userId, companion_name:name, age_group:nextAgeGroup})});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "暂时无法保存名字。");
  setCompanion(data.profile);
  return data.profile;
}
function messageHtml(text, attachments) {
  const media = (attachments || []).map(attachmentHtml).join("");
  return media + (text ? '<p class="reply">' + escapeHtml(text) + '</p>' : "");
}
function appendUserMessage(message, attachments = []) {
  $("#messages").querySelector(".welcome-message")?.remove();
  const bubble = document.createElement("article"); bubble.className = "message user";
  bubble.innerHTML = '<span class="message-avatar user-avatar" aria-label="我">我</span><div class="message-bubble">' + messageHtml(message, attachments) + '</div>';
  $("#messages").append(bubble); scrollChatToLatest();
}
function appendSystemMessage(message) {
  const note = document.createElement("p"); note.className = "chat-note"; note.textContent = message;
  $("#messages").append(note); scrollChatToLatest();
}
function appendMirrorMessage(data) {
  const candidate = data.candidate_connection ? '<div class="candidate"><strong>暂时观察</strong><p>' + escapeHtml(data.candidate_connection.statement) + '</p></div>' : "";
  const reflection = data.reflection_card ? '<div class="candidate reflection-card"><strong>这一段的暂时整理</strong><p>' + escapeHtml(data.reflection_card.text) + '</p></div>' : "";
  const confirmation = data.confirmation?.stage === "reflection" ? '<div class="reflection-actions"><p>' + escapeHtml(data.confirmation.prompt) + '</p><button data-reflection="confirmed">贴近</button><button class="quiet" data-reflection="rejected">先不留</button></div>' : "";
  const nextStep = data.continuation_prompt ? '<div class="next-step"><p>' + escapeHtml(data.continuation_prompt) + '</p><button class="quiet" data-continue type="button">继续说</button></div>' : "";
  const saveControl = data.can_save && data.event_id ? '<div class="next-step"><button class="quiet" data-save type="button">保存这段</button></div>' : "";
  const bubble = document.createElement("article"); bubble.className = "message mirror";
  bubble.innerHTML = '<span class="message-avatar mirror-avatar" aria-label="' + escapeHtml(companionName) + '">' + escapeHtml(companionName.slice(0, 1)) + '</span><div class="message-bubble">' + messageHtml(data.reply || "", []) + candidate + reflection + confirmation + nextStep + saveControl + '</div>';
  $("#messages").append(bubble);
  bubble.querySelector("[data-continue]")?.addEventListener("click", () => { $("#message").placeholder = data.continuation_prompt; $("#message").focus(); });
  bubble.querySelector("[data-save]")?.addEventListener("click", () => saveReflection(data.event_id, bubble));
  bubble.querySelectorAll("[data-reflection]").forEach((button) => button.addEventListener("click", () => sendReflectionFeedback(data.confirmation, button.dataset.reflection, bubble)));
  if (data.saved) loadRecords(); scrollChatToLatest();
}
function supportedUpload(file) {
  return ["image/jpeg", "image/png", "image/webp", "image/gif", "audio/webm", "audio/ogg", "audio/wav", "audio/mp4"].includes(file.type.split(";")[0]);
}
function addAttachment(file, kind) {
  const error = $("#error"); error.textContent = "";
  if (!file || !supportedUpload(file)) { error.textContent = "图片支持 JPG、PNG、WEBP、GIF；语音支持常见浏览器录音格式。"; return; }
  if (file.size > 5 * 1024 * 1024) { error.textContent = "单个附件请控制在 5MB 以内。"; return; }
  if (pendingAttachments.length >= 2) { error.textContent = "一次最多发送两份附件。"; return; }
  pendingAttachments.push({file, kind, url: URL.createObjectURL(file), name: file.name || (kind === "image" ? "图片" : "语音")});
  renderAttachmentTray();
}
function removeAttachment(index) {
  const [removed] = pendingAttachments.splice(index, 1);
  if (removed) URL.revokeObjectURL(removed.url);
  renderAttachmentTray();
}
function clearPendingAttachments(revoke = true) { if (revoke) pendingAttachments.forEach((attachment) => URL.revokeObjectURL(attachment.url)); pendingAttachments = []; renderAttachmentTray(); }
function renderAttachmentTray() {
  const tray = $("#attachment-tray");
  tray.classList.toggle("hidden", pendingAttachments.length === 0);
  tray.innerHTML = pendingAttachments.map((attachment, index) => '<div class="attachment-preview">' + attachmentHtml(attachment) + '<button type="button" aria-label="移除附件" data-remove="' + index + '">×</button></div>').join("");
  tray.querySelectorAll("[data-remove]").forEach((button) => button.addEventListener("click", () => removeAttachment(Number(button.dataset.remove))));
}
function setVoiceStatus(message = "") { const status = $("#voice-status"); status.textContent = message; status.classList.toggle("hidden", !message); }
function stopRecording() {
  if (mediaRecorder && mediaRecorder.state !== "inactive") mediaRecorder.stop();
  recordingStream?.getTracks().forEach((track) => track.stop()); recordingStream = null;
  speechRecognition?.stop(); speechRecognition = null;
  $("#voice-button").classList.remove("recording"); $("#voice-button").setAttribute("aria-label", "录制语音");
}
async function toggleRecording() {
  if (mediaRecorder?.state === "recording") { stopRecording(); return; }
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { $("#error").textContent = "当前浏览器不支持录音，可以用文字或图片继续说。"; return; }
  try {
    recordingStream = await navigator.mediaDevices.getUserMedia({audio:true});
    const chunks = []; mediaRecorder = new MediaRecorder(recordingStream);
    mediaRecorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
    mediaRecorder.onstop = () => { if (chunks.length) addAttachment(new File([new Blob(chunks, {type:mediaRecorder.mimeType || "audio/webm"})], "语音.webm", {type:mediaRecorder.mimeType || "audio/webm"}), "audio"); setVoiceStatus(speechTranscript ? "已转写到输入框，可修改后一起发送。" : "语音已加入本条消息。"); };
    mediaRecorder.start(); speechTranscript = ""; $("#voice-button").classList.add("recording"); $("#voice-button").setAttribute("aria-label", "结束录音"); setVoiceStatus("正在录音，再点一次结束。");
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (Recognition) {
      speechRecognition = new Recognition(); speechRecognition.lang = "zh-CN"; speechRecognition.interimResults = true;
      speechRecognition.onresult = (event) => { speechTranscript = Array.from(event.results).map((item) => item[0].transcript).join(""); $("#message").value = speechTranscript; };
      speechRecognition.start();
    }
  } catch (_) { $("#error").textContent = "没有获得麦克风权限，所以没有开始录音。"; stopRecording(); }
}
async function reflect() {
  const message = $("#message").value.trim(); const error = $("#error"); error.textContent = "";
  if (!message && !pendingAttachments.length) { error.textContent = "想说什么都可以。"; return; }
  const button = $("#reflect"); if (button.disabled) return; button.disabled = true;
  const localAttachments = pendingAttachments.slice();
  try {
    appendUserMessage(message, localAttachments); $("#message").value = ""; clearPendingAttachments(false); setVoiceStatus("");
    if (localAttachments.length) appendSystemMessage("图片和语音只留在本次屏幕，不上传、不保存，也不会自动分析。");
    if (!message) { appendMirrorMessage({reply:"我收到了。你愿意的话，也可以用一句话告诉我，它和你现在的心情有什么关系。"}); return; }
    const response = await fetch("/api/reflect", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({message,intent:currentIntent,user_id:userId,conversation_id:conversationId})});
    const data = await response.json(); if (!response.ok) throw new Error(data.error || "暂时无法回应。"); latestOrganizableMessage = message; $("#organize-button").classList.toggle("hidden", !message); appendMirrorMessage(data);
  } catch (caught) { error.textContent = caught.message; } finally { button.disabled = false; }
}
async function organizeLatest() {
  if (!latestOrganizableMessage) return;
  const button = $("#organize-button"); button.disabled = true;
  try {
    const response = await fetch("/api/organize", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({user_id:userId,conversation_id:conversationId,message:latestOrganizableMessage})});
    const data = await response.json(); if (!response.ok) throw new Error(data.error || "这段暂时无法整理。"); appendMirrorMessage(data); button.classList.add("hidden");
  } catch (caught) { $("#error").textContent = caught.message; } finally { button.disabled = false; }
}
async function sendReflectionFeedback(confirmation, feedback, bubble) {
  if (!confirmation) return;
  bubble.querySelectorAll("button").forEach((button) => button.disabled = true);
  try {
    const response = await fetch("/api/feedback", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({event_id:confirmation.event_id,user_id:userId,conversation_id:conversationId,stage:"reflection",feedback})});
    const data = await response.json(); if (!response.ok) throw new Error(data.error || "这段整理没有成功。"); appendMirrorMessage(data);
  } catch (caught) { $("#error").textContent = caught.message; bubble.querySelectorAll("button").forEach((button) => button.disabled = false); }
}
async function saveReflection(eventId, bubble) {
  const button = bubble.querySelector("[data-save]"); if (button) button.disabled = true;
  try { const response = await fetch("/api/save", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({event_id:eventId,user_id:userId,conversation_id:conversationId})}); const data = await response.json(); if (!response.ok) throw new Error(data.error || "暂时无法保存。"); appendMirrorMessage(data); } catch (caught) { $("#error").textContent = caught.message; if (button) button.disabled = false; }
}
function showSheet(id) { $(id).classList.remove("hidden"); }
function hideSheet(id) { $(id).classList.add("hidden"); }
async function loadRecords() { const data = await (await fetch("/api/records?user_id=" + encodeURIComponent(userId))).json(); const holder=$("#records"); holder.innerHTML = data.records.length ? data.records.map((record)=>'<article class="record"><time>'+escapeHtml(record.created_at)+'</time><p>'+escapeHtml(record.source_text)+'</p><div class="record-actions"><button class="quiet" data-delete="'+record.id+'">删除</button></div></article>').join("") : '<p class="empty">还没有保存的反思。</p>'; holder.querySelectorAll("[data-delete]").forEach((button)=>button.addEventListener("click",()=>deleteRecord(button.dataset.delete))); }
async function reviewRecords() { appendMirrorMessage(await (await fetch("/api/review?user_id="+encodeURIComponent(userId))).json()); }
async function deleteRecord(id) { await fetch("/api/records/"+id+"?user_id="+encodeURIComponent(userId),{method:"DELETE"}); loadRecords(); }
$("#profile-form").addEventListener("submit", async (event) => { event.preventDefault(); try { await saveName($("#companion-name").value, $("#age-group").value); $("#welcome").classList.add("hidden"); $("#app").classList.remove("hidden"); $("#message").focus(); } catch (caught) { $("#welcome-error").textContent = caught.message; } });
$("#rename-form").addEventListener("submit", async (event) => { event.preventDefault(); try { await saveName($("#rename-input").value, ageGroup); hideSheet("#profile-sheet"); } catch (caught) { $("#error").textContent = caught.message; } });
$("#profile-button").addEventListener("click",()=>showSheet("#profile-sheet"));
$("#memory-button").addEventListener("click",()=>showSheet("#memory-sheet"));
$("#organize-button").addEventListener("click",organizeLatest);
$("#clear-local").addEventListener("click", async () => { await fetch("/api/local-data?user_id=" + encodeURIComponent(userId), {method:"DELETE"}); localStorage.removeItem("mirror-user-id"); location.reload(); });
$("#mode-button").addEventListener("click",()=>showSheet("#mode-sheet"));
$("#mode-sheet").querySelectorAll("[data-intent]").forEach((button)=>button.addEventListener("click",()=>{ currentIntent=button.dataset.intent; $("#mode-button").textContent=button.dataset.label; hideSheet("#mode-sheet"); $("#message").focus(); }));
$("#image-button").addEventListener("click", () => $("#image-input").click());
$("#image-input").addEventListener("change", (event) => { Array.from(event.target.files || []).forEach((file) => addAttachment(file, "image")); event.target.value = ""; });
const enterSetting = $("#enter-to-send");
const savedEnterPreference = localStorage.getItem("mirror-enter-to-send");
enterSetting.checked = savedEnterPreference === null ? !window.matchMedia("(pointer: coarse)").matches : savedEnterPreference === "true";
enterSetting.addEventListener("change", () => localStorage.setItem("mirror-enter-to-send", String(enterSetting.checked)));
$("#message").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing || !enterSetting.checked || window.matchMedia("(pointer: coarse)").matches) return;
  event.preventDefault();
  reflect();
});
$("#voice-button").addEventListener("click", toggleRecording);
$("#reflect").addEventListener("click",reflect);
$("#new-chat").addEventListener("click",()=>{ stopRecording(); clearPendingAttachments(); fetch("/api/conversations/"+encodeURIComponent(conversationId),{method:"DELETE"}); conversationId=crypto.randomUUID(); latestOrganizableMessage=""; $("#organize-button").classList.add("hidden"); $("#messages").innerHTML='<p class="day-marker"><span>新的此时</span></p><article class="welcome-message"><p>新的一段开始了。</p><p>想从哪里说起？</p></article>'; $("#message").value=""; $("#message").focus(); });
$("#refresh").addEventListener("click",loadRecords); $("#review").addEventListener("click",reviewRecords); loadProfile(); loadRecords();
