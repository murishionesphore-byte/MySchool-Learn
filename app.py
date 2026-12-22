"""MySchool Learn - an offline English school for Grades 1 to 12.

Anyone can choose a grade and learn to read and speak English, with no login and no internet.
Teachers sign in with a password to add lessons and upload materials.

Start with start_myschool_learn.bat, then open http://127.0.0.1:5070
(other computers on the same network can use http://<this computer's IP>:5070)
"""
import hashlib
import json
import os
import random
import re
import sqlite3

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
FILES = os.path.join(DATA, "files")
AUDIO = os.path.join(DATA, "audio")
CONTENT = os.path.join(BASE, "content")
DB = os.path.join(DATA, "learn.db")
ALLOWED = {".pdf", ".txt", ".png", ".jpg", ".jpeg", ".mp3", ".mp4", ".docx", ".pptx"}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS lessons (
    id INTEGER PRIMARY KEY, grade INTEGER NOT NULL, num INTEGER NOT NULL,
    title TEXT NOT NULL, skill TEXT, passage TEXT, vocab TEXT, questions TEXT,
    think TEXT, activity TEXT, source TEXT DEFAULT 'seed',
    kind TEXT DEFAULT 'story', extra TEXT DEFAULT '{}');
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY, grade INTEGER NOT NULL, title TEXT, filename TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(lesson_id UNINDEXED, title, body);
"""

GRADE_STAGES = [(1, 3, "Beginner", "First sounds, words and sentences"),
                (4, 6, "Elementary", "Everyday English"),
                (7, 9, "Intermediate", "Speaking and reading with confidence"),
                (10, 12, "Advanced", "Fluent, academic and professional English")]

# Approximate international (CEFR) level of each grade, and what a learner can do after it.
GRADE_LEVELS = {
    1: ("Pre-A1", "say hello, give my name and age, and read very short words like cat and pen"),
    2: ("A1", "talk about my day, my home and food, and read a short, simple story"),
    3: ("A1+", "talk about yesterday and tomorrow, ask for directions, compare things and write a short letter"),
    4: ("A2", "start a conversation, order food, make a phone call, tell a short story and give a simple report"),
    5: ("A2+", "give my opinion with reasons and explain how something is done"),
    6: ("A2+/B1", "answer simple interview questions, follow the news and give a short talk"),
    7: ("B1", "make a polite complaint, take part in a meeting and understand health advice"),
    8: ("B1+", "discuss ideas, write formal emails and understand what a writer only suggests"),
    9: ("B1+/B2", "debate, describe data, persuade people and summarise what I hear"),
    10: ("B2", "speak fluently on many topics, lead a meeting and write a clear essay"),
    11: ("B2+", "negotiate, change my tone for different people and present evidence carefully"),
    12: ("C1", "handle difficult questions, judge arguments and give a full speech in my own voice"),
}
EXTRAS = ("unit", "before", "goal", "sounds", "dialogue", "grammar", "say", "listen", "craft", "homework",
          "steps", "rubric")
# Parts added in later versions: lessons already in the database get each of them once.
ADDED_LATER = ("craft", "unit", "before", "listen", "homework")
KINDS = {"english": "English lesson", "story": "Story reading", "poem": "Poem", "play": "Class play",
         "project": "Class project"}


def stage(grade):
    for lo, hi, name, focus in GRADE_STAGES:
        if lo <= grade <= hi:
            return name, focus
    return "", ""


# ---------------------------------------------------------------- database
def db():
    if "db" not in g:
        os.makedirs(FILES, exist_ok=True)
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
        g.db.executescript(SCHEMA)
        cols = {c["name"] for c in g.db.execute("PRAGMA table_info(lessons)")}
        if "kind" not in cols:      # databases made before the English lessons were added
            g.db.execute("ALTER TABLE lessons ADD COLUMN kind TEXT DEFAULT 'story'")
        if "extra" not in cols:
            g.db.execute("ALTER TABLE lessons ADD COLUMN extra TEXT DEFAULT '{}'")
    return g.db


@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d is not None:
        d.close()


def secret_key():
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, "secret.key")
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(os.urandom(32))
    with open(path, "rb") as f:
        return f.read()


app.secret_key = secret_key()


def index_lesson(d, lid):
    r = d.execute("SELECT * FROM lessons WHERE id=?", (lid,)).fetchone()
    d.execute("DELETE FROM search WHERE lesson_id=?", (lid,))
    vocab = " ".join(f"{v['word']} {v['meaning']}" for v in json.loads(r["vocab"] or "[]"))
    x = json.loads(r["extra"] or "{}")
    more = " ".join([x.get("goal", "")] + [t["line"] for t in x.get("dialogue", [])] + x.get("say", [])
                    + [x.get("unit", ""), x.get("before", ""), x.get("homework", "")] + x.get("steps", [])
                    + [x.get("grammar", {}).get("title", ""), x.get("grammar", {}).get("explain", ""),
                       x.get("craft", {}).get("title", ""), x.get("craft", {}).get("explain", "")])
    d.execute("INSERT INTO search(lesson_id, title, body) VALUES (?,?,?)",
              (lid, r["title"], " ".join([r["skill"] or "", r["passage"] or "", vocab, more])))


def load_seed(d):
    """Load content/english_XX.json and grade_XX.json files (only lessons not already loaded)."""
    added = 0
    for name in sorted(os.listdir(CONTENT)):
        if not re.match(r"(english|grade)_\d+\.json$", name):
            continue
        with open(os.path.join(CONTENT, name), encoding="utf-8") as f:
            grade = json.load(f)
        for i, les in enumerate(grade["lessons"], 1):
            exists = d.execute("SELECT id, extra FROM lessons WHERE grade=? AND title=?",
                               (grade["grade"], les["title"])).fetchone()
            if exists:
                # Lessons loaded by an older version get the new parts once; teacher edits are kept.
                extra = json.loads(exists["extra"] or "{}")
                new = {k: les[k] for k in ADDED_LATER if les.get(k) and k not in extra}
                if new:
                    extra.update(new)
                    d.execute("UPDATE lessons SET extra=? WHERE id=?", (json.dumps(extra), exists["id"]))
                    index_lesson(d, exists["id"])
                d.execute("UPDATE lessons SET num=? WHERE id=? AND source='seed' AND num<>?", (i, exists["id"], i))
                continue
            cur = d.execute(
                "INSERT INTO lessons(grade,num,title,skill,passage,vocab,questions,think,activity,kind,extra)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (grade["grade"], i, les["title"], les.get("skill", ""), les["passage"],
                 json.dumps(les.get("vocab", [])), json.dumps(les.get("questions", [])),
                 json.dumps(les.get("think", [])), les.get("activity", ""), les.get("kind", "story"),
                 json.dumps({k: les[k] for k in EXTRAS if les.get(k)})))
            index_lesson(d, cur.lastrowid)
            added += 1
    d.commit()
    return added


def lesson_dict(r):
    x = dict(r)
    for k in ("vocab", "questions", "think"):
        x[k] = json.loads(x[k] or "[]")
    x["extra"] = json.loads(x["extra"] or "{}")
    x["paragraphs"] = [p.strip() for p in (x["passage"] or "").split("\n\n") if p.strip()]
    return x


def audio_name(grade, title):
    """Recorded audio for a lesson: data/audio/g<grade>_<title-slug>.mp3"""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60]
    return f"g{grade:02d}_{slug}.mp3"


def speed(grade):
    """Piper length_scale: above 1 is slower, so beginners hear slow and clear speech."""
    return 1.3 if grade <= 2 else 1.18 if grade <= 4 else 1.08 if grade <= 7 else 1.0


def clip_name(grade, text):
    """Recorded audio for one word or sentence: data/audio/clips/<hash>.mp3"""
    return hashlib.sha1(f"{speed(grade)}|{text}".encode("utf-8")).hexdigest()[:16] + ".mp3"


def clip_texts(les):
    """Every word and sentence of a lesson that has its own Listen button."""
    x = les["extra"]
    return ([v["word"] for v in les["vocab"]] + x.get("sounds", {}).get("words", [])
            + [t["line"] for t in x.get("dialogue", [])] + x.get("grammar", {}).get("examples", [])
            + x.get("say", []) + [good for _, good in x.get("craft", {}).get("pairs", [])]
            + ([x["listen"]["text"]] if x.get("listen") else []))


def clip_url(grade, text):
    n = clip_name(grade, text)
    return url_for("clip_file", name=n) if os.path.exists(os.path.join(AUDIO, "clips", n)) else ""


def dictation(les):
    """Short texts for "Listen and write": words and short sentences for beginners, sentences for others."""
    x = les["extra"]
    say = x.get("say", [])
    if les["grade"] <= 2:
        return x.get("sounds", {}).get("words", [])[:3] + sorted(say, key=len)[:2]
    return say[:3]


def record_in_background(les, old_name=None):
    """Re-record narration after a teacher saves a lesson (skipped quietly if Piper is not installed)."""
    import threading

    grade, title, passage = les["grade"], les["title"], les["passage"]

    def work():
        try:
            import record_audio
            from piper_tts import PiperVoice
            os.makedirs(AUDIO, exist_ok=True)
            if old_name and old_name != audio_name(grade, title):
                try:
                    os.remove(os.path.join(AUDIO, old_name))
                except OSError:
                    pass
            voice = PiperVoice.load(record_audio.VOICE)
            record_audio.record(voice, grade, title, passage, os.path.join(AUDIO, audio_name(grade, title)))
            record_audio.record_clips(voice, les)
        except Exception as e:  # never break saving because of audio
            print("Audio not recorded:", e)
    threading.Thread(target=work, daemon=True).start()


def is_teacher():
    return session.get("teacher") is True


@app.context_processor
def inject():
    return {"is_teacher": is_teacher(), "grades": range(1, 13), "stage": stage, "levels": GRADE_LEVELS,
            "kinds": KINDS}


# ---------------------------------------------------------------- pupil pages
@app.route("/")
def home():
    counts = {r["grade"]: r["n"] for r in
              db().execute("SELECT grade, COUNT(*) n FROM lessons GROUP BY grade")}
    return render_template("home.html", counts=counts, stages=GRADE_STAGES)


@app.route("/grade/<int:grade>")
def grade_page(grade):
    if not 1 <= grade <= 12:
        abort(404)
    rows = db().execute("SELECT * FROM lessons WHERE grade=? ORDER BY num, id", (grade,)).fetchall()
    by_kind = {k: [] for k in KINDS}
    for r in rows:
        by_kind.get(r["kind"], by_kind["story"]).append(r)
    units = []      # English lessons grouped under their unit names, in order
    for n, r in enumerate(by_kind["english"], 1):
        name = json.loads(r["extra"] or "{}").get("unit") or "More lessons"
        if not units or units[-1][0] != name:
            units.append((name, []))
        units[-1][1].append((n, r))
    files = db().execute("SELECT * FROM files WHERE grade=? ORDER BY id", (grade,)).fetchall()
    return render_template("grade.html", grade=grade, units=units, by_kind=by_kind, total=len(rows), files=files,
                           has_test=len(by_kind["english"]) >= 3)


@app.route("/lesson/<int:lid>")
def lesson_page(lid):
    r = db().execute("SELECT * FROM lessons WHERE id=?", (lid,)).fetchone()
    if not r:
        abort(404)
    les = lesson_dict(r)
    siblings = db().execute("SELECT id FROM lessons WHERE grade=? AND kind=? ORDER BY num, id",
                            (r["grade"], r["kind"])).fetchall()
    ids = [s["id"] for s in siblings]
    i = ids.index(lid)
    prev_id = ids[i - 1] if i > 0 else None
    next_id = ids[i + 1] if i + 1 < len(ids) else None
    aname = audio_name(les["grade"], les["title"])
    les["audio"] = url_for("audio_file", name=aname) if os.path.exists(os.path.join(AUDIO, aname)) else None
    return render_template("lesson.html", les=les, clip=lambda t: clip_url(les["grade"], t),
                           dictation=dictation(les), prev_id=prev_id, next_id=next_id, pos=i + 1, total=len(ids))


# ---------------------------------------------------------------- teaching plans
def plan_periods(les):
    """A timed classroom plan built from the lesson's own parts: [(period title, [(minutes, step, do, show)])]."""
    x, kind = les["extra"], les["kind"]
    words = [v["word"] for v in les["vocab"]]
    before = x.get("before") or "What do you already know about this title? Tell a partner."
    if kind == "project":
        steps = x.get("steps", [])
        return [("Class project", [("", f"Step {n}", t, []) for n, t in enumerate(steps, 1)])]
    if kind == "poem":
        return [("One lesson of 40 minutes", [
            (5, "Warm-up", "Read only the title. Pupils guess what the poem is about and which words it may use.", [les["title"]]),
            (5, "New words", "Show each word with an object, a drawing or an action. Pupils say it three times.", words),
            (8, "Listen", "Play or read the poem twice. First, pupils only listen. The second time, they follow the lines.", []),
            (7, "Understand", "Ask the questions. Pupils point to the line that helped them.", [q["q"] for q in les["questions"]]),
            (10, "Perform", les["activity"], []),
            (5, "Create", "Pupils begin the writing task and finish it at home.", les["think"])])]
    if kind == "play":
        who = list(dict.fromkeys(t["who"] for t in x.get("dialogue", [])))
        return [("Two lessons of 40 minutes", [
            (8, "Set the scene", "Read the introduction. Pupils guess what will go wrong.", []),
            (7, "New words", "Act each word. Pupils guess it, then say it.", words),
            (10, "First reading", "Play the recording. Then read it around the class, one line each.", []),
            (15, "Rehearse in groups", "Give each group one part of the room. Everyone needs a part, a prop or a sound.", who),
            (25, "Perform", "Two or three groups perform. The class names one thing that each group did well.", []),
            (15, "Talk and change it", les["activity"], [q["q"] for q in les["questions"]])])]
    if kind != "english":
        return [("One lesson of 40 minutes", [
            (5, "Before reading", before, [les["title"]]),
            (6, "New words", "Show or act each word. Pupils use it in a sentence.", words),
            (6, "First reading", "Play or read the story aloud. Pupils listen for who, where and what happens.", []),
            (10, "Second reading", "Pupils read in pairs, one paragraph each. Help with words quietly.", []),
            (5, "Check", "Pupils answer, then show the sentence that proves it.", [q["q"] for q in les["questions"]]),
            (8, "Think and write", les["activity"], les["think"])])]
    gr = x.get("grammar", {})
    one = [(5, "Warm-up", before + " Pupils talk in pairs. Do not correct mistakes yet.", []),
           (5, "Sounds", (x["sounds"]["focus"] + ". " + x["sounds"]["tip"]) if x.get("sounds") else
            "Practise words that pupils found hard last time.", x.get("sounds", {}).get("words", [])),
           (7, "New words", "Show each word with an object, a drawing or an action. Say it, pupils repeat it, then one pupil uses it.", words),
           (10, "Conversation", "Play it twice. First with books closed: who is speaking, and about what? Then pupils read it in pairs and change roles.", []),
           (8, "How English works", gr.get("explain", "Look for a pattern in the sentences."), gr.get("examples", [])),
           (5, "Say it", "Pupils say the sentences to a partner, then change one word to make them true for themselves.", x.get("say", []))]
    if x.get("listen"):
        first = (7, "Listening", "Write the questions on the board first. Play the recording twice, or read the script aloud. Pupils answer with books closed.",
                 [q["q"] for q in x["listen"]["questions"]])
    else:
        first = (7, "Remember and write", "Say each sentence twice. Pupils write it, then check with a partner.", dictation(les))
    two = [first,
           (12, "Reading", "Pupils read silently, then in pairs. Stop once in the middle and ask: What do you think will happen or come next?", []),
           (5, "Check", "Pupils answer, then show the sentence that proves it.", [q["q"] for q in les["questions"]]),
           (9, "Writing", x["craft"]["title"] + ". " + x["craft"]["explain"] if x.get("craft") else
            "Say an example together first. Then pupils write. Walk around and help.", les["think"]),
           (5, "Activity", les["activity"] or "Pupils read their work to a partner.", []),
           (2, "Homework and goodbye", x.get("homework") or "Read the text aloud to someone at home.", [])]
    return [("Lesson 1: listen and speak (40 minutes)", one), ("Lesson 2: read and write (40 minutes)", two)]


