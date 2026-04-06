from flask import Flask, render_template, request, jsonify, session, redirect
from werkzeug.security import generate_password_hash, check_password_hash
import json
import os
import uuid
from datetime import datetime

# ── アプリ設定 ────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = "mysite-secret-key-2024"
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50MB

DATA_FILE     = "data.json"
UPLOAD_FOLDER = os.path.join("static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOW_IMG = {"png", "jpg", "jpeg", "gif", "webp"}
ALLOW_VID = {"mp4", "webm", "mov"}
ALLOW_ALL = ALLOW_IMG | ALLOW_VID


# ── ヘルパー ──────────────────────────────────────────────────
def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")

def ext(filename):
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

def is_video(filename):
    return ext(filename) in ALLOW_VID

def load():
    if not os.path.exists(DATA_FILE):
        default = {
            "users": [],
            "pages": {
                "home": {
                    "title": "ホーム",
                    "content": "ようこそ！このサイトへ。\n左のメニューからページを切り替えられます。"
                },
                "about": {
                    "title": "このサイトについて",
                    "content": "このサイトについての説明をここに書いてください。"
                },
                "contact": {
                    "title": "お問い合わせ",
                    "content": "Discordかコメント欄からお気軽にどうぞ！"
                }
            },
            "threads":  [],
            "comments": [],
            "discord":  "https://discord.gg/your-invite-code"
        }
        save(default)
        return default
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_user():
    uid = session.get("uid")
    if not uid:
        return None
    data = load()
    for u in data["users"]:
        if u["id"] == uid:
            return u
    return None


# ── ページルート ──────────────────────────────────────────────
@app.route("/")
def index():
    user = get_user()
    if not user:
        return redirect("/login")
    data = load()
    return render_template(
        "index.html",
        pages_json   = json.dumps(data["pages"],   ensure_ascii=False),
        discord_url  = data["discord"],
        username     = user["name"]
    )

@app.route("/login")
def login_page():
    if get_user():
        return redirect("/")
    return render_template("auth.html")

# ── 動作確認用（ブラウザで /ping を開くと OK と表示） ────────
@app.route("/ping")
def ping():
    return "OK - Flaskは正常に動いています！"


# ── 認証API ───────────────────────────────────────────────────
@app.route("/api/register", methods=["POST"])
def register():
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"ok": False, "msg": "データが送られていません"}), 400

    name  = str(body.get("name",  "")).strip()
    email = str(body.get("email", "")).strip().lower()
    pw    = str(body.get("password", ""))

    if not name or not email or not pw:
        return jsonify({"ok": False, "msg": "すべての項目を入力してください"}), 400
    if len(name) < 2:
        return jsonify({"ok": False, "msg": "名前は2文字以上必要です"}), 400
    if "@" not in email:
        return jsonify({"ok": False, "msg": "正しいメールアドレスを入力してください"}), 400
    if len(pw) < 6:
        return jsonify({"ok": False, "msg": "パスワードは6文字以上必要です"}), 400

    data = load()
    for u in data["users"]:
        if u["name"].lower() == name.lower():
            return jsonify({"ok": False, "msg": "この名前はすでに使われています"}), 400
        if u["email"] == email:
            return jsonify({"ok": False, "msg": "このメールはすでに登録されています"}), 400

    new_user = {
        "id":       str(uuid.uuid4()),
        "name":     name,
        "email":    email,
        "password": generate_password_hash(pw),
        "joined":   now()
    }
    data["users"].append(new_user)
    save(data)
    session["uid"] = new_user["id"]
    return jsonify({"ok": True, "name": name})


@app.route("/api/login", methods=["POST"])
def login():
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"ok": False, "msg": "データが送られていません"}), 400

    email = str(body.get("email", "")).strip().lower()
    pw    = str(body.get("password", ""))

    if not email or not pw:
        return jsonify({"ok": False, "msg": "メールとパスワードを入力してください"}), 400

    data = load()
    for u in data["users"]:
        if u["email"] == email:
            if check_password_hash(u["password"], pw):
                session["uid"] = u["id"]
                return jsonify({"ok": True, "name": u["name"]})
            else:
                return jsonify({"ok": False, "msg": "パスワードが違います"}), 401

    return jsonify({"ok": False, "msg": "このメールアドレスは登録されていません"}), 401


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/me")
def me():
    user = get_user()
    if not user:
        return jsonify({"ok": False}), 401
    return jsonify({"ok": True, "name": user["name"], "email": user["email"]})


# ── ページ編集API ─────────────────────────────────────────────
@app.route("/api/page/<key>", methods=["POST"])
def save_page(key):
    if not get_user():
        return jsonify({"ok": False}), 401
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"ok": False}), 400
    data = load()
    data["pages"].setdefault(key, {})
    data["pages"][key]["title"]   = str(body.get("title",   ""))
    data["pages"][key]["content"] = str(body.get("content", ""))
    save(data)
    return jsonify({"ok": True})


# ── Discord API ───────────────────────────────────────────────
@app.route("/api/discord", methods=["POST"])
def save_discord():
    if not get_user():
        return jsonify({"ok": False}), 401
    body = request.get_json(silent=True)
    if not body or not body.get("url"):
        return jsonify({"ok": False}), 400
    data = load()
    data["discord"] = str(body["url"])
    save(data)
    return jsonify({"ok": True})


# ── スレッドAPI ───────────────────────────────────────────────
@app.route("/api/threads")
def get_threads():
    if not get_user():
        return jsonify({"ok": False}), 401
    data = load()
    return jsonify({"ok": True, "threads": data.get("threads", [])})


