"""Form detection and correction.

Each rule has a name and a corrective cue that tells the user how to fix it. Rules use
the eleven features plus extra body measurements computed from all landmarks
(see services.analyzer.body_metrics):

  torso_tilt        torso angle from vertical (0 = upright, 90 = horizontal)
  hip_offset        push-ups: hip distance below (+) / above (−) the shoulder–ankle line
  front_view        True when the person faces the camera
  knee_ankle_ratio  knee width / ankle width (front view)
  feet_hip_ratio    ankle width / hip width (front view)

The three report rules (Table 4.4) are kept; the rest extend them. Each error is
recorded at most once per repetition.
"""
from collections import defaultdict

import config

CUES = {
    # Squats
    "Squat too deep": "Control the depth: stop when your thighs are about parallel to the floor.",
    "Knees caving in": "Push your knees outward so they stay in line with your toes.",
    "Leaning too far forward": "Keep your chest up and your back straight; sit back into your hips.",
    "Partial squat": "Go lower: bend your knees to about 90° on every rep.",
    # Push-ups
    "Hip sagging": "Tighten your core and squeeze your glutes to lift your hips into a straight line.",
    "Hips too high": "Lower your hips so your shoulders, hips and ankles form one straight line.",
    "Partial push-up": "Go lower: bend your elbows to 90° and bring your chest close to the floor.",
    # Jumping jacks
    "Insufficient arm extension": "Straighten your elbows fully as you raise your arms.",
    "Feet not wide enough": "Jump your feet out wider than your shoulders.",
    "Arms not raised fully": "Raise your arms all the way above your head on every rep.",
    # Pull-ups
    "Swinging body": "Keep your body still: brace your core and avoid kicking or swinging.",
    "Partial pull-up": "Pull higher: bring your chin above the bar.",
    "Incomplete extension": "Lower all the way down until your arms are straight before the next rep.",
    # Russian twists
    "Sitting too upright": "Lean back to about 45° to engage your core.",
    "Leaning back too far": "Sit up a little: keep your torso at about 45°, not close to lying down.",
    "Partial twist": "Rotate further: bring your hands all the way to the side of your hips.",
    # Biceps curls
    "Elbow drifting forward": "Keep your elbows pinned to your sides; only your forearms should move.",
    "Swinging the weight": "Stand tall and don't lean back: use a lighter weight if you need momentum.",
    "Partial curl": "Curl all the way up until the weight reaches your shoulder, then lower it fully.",
    # All
    "Rushed rep": "Slow down: take about 2 seconds per rep for better control.",
}

PARTIAL_ERROR = {"Squats": "Partial squat", "Push Ups": "Partial push-up", "Jumping Jacks": "Arms not raised fully",
                 "Pull Ups": "Partial pull-up", "Russian Twists": "Partial twist",
                 "Biceps Curls": "Partial curl"}


def _squat_rules(m):
    errors = []
    if not m.get("front_view"):
        if m["Knee_Angle"] < config.SQUAT_TOO_DEEP_KNEE:
            errors.append("Squat too deep")
        if m["Knee_Angle"] < 120 and m.get("torso_tilt", 0) > config.SQUAT_MAX_TORSO_LEAN:
            errors.append("Leaning too far forward")
    else:
        ratio = m.get("knee_ankle_ratio")
        if ratio is not None and m.get("knee_bent") and ratio < config.SQUAT_VALGUS_RATIO:
            errors.append("Knees caving in")
    return errors


def _pushup_rules(m):
    if m.get("front_view") or m["Hip_Angle"] >= config.PUSHUP_MIN_HIP_ANGLE:
        return []
    offset = m.get("hip_offset")
    return ["Hips too high"] if offset is not None and offset < 0 else ["Hip sagging"]


def _jumping_jack_rules(m):
    errors = []
    if m["Shoulder_Angle"] > 90 and m["Elbow_Angle"] < config.JJ_MIN_ELBOW_ANGLE:
        errors.append("Insufficient arm extension")
    ratio = m.get("feet_hip_ratio")
    if m.get("front_view") and m["Shoulder_Angle"] > 150 and ratio is not None and ratio < config.JJ_MIN_FEET_RATIO:
        errors.append("Feet not wide enough")
    return errors


def _pullup_rules(m):
    if m.get("torso_tilt", 0) > config.PULLUP_MAX_SWING_TILT:
        return ["Swinging body"]
    return []


def _twist_rules(m):
    if m.get("front_view"):
        return []  # torso lean is only visible from the side
    tilt = m.get("torso_tilt", 0)
    if tilt < config.TWIST_MIN_LEAN:
        return ["Sitting too upright"]
    if tilt > config.TWIST_MAX_LEAN:
        return ["Leaning back too far"]
    return []


def _curl_rules(m):
    errors = []
    elbow, upper = m.get("curl_elbow"), m.get("curl_upper_arm")
    if elbow is not None and upper is not None and elbow < 100 and upper > config.CURL_MAX_UPPER_ARM_DRIFT:
        errors.append("Elbow drifting forward")
    if m.get("torso_tilt", 0) > config.CURL_MAX_LEAN:
        errors.append("Swinging the weight")
    return errors


RULES = {"Squats": _squat_rules, "Push Ups": _pushup_rules, "Jumping Jacks": _jumping_jack_rules,
         "Pull Ups": _pullup_rules, "Russian Twists": _twist_rules,
         "Biceps Curls": _curl_rules}


def cue(error):
    return CUES.get(error, "Review your technique for this movement.")


class FormDetector:
    def __init__(self):
        # errors[exercise][error_name] -> number of repetitions in which it occurred
        self.errors = defaultdict(lambda: defaultdict(int))
        self._seen = set()

    def check(self, exercise, metrics, rep_index):
        """Return the list of error names active on this frame."""
        rule = RULES.get(exercise)
        active = rule(metrics) if rule else []
        for err in active:
            self.record(exercise, rep_index, err)
        return active

    def record(self, exercise, rep_index, error):
        """Count an error once for the given repetition (rep_index may be any hashable key)."""
        key = (exercise, rep_index, error)
        if key not in self._seen:
            self._seen.add(key)
            self.errors[exercise][error] += 1

    def summary(self):
        return {ex: dict(errs) for ex, errs in self.errors.items()}

    def cues(self):
        return {err: cue(err) for errs in self.errors.values() for err in errs}
