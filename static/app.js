// Progress, answers and settings are kept in this browser (localStorage); no account needed.
(function () {
  const KEY = "myschool-learn-done";
  const done = () => JSON.parse(localStorage.getItem(KEY) || "{}");
  const save = (d) => localStorage.setItem(KEY, JSON.stringify(d));

  // ticks and progress on grade and home pages
  const d0 = done();
  document.querySelectorAll(".tick").forEach(t => { if (d0[t.dataset.lesson]) t.classList.add("on"); });
  document.querySelectorAll(".fill").forEach(f => {
    const ids = [...document.querySelectorAll(".tick")].map(t => t.dataset.lesson);
    const n = ids.filter(i => d0[i]).length, total = +f.dataset.total || 1;
    f.style.width = (100 * n / total) + "%";
  });
  document.querySelectorAll(".done-count").forEach(el => {
    el.textContent = Object.values(d0).filter(v => String(v.grade) === el.dataset.grade).length;
  });

  const art = document.querySelector("article.lesson");
  if (!art) return;
  const lid = art.dataset.lesson, grade = art.dataset.grade;

  // finished button
  const btn = document.getElementById("markDone");
  const paint = () => { const on = !!done()[lid]; btn.classList.toggle("done", on);
    btn.textContent = on ? "Finished ✓ (tap to undo)" : "I finished this lesson ✓"; };
  btn.addEventListener("click", () => { const d = done(); if (d[lid]) delete d[lid]; else d[lid] = { grade: +grade };
    save(d); paint(); });
  paint();

  // quizzes (reading and listening are marked separately)
  document.querySelectorAll(".quiz").forEach(box => box.querySelector(".check").addEventListener("click", () => {
    let right = 0;
    const qs = box.querySelectorAll(".q"), listening = box.classList.contains("listening");
    qs.forEach(q => {
      const ans = q.dataset.answer, pick = q.querySelector("input:checked"), fb = q.querySelector(".feedback");
      q.classList.remove("right", "wrong");
      q.querySelectorAll("label").forEach((l, i) => { l.classList.toggle("chosen", !!pick && pick.value == i); l.classList.toggle("correct", i == ans); });
      if (!pick) { fb.textContent = "Choose an answer."; return; }
      if (pick.value == ans) { right++; q.classList.add("right"); fb.textContent = "Correct!"; }
      else { q.classList.add("wrong"); fb.textContent = "Not quite. The right answer is outlined in green. " + (listening ? "Listen again." : "Read the text again."); }
    });
    box.querySelector(".score").textContent = `You got ${right} out of ${qs.length}.` + (right === qs.length ? " Excellent work!" : "");
  }));

  // saved writing
  const ta = document.getElementById("mywork");
  if (ta) { const k = "myschool-learn-work-" + lid; ta.value = localStorage.getItem(k) || "";
    ta.addEventListener("input", () => localStorage.setItem(k, ta.value)); }

  // text size
  let fs = parseFloat(localStorage.getItem("myschool-learn-fs") || "0");
  const passage = document.getElementById("passage");
  const applyFs = () => { passage.style.fontSize = fs ? fs + "rem" : ""; };
  applyFs();
  const base = () => parseFloat(getComputedStyle(passage).fontSize) / 16;
  document.getElementById("bigger").onclick = () => { fs = (fs || base()) + 0.15; localStorage.setItem("myschool-learn-fs", fs); applyFs(); };
  document.getElementById("smaller").onclick = () => { fs = Math.max(0.9, (fs || base()) - 0.15); localStorage.setItem("myschool-learn-fs", fs); applyFs(); };

  // read aloud: recorded human-like audio if the lesson has it, otherwise the device's best voice
  const read = document.getElementById("readAloud"), stop = document.getElementById("stopRead");
  const pick = document.getElementById("voicePick");
  const slow = +grade <= 3 ? 0.8 : 0.95;
  if (art.dataset.audio) {
    const audio = new Audio(art.dataset.audio);
    audio.playbackRate = +grade <= 3 ? 0.9 : 1;
    read.textContent = "▶ Listen";
    read.onclick = () => { audio.play(); };
    stop.onclick = () => { audio.pause(); audio.currentTime = 0; };
    return;
  }
  if (!("speechSynthesis" in window)) { read.style.display = stop.style.display = "none"; return; }
  // rank voices: natural/neural voices first, then African or British English, then any English
  const score = v => (/natural|neural|online|premium|enhanced/i.test(v.name) ? 100 : 0)
    + (/en-(ZA|NG|KE|TZ|GH)/i.test(v.lang) ? 20 : /en-GB/i.test(v.lang) ? 10 : /^en/i.test(v.lang) ? 5 : -100)
    + (/google/i.test(v.name) ? 30 : 0);
  let voices = [];
  const loadVoices = () => {
    voices = speechSynthesis.getVoices().filter(v => /^en/i.test(v.lang)).sort((a, b) => score(b) - score(a));
    if (!voices.length) return;
    const saved = localStorage.getItem("myschool-learn-voice");
    pick.innerHTML = voices.map(v => `<option value="${v.name}">${v.name.replace(/Microsoft |Google /, "")}</option>`).join("");
    if (saved && voices.some(v => v.name === saved)) pick.value = saved;
    pick.hidden = voices.length < 2;
  };
  loadVoices();
  speechSynthesis.onvoiceschanged = loadVoices;
  pick.onchange = () => localStorage.setItem("myschool-learn-voice", pick.value);
  read.onclick = () => {
    speechSynthesis.cancel();
    const voice = voices.find(v => v.name === pick.value) || voices[0];
    const ps = [...passage.querySelectorAll("p")];
    ps.forEach((p, i) => {
      // speak sentence by sentence with natural pauses
      const sentences = p.textContent.match(/[^.!?]+[.!?"]*\s*/g) || [p.textContent];
      sentences.forEach((t, j) => {
        const u = new SpeechSynthesisUtterance(t.trim());
        if (voice) { u.voice = voice; u.lang = voice.lang; } else u.lang = "en";
        u.rate = slow; u.pitch = 1;
        if (j === 0) u.onstart = () => { ps.forEach(x => x.classList.remove("speaking")); p.classList.add("speaking"); };
        if (i === ps.length - 1 && j === sentences.length - 1) u.onend = () => p.classList.remove("speaking");
        speechSynthesis.speak(u);
      });
    });
  };
  stop.onclick = () => { speechSynthesis.cancel(); passage.querySelectorAll("p").forEach(x => x.classList.remove("speaking")); };
})();
