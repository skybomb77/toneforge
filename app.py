#!/usr/bin/env python3
"""ToneForge 音鍛 — AI 配樂引擎後端"""
import os, uuid, json, time, hashlib
from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import Flask, request, jsonify, send_file, abort
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
CORS(app)

# Config
BASE_DIR = Path(__file__).parent
UPLOAD_DIR = BASE_DIR / "output"
UPLOAD_DIR.mkdir(exist_ok=True)
app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{BASE_DIR / "toneforge.db"}'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB

db = SQLAlchemy(app)

# ── Models ──────────────────────────────────────────
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(64), nullable=False)
    plan = db.Column(db.String(20), default='free')  # free/pro/studio
    usage_today = db.Column(db.Integer, default=0)
    usage_total = db.Column(db.Integer, default=0)
    last_reset = db.Column(db.Date, default=datetime.utcnow)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Generation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    prompt = db.Column(db.Text)
    genre = db.Column(db.String(50))
    duration = db.Column(db.Integer)
    filename = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# ── Auth Helper ─────────────────────────────────────
def get_current_user():
    token = request.headers.get('Authorization', '').replace('Bearer ', '')
    if not token:
        return None
    try:
        uid = int(token.split('_')[-1])
        return User.query.get(uid)
    except:
        return None

def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "請先登入"}), 401
        return f(user, *args, **kwargs)
    return decorated

# ── Routes ──────────────────────────────────────────
@app.route("/")
def index():
    return jsonify({"service": "ToneForge 音鍛", "version": "1.0.0", "status": "running"})

@app.route("/health")
def health():
    return jsonify({"ok": True, "service": "toneforge"})

@app.route("/api/auth/register", methods=["POST"])
def register():
    data = request.json
    email = data.get('email', '').strip().lower()
    password = data.get('password', '')
    if not email or not password:
        return jsonify({"error": "請填寫所有欄位"}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "此信箱已註冊"}), 400
    pw_hash = hashlib.sha256(password.encode()).hexdigest()
    user = User(email=email, password_hash=pw_hash)
    db.session.add(user)
    db.session.commit()
    token = f"tf_{user.id}"
    return jsonify({"success": True, "token": token, "user": {"id": user.id, "email": user.email, "plan": user.plan}})

@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.json
    email = data.get('email', '').strip().lower()
    password = data.get('password', '')
    pw_hash = hashlib.sha256(password.encode()).hexdigest()
    user = User.query.filter_by(email=email, password_hash=pw_hash).first()
    if not user:
        return jsonify({"error": "帳號或密碼錯誤"}), 401
    token = f"tf_{user.id}"
    return jsonify({"success": True, "token": token, "user": {"id": user.id, "email": user.email, "plan": user.plan}})

@app.route("/api/me")
@require_auth
def me(user):
    limits = {"free": 10, "pro": 100, "studio": 500}
    limit = limits.get(user.plan, 10)
    return jsonify({
        "id": user.id, "email": user.email, "plan": user.plan,
        "usage_today": user.usage_today, "usage_total": user.usage_total,
        "limit": limit, "remaining": max(0, limit - user.usage_today)
    })

@app.route("/api/genres")
def get_genres():
    genres = [
        {"id": "pop", "name": "流行", "emoji": "🎵"},
        {"id": "rock", "name": "搖滾", "emoji": "🎸"},
        {"id": "classical", "name": "古典", "emoji": "🎹"},
        {"id": "jazz", "name": "爵士", "emoji": "🎷"},
        {"id": "electronic", "name": "電子", "emoji": "🎧"},
        {"id": "orchestral", "name": "管弦樂", "emoji": "🎻"},
        {"id": "hiphop", "name": "嘻哈", "emoji": "🥁"},
        {"id": "ambient", "name": "環境", "emoji": "🌿"},
    ]
    return jsonify(genres)

@app.route("/api/generate", methods=["POST"])
@require_auth
def generate(user):
    data = request.json
    prompt = data.get('prompt', '').strip()
    genre = data.get('genre', 'pop')
    duration = min(int(data.get('duration', 10)), 30)

    if not prompt:
        return jsonify({"error": "請輸入音樂描述"}), 400

    # Check limits
    limits = {"free": 10, "pro": 100, "studio": 500}
    limit = limits.get(user.plan, 10)
    if user.usage_today >= limit:
        return jsonify({"error": f"今日額度已用完（{limit}首）"}), 429

    # Generate music (stub — replace with MusicGen later)
    filename = f"tf_{uuid.uuid4().hex[:12]}.mp3"
    output_path = UPLOAD_DIR / filename

    # TODO: Replace with actual MusicGen inference
    # For now, create a placeholder
    try:
        _generate_music(prompt, genre, duration, output_path)
    except Exception as e:
        return jsonify({"error": f"生成失敗: {str(e)}"}), 500

    # Update usage
    user.usage_today += 1
    user.usage_total += 1
    db.session.commit()

    # Save record
    gen = Generation(user_id=user.id, prompt=prompt, genre=genre, duration=duration, filename=filename)
    db.session.add(gen)
    db.session.commit()

    return jsonify({
        "success": True,
        "title": f"{genre} 配樂",
        "audio_url": f"/api/audio/{filename}",
        "duration": f"{duration}s",
        "genre": genre,
        "remaining": limit - user.usage_today
    })

def _generate_music(prompt, genre, duration, output_path):
    """Generate music — stub implementation.
    Replace with actual MusicGen when available:
        from audiocraft.models import MusicGen
        model = MusicGen.get_pretrained('small')
        model.set_generation_params(duration=duration)
        wav = model.generate([prompt])
        # Save wav to mp3
    """
    # Placeholder: generate a silent MP3 for testing
    # In production, this calls MusicGen on the local AI engine
    import subprocess
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i",
        f"sine=frequency=440:duration={duration}",
        "-codec:a", "libmp3lame", "-qscale:a", "2",
        str(output_path)
    ], capture_output=True, check=True)

@app.route("/api/audio/<filename>")
def serve_audio(filename):
    path = UPLOAD_DIR / filename
    if not path.exists():
        abort(404)
    return send_file(str(path), mimetype='audio/mpeg')

@app.route("/api/history")
@require_auth
def history(user):
    gens = Generation.query.filter_by(user_id=user.id).order_by(Generation.created_at.desc()).limit(20).all()
    return jsonify([{
        "id": g.id, "prompt": g.prompt, "genre": g.genre,
        "duration": g.duration, "audio_url": f"/api/audio/{g.filename}",
        "created_at": g.created_at.isoformat()
    } for g in gens])

# ── Init ────────────────────────────────────────────
with app.app_context():
    db.create_all()

if __name__ == "__main__":
    print("🎵 ToneForge 後端啟動 → http://localhost:5001")
    app.run(host="0.0.0.0", port=5001, debug=True)