def plan_help(grade):
    """How to support and stretch pupils in a mixed class."""
    if grade <= 3:
        return ["Let pupils point, act or draw before they speak.", "Accept one word first. Then help them build the sentence.",
                "Pair a confident speaker with a shy one."], \
               ["Ask for two sentences instead of one.", "Let pupils be the teacher and ask the questions."]
    if grade <= 7:
        return ["Give the first words of the answer: \"I think ... because ...\".", "Read the text aloud before pupils read alone.",
                "Let pupils plan in their own language, then say it in English."], \
               ["Ask \"How do you know?\" after each answer.", "Pupils write one more question for the class."]
    return ["Share the reading: each group explains one paragraph.", "Give a sentence frame: \"Although ..., I would argue that ...\".",
            "Allow two minutes to think or write before anyone speaks."], \
           ["Argue the opposite view, using evidence from the text.", "Rewrite one paragraph for a different reader."]


@app.route("/lesson/<int:lid>/plan")
def lesson_plan(lid):
    r = db().execute("SELECT * FROM lessons WHERE id=?", (lid,)).fetchone()
    if not r:
        abort(404)
    les = lesson_dict(r)
    support, stretch = plan_help(les["grade"])
    return render_template("plan.html", les=les, periods=plan_periods(les), support=support, stretch=stretch)


