"""Tests for the session analyzer, model registry and API, with pose detection stubbed out."""
import io
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
from services import analyzer as analyzer_mod  # noqa: E402
from services.exercise_classifier import ModelRegistry  # noqa: E402

needs_models = pytest.mark.skipif(
    not (config.MODELS_DIR / "random_forest.joblib").exists(), reason="trained models not present")


def _leg(knee_angle):
    """Side-view leg points with the given knee angle (hip above knee, shin vertical)."""
    knee, ankle = (0.0, 100.0), (0.0, 150.0)
    a = math.radians(knee_angle)
    hip = (knee[0] + 50 * math.sin(a), knee[1] + 50 * math.cos(a))  # angle measured from shin
    return dict(shoulder=(hip[0] - 10, hip[1] - 60), elbow=(hip[0] + 20, hip[1] - 60),
                wrist=(hip[0] + 45, hip[1] - 60), hip=hip, knee=knee, ankle=ankle, foot=(15, 150))


class FakePose:
    def __init__(self, *a, **k):
        self.queue = []

    body = {}

    def detect(self, frame):
        if not self.queue:
            return None, None
        item = self.queue.pop(0)
        points, self.body = item if isinstance(item, tuple) else (item, {})
        return "left", points

    def landmarks(self):
        return []

    def body_points(self, shape):
        return self.body

    def draw(self, frame):
        return frame

    def close(self):
        pass


@needs_models
def test_registry_loads_three_models_and_best_default():
    reg = ModelRegistry()
    assert set(reg.models) == {"random_forest", "svm", "gradient_boosting"}
    assert reg.default in reg.models
    key, art = reg.get("does-not-exist")
    assert key == reg.default and art is not None


@needs_models
def test_analyzer_counts_reps_and_builds_summary(monkeypatch):
    monkeypatch.setattr(analyzer_mod, "PoseDetector", FakePose)
    _, art = ModelRegistry().get("random_forest")
    an = analyzer_mod.SessionAnalyzer(art, "random_forest", body_weight_kg=80)
    # Force the exercise so the test only checks counting/summary logic.
    an.classifier.predict = lambda *a: ("Squats", 0.9, {"Squats": 0.9, "Push Ups": 0.05, "Jumping Jacks": 0.05})

    cycle = [175, 140, 100, 80, 50, 80, 120, 170]  # 50° triggers "Squat too deep" in the first rep
    cycle2 = [175, 140, 80, 120, 170]
    angles = cycle + cycle2
    an.pose.queue = [_leg(k) for k in angles]
    frame = np.zeros((10, 10, 3), np.uint8)
    for i in range(len(angles) + 1):  # final frame has no pose
        an.process(frame, i * 0.4)

    s = an.summary()
    assert s["total_repetitions"] == 2
    assert [r["errors"] for r in s["rep_log"]] == [["Squat too deep"], []]
    assert "Squat too deep" in s["form_cues"]
    assert s["form_score"] == 50
    assert s["exercise_stats"]["Squats"]["good_reps"] == 1
    assert s["frames_with_pose"] == len(angles)
    assert s["calories"] > 0
    assert all(r["duration"] > 0 for r in s["rep_log"])