@app.route("/api/threads", methods=["POST"])
def create_thread():
    user = get_user()
    if not user:
        return jsonify({"ok": False}), 401
    body = request.get_json(silent=True)
    if not body or not str(body.get("title", "")).strip():
        return jsonify({"ok": False, "msg": "タイトルを入力してください"}), 400
    thread = {
        "id":        str(uuid.uuid4())[:8],
        "title":     str(body["title"])[:80],
        "author":    user["name"],
        "content":   str(body.get("content", "")),
        "timestamp": now(),
        "replies":   [],
        "media":     []
    }
    data = load()
    data.setdefault("threads", []).append(thread)
    save(data)
    return jsonify({"ok": True, "thread": thread})


@app.route("/api/threads/<tid>")
def get_thread(tid):
    if not get_user():
        return jsonify({"ok": False}), 401
    data = load()
    for t in data.get("threads", []):
        if t["id"] == tid:
            return jsonify({"ok": True, "thread": t})
    return jsonify({"ok": False, "msg": "見つかりません"}), 404


@app.route("/api/threads/<tid>", methods=["DELETE"])
def delete_thread(tid):
    if not get_user():
        return jsonify({"ok": False}), 401
    data = load()
    data["threads"] = [t for t in data.get("threads", []) if t["id"] != tid]
    save(data)
    return jsonify({"ok": True})


@app.route("/api/threads/<tid>/reply", methods=["POST"])
def add_reply(tid):
    user = get_user()
    if not user:
        return jsonify({"ok": False}), 401
    body = request.get_json(silent=True)
    if not body or not str(body.get("content", "")).strip():
        return jsonify({"ok": False, "msg": "返信内容を入力してください"}), 400
    reply = {
        "id":        str(uuid.uuid4())[:8],
        "author":    user["name"],
        "content":   str(body["content"])[:1000],
        "timestamp": now(),
        "media":     []
    }
    data = load()
    for t in data.get("threads", []):
        if t["id"] == tid:
            t.setdefault("replies", []).append(reply)
            save(data)
            return jsonify({"ok": True, "reply": reply})
    return jsonify({"ok": False}), 404


@app.route("/api/threads/<tid>/reply/<rid>", methods=["DELETE"])
def delete_reply(tid, rid):
    if not get_user():
        return jsonify({"ok": False}), 401
    data = load()
    for t in data.get("threads", []):
        if t["id"] == tid:
            t["replies"] = [r for r in t.get("replies", []) if r["id"] != rid]
            save(data)
            return jsonify({"ok": True})
    return jsonify({"ok": False}), 404


# ── ファイルアップロードAPI ────────────────────────────────────
@app.route("/api/upload", methods=["POST"])
def upload():
    if not get_user():
        return jsonify({"ok": False}), 401
    if "file" not in request.files:
        return jsonify({"ok": False, "msg": "ファイルがありません"}), 400
    f = request.files["file"]
    if not f.filename or ext(f.filename) not in ALLOW_ALL:
        return jsonify({"ok": False, "msg": "jpg/png/gif/webp/mp4/mov のみ対応"}), 400
    fname = str(uuid.uuid4())[:12] + "." + ext(f.filename)
    f.save(os.path.join(UPLOAD_FOLDER, fname))
    return jsonify({"ok": True, "url": f"/static/uploads/{fname}", "is_video": is_video(fname)})


@app.route("/api/threads/<tid>/media", methods=["POST"])
def thread_media(tid):
    user = get_user()
    if not user:
        return jsonify({"ok": False}), 401
    if "file" not in request.files:
        return jsonify({"ok": False}), 400
    f = request.files["file"]
    if not f.filename or ext(f.filename) not in ALLOW_ALL:
        return jsonify({"ok": False}), 400
    fname = str(uuid.uuid4())[:12] + "." + ext(f.filename)
    f.save(os.path.join(UPLOAD_FOLDER, fname))
    url = f"/static/uploads/{fname}"
    rid = request.form.get("reply_id", "")
    data = load()
    for t in data.get("threads", []):
        if t["id"] == tid:
            target = t
            if rid:
                for r in t.get("replies", []):
                    if r["id"] == rid:
                        target = r
                        break
            target.setdefault("media", []).append({"url": url, "is_video": is_video(fname)})
            save(data)
            return jsonify({"ok": True, "url": url, "is_video": is_video(fname)})
    return jsonify({"ok": False}), 404


# ── コメントAPI ───────────────────────────────────────────────
@app.route("/api/comments")
def get_comments():
    if not get_user():
        return jsonify({"ok": False}), 401
    data = load()
    return jsonify({"ok": True, "comments": data.get("comments", [])})


@app.route("/api/comments", methods=["POST"])
def post_comment():
    user = get_user()
    if not user:
        return jsonify({"ok": False}), 401
    body = request.get_json(silent=True)
    if not body or not str(body.get("text", "")).strip():
        return jsonify({"ok": False, "msg": "コメントを入力してください"}), 400
    comment = {
        "id":        str(uuid.uuid4())[:8],
        "name":      user["name"],
        "text":      str(body["text"])[:500],
        "timestamp": now()
    }
    data = load()
    data.setdefault("comments", []).append(comment)
    save(data)
    return jsonify({"ok": True, "comment": comment})


@app.route("/api/comments/<cid>", methods=["DELETE"])
def delete_comment(cid):
    if not get_user():
        return jsonify({"ok": False}), 401
    data = load()
    data["comments"] = [c for c in data.get("comments", []) if c["id"] != cid]
    save(data)
    return jsonify({"ok": True})


if __name__ == "__main__":
    print("=" * 50)
    print("サーバー起動中...")
    print("ブラウザで http://localhost:5000 を開いてください")
    print("動作確認: http://localhost:5000/ping")
    print("=" * 50)
    app.run(host="0.0.0.0", port=5000, debug=True)