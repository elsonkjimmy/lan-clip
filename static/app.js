const sendInput = document.getElementById("sendInput");
const sendBtn = document.getElementById("sendBtn");
const clearBtn = document.getElementById("clearBtn");
const refreshBtn = document.getElementById("refreshBtn");
const copyPcBtn = document.getElementById("copyPcBtn");
const pcClipboardEl = document.getElementById("pcClipboard");
const historyListEl = document.getElementById("historyList");
const statusEl = document.getElementById("status");
const toastEl = document.getElementById("toast");

let currentPcText = "";
let toastTimer = null;

function showToast(message) {
  toastEl.textContent = message;
  toastEl.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2200);
}

function setStatus(ok, label) {
  statusEl.textContent = label;
  statusEl.classList.remove("ok", "err");
  statusEl.classList.add(ok ? "ok" : "err");
}

async function copyToPhone(text) {
  if (!text) {
    showToast("Rien à copier.");
    return;
  }

  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    showToast("Copié sur le téléphone !");
    return;
  }

  // Fallback for plain HTTP on LAN where navigator.clipboard is unavailable.
  const helper = document.createElement("textarea");
  helper.value = text;
  helper.setAttribute("readonly", "");
  helper.style.position = "fixed";
  helper.style.top = "-9999px";
  document.body.appendChild(helper);
  helper.select();
  helper.setSelectionRange(0, text.length);
  const ok = document.execCommand("copy");
  document.body.removeChild(helper);
  showToast(ok ? "Copié sur le téléphone !" : "Copie manuelle requise.");
}

function renderHistory(items) {
  historyListEl.innerHTML = "";
  if (!items || items.length === 0) {
    const empty = document.createElement("li");
    empty.className = "empty";
    empty.textContent = "Aucun élément pour le moment.";
    historyListEl.appendChild(empty);
    return;
  }

  for (const item of items) {
    const li = document.createElement("li");
    const span = document.createElement("span");
    span.className = "item-text";
    span.textContent = item;

    const btn = document.createElement("button");
    btn.className = "btn small secondary";
    btn.type = "button";
    btn.textContent = "Copier";
    btn.addEventListener("click", () => copyToPhone(item));

    li.appendChild(span);
    li.appendChild(btn);
    historyListEl.appendChild(li);
  }
}

async function refreshClipboard() {
  try {
    const res = await fetch("/api/clipboard");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    currentPcText = data.text || "";
    pcClipboardEl.textContent = currentPcText || "(vide)";
    renderHistory(data.history || []);
    setStatus(true, "Connecté");
  } catch {
    setStatus(false, "Hors ligne");
  }
}

async function sendToPc() {
  const text = sendInput.value;
  if (!text.trim()) {
    showToast("Entrez d'abord du texte.");
    return;
  }

  try {
    const res = await fetch("/api/clipboard", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    currentPcText = data.text || text;
    pcClipboardEl.textContent = currentPcText;
    renderHistory(data.history || []);
    setStatus(true, "Connecté");
    showToast("Envoyé au presse-papiers du PC !");
  } catch {
    setStatus(false, "Erreur");
    showToast("Impossible d'envoyer au PC.");
  }
}

sendBtn.addEventListener("click", sendToPc);
clearBtn.addEventListener("click", () => {
  sendInput.value = "";
  sendInput.focus();
});
refreshBtn.addEventListener("click", refreshClipboard);
copyPcBtn.addEventListener("click", () => copyToPhone(currentPcText));

refreshClipboard();
setInterval(() => {
  if (!document.hidden) {
    refreshClipboard();
  }
}, 3000);

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
