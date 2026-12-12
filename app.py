import os, sqlite3, secrets
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_wtf.csrf import CSRFProtect

ROOT = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(ROOT, "pinkify.db")
UPLOAD_DIR = os.path.join(ROOT, "static", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("PINKIFY_SECRET_KEY") or secrets.token_hex(32)
csrf = CSRFProtect(app)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
ALLOWED = {"png", "jpg", "jpeg", "webp", "gif"}

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS admins (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS questions (
      id INTEGER PRIMARY KEY AUTOINCREMENT, prompt TEXT NOT NULL,
      option_a TEXT NOT NULL, option_b TEXT NOT NULL,
      image_a TEXT DEFAULT '', image_b TEXT DEFAULT '',
      caption_a TEXT DEFAULT 'Option A', caption_b TEXT DEFAULT 'Option B', correct_option TEXT DEFAULT 'a',
      active INTEGER DEFAULT 1, sort_order INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS scores (
      id INTEGER PRIMARY KEY AUTOINCREMENT, player_name TEXT NOT NULL,
      score INTEGER NOT NULL, total INTEGER NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)
    defaults = {
      "site_name":"SoulSync", "tagline":"A little quiz, a lot of fun!",
      "welcome":"Kya tum mujhe kitna jaante ho?",
      "intro":"Apne dost ka naam likho aur fun quiz shuru karo!",
      "primary":"#1598f4", "background":"#dceeff", "accent":"#ff7aa8",
      "language":"Hinglish", "questions_per_quiz":"10",
      "result_title":"Quiz complete!", "result_message":"Thanks for playing 💗"
    }
    for k,v in defaults.items():
        con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",(k,v))
    count = con.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
    if count == 0:
        samples = [
          ("Mera favourite snack kya hai?","Pizza","Momos","","","Pizza 🍕","Momos 🥟"),
          ("Main free time mein kya karna pasand karta/karti hoon?","Music sunna","Movies dekhna","","","Music 🎧","Movies 🎬"),
          ("Meri dream trip kahan ki hai?","Mountains","Beach","","","Mountains 🏔️","Beach 🏖️"),
          ("Mera favourite colour kaunsa hai?","Blue","Pink","","","Blue 💙","Pink 💗"),
          ("Main weekend par kya choose karunga/karungi?"," बाहर घूमना","Ghar par chill","","","Outing ✨","Chill 🧸"),
          ("Mujhe kaunsa pet cute lagta hai?","Cat","Dog","","","Cat 🐱","Dog 🐶"),
          ("Mera favourite season?","Winter","Rainy","","","Winter ❄️","Rainy 🌧️"),
          ("Main kya peena pasand karunga/karungi?","Cold coffee","Milkshake","","","Cold coffee 🧋","Milkshake 🍓"),
          ("Meri superpower kya hoti?","Flying","Invisible hona","","","Flying 🪽","Invisible 👻"),
          ("Perfect day kaisa hoga?","Adventure","Lazy day","","","Adventure 🌈","Lazy day ☁️"),
        ]
        for i,q in enumerate(samples):
            con.execute("""INSERT INTO questions(prompt,option_a,option_b,image_a,image_b,caption_a,caption_b,sort_order)
            VALUES(?,?,?,?,?,?,?,?)""", (*q,i))
    con.commit()
    con.close()

def settings():
    con=db()
    data={r["key"]:r["value"] for r in con.execute("SELECT key,value FROM settings")}
    con.close()
    return data

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin_id"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

def save_upload(field):
    f=request.files.get(field)
    if not f or not f.filename:
        return None
    ext=f.filename.rsplit(".",1)[-1].lower() if "." in f.filename else ""
    if ext not in ALLOWED:
        flash("Image format PNG, JPG, WEBP ya GIF hona chahiye.", "error")
        return None
    name=secure_filename(f.filename)
    filename=secrets.token_hex(8)+"_"+name
    f.save(os.path.join(UPLOAD_DIR,filename))
    return filename

@app.route("/")
def home():
    return render_template("home.html", s=settings())

@app.route("/quiz/start", methods=["POST"])
def quiz_start():
    name=(request.form.get("player_name") or "").strip()[:24]
    if not name:
        flash("Pehle naam likho 😊", "error")
        return redirect(url_for("home"))
    con=db()
    limit=max(1,min(30,int(settings().get("questions_per_quiz","10") or 10)))
    qs=con.execute("SELECT * FROM questions WHERE active=1 ORDER BY sort_order,id LIMIT ?",(limit,)).fetchall()
    con.close()
    if not qs:
        flash("Abhi quiz questions available nahi hain.", "error")
        return redirect(url_for("home"))
    session["quiz_name"]=name
    session["quiz_ids"]=[q["id"] for q in qs]
    session["quiz_index"]=0
    session["quiz_score"]=0
    session["quiz_answers"]=[]
    session["score_saved"]=False
    return redirect(url_for("quiz_question"))

@app.route("/quiz")
def quiz_question():
    ids=session.get("quiz_ids",[])
    idx=session.get("quiz_index",0)
    if not ids or idx>=len(ids):
        return redirect(url_for("quiz_result"))
    con=db()
    q=con.execute("SELECT * FROM questions WHERE id=? AND active=1",(ids[idx],)).fetchone()
    con.close()
    if not q:
        session["quiz_index"]=idx+1
        return redirect(url_for("quiz_question"))
    return render_template("question.html",s=settings(),q=q,index=idx+1,total=len(ids))

@app.route("/quiz/answer", methods=["POST"])
def quiz_answer():
    ids=session.get("quiz_ids",[])
    idx=session.get("quiz_index",0)
    if not ids or idx>=len(ids):
        return redirect(url_for("quiz_result"))
    choice=request.form.get("choice")
    if choice not in ("a","b"):
        return redirect(url_for("quiz_question"))
    con=db()
    row=con.execute("SELECT correct_option FROM questions WHERE id=?",(ids[idx],)).fetchone()
    con.close()
    if row and row["correct_option"] == choice:
        session["quiz_score"]=session.get("quiz_score",0)+1
    answers=session.get("quiz_answers",[])
    answers.append(choice)
    session["quiz_answers"]=answers
    session["quiz_index"]=idx+1
    return redirect(url_for("quiz_question"))

@app.route("/result")
def quiz_result():
    ids=session.get("quiz_ids",[])
    if not ids:
        return redirect(url_for("home"))
    # Score is based on the correct option selected by the quiz creator.
    score=session.get("quiz_score",0)
    total=len(ids)
    name=session.get("quiz_name","Friend")
    if not session.get("score_saved"):
        con=db()
        con.execute("INSERT INTO scores(player_name,score,total) VALUES(?,?,?)",(name,score,total))
        con.commit(); con.close()
        session["score_saved"]=True
    return render_template("result.html",s=settings(),name=name,score=score,total=total)

@app.route("/leaderboard")
def leaderboard():
    con=db()
    rows=con.execute("SELECT player_name,score,total,created_at FROM scores ORDER BY id DESC LIMIT 20").fetchall()
    con.close()
    return render_template("leaderboard.html",s=settings(),rows=rows)

@app.route("/admin")
@admin_required
def admin():
    con=db()
    questions=con.execute("SELECT * FROM questions ORDER BY sort_order,id").fetchall()
    scores=con.execute("SELECT * FROM scores ORDER BY id DESC LIMIT 10").fetchall()
    con.close()
    return render_template("admin.html",s=settings(),questions=questions,scores=scores)

@app.route("/admin/setup", methods=["GET","POST"])
def admin_setup():
    con = db()
    exists = con.execute("SELECT COUNT(*) FROM admins").fetchone()[0]
    con.close()

    if exists:
        return redirect(url_for("admin_login"))

    setup_key = os.environ.get("ADMIN_SETUP_KEY")

    if not setup_key:
        return "Admin setup is disabled.", 403

    if request.method == "POST":
        entered_key = request.form.get("setup_key", "")

        if not secrets.compare_digest(entered_key, setup_key):
            flash("Invalid setup key.", "error")
            return redirect(url_for("admin_setup"))

        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        if len(username) < 3 or len(password) < 12:
            flash("Username kam se kam 3 aur password kam se kam 12 characters ka rakho.", "error")
        else:
            con = db()
            con.execute(
                "INSERT INTO admins(username,password_hash) VALUES(?,?)",
                (username, generate_password_hash(password))
            )
            con.commit()
            con.close()

            flash("Admin account ban gaya. Ab login karo.", "success")
            return redirect(url_for("admin_login"))

    return render_template("admin_auth.html", s=settings(), setup=True)

@app.route("/admin/login", methods=["GET","POST"])
def admin_login():
    if request.method=="POST":
        con=db()
        row=con.execute("SELECT * FROM admins WHERE username=?",(request.form.get("username","").strip(),)).fetchone()
        con.close()
        if row and check_password_hash(row["password_hash"],request.form.get("password","")):
            session["admin_id"]=row["id"]
            return redirect(url_for("admin"))
        flash("Username ya password sahi nahi hai.","error")
    return render_template("admin_auth.html",s=settings(),setup=False)

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin/settings", methods=["POST"])
@admin_required
def update_settings():
    allowed=["site_name","tagline","welcome","intro","primary","background","accent","questions_per_quiz","result_title","result_message"]
    con=db()
    for key in allowed:
        value=(request.form.get(key) or "").strip()
        if key in ("site_name","tagline","welcome","intro","result_title","result_message"):
            value=value[:160]
        if key=="questions_per_quiz":
            try: value=str(max(1,min(30,int(value))))
            except: value="10"
        if key in ("primary","background","accent") and (len(value)!=7 or not value.startswith("#")):
            continue
        con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,value))
    con.commit(); con.close()
    flash("Website settings save ho gayi!","success")
    return redirect(url_for("admin"))

@app.route("/admin/question/add", methods=["POST"])
@admin_required
def add_question():
    prompt=(request.form.get("prompt") or "").strip()
    a=(request.form.get("option_a") or "").strip()
    b=(request.form.get("option_b") or "").strip()
    if not prompt or not a or not b:
        flash("Question aur dono options bharna zaroori hai.","error")
        return redirect(url_for("admin"))
    ia=save_upload("image_a") or ""
    ib=save_upload("image_b") or ""
    ca=(request.form.get("caption_a") or "Option A").strip()[:50]
    cb=(request.form.get("caption_b") or "Option B").strip()[:50]
    con=db()
    correct=request.form.get("correct_option","a")
    if correct not in ("a","b"): correct="a"
    con.execute("INSERT INTO questions(prompt,option_a,option_b,image_a,image_b,caption_a,caption_b,correct_option,sort_order) VALUES(?,?,?,?,?,?,?,?,?)",
                (prompt[:220],a[:100],b[:100],ia,ib,ca,cb,correct,con.execute("SELECT COUNT(*) FROM questions").fetchone()[0]))
    con.commit(); con.close()
    flash("Question add ho gaya!","success")
    return redirect(url_for("admin"))

@app.route("/admin/question/<int:qid>/delete", methods=["POST"])
@admin_required
def delete_question(qid):
    con=db(); con.execute("DELETE FROM questions WHERE id=?",(qid,)); con.commit(); con.close()
    flash("Question delete ho gaya.","success")
    return redirect(url_for("admin"))

@app.route("/admin/question/<int:qid>/toggle", methods=["POST"])
@admin_required
def toggle_question(qid):
    con=db()
    con.execute("UPDATE questions SET active=CASE WHEN active=1 THEN 0 ELSE 1 END WHERE id=?",(qid,))
    con.commit(); con.close()
    return redirect(url_for("admin"))

@app.route("/admin/leaderboard/clear", methods=["POST"])
@admin_required
def clear_scores():
    con=db(); con.execute("DELETE FROM scores"); con.commit(); con.close()
    flash("Scoreboard clear kar diya.","success")
    return redirect(url_for("admin"))

@app.route("/health")
def health():
    return jsonify(status="ok")

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
