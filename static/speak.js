// Listening and speaking practice: play words and sentences, record your own voice and compare.
// Recordings stay in memory on this device and disappear when the page is closed.
(function () {
  const active = document.querySelector(".tab.on");
  if (active) active.parentElement.scrollLeft = active.offsetLeft - active.parentElement.clientWidth / 2 + active.clientWidth / 2;

  let current = null, stopCurrent = null;
  const halt = () => { if (stopCurrent) { const s = stopCurrent; stopCurrent = null; s(); } };

  // play one button's recording, or use the device voice if there is no recording; resolves true when it ends by itself
  function play(btn) {
    halt();
    return new Promise(resolve => {
      const box = btn.closest(".line") || btn;
      let over = false;
      const finish = ok => { if (over) return; over = true; box.classList.remove("playing"); resolve(ok); };
      box.classList.add("playing");
      const speak = () => {
        if (!("speechSynthesis" in window)) return finish(false);
        const u = new SpeechSynthesisUtterance(btn.dataset.text);
        u.lang = "en"; u.rate = 0.9; u.onend = () => finish(true); u.onerror = () => finish(false);
        speechSynthesis.speak(u);
        stopCurrent = () => { speechSynthesis.cancel(); finish(false); };
      };
      if (!btn.dataset.src) return speak();
      current = new Audio(btn.dataset.src);
      const a = current;
      stopCurrent = () => { a.pause(); finish(false); };
      a.onended = () => finish(true);
      a.play().catch(() => { if (!over) speak(); });
    });
  }
  document.querySelectorAll(".hear").forEach(b => b.addEventListener("click", () => play(b)));

  window.myschoolHalt = halt;     // used by class.js

  const talk = document.getElementById("playTalk");
  if (talk) {
    let running = false;
    const label = talk.textContent;
    talk.addEventListener("click", async () => {
      if (running) { running = false; halt(); return; }
      running = true; talk.textContent = "■ Stop";
      for (const b of document.querySelectorAll(".talk .hear")) {
        if (!running) break;
        const line = b.closest(".line"), role = document.getElementById("role").value;
        if (role && line.dataset.who === role) {      // the learner says this line
          line.classList.add("mine-now");
          const words = b.dataset.text.split(/\s+/).length;
          const ok = await new Promise(r => {
            const t = setTimeout(() => { stopCurrent = null; r(true); }, 1500 + words * 550);
            stopCurrent = () => { clearTimeout(t); r(false); };
          });
          line.classList.remove("mine-now");
          if (!ok) break;
        } else if (!(await play(b))) break;
        await new Promise(r => setTimeout(r, 350));
      }
      running = false; talk.textContent = label;
    });
  }

  // the main reading and the short clips should not talk over each other
  const read = document.getElementById("readAloud");
  if (read) read.addEventListener("click", halt);

  const rows = document.querySelectorAll(".sayrow");
  if (!rows.length) return;
  // browsers only allow the microphone on this computer (localhost) or on https pages
  if (!navigator.mediaDevices || !window.MediaRecorder) { document.getElementById("noMic").hidden = false; return; }
  let recorder = null;
  rows.forEach(row => {
    const rec = row.querySelector(".rec"), mine = row.querySelector(".mine");
    let url = null;
    rec.hidden = false;
    rec.addEventListener("click", async () => {
      if (recorder) { if (recorder.row === row) recorder.stop(); return; }
      halt();
      let stream;
      recorder = { row, stop() {} };           // hold the slot while the browser asks for permission
      try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
      catch (e) { recorder = null; const n = document.getElementById("noMic"); n.textContent = "The microphone is off. Allow it in your browser to record your voice."; n.hidden = false; return; }
      const mr = new MediaRecorder(stream), parts = [];
      const timer = setTimeout(() => mr.state === "recording" && mr.stop(), 20000);
      mr.ondataavailable = e => parts.push(e.data);
      mr.onstop = () => {
        clearTimeout(timer); stream.getTracks().forEach(t => t.stop()); recorder = null;
        rec.classList.remove("on"); rec.textContent = "● Record again";
        if (url) URL.revokeObjectURL(url);
        url = URL.createObjectURL(new Blob(parts, { type: mr.mimeType })); mine.hidden = false;
      };
      recorder = { row, stop: () => mr.state === "recording" && mr.stop() };
      mr.start(); rec.classList.add("on"); rec.textContent = "■ Stop";
    });
    mine.addEventListener("click", () => { halt(); const a = new Audio(url); stopCurrent = () => a.pause(); a.play(); });
  });
})();
