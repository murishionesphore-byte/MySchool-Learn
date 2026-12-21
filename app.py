"""MySchool Learn - an offline reading school for Grades 1 to 12.

Pupils choose a grade and read lessons with no login and no internet.
Teachers sign in with a password to add lessons and upload materials.

Start with start_myschool_learn.bat, then open http://127.0.0.1:5070
(other computers on the same network can use http://<this computer's IP>:5070)
"""
import json
import os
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
    think TEXT, activity TEXT, source TEXT DEFAULT 'seed');
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY, grade INTEGER NOT NULL, title TEXT, filename TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(lesson_id UNINDEXED, title, body);
"""

GRADE_STAGES = [(1, 4, "Lower primary", "Learning to read"),
                (5, 7, "Upper primary", "Reading to learn"),
                (8, 9, "Junior secondary", "Reading for meaning"),
                (10, 12, "Senior secondary", "Reading critically")]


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
    d.execute("INSERT INTO search(lesson_id, title, body) VALUES (?,?,?)",
              (lid, r["title"], " ".join([r["skill"] or "", r["passage"] or "", vocab])))


def load_seed(d):
    """Load content/grade_XX.json files (only lessons not already loaded)."""
    added = 0
    for name in sorted(os.listdir(CONTENT)):
        if not re.match(r"grade_\d+\.json$", name):
            continue
        with open(os.path.join(CONTENT, name), encoding="utf-8") as f:
            grade = json.load(f)
        for i, les in enumerate(grade["lessons"], 1):
            exists = d.execute("SELECT 1 FROM lessons WHERE grade=? AND title=?",
                               (grade["grade"], les["title"])).fetchone()
            if exists:
                continue
            cur = d.execute(
                "INSERT INTO lessons(grade,num,title,skill,passage,vocab,questions,think,activity)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (grade["grade"], i, les["title"], les.get("skill", ""), les["passage"],
                 json.dumps(les.get("vocab", [])), json.dumps(les.get("questions", [])),
                 json.dumps(les.get("think", [])), les.get("activity", "")))
            index_lesson(d, cur.lastrowid)
            added += 1
    d.commit()
    return added


def lesson_dict(r):
    x = dict(r)
    for k in ("vocab", "questions", "think"):
        x[k] = json.loads(x[k] or "[]")
    x["paragraphs"] = [p.strip() for p in (x["passage"] or "").split("\n\n") if p.strip()]
    return x


def audio_name(grade, title):
    """Recorded audio for a lesson: data/audio/g<grade>_<title-slug>.mp3"""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60]
    return f"g{grade:02d}_{slug}.mp3"


def record_in_background(grade, title, passage, old_name=None):
    """Re-record narration after a teacher saves a lesson (skipped quietly if Piper is not installed)."""
    import threading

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
        except Exception as e:  # never break saving because of audio
            print("Audio not recorded:", e)
    threading.Thread(target=work, daemon=True).start()


def is_teacher():
    return session.get("teacher") is True


@app.context_processor
def inject():
    return {"is_teacher": is_teacher(), "grades": range(1, 13), "stage": stage}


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
    lessons = db().execute("SELECT * FROM lessons WHERE grade=? ORDER BY num, id", (grade,)).fetchall()
    files = db().execute("SELECT * FROM files WHERE grade=? ORDER BY id", (grade,)).fetchall()
    return render_template("grade.html", grade=grade, lessons=lessons, files=files)


@app.route("/lesson/<int:lid>")
def lesson_page(lid):
    r = db().execute("SELECT * FROM lessons WHERE id=?", (lid,)).fetchone()
    if not r:
        abort(404)
    les = lesson_dict(r)
    siblings = db().execute("SELECT id FROM lessons WHERE grade=? ORDER BY num, id", (r["grade"],)).fetchall()
    ids = [s["id"] for s in siblings]
    i = ids.index(lid)
    prev_id = ids[i - 1] if i > 0 else None
    next_id = ids[i + 1] if i + 1 < len(ids) else None
    aname = audio_name(les["grade"], les["title"])
    les["audio"] = url_for("audio_file", name=aname) if os.path.exists(os.path.join(AUDIO, aname)) else None
    return render_template("lesson.html", les=les, prev_id=prev_id, next_id=next_id,
                           pos=i + 1, total=len(ids))


@app.route("/file/<int:fid>")
def file_view(fid):
    r = db().execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
    if not r:
        abort(404)
    return send_from_directory(FILES, r["filename"])


@app.route("/audio/<name>")
def audio_file(name):
    return send_from_directory(AUDIO, secure_filename(name))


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


def parse_form(f):
    vocab = []
    for line in f.get("vocab", "").splitlines():
        if ":" in line:
            w, m = line.split(":", 1)
            vocab.append({"word": w.strip(), "meaning": m.strip()})
    questions = []
    for block in re.split(r"\n\s*\n", f.get("questions", "").strip()):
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
    think = [l.strip() for l in f.get("think", "").splitlines() if l.strip()]
    return vocab, questions, think


def form_text(les):
    vocab = "\n".join(f"{v['word']}: {v['meaning']}" for v in les["vocab"])
    qs = "\n\n".join(q["q"] + "\n" + "\n".join(("*" if i == q["answer"] else "") + o
                                               for i, o in enumerate(q["options"])) for q in les["questions"])
    return vocab, qs, "\n".join(les["think"])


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
        vals = (grade, f["title"].strip(), f.get("skill", "").strip(), f.get("passage", "").strip(),
                json.dumps(vocab), json.dumps(questions), json.dumps(think), f.get("activity", "").strip())
        if lid:
            d.execute("UPDATE lessons SET grade=?, title=?, skill=?, passage=?, vocab=?, questions=?, think=?,"
                      " activity=? WHERE id=?", vals + (lid,))
        else:
            num = (d.execute("SELECT MAX(num) m FROM lessons WHERE grade=?", (grade,)).fetchone()["m"] or 0) + 1
            lid = d.execute("INSERT INTO lessons(grade,title,skill,passage,vocab,questions,think,activity,num,source)"
                            " VALUES (?,?,?,?,?,?,?,?,?,'teacher')", vals + (num,)).lastrowid
        index_lesson(d, lid)
        d.commit()
        record_in_background(grade, vals[1], vals[3], audio_name(les["grade"], les["title"]) if les else None)
        flash("Lesson saved. Its audio will be ready in about a minute.")
        return redirect(url_for("lesson_page", lid=lid))
    texts = form_text(les) if les else ("", "", "")
    return render_template("lesson_form.html", les=les, texts=texts,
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
