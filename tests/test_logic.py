"""Unit tests for angle calculation, repetition counting, form detection and coaching fallback."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
from services.angle_calculator import compute_features, ground_angle, joint_angle, to_vector  # noqa: E402
from services.coaching_service import CoachingService  # noqa: E402
from services.form_detector import FormDetector  # noqa: E402
from services.repetition_counter import RepetitionCounter  # noqa: E402


def test_joint_angle_right_angle():
    assert joint_angle((1, 0), (0, 0), (0, 1)) == pytest.approx(90)


def test_joint_angle_straight_line():
    assert joint_angle((-1, 0), (0, 0), (1, 0)) == pytest.approx(180)


def test_joint_angle_is_folded_into_0_180():
    # Raw atan2 difference here is 270°, internal angle must be 90°.
    assert joint_angle((0, -1), (0, 0), (-1, 0)) == pytest.approx(90)


def test_ground_angle_vertical_and_horizontal():
    assert ground_angle((0, 0), (0, 1)) == pytest.approx(90)
    assert ground_angle((1, 0), (0, 0)) == pytest.approx(0)


def test_feature_vector_has_eleven_features_in_order():
    pts = dict(shoulder=(0, -50), elbow=(0, -20), wrist=(0, 5), hip=(0, 0),
               knee=(0, 45), ankle=(0, 87), foot=(14, 87))
    feats = compute_features(pts, "right")
    vec = to_vector(feats)
    assert len(vec) == 11
    assert vec[-1] == 1
    assert feats["Knee_Angle"] == pytest.approx(180)
    assert feats["Ankle_Angle"] == pytest.approx(90)


def _frames(angle_name, values):
    return [{angle_name: v} for v in values]


def test_squat_rep_counted_after_down_then_up():
    rc = RepetitionCounter()
    for f in _frames("Knee_Angle", [170, 120, 85, 80, 120, 165, 170, 85, 165]):
        rc.update("Squats", f)
    assert rc.counts["Squats"] == 2


def test_squat_partial_rep_not_counted():
    rc = RepetitionCounter()
    for f in _frames("Knee_Angle", [170, 120, 100, 120, 170]):
        rc.update("Squats", f)
    assert rc.counts["Squats"] == 0


def test_jumping_jack_rep():
    rc = RepetitionCounter()
    for f in _frames("Shoulder_Angle", [20, 100, 160, 100, 30]):
        rc.update("Jumping Jacks", f)
    assert rc.counts["Jumping Jacks"] == 1


def test_form_error_recorded_once_per_rep():
    fd = FormDetector()
    for _ in range(5):
        assert fd.check("Push Ups", {"Hip_Angle": 140}, rep_index=0) == ["Hip sagging"]
    fd.check("Push Ups", {"Hip_Angle": 140}, rep_index=1)
    fd.check("Push Ups", {"Hip_Angle": 175}, rep_index=2)
    assert fd.summary() == {"Push Ups": {"Hip sagging": 2}}


def test_jumping_jack_elbow_rule_only_when_arms_raised():
    fd = FormDetector()
    assert fd.check("Jumping Jacks", {"Elbow_Angle": 100, "Shoulder_Angle": 30}, 0) == []
    assert fd.check("Jumping Jacks", {"Elbow_Angle": 100, "Shoulder_Angle": 160}, 0) == ["Insufficient arm extension"]


def test_coaching_fallback_without_api_keys(monkeypatch):
    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    out = CoachingService().generate({"repetitions": {"Squats": 5}, "form_errors": {"Squats": {"Knee caving": 2}}})
    assert out["provider"] == "Built-in rules"
    assert "Squats" in out["report"] and "Knee caving" in out["report"]


# --- Form correction (extended rules) ------------------------------------------------
def test_partial_squat_detected_and_not_counted():
    rc = RepetitionCounter()
    events = [rc.update("Squats", {"Knee_Angle": a}) for a in [170, 140, 115, 110, 140, 168]]
    assert events[-1] == "partial"
    assert rc.counts["Squats"] == 0 and rc.partials["Squats"] == 1


def test_full_rep_is_not_partial():
    rc = RepetitionCounter()
    events = [rc.update("Push Ups", {"Elbow_Angle": a}) for a in [170, 120, 85, 120, 165]]
    assert events[-1] == "rep" and rc.partials["Push Ups"] == 0


def test_jumping_jack_partial_arms():
    rc = RepetitionCounter()
    events = [rc.update("Jumping Jacks", {"Shoulder_Angle": a}) for a in [20, 90, 100, 60, 30]]
    assert events[-1] == "partial"


def _pushup_metrics(hip_angle, hip_offset):
    return {"Hip_Angle": hip_angle, "hip_offset": hip_offset, "front_view": False}


def test_pushup_sag_vs_pike():
    fd = FormDetector()
    assert fd.check("Push Ups", _pushup_metrics(150, 0.08), 0) == ["Hip sagging"]
    assert fd.check("Push Ups", _pushup_metrics(150, -0.08), 1) == ["Hips too high"]
    assert fd.check("Push Ups", _pushup_metrics(172, 0.0), 2) == []


def test_squat_valgus_front_view_and_lean_side_view():
    fd = FormDetector()
    front = {"Knee_Angle": 100, "front_view": True, "knee_bent": True, "knee_ankle_ratio": 0.6}
    assert fd.check("Squats", front, 0) == ["Knees caving in"]
    side = {"Knee_Angle": 95, "front_view": False, "torso_tilt": 58}
    assert fd.check("Squats", side, 1) == ["Leaning too far forward"]
    assert fd.check("Squats", {"Knee_Angle": 55, "front_view": False, "torso_tilt": 30}, 2) == ["Squat too deep"]


def test_every_error_has_a_cue():
    from services.form_detector import CUES, PARTIAL_ERROR, cue
    for name in list(CUES) + list(PARTIAL_ERROR.values()):
        assert cue(name) and not cue(name).startswith("Review")


def test_model_picking_prefers_known_free_models(monkeypatch):
    monkeypatch.setattr(config, "GROQ_MODEL", "")
    monkeypatch.setattr(config, "GEMINI_MODEL", "")
    pick = CoachingService._pick
    assert pick("groq", ["whatever-small", "llama-3.3-70b-versatile"]) == "llama-3.3-70b-versatile"
    assert pick("groq", ["some-new-model"]) == "some-new-model"
    assert pick("gemini", ["gemini-2.0-flash", "gemini-3.0-flash", "gemini-3.5-pro-preview", "gemini-3.0-flash-lite"]) == "gemini-3.0-flash"
    assert pick("gemini", ["gemini-3.0-flash", "gemini-flash-latest"]) == "gemini-flash-latest"
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-2.0-flash")
    assert pick("gemini", ["gemini-2.0-flash", "gemini-3.0-flash"]) == "gemini-2.0-flash"


def test_biceps_curl_counted_per_arm_and_partial():
    c = RepetitionCounter()
    seq = [  # (left elbow, right elbow)
        (170, 170), (120, 170), (40, 170), (100, 170), (160, 170),   # left full rep
        (170, 120), (170, 40), (170, 160),                           # right full rep
        (90, 170), (160, 170),                                       # left partial
    ]
    events = [c.update("Biceps Curls", {"elbow_left": l, "elbow_right": r}) for l, r in seq]
    assert c.counts["Biceps Curls"] == 2 and c.partials["Biceps Curls"] == 1
    assert events.count("rep") == 2 and events.count("partial") == 1


def test_russian_twist_alternating_reps():
    c = RepetitionCounter()
    for v in [0.0, 0.4, 0.0, -0.4, 0.0, 0.4]:
        c.update("Russian Twists", {"twist_offset": v})
    assert c.counts["Russian Twists"] == 3


def test_curl_form_rules():
    f = FormDetector()
    assert f.check("Biceps Curls", {"curl_elbow": 60, "curl_upper_arm": 50, "torso_tilt": 5}, 0) == ["Elbow drifting forward"]
    assert f.check("Biceps Curls", {"curl_elbow": 60, "curl_upper_arm": 10, "torso_tilt": 30}, 1) == ["Swinging the weight"]
    assert f.check("Biceps Curls", {"curl_elbow": 60, "curl_upper_arm": 10, "torso_tilt": 5}, 2) == []
