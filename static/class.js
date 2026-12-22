// Classroom tools: "Listen and write", grade tests and printing. Scores stay in this browser.
(function () {
  document.querySelectorAll(".print").forEach(b => b.addEventListener("click", () => window.print()));

  const tidy = s => s.replace(/[\u2018\u2019]/g, "'").replace(/[\u201c\u201d]/g, '"').replace(/\s+/g, " ").trim();
  const words = s => tidy(s).toLowerCase().replace(/-/g, " ").replace(/[^\p{L}\p{N}' ]/gu, "").split(" ").filter(Boolean);

  // Mark each word of the sentence: true if the learner wrote it, in the right order.
  function compare(target, typed) {
    const a = words(target), b = words(typed);
    const t = Array.from({ length: a.length + 1 }, () => Array(b.length + 1).fill(0));
    for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--)
      t[i][j] = a[i] === b[j] ? 1 + t[i + 1][j + 1] : Math.max(t[i + 1][j], t[i][j + 1]);
    const marks = []; let i = 0, j = 0;
    while (i < a.length) {
      if (j < b.length && a[i] === b[j]) { marks.push([a[i], true]); i++; j++; }
      else if (j < b.length && t[i][j + 1] >= t[i + 1][j]) j++;
      else { marks.push([a[i], false]); i++; }
    }
    return { marks, extra: b.length - t[0][0], ok: a.length === b.length && t[0][0] === a.length };
  }

  function markDictation(row) {
    const target = row.dataset.text, typed = row.querySelector("input").value, out = row.querySelector(".dfeed");
    out.textContent = "";
    if (!typed.trim()) { out.textContent = "Listen and write first."; return false; }
    const c = compare(target, typed);
    row.classList.toggle("right", c.ok);
    if (c.ok) {
      out.textContent = tidy(typed) === tidy(target) ? "Correct!" : "All the words are right. Now check capital letters and punctuation: " + target;
      return true;
    }
    c.marks.forEach(([w, ok]) => { const s = document.createElement("span"); s.className = ok ? "w-ok" : "w-no"; s.textContent = w; out.append(s, " "); });
    out.append(c.extra ? "The underlined words were missing or different. You also wrote something extra." : "The underlined words were missing or different.");
    return false;
  }
  document.querySelectorAll(".dict").forEach(row => {
    const btn = row.querySelector(".dcheck");
    if (!btn) return;
    btn.addEventListener("click", () => markDictation(row));
    row.querySelector("input").addEventListener("keydown", e => { if (e.key === "Enter") markDictation(row); });
  });

  // best test score on the grade page
  const key = g => "myschool-learn-test-" + g, best = document.getElementById("bestTest");
  const saved = g => JSON.parse(localStorage.getItem(key(g)) || "null");
  if (best && saved(best.dataset.grade)) { const s = saved(best.dataset.grade); best.textContent = `Your best score: ${s.right} out of ${s.total}.`; }

  const test = document.getElementById("test"), finish = document.getElementById("markTest");
  if (!test || !finish) return;
  finish.addEventListener("click", () => {
    if (window.myschoolHalt) window.myschoolHalt();
    const qs = [...test.querySelectorAll(".q")], ds = [...test.querySelectorAll(".dict")];
    const empty = qs.filter(q => !q.querySelector("input:checked")).length + ds.filter(d => !d.querySelector("input").value.trim()).length;
    if (empty && !finish.dataset.sure) {
      finish.dataset.sure = "1"; finish.textContent = "Finish anyway";
      document.getElementById("testScore").textContent = `${empty} still to answer.`;
      return;
    }
    let right = 0;
    qs.forEach(q => {
      const pick = q.querySelector("input:checked"), ok = !!pick && pick.value === q.dataset.answer;
      if (ok) right++;
      q.classList.add(ok ? "right" : "wrong");
      q.querySelectorAll("label").forEach((l, i) => { l.classList.toggle("chosen", !!pick && +pick.value === i); l.classList.toggle("correct", i === +q.dataset.answer); });
      q.querySelector(".feedback").textContent = ok ? "Correct!" : "The right answer is outlined in green.";
      q.querySelectorAll("input").forEach(x => { x.disabled = true; });
    });
    ds.forEach(d => {
      if (markDictation(d)) right++;
      else if (!d.querySelector("input").value.trim()) d.querySelector(".dfeed").textContent = d.dataset.text;
      d.querySelector("input").disabled = true;
    });
    const total = qs.length + ds.length, old = saved(test.dataset.grade);
    if (!old || right / total >= old.right / old.total) localStorage.setItem(key(test.dataset.grade), JSON.stringify({ right, total }));
    document.getElementById("testScore").textContent = `You got ${right} out of ${total}. `
      + (right / total >= 0.8 ? "Excellent! You are ready for the next step." : right / total >= 0.5 ? "Good work. Look at the answers in green, then study those lessons again." : "Keep going. Do the lessons again, then try a new test.");
    finish.hidden = true;
  });
})();