# ---------------------------------------------------------------- grade tests
def shuffled(rng, right, wrong):
    options = [right] + wrong
    rng.shuffle(options)
    return options, options.index(right)


def build_test(grade, version):
    """A 20-mark practice test made from the grade's lessons. The same version number gives the same test."""
    rng = random.Random(f"{grade}-{version}")
    rows = [lesson_dict(r) for r in
            db().execute("SELECT * FROM lessons WHERE grade=? ORDER BY kind, num, id", (grade,)).fetchall()]
    english = [r for r in rows if r["kind"] == "english"]
    path, authored = os.path.join(CONTENT, f"test_{grade:02d}.json"), {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            authored = json.load(f)

    meanings = {}
    for v in (v for r in english for v in r["vocab"]):
        meanings.setdefault(v["word"], v["meaning"])
    words = []
    if len(set(meanings.values())) >= 3:
        for w in rng.sample(sorted(meanings), min(5, len(meanings))):
            others = sorted({m for m in meanings.values() if m != meanings[w]})
            options, answer = shuffled(rng, meanings[w], rng.sample(others, 2))
            words.append({"q": f"What does “{w}” mean?", "options": options, "answer": answer})

    pool = authored.get("questions", []) + [q for r in english for q in r["questions"] if q["q"].startswith("Choose")]
    pool = list({(q["q"], q["options"][q["answer"]]): q for q in pool}.values())     # no repeated questions
    grammar = rng.sample(pool, min(6, len(pool)))

    spoken = [r for r in english if len(set(r["extra"].get("say", []))) >= 4]
    rng.shuffle(spoken)
    listening, write = [], []
    for r in spoken[:3]:
        said = sorted(set(r["extra"]["say"]))
        target, *others = rng.sample(said, 3)
        options, answer = shuffled(rng, target, others)
        listening.append({"text": target, "options": options, "answer": answer})
    for r in (spoken[3:] + spoken[:3])[:3]:
        used = {t["text"] for t in listening}
        write.append(rng.choice(sorted((s for s in set(r["extra"]["say"]) if s not in used), key=lambda s: (len(s), s))[:3]))

    readable = [r for r in rows if r["kind"] == "story" and len(r["questions"]) >= 3] or \
               [r for r in english if len(r["questions"]) >= 3]
    reading = rng.choice(readable) if readable else None
    return {"words": words, "grammar": grammar, "listening": listening, "write": write, "reading": reading,
            "reading_questions": reading["questions"][:3] if reading else [],
            "speaking": authored.get("speaking", "Speak for one minute about something you learned in this grade."),
            "writing": authored.get("writing", "Write about something you learned in this grade.")}


@app.route("/grade/<int:grade>/test")
def grade_test(grade):
    if not 1 <= grade <= 12:
        abort(404)
    version = request.args.get("v", type=int)
    if version is None or not 0 < version < 10000:
        return redirect(url_for("grade_test", grade=grade, v=random.randint(1, 9999)))
    answers = request.args.get("answers") == "1"
    if answers:
        need_teacher()
    test = build_test(grade, version)
    marks = sum(len(test[k]) for k in ("words", "grammar", "listening", "write", "reading_questions"))
    return render_template("test.html", grade=grade, version=version, test=test, marks=marks, answers=answers,
                           clip=lambda t: clip_url(grade, t))


@app.route("/file/<int:fid>")
def file_view(fid):
    r = db().execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
    if not r:
        abort(404)
    return send_from_directory(FILES, r["filename"])


@app.route("/audio/<name>")
def audio_file(name):
    return send_from_directory(AUDIO, secure_filename(name))


@app.route("/audio/clips/<name>")
def clip_file(name):
    return send_from_directory(os.path.join(AUDIO, "clips"), secure_filename(name))


@app.route("/search")
def search():
    q = request.args.get("q", "").strip()
    results = []
    if q:
        terms = " ".join('"' + t.replace('"', "") + '"*' for t in q.split() if t.replace('"', ""))
        if terms:
            results = db().execute(
                "SELECT l.id, l.grade, l.title, l.skill, snippet(search, 2, '<mark>', '</mark>', ' … ', 18) snip "
                "FROM search JOIN lessons l ON l.id = search.lesson_id WHERE search MATCH ? "
                "ORDER BY l.grade, l.num LIMIT 60", (terms,)).fetchall()
    return render_template("search.html", q=q, results=results)


# ---------------------------------------------------------------- teacher pages
def get_setting(key):
    r = db().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else None


@app.route("/teacher", methods=["GET", "POST"])
def teacher_login():
    has_pw = get_setting("teacher_pw") is not None
    if request.method == "POST":
        pw = request.form.get("password", "")
        if not has_pw:
            if len(pw) < 6 or pw != request.form.get("confirm", ""):
                flash("Choose a password of at least 6 characters and type it twice.")
                return redirect(url_for("teacher_login"))
            db().execute("INSERT INTO settings VALUES ('teacher_pw', ?)", (generate_password_hash(pw),))
            db().commit()
            session["teacher"] = True
            flash("Teacher password set. You are signed in.")
            return redirect(url_for("home"))
        if check_password_hash(get_setting("teacher_pw"), pw):
            session["teacher"] = True
            return redirect(request.args.get("next") or url_for("home"))
        flash("That password is not correct.")
    return render_template("teacher_login.html", has_pw=has_pw)


@app.route("/teacher/logout")
def teacher_logout():
    session.pop("teacher", None)
    return redirect(url_for("home"))


def need_teacher():
    if not is_teacher():
        abort(403)


def blocks(text):
    """Split a text box at its blank lines."""
    return [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]


def parse_questions(parts):
    questions = []
    for block in parts:
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        if len(lines) < 3:
            continue
        opts, ans = [], 0
        for l in lines[1:]:
            if l.startswith("*"):
                ans = len(opts)
                l = l[1:].strip()
            opts.append(l)
        questions.append({"q": lines[0], "options": opts, "answer": ans})
    return questions


def questions_text(questions):
    return "\n\n".join(q["q"] + "\n" + "\n".join(("*" if i == q["answer"] else "") + o
                                                for i, o in enumerate(q["options"])) for q in questions)


def parse_form(f):
    vocab = []
    for line in f.get("vocab", "").splitlines():
        if ":" in line:
            w, m = line.split(":", 1)
            vocab.append({"word": w.strip(), "meaning": m.strip()})
    questions = parse_questions(blocks(f.get("questions", "")))
    think = [l.strip() for l in f.get("think", "").splitlines() if l.strip()]
    return vocab, questions, think


def parse_extra(f):
    """English-lesson parts of the teacher form (all optional)."""
    def rows(name):
        return [l.strip() for l in f.get(name, "").splitlines() if l.strip()]
    x = {}
    if f.get("goal", "").strip():
        x["goal"] = f["goal"].strip()
    s = rows("sounds")
    if s:
        x["sounds"] = {"focus": s[0], "tip": " ".join(s[1:-1]),
                       "words": [w.strip() for w in s[-1].split(",") if w.strip()] if len(s) > 1 else []}
    d = [l.split(":", 1) for l in rows("dialogue") if ":" in l]
    if d:
        x["dialogue"] = [{"who": a.strip(), "line": b.strip()} for a, b in d]
    gr = rows("grammar")
    if gr:
        x["grammar"] = {"title": gr[0], "explain": gr[1] if len(gr) > 1 else "", "examples": gr[2:]}
    if rows("say"):
        x["say"] = rows("say")
    x["craft"] = {}  # stays empty if the teacher clears it
    c = rows("craft")
    if c:
        rest = c[2:]
        x["craft"] = {"title": c[0], "explain": c[1] if len(c) > 1 else "",
                      "pairs": [[t.strip() for t in l.split("=>", 1)] for l in rest if "=>" in l],
                      "check": [l.lstrip("- ").strip() for l in rest if "=>" not in l]}
    # These also stay in place when empty, so that a cleared part does not come back.
    for k in ("unit", "before", "homework"):
        x[k] = f.get(k, "").strip()
    b = blocks(f.get("listen", ""))
    x["listen"] = {"text": " ".join(b[0].split()), "questions": parse_questions(b[1:])} if b else {}
    for k in ("steps", "rubric"):
        if rows(k):
            x[k] = rows(k)
    return x


def extra_text(x):
    s, gr, c, li = x.get("sounds"), x.get("grammar"), x.get("craft"), x.get("listen")
    return {"goal": x.get("goal", ""), "unit": x.get("unit", ""), "before": x.get("before", ""),
            "homework": x.get("homework", ""), "steps": "\n".join(x.get("steps", [])),
            "rubric": "\n".join(x.get("rubric", [])),
            "listen": (li["text"] + "\n\n" + questions_text(li["questions"])).strip() if li else "",
            "sounds": "\n".join(t for t in [s["focus"], s["tip"], ", ".join(s["words"])] if t) if s else "",
            "dialogue": "\n".join(f"{t['who']}: {t['line']}" for t in x.get("dialogue", [])),
            "grammar": "\n".join([gr["title"], gr["explain"]] + gr["examples"]) if gr else "",
            "say": "\n".join(x.get("say", [])),
            "craft": "\n".join([c["title"], c["explain"]] + [f"{a} => {b}" for a, b in c["pairs"]]
                               + [f"- {t}" for t in c["check"]]) if c else ""}


def form_text(les):
    vocab = "\n".join(f"{v['word']}: {v['meaning']}" for v in les["vocab"])
    return vocab, questions_text(les["questions"]), "\n".join(les["think"])


@app.route("/teacher/lesson/new", methods=["GET", "POST"])
@app.route("/teacher/lesson/<int:lid>/edit", methods=["GET", "POST"])
def lesson_edit(lid=None):
    need_teacher()
    d = db()
    les = lesson_dict(d.execute("SELECT * FROM lessons WHERE id=?", (lid,)).fetchone()) if lid else None
    if lid and not les:
        abort(404)
    if request.method == "POST":
        f = request.form
        grade = int(f.get("grade", 1))
        vocab, questions, think = parse_form(f)
        vals = (grade, f["title"].strip(), f.get("skill", "").strip(), f.get("passage", "").replace("\r\n", "\n").strip(),
                json.dumps(vocab), json.dumps(questions), json.dumps(think), f.get("activity", "").strip(),
                f["kind"] if f.get("kind") in KINDS else "story", json.dumps(parse_extra(f)))
        if lid:
            d.execute("UPDATE lessons SET grade=?, title=?, skill=?, passage=?, vocab=?, questions=?, think=?,"
                      " activity=?, kind=?, extra=? WHERE id=?", vals + (lid,))
        else:
            num = (d.execute("SELECT MAX(num) m FROM lessons WHERE grade=?", (grade,)).fetchone()["m"] or 0) + 1
            lid = d.execute("INSERT INTO lessons(grade,title,skill,passage,vocab,questions,think,activity,"
                            "kind,extra,num,source) VALUES (?,?,?,?,?,?,?,?,?,?,?,'teacher')", vals + (num,)).lastrowid
        index_lesson(d, lid)
        d.commit()
        new = lesson_dict(d.execute("SELECT * FROM lessons WHERE id=?", (lid,)).fetchone())
        record_in_background(new, audio_name(les["grade"], les["title"]) if les else None)
        flash("Lesson saved. Its audio will be ready in about a minute.")
        return redirect(url_for("lesson_page", lid=lid))
    texts = form_text(les) if les else ("", "", "")
    return render_template("lesson_form.html", les=les, texts=texts, extra=extra_text(les["extra"] if les else {}),
                           grade=int(request.args.get("grade", les["grade"] if les else 1)))


@app.route("/teacher/lesson/<int:lid>/delete", methods=["POST"])
def lesson_delete(lid):
    need_teacher()
    r = db().execute("SELECT grade, title FROM lessons WHERE id=?", (lid,)).fetchone()
    if not r:
        abort(404)
    try:
        os.remove(os.path.join(AUDIO, audio_name(r["grade"], r["title"])))
    except OSError:
        pass
    db().execute("DELETE FROM lessons WHERE id=?", (lid,))
    db().execute("DELETE FROM search WHERE lesson_id=?", (lid,))
    db().commit()
    flash("Lesson deleted.")
    return redirect(url_for("grade_page", grade=r["grade"]))


@app.route("/teacher/grade/<int:grade>/upload", methods=["POST"])
def upload(grade):
    need_teacher()
    f = request.files.get("file")
    if not f or not f.filename:
        flash("Choose a file first.")
        return redirect(url_for("grade_page", grade=grade))
    name = secure_filename(f.filename)
    if os.path.splitext(name)[1].lower() not in ALLOWED:
        flash("That file type is not allowed. Use PDF, Word, PowerPoint, text, pictures, audio or video.")
        return redirect(url_for("grade_page", grade=grade))
    base, ext = os.path.splitext(name)
    final, n = name, 1
    while os.path.exists(os.path.join(FILES, final)):
        final = f"{base}_{n}{ext}"
        n += 1
    f.save(os.path.join(FILES, final))
    title = request.form.get("title", "").strip() or base.replace("_", " ")
    db().execute("INSERT INTO files(grade, title, filename) VALUES (?,?,?)", (grade, title, final))
    db().commit()
    flash("Material uploaded.")
    return redirect(url_for("grade_page", grade=grade))


@app.route("/teacher/file/<int:fid>/delete", methods=["POST"])
def file_delete(fid):
    need_teacher()
    r = db().execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
    if not r:
        abort(404)
    try:
        os.remove(os.path.join(FILES, r["filename"]))
    except OSError:
        pass
    db().execute("DELETE FROM files WHERE id=?", (fid,))
    db().commit()
    return redirect(url_for("grade_page", grade=r["grade"]))


@app.errorhandler(403)
def forbidden(_):
    return render_template("message.html", title="Teachers only",
                           text="Please sign in as a teacher to do that."), 403


@app.errorhandler(404)
def not_found(_):
    return render_template("message.html", title="Not found", text="We could not find that page."), 404


if __name__ == "__main__":
    with app.app_context():
        n = load_seed(db())
        if n:
            print(f"Loaded {n} new lessons.")
    # host 0.0.0.0 lets other computers on the same local network open it
    app.run(host=os.environ.get("MYSCHOOL_HOST", "127.0.0.1"), port=int(os.environ.get("MYSCHOOL_PORT", "5070")), debug=False)
