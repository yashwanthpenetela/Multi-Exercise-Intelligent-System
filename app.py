"""Flask web application.

Modes:
  * Video upload: annotated video, session summary and coaching report
  * Live camera: browser streams webcam frames, the server returns real-time analysis
  * Photo: single-image exercise recognition and form check
Plus model selection/comparison and workout history.
"""
import base64
import logging
import os
import threading
import time
import uuid

import cv2
import numpy as np
import requests
from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename

import config
from services import history
from services.analyzer import SessionAnalyzer
from services.coaching_service import PROVIDERS, CoachingService, ProviderError
from services.exercise_classifier import ModelRegistry
from services.pose_detector import POSE_CONNECTIONS
from services.video_processor import VideoProcessor

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")

app = Flask(__name__)
app.config["SECRET_KEY"] = config.FLASK_SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_MB * 1024 * 1024

config.UPLOAD_DIR.mkdir(exist_ok=True)
config.OUTPUT_DIR.mkdir(exist_ok=True)

MODELS = ModelRegistry()
for err in MODELS.errors:
    log.error(err)
log.info("Models loaded: %s (default: %s)", list(MODELS.models), MODELS.default)
COACH = CoachingService()
IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "bmp", "webp"}


# ----------------------------------------------------------------------------- helpers
def _ext(filename):
    return filename.rsplit(".", 1)[1].lower() if "." in filename else ""


def _model_from_request():
    key, artifact = MODELS.get(request.values.get("model"))
    if artifact is None:
        abort(503, description=MODELS.errors[0] if MODELS.errors else "No model available.")
    return key, artifact


def _body_weight():
    try:
        w = float(request.values.get("weight", config.DEFAULT_BODY_WEIGHT_KG))
        return w if 20 <= w <= 300 else config.DEFAULT_BODY_WEIGHT_KG
    except ValueError:
        return config.DEFAULT_BODY_WEIGHT_KG


def _decode_image(data):
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        abort(400, description="Could not read the image.")
    return frame


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(503)
def json_error(err):
    return jsonify(error=err.description), err.code


@app.errorhandler(413)
def too_large(_):
    return jsonify(error=f"File too large. Maximum size is {config.MAX_UPLOAD_MB} MB."), 413


# ----------------------------------------------------------------------------- pages / info
FRONTEND_DIST = config.BASE_DIR / "frontend" / "dist"


@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def frontend(path):
    """Serve the built React app; unknown paths fall back to index.html (client-side routing)."""
    if path.startswith(("api/", "outputs/", "reports/")):
        abort(404, description="Not found.")
    if not (FRONTEND_DIST / "index.html").exists():
        return ("React frontend not built. Run: cd frontend && npm install && npm run build", 503)
    if path and (FRONTEND_DIST / path).is_file():
        return send_from_directory(FRONTEND_DIST, path)
    return send_from_directory(FRONTEND_DIST, "index.html")


@app.route("/api/health")
def health():
    return jsonify(
        models=list(MODELS.models),
        default_model=MODELS.default,
        model_errors=MODELS.errors,
        coaching_providers=[name for name, _ in COACH.providers] or ["Built-in rules"],
        live_sessions=len(LIVE_SESSIONS),
    )


@app.route("/api/models")
def models_info():
    return jsonify(
        default=MODELS.default,
        models={k: {kk: vv for kk, vv in a["metrics"].items() if kk != "classification_report"}
                for k, a in MODELS.models.items()},
        classes=next(iter(MODELS.models.values()))["classes"] if MODELS.models else [],
    )


@app.route("/reports/<path:filename>")
def reports(filename):
    return send_from_directory(config.MODELS_DIR / "reports", filename)


@app.route("/outputs/<path:filename>")
def outputs(filename):
    return send_from_directory(config.OUTPUT_DIR, filename)


# ----------------------------------------------------------------------------- video upload
@app.route("/api/analyze", methods=["POST"])
def analyze():
    key, artifact = _model_from_request()
    file = request.files.get("video")
    if file is None or file.filename == "":
        return jsonify(error="No video file was uploaded."), 400
    if _ext(file.filename) not in config.ALLOWED_EXTENSIONS:
        return jsonify(error=f"Unsupported file type. Allowed: {', '.join(sorted(config.ALLOWED_EXTENSIONS))}"), 400

    job_id = uuid.uuid4().hex
    upload_path = config.UPLOAD_DIR / f"{job_id}.{_ext(secure_filename(file.filename))}"
    output_name = f"{job_id}.mp4"
    file.save(upload_path)
    try:
        processor = VideoProcessor(artifact, key, body_weight_kg=_body_weight())
        summary = processor.process(upload_path, config.OUTPUT_DIR / output_name)
    except Exception as exc:
        log.exception("Processing failed")
        return jsonify(error=f"Video processing failed: {exc}"), 500
    finally:
        upload_path.unlink(missing_ok=True)

    coaching = COACH.generate(summary)
    history.save("video", summary, coaching)
    return jsonify(video_url=f"/outputs/{output_name}", summary=summary, coaching=coaching)


# ----------------------------------------------------------------------------- photo
@app.route("/api/image", methods=["POST"])
def analyze_image():
    key, artifact = _model_from_request()
    file = request.files.get("image")
    if file is None or _ext(file.filename) not in IMAGE_EXTENSIONS:
        return jsonify(error=f"Upload an image ({', '.join(sorted(IMAGE_EXTENSIONS))})."), 400
    frame = _decode_image(file.read())
    analyzer = SessionAnalyzer(artifact, key, static_image=True)
    try:
        result = analyzer.process(frame, 0.0)
        analyzer.annotate(frame, result)
    finally:
        analyzer.close()
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
    result.pop("landmarks", None)
    result["image"] = "data:image/jpeg;base64," + base64.b64encode(buf).decode()
    result["model"] = artifact["metrics"]["model"]
    return jsonify(result)


# ----------------------------------------------------------------------------- live camera
class LiveSession:
    def __init__(self, artifact, key, weight):
        self.analyzer = SessionAnalyzer(artifact, key, body_weight_kg=weight)
        self.lock = threading.Lock()
        self.started = time.monotonic()
        self.last_seen = self.started


LIVE_SESSIONS = {}
LIVE_LOCK = threading.Lock()


def _cleanup_live_sessions():
    now = time.monotonic()
    with LIVE_LOCK:
        stale = [sid for sid, s in LIVE_SESSIONS.items()
                 if now - s.last_seen > config.LIVE_SESSION_TIMEOUT_SECONDS]
        for sid in stale:
            LIVE_SESSIONS.pop(sid).analyzer.close()


def _get_live(sid):
    with LIVE_LOCK:
        session = LIVE_SESSIONS.get(sid)
    if session is None:
        abort(404, description="Live session not found or expired. Start again.")
    return session


@app.route("/api/live/start", methods=["POST"])
def live_start():
    _cleanup_live_sessions()
    key, artifact = _model_from_request()
    sid = uuid.uuid4().hex
    with LIVE_LOCK:
        LIVE_SESSIONS[sid] = LiveSession(artifact, key, _body_weight())
    return jsonify(session_id=sid, model=artifact["metrics"]["model"], connections=POSE_CONNECTIONS)


@app.route("/api/live/frame", methods=["POST"])
def live_frame():
    session = _get_live(request.values.get("session_id"))
    file = request.files.get("frame")
    if file is None:
        return jsonify(error="No frame."), 400
    frame = _decode_image(file.read())
    with session.lock:
        session.last_seen = time.monotonic()
        result = session.analyzer.process(frame, session.last_seen - session.started)
    return jsonify(result)


@app.route("/api/live/stop", methods=["POST"])
def live_stop():
    sid = request.values.get("session_id")
    with LIVE_LOCK:
        session = LIVE_SESSIONS.pop(sid, None)
    if session is None:
        return jsonify(error="Live session not found or expired."), 404
    with session.lock:
        summary = session.analyzer.summary()
        session.analyzer.close()
    coaching = COACH.generate(summary)
    if summary["frames_with_pose"]:
        history.save("live", summary, coaching)
    return jsonify(summary=summary, coaching=coaching)


# ----------------------------------------------------------------------------- AI coach settings
# The server only listens on 127.0.0.1, so keys can only be set from this computer.
def _provider_arg():
    provider = (request.get_json(silent=True) or {}).get("provider") or request.values.get("provider")
    if provider not in PROVIDERS:
        abort(400, description=f"Unknown provider. Use one of: {', '.join(PROVIDERS)}.")
    return provider


@app.route("/api/settings/ai", methods=["GET"])
def ai_status():
    return jsonify(COACH.status())


@app.route("/api/settings/ai", methods=["POST"])
def ai_save_key():
    provider = _provider_arg()
    key = (request.get_json(silent=True) or {}).get("api_key") or request.values.get("api_key")
    try:
        COACH.save_key(provider, key)
        result = COACH.test(provider)
    except (ProviderError, requests.RequestException) as exc:
        return jsonify(error=str(exc), status=COACH.status()), 400
    return jsonify(ok=True, test=result, status=COACH.status())


@app.route("/api/settings/ai/test", methods=["POST"])
def ai_test():
    provider = _provider_arg()
    if not COACH.key(provider):
        return jsonify(error="No key saved for this provider."), 400
    try:
        return jsonify(ok=True, test=COACH.test(provider), status=COACH.status())
    except (ProviderError, requests.RequestException) as exc:
        return jsonify(error=str(exc), status=COACH.status()), 400


@app.route("/api/settings/ai", methods=["DELETE"])
def ai_remove_key():
    COACH.remove_key(_provider_arg())
    return jsonify(ok=True, status=COACH.status())


# ----------------------------------------------------------------------------- history
@app.route("/api/history", methods=["GET", "DELETE"])
def history_api():
    if request.method == "DELETE":
        history.clear()
        return jsonify(ok=True)
    return jsonify(history=history.load())


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))  # not 5000: macOS AirPlay Receiver uses it
    log.info("Open http://127.0.0.1:%d", port)
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