@needs_models
def test_api_endpoints(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HISTORY_PATH", tmp_path / "history.jsonl")
    import cv2
    from app import app

    c = app.test_client()
    assert c.get("/api/health").status_code == 200
    models = c.get("/api/models").json
    assert len(models["models"]) == 3 and models["default"] in models["models"]

    # Live session lifecycle with a blank frame (no person).
    sid = c.post("/api/live/start", data={"model": "svm"}).json["session_id"]
    ok, buf = cv2.imencode(".jpg", np.zeros((120, 160, 3), np.uint8))
    r = c.post("/api/live/frame", data={"session_id": sid, "frame": (io.BytesIO(buf.tobytes()), "f.jpg")},
               content_type="multipart/form-data")
    assert r.status_code == 200 and r.json["pose"] is False
    stop = c.post("/api/live/stop", data={"session_id": sid}).json
    assert stop["summary"]["frames_total"] == 1 and "report" in stop["coaching"]
    assert c.post("/api/live/stop", data={"session_id": sid}).status_code == 404

    # Photo endpoint.
    r = c.post("/api/image", data={"image": (io.BytesIO(buf.tobytes()), "p.jpg")}, content_type="multipart/form-data")
    assert r.status_code == 200 and r.json["image"].startswith("data:image/jpeg;base64,")

    # History is empty (blank sessions are not saved) and can be cleared.
    assert c.get("/api/history").json["history"] == []
    assert c.delete("/api/history").json["ok"] is True


# --- Posture-aware classification: regression test for side-view squats --------------
def _stick(torso, thigh, shin, foot, uarm, farm):
    def step(p, deg, length):
        a = math.radians(deg)
        return (p[0] + length * math.cos(a), p[1] + length * math.sin(a))
    hip = (300.0, 300.0)
    sh = step(hip, torso, 100); el = step(sh, uarm, 60); wr = step(el, farm, 55)
    kn = step(hip, thigh, 90); an = step(kn, shin, 85); ft = step(an, foot, 30)
    return dict(shoulder=sh, elbow=el, wrist=wr, hip=hip, knee=kn, ankle=an, foot=ft)


POSES = [  # (description, stick figure, expected) — image coords, 0° = right, 90° = down
    ("squat side standing", _stick(-90, 90, 90, 0, 0, 0), "Squats"),
    ("squat side half", _stick(-70, 40, 110, 0, 0, 0), "Squats"),
    ("squat side deep", _stick(-55, 5, 115, 0, 0, 0), "Squats"),
    ("squat side arms down", _stick(-65, 30, 110, 0, 95, 95), "Squats"),
    ("push-up side top", _stick(-5, 178, 178, 105, 90, 90), "Push Ups"),
    ("push-up side bottom", _stick(-3, 178, 178, 105, 170, 95), "Push Ups"),
    ("jumping jack arms up", _stick(-90, 100, 100, 75, -80, -80), "Jumping Jacks"),
    ("jumping jack arms down", _stick(-90, 92, 92, 75, 100, 100), "Jumping Jacks"),
]


@needs_models
@pytest.mark.parametrize("model_key", ["random_forest", "svm", "gradient_boosting"])
def test_posture_aware_classification(model_key):
    from services.angle_calculator import compute_features
    from services.exercise_classifier import ExerciseClassifier

    _, art = ModelRegistry().get(model_key)
    wrong = []
    for name, pts, expected in POSES:
        clf = ExerciseClassifier(art, window=1)
        feats = compute_features(pts, "left")
        label, _, _ = clf.predict(feats, analyzer_mod.body_metrics(pts, {}, feats))
        if label != expected:
            wrong.append(f"{name}: got {label}")
    assert not wrong, wrong


@needs_models
def test_ai_settings_rejects_bad_key_without_saving(tmp_path, monkeypatch):
    from services import coaching_service as cs
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    monkeypatch.setattr(config, "GROQ_API_KEY", "")

    class Resp:
        status_code = 401
        def json(self):
            return {"error": {"message": "Invalid API Key"}}
    monkeypatch.setattr(cs.requests, "get", lambda *a, **k: Resp())

    from app import app
    c = app.test_client()
    st = c.get("/api/settings/ai").json
    assert st["groq"]["configured"] is False and st["active"] == "Built-in rules"
    r = c.post("/api/settings/ai", json={"provider": "groq", "api_key": "gsk_fake_key_123456"})
    assert r.status_code == 400 and "rejected" in r.json["error"]
    assert not (tmp_path / ".env").exists() and config.GROQ_API_KEY == ""
    assert c.post("/api/settings/ai", json={"provider": "nope", "api_key": "x"}).status_code == 400


# --- Open-set recognition and rule-based biceps curls ----------------------------------
def _body(pts, leg_visibility):
    """Both sides at the same coordinates (side view), with the given leg visibility."""
    body = {}
    for s in ("left", "right"):
        for part in ("shoulder", "elbow", "wrist", "hip"):
            body[f"{s}_{part}"] = (*pts[part], 0.9)
        for part in ("knee", "ankle"):
            body[f"{s}_{part}"] = (*pts[part], leg_visibility)
    return body


def _run(monkeypatch, frames, step=0.1, label="Squats"):
    monkeypatch.setattr(analyzer_mod, "PoseDetector", FakePose)
    _, art = ModelRegistry().get("random_forest")
    an = analyzer_mod.SessionAnalyzer(art, "random_forest")
    clf = an.classifier

    def fake_predict(features, metrics):  # fixed label, real posture gating
        clf.last_allowed = clf.allowed_classes(features, metrics)
        return label, 0.9, {label: 0.9}
    clf.predict = fake_predict
    an.pose.queue = list(frames)
    frame = np.zeros((1000, 1000, 3), np.uint8)
    return an, [an.process(frame, i * step) for i in range(len(frames))]


@needs_models
def test_kneeling_curl_with_legs_out_of_frame_is_a_curl_not_a_squat(monkeypatch):
    # The reported case: kneeling one-arm curl, legs cut off, the model says "Squats".
    farm = [90, 60, 20, -20, -60, -90, -60, -20, 20, 60] * 3   # forearm direction: down -> up -> down
    frames = []
    for f in farm:
        pts = _stick(-90, 0, 90, 0, 90, f)   # upper arm hanging straight down, knee bent 90°
        frames.append((pts, _body(pts, leg_visibility=0.1)))
    an, results = _run(monkeypatch, frames)
    assert results[-1]["exercise"] == "Biceps Curls"
    assert results[-1]["legs_visible"] is False
    assert an.counter.counts["Biceps Curls"] >= 2
    assert an.counter.counts["Squats"] == 0


@needs_models
def test_movement_that_does_not_match_the_label_is_unknown(monkeypatch):
    # Arm raised forward (not a curl) and bending, while knees and hips stay still.
    farm = [0, 30, 60, 90, 60, 30] * 4   # hands stay below the shoulders
    frames = []
    for f in farm:
        pts = _stick(-90, 90, 90, 0, 0, f)
        frames.append((pts, _body(pts, leg_visibility=0.9)))
    an, results = _run(monkeypatch, frames)
    assert results[-1]["exercise"] == config.UNKNOWN
    assert results[-1]["reps"] == 0 and results[-1]["cues"] == []
    assert sum(an.counter.counts.values()) == 0


@needs_models
def test_posture_that_fits_no_exercise_is_unknown(monkeypatch):
    # Kneeling upright with the legs out of frame and hands low: no supported exercise fits.
    pts = _stick(-90, 0, 90, 0, 90, 90)
    an, results = _run(monkeypatch, [(pts, _body(pts, leg_visibility=0.1))] * 3)
    assert results[-1]["exercise"] == config.UNKNOWN


@needs_models
def test_plank_rules_push_up_vs_sit_up_vs_bending_over():
    from services.angle_calculator import compute_features
    from services.exercise_classifier import ExerciseClassifier
    _, art = ModelRegistry().get()
    clf = ExerciseClassifier(art, window=1)
    cases = [
        ("push-up from the side", _stick(-5, 178, 178, 105, 90, 90), {"Push Ups"}),
        # Lying on the back, knees bent, hands behind the head (sit-up / crunch).
        ("sit-up", _stick(180, -45, 45, 0, 200, -20), set()),
        # Bending over to pick something up: torso horizontal, hips sharply bent.
        ("bending over", _stick(-5, 85, 90, 0, 90, 90), set()),
    ]
    for name, pts, expected in cases:
        feats = compute_features(pts, "left")
        assert clf.allowed_classes(feats, analyzer_mod.body_metrics(pts, {}, feats)) == expected, name


@needs_models
def test_photo_mode_labels_a_single_frame(monkeypatch):
    monkeypatch.setattr(analyzer_mod, "PoseDetector", FakePose)
    _, art = ModelRegistry().get()
    an = analyzer_mod.SessionAnalyzer(art, static_image=True)
    an.pose.queue = [_stick(-5, 178, 178, 105, 90, 90)]  # push-up plank
    r = an.process(np.zeros((1000, 1000, 3), np.uint8), 0.0)
    assert r["exercise"] == "Push Ups" and r["confidence"] > 0
