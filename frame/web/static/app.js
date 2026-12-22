"use strict";

const csrf = () => document.querySelector('meta[name="csrf-token"]').content;

// Original / E-Ink toggle
document.querySelectorAll("[data-view]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-view]").forEach((b) =>
      b.setAttribute("aria-pressed", String(b === btn)));
    document.querySelectorAll("[data-pane]").forEach((pane) => {
      pane.hidden = pane.dataset.pane !== btn.dataset.view;
    });
  });
});

// Reload once processing has finished
if (document.querySelector("[data-poll]")) {
  const poll = async () => {
    try {
      const res = await fetch("/api/status", { headers: { Accept: "application/json" } });
      if (res.ok && (await res.json()).processing === 0) return location.reload();
    } catch (_) { /* frame briefly unreachable: try again */ }
    setTimeout(poll, 3000);
  };
  setTimeout(poll, 3000);
}

// Upload: one request per file, sequentially (the Pi has little RAM), with progress
const form = document.getElementById("upload");
if (form) {
  const input = form.querySelector("input[type=file]");
  const drop = form.querySelector(".drop");
  const queue = document.getElementById("queue");
  const maxBytes = Number(form.dataset.maxMb) * 1024 * 1024;

  const send = (file, bar, info) => new Promise((resolve) => {
    const xhr = new XMLHttpRequest();
    const data = new FormData();
    data.append("files", file, file.name);
    xhr.open("POST", "/upload");
    xhr.setRequestHeader("X-CSRF-Token", csrf());
    xhr.setRequestHeader("Accept", "application/json");
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) bar.value = e.loaded / e.total; };
    xhr.onload = () => {
      let ok = xhr.status === 200, msg = ok ? "Fertig" : "Fehler";
      if (xhr.status === 413) msg = "Zu groß";
      if (ok) {
        const r = JSON.parse(xhr.responseText)[0] || {};
        if (r.error) { ok = false; msg = r.error; }
        else if (r.duplicate) msg = "Schon vorhanden";
      }
      bar.value = 1;
      info.textContent = msg;
      resolve(ok);
    };
    xhr.onerror = () => { info.textContent = "Keine Verbindung"; resolve(false); };
    xhr.send(data);
  });

  const upload = async (files) => {
    const items = [...files].map((file) => {
      const li = document.createElement("li");
      li.innerHTML = '<div class="name"><span></span><span class="muted">Wartet</span></div><progress max="1" value="0"></progress>';
      li.querySelector(".name span").textContent = file.name;
      queue.append(li);
      return { file, bar: li.querySelector("progress"), info: li.querySelector(".muted") };
    });
    let allOk = true;
    for (const { file, bar, info } of items) {
      if (file.size > maxBytes) { info.textContent = "Zu groß"; allOk = false; continue; }
      info.textContent = "Lädt hoch …";
      allOk = (await send(file, bar, info)) && allOk;
    }
    if (allOk) location.href = "/";
  };

  input.addEventListener("change", () => upload(input.files));
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => {
    e.preventDefault(); drop.classList.add("over");
  }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, () => drop.classList.remove("over")));
  drop.addEventListener("drop", (e) => { e.preventDefault(); upload(e.dataTransfer.files); });
}
