"""Session analyzer: the per-frame pipeline shared by video, live camera and photo modes.

frame → pose landmarks → 11 features + body metrics → classifier (posture-aware)
      → repetition counter (full / partial reps) + form detector (errors with cues)
Also tracks per-rep details (duration, errors), active time per exercise and calories.
"""
import math
from collections import defaultdict, deque

import cv2

import config
from services.angle_calculator import compute_features, joint_angle, torso_tilt
from services.exercise_classifier import ExerciseClassifier
from services.form_detector import PARTIAL_ERROR, FormDetector, cue
from services.pose_detector import PoseDetector
from services.repetition_counter import PARTIAL, REP, RepetitionCounter

MAX_FRAME_GAP = 1.0  # seconds; longer gaps (e.g. paused camera) don't count as active time
VISIBLE = 0.5


# Main joint of each exercise, used by the open-set check: if it is not moving while
# another joint clearly is, the person is doing something else.
PRIMARY_JOINT = {"Squats": "knee", "Push Ups": "elbow", "Jumping Jacks": "shoulder",
                 "Pull Ups": "elbow", "Russian Twists": "twist"}


def _visible(body, *keys):
    return all(k in body and body[k][2] > VISIBLE for k in keys)


def body_metrics(points, body, features, side=None, frame_shape=None):
    """Extra measurements for form correction and open-set checks (see services.form_detector)."""
    m = dict(features)
    body = body or {}
    # Both arms separately (biceps curls can be done with one arm or alternating).
    for s in ("left", "right"):
        sh, el, wr, hp = (f"{s}_shoulder", f"{s}_elbow", f"{s}_wrist", f"{s}_hip")
        m[f"elbow_{s}"] = (joint_angle(body[sh][:2], body[el][:2], body[wr][:2])
                           if _visible(body, sh, el, wr) else None)
        # Upper arm vs torso: ~0 = arm hanging by the side, 90 = raised forward/sideways.
        m[f"upper_arm_{s}"] = (joint_angle(body[hp][:2], body[sh][:2], body[el][:2])
                               if _visible(body, sh, el, hp) else None)
    # Legs cut off by the frame edge: MediaPipe still guesses knees/ankles, but they are
    # unreliable, so leg-based exercises and leg angles must not be used.
    m["legs_visible"] = True
    if side and body:
        knee, ankle = body.get(f"{side}_knee"), body.get(f"{side}_ankle")
        # The knee must be inside the picture; feet may touch the bottom edge.
        frame_h = frame_shape[0] if frame_shape else None
        inside = frame_h is None or (knee and ankle and knee[1] < 0.97 * frame_h and ankle[1] < 1.03 * frame_h)
        m["legs_visible"] = bool(_visible(body, f"{side}_knee", f"{side}_ankle") and inside)
    # Close-ups and odd camera angles: the shoulder and hip must be clearly visible inside the
    # picture, otherwise the angles are guesses.
    m["body_visible"] = True
    if side and body:
        h, w = frame_shape[:2] if frame_shape else (float("inf"), float("inf"))
        core = [body.get(f"{side}_shoulder"), body.get(f"{side}_hip")]
        m["body_visible"] = bool(_visible(body, f"{side}_shoulder", f"{side}_hip")
                                 and all(0 <= p[0] <= w and 0 <= p[1] <= h for p in core))
    m["torso_tilt"] = torso_tilt(points)
    m["knee_bent"] = m["legs_visible"] and features["Knee_Angle"] < 150
    torso_len = max(math.dist(points["shoulder"], points["hip"]), 1.0)
    # Seated on the floor (Russian twists): feet roughly at hip level, hips and knees bent.
    m["seated"] = m["legs_visible"] and ((points["ankle"][1] - points["hip"][1]) < config.SEATED_MAX_ANKLE_DROP * torso_len
                   and features["Hip_Angle"] < 130 and features["Knee_Angle"] > 55)
    # Hands on the floor near the feet's height (push-ups, also when filmed from the front).
    m["hands_on_floor"] = bool(m["legs_visible"] and points["wrist"][1] > points["hip"][1]
                               and points["ankle"][1] - points["wrist"][1] < config.HANDS_ON_FLOOR_RATIO * torso_len)
    # A push-up position: straight body line, legs visible, torso horizontal or hands on the floor.
    m["plank"] = bool(m["legs_visible"] and features["Hip_Angle"] > config.PLANK_MIN_HIP_ANGLE
                      and features["Knee_Angle"] > config.PLANK_MIN_KNEE_ANGLE
                      and points["wrist"][1] - points["shoulder"][1] > config.PLANK_WRIST_BELOW_SHOULDER * torso_len
                      and (m["torso_tilt"] >= config.POSTURE_HORIZONTAL_TILT or m["hands_on_floor"]))
    # Hands above the head (pull-ups, jumping jacks with arms up).
    m["wrists_up"] = points["wrist"][1] < points["shoulder"][1] - 0.1 * torso_len
    # Russian twists: horizontal hand position relative to the hips, in torso lengths.
    m["twist_offset"] = (points["wrist"][0] - points["hip"][0]) / torso_len

    # Push-ups: signed distance of the hip from the shoulder–ankle line (+ = below = sagging).
    (sx, sy), (hx, hy), (ax, ay) = points["shoulder"], points["hip"], points["ankle"]
    length = math.hypot(ax - sx, ay - sy)
    if length > 1 and abs(ax - sx) > 0.2 * length:
        line_y = sy + (ay - sy) * (hx - sx) / (ax - sx)
        m["hip_offset"] = (hy - line_y) / length
    else:
        m["hip_offset"] = None

    # Front view: both shoulders visible and far apart compared with the torso length.
    m["front_view"] = False
    m["knee_ankle_ratio"] = m["feet_hip_ratio"] = None
    if body and all(body[f"{s}_{p}"][2] > VISIBLE for s in ("left", "right") for p in ("shoulder", "hip")):
        ls, rs, lh, rh = (body[k] for k in ("left_shoulder", "right_shoulder", "left_hip", "right_hip"))
        torso = math.hypot((ls[0] + rs[0]) / 2 - (lh[0] + rh[0]) / 2, (ls[1] + rs[1]) / 2 - (lh[1] + rh[1]) / 2)
        if torso > 1:
            m["front_view"] = abs(ls[0] - rs[0]) > config.FRONT_VIEW_SHOULDER_RATIO * torso
            legs_visible = all(body[f"{s}_{p}"][2] > VISIBLE for s in ("left", "right") for p in ("knee", "ankle"))
            ankle_w = abs(body["left_ankle"][0] - body["right_ankle"][0])
            hip_w = abs(lh[0] - rh[0])
            if legs_visible and ankle_w > 0.05 * torso:
                m["knee_ankle_ratio"] = abs(body["left_knee"][0] - body["right_knee"][0]) / ankle_w
            if legs_visible and hip_w > 0.05 * torso:
                m["feet_hip_ratio"] = ankle_w / hip_w
            if body["left_wrist"][2] > VISIBLE and body["right_wrist"][2] > VISIBLE:
                hands_x = (body["left_wrist"][0] + body["right_wrist"][0]) / 2
                m["twist_offset"] = (hands_x - (lh[0] + rh[0]) / 2) / torso
    return m


class MotionWindow:
    """Joint angles over the last few seconds, to see which joints are actually moving."""

    def __init__(self, seconds=config.MOTION_WINDOW_SECONDS):
        self.seconds = seconds
        self._items = deque()

    def add(self, t, values):
        self._items.append((t, values))
        while self._items and t - self._items[0][0] > self.seconds:
            self._items.popleft()

    def span(self):
        return self._items[-1][0] - self._items[0][0] if self._items else 0.0

    def _values(self, key):
        return [v[key] for _, v in self._items if v.get(key) is not None]

    def range(self, key):
        vals = self._values(key)
        return max(vals) - min(vals) if len(vals) > 1 else 0.0

    def max(self, key):
        vals = self._values(key)
        return max(vals) if vals else None

    def min(self, key):
        vals = self._values(key)
        return min(vals) if vals else None


class SessionAnalyzer:
    def __init__(self, artifact, model_key="", static_image=False,
                 body_weight_kg=config.DEFAULT_BODY_WEIGHT_KG):
        self.model_key = model_key
        self.static_image = static_image  # photo mode: one frame, so no movement or label history
        self.model_name = artifact["metrics"]["model"] if "metrics" in artifact else model_key
        self.body_weight_kg = body_weight_kg
        self.pose = PoseDetector(static_image=static_image)
        self.classifier = ExerciseClassifier(artifact, window=1 if static_image else config.PREDICTION_WINDOW)
        self.counter = RepetitionCounter()
        self.form = FormDetector()
        self.motion = MotionWindow()
        self._label = None
        self._pending = None
        self._last_pose_t = None

        self.frames_total = 0
        self.frames_with_pose = 0
        self.active_seconds = defaultdict(float)
        self.reps = []  # one dict per completed repetition
        self._rep_start = {}
        self._rep_errors = defaultdict(set)
        self._last_t = None
        self._last_t_seen = 0.0

    # ------------------------------------------------------------------ per frame
    def process(self, frame_bgr, t):
        """Analyse one BGR frame captured at time t (seconds). Returns a result dict."""
        self.frames_total += 1
        dt = 0.0 if self._last_t is None else min(max(t - self._last_t, 0.0), MAX_FRAME_GAP)
        self._last_t = t
        self._last_t_seen = t

        side, points = self.pose.detect(frame_bgr)
        result = {"pose": points is not None, "landmarks": self.pose.landmarks(), "t": round(t, 2)}
        if points is None:
            if self._last_pose_t is not None and t - self._last_pose_t > MAX_FRAME_GAP:
                self._label = self._pending = None  # person left: decide the exercise afresh
            return result
        self._last_pose_t = t

        self.frames_with_pose += 1
        features = compute_features(points, side)
        metrics = body_metrics(points, self.pose.body_points(frame_bgr.shape), features,
                               side=side, frame_shape=frame_bgr.shape)
        tilt = metrics["torso_tilt"]
        exercise, confidence, probs = self.classifier.predict(features, metrics)
        exercise, confidence, probs = self._recognise(t, features, metrics, exercise, confidence, probs)

        base = {
            "side": side,
            "torso_tilt": round(tilt, 1),
            "posture": ("horizontal" if tilt >= config.POSTURE_HORIZONTAL_TILT
                        else "upright" if tilt <= config.POSTURE_UPRIGHT_TILT else "transition"),
            "view": "front" if metrics["front_view"] else "side",
            "legs_visible": metrics["legs_visible"],
            "exercise": exercise,
            "confidence": round(confidence, 3),
            "probabilities": {k: round(v, 3) for k, v in probs.items()},
            "angles": {k: round(features[k], 1) for k in
                       ("Shoulder_Angle", "Elbow_Angle", "Hip_Angle", "Knee_Angle", "Ankle_Angle")},
        }
        if exercise == config.UNKNOWN:
            # Not one of the supported exercises: no counting and no form checks.
            result.update(base, reps=0, all_reps=dict(self.counter.counts), errors=[], cues=[],
                          rep_completed=None, partial_rep=None)
            return result
        self.active_seconds[exercise] += dt

        rep_index = self.counter.counts.get(exercise, 0)
        errors = self.form.check(exercise, metrics, rep_index)
        self._rep_errors[exercise].update(errors)

        # Pull-ups: arms must straighten fully (dead hang) between reps.
        if exercise == "Pull Ups":
            if not self.counter.attempting(exercise):
                self._hang_max = max(getattr(self, "_hang_max", 0.0), features["Elbow_Angle"])

        was_attempting = self.counter.attempting(exercise)
        event = self.counter.update(exercise, metrics)
        if not was_attempting and self.counter.attempting(exercise):
            self._rep_start[exercise] = t  # start of the downward (or arms-up) movement
            if exercise == "Pull Ups" and self.counter.counts.get(exercise, 0) > 0:
                if getattr(self, "_hang_max", 180.0) < config.PULLUP_FULL_EXTENSION:
                    self._rep_errors[exercise].add("Incomplete extension")
                    self.form.record(exercise, rep_index, "Incomplete extension")
                self._hang_max = 0.0

        rep = partial = None
        if event == REP:
            start = self._rep_start.pop(exercise, t)
            duration = max(t - start, 0.0)
            rep_errors = self._rep_errors.pop(exercise, set())
            if exercise not in ("Jumping Jacks", "Russian Twists") and 0 < duration < config.RUSHED_REP_SECONDS:
                rep_errors.add("Rushed rep")
                self.form.record(exercise, rep_index, "Rushed rep")
            rep = {
                "exercise": exercise,
                "number": self.counter.counts[exercise],
                "start": round(start, 2),
                "duration": round(duration, 2),
                "errors": sorted(rep_errors),
            }
            self.reps.append(rep)
            if self.counter.attempting(exercise):  # alternating exercises: next rep starts now
                self._rep_start[exercise] = t
        elif event == PARTIAL:
            name = PARTIAL_ERROR[exercise]
            self.form.record(exercise, ("partial", self.counter.partials[exercise]), name)
            self._rep_start.pop(exercise, None)
            self._rep_errors.pop(exercise, None)
            partial = {"exercise": exercise, "error": name, "cue": cue(name)}

        result.update(base)
        result.update({
            "reps": self.counter.counts.get(exercise, 0),
            "all_reps": dict(self.counter.counts),
            "errors": errors,
            "cues": [{"error": e, "cue": cue(e)} for e in errors],
            "rep_completed": rep,
            "partial_rep": partial,
        })
        return result

    # ------------------------------------------------------------------ open-set recognition
    def _recognise(self, t, features, metrics, exercise, confidence, probs):
        """Check the model's label against how the body is actually moving.

        Returns Biceps Curls (rule-based), the model's label, or Unknown.
        """
        legs = metrics["legs_visible"]
        self.motion.add(t, {
            "knee": features["Knee_Angle"] if legs else None,
            "hip": features["Hip_Angle"] if legs else None,
            "shoulder": features["Shoulder_Angle"],
            "elbow": features["Elbow_Angle"],
            "elbow_left": metrics["elbow_left"], "elbow_right": metrics["elbow_right"],
            "upper_arm_left": metrics["upper_arm_left"], "upper_arm_right": metrics["upper_arm_right"],
            "twist": None if metrics.get("twist_offset") is None else metrics["twist_offset"] * 100,
        })
        m = self.motion
        elbows = max(m.range("elbow"), m.range("elbow_left"), m.range("elbow_right"))
        # The arm that moves most is the curling arm (used by the curl form rules).
        arm = max(("left", "right"), key=lambda s: m.range(f"elbow_{s}"))
        metrics["curl_elbow"] = metrics[f"elbow_{arm}"]
        metrics["curl_upper_arm"] = metrics[f"upper_arm_{arm}"]

        # 1. Biceps curl: one elbow goes from nearly straight to well bent while that upper
        #    arm stays by the side and the legs and hips stay still.
        lo, hi, upper = m.min(f"elbow_{arm}"), m.max(f"elbow_{arm}"), m.max(f"upper_arm_{arm}")
        if (lo is not None and hi is not None and upper is not None
                and hi - lo > config.CURL_MIN_ELBOW_RANGE
                and lo < config.CURL_BENT_ELBOW and hi > config.CURL_STRAIGHT_ELBOW
                and upper < config.CURL_MAX_UPPER_ARM
                and max(m.range("knee"), m.range("hip")) < config.CURL_MAX_BODY_RANGE
                and metrics["torso_tilt"] < config.POSTURE_UPRIGHT_TILT and not metrics.get("seated")):
            conf = min(0.99, (hi - lo) / 100)
            label = "Biceps Curls"
            probs = {"Biceps Curls": conf, **{k: v * (1 - conf) for k, v in probs.items()}}
            confidence = conf
        # 2. No supported exercise fits this posture (e.g. kneeling with the legs out of frame).
        elif not self.classifier.last_allowed:
            label = config.UNKNOWN
        else:
            label = exercise
            # 3. Movement decides: the exercise's main joint must be the one that moves.
            if m.span() >= 1.0:
                ranges = {"knee": m.range("knee"), "hip": m.range("hip"), "shoulder": m.range("shoulder"),
                          "elbow": elbows, "twist": m.range("twist")}
                primary = PRIMARY_JOINT.get(exercise)
                if primary and ranges[primary] < config.MOTION_PRIMARY_MIN:
                    # Another possible exercise whose main joint is clearly moving?
                    movers = [c for c in self.classifier.last_allowed
                              if c != exercise and ranges[PRIMARY_JOINT[c]] >= config.MOTION_OTHER_MAX]
                    others = [v for k, v in ranges.items() if k != primary and not (primary == "knee" and k == "hip")]
                    if movers:
                        label = max(movers, key=lambda c: ranges[PRIMARY_JOINT[c]])
                        confidence = probs.get(label, confidence)
                    elif max(others) > config.MOTION_OTHER_MAX:
                        label = config.UNKNOWN
        return self._stabilise(t, label, confidence, probs)

    def _stabilise(self, t, label, confidence, probs):
        """Only switch exercise when the new label lasts LABEL_SWITCH_SECONDS (stops flicker
        from splitting one set's reps across several exercises)."""
        if self.static_image:
            return label, confidence, probs
        if label != self._label:
            if self._pending is None or self._pending[0] != label:
                self._pending = (label, t)
            if t - self._pending[1] >= config.LABEL_SWITCH_SECONDS:
                self._label, self._pending = label, None
        else:
            self._pending = None
        if self._label is None:  # still deciding what the exercise is
            return config.UNKNOWN, 0.0, probs
        if self._label != label:
            confidence = probs.get(self._label, confidence)
        return self._label, confidence, probs

    # ------------------------------------------------------------------ drawing
    def annotate(self, frame, result):
        """Draw the skeleton and an information panel with corrections onto the frame (in place)."""
        self.pose.draw(frame)
        h, w = frame.shape[:2]
        scale = max(0.5, min(w, h) / 720)
        thick = max(1, int(2 * scale))
        font = cv2.FONT_HERSHEY_SIMPLEX

        if not result.get("pose"):
            lines = [("No person detected", (255, 255, 255), 0.8)]
        elif result["exercise"] == config.UNKNOWN:
            lines = [("Unknown exercise", (0, 200, 255), 0.8),
                     ("Not a supported movement - not counted", (200, 220, 255), 0.5)]
        else:
            lines = [
                (f"{result['exercise']}  ({result['confidence'] * 100:.0f}%)", (255, 255, 255), 0.8),
                (f"Reps: {result['reps']}", (120, 230, 120), 0.8),
            ]
            for c in result["cues"]:
                lines.append((f"! {c['error']}", (60, 60, 255), 0.7))
                lines.append((f"  {c['cue']}", (200, 220, 255), 0.5))
            if result.get("partial_rep"):
                lines.append((f"! {result['partial_rep']['cue']}", (0, 200, 255), 0.55))

        width = max(int(440 * scale), max(cv2.getTextSize(t, font, s * scale, thick)[0][0] for t, _, s in lines) + int(24 * scale))
        panel_h = int((22 + 32 * len(lines)) * scale)
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (min(width, w), panel_h), (20, 20, 20), -1)
        cv2.addWeighted(overlay, 0.6, frame, 0.4, 0, frame)
        y = int(10 * scale)
        for text, color, size in lines:
            y += int(32 * scale)
            cv2.putText(frame, text, (int(12 * scale), y), font, size * scale, color, thick, cv2.LINE_AA)
        return frame

    # ------------------------------------------------------------------ summary
    def summary(self, duration=None):
        duration = self._last_t_seen if duration is None else duration
        exercises = {}
        total_kcal = 0.0
        for ex in sorted(set(self.active_seconds) | {r["exercise"] for r in self.reps}):
            reps = [r for r in self.reps if r["exercise"] == ex]
            good = sum(1 for r in reps if not r["errors"])
            active = self.active_seconds.get(ex, 0.0)
            kcal = config.MET_VALUES.get(ex, 5.0) * self.body_weight_kg * active / 3600
            total_kcal += kcal
            exercises[ex] = {
                "reps": len(reps),
                "good_reps": good,
                "partial_reps": self.counter.partials.get(ex, 0),
                "form_score": round(100 * good / len(reps)) if reps else None,
                "avg_rep_seconds": round(sum(r["duration"] for r in reps) / len(reps), 2) if reps else None,
                "active_seconds": round(active, 1),
                "calories": round(kcal, 1),
            }

        all_reps = len(self.reps)
        all_good = sum(1 for r in self.reps if not r["errors"])
        return {
            "model": self.model_name,
            "duration_seconds": round(duration, 1),
            "frames_total": self.frames_total,
            "frames_with_pose": self.frames_with_pose,
            "exercises_detected": sorted(exercises, key=lambda e: exercises[e]["active_seconds"], reverse=True),
            "repetitions": {ex: s["reps"] for ex, s in exercises.items()},
            "total_repetitions": all_reps,
            "partial_reps": {ex: s["partial_reps"] for ex, s in exercises.items() if s["partial_reps"]},
            "form_errors": self.form.summary(),
            "form_cues": self.form.cues(),
            "form_score": round(100 * all_good / all_reps) if all_reps else None,
            "exercise_stats": exercises,
            "rep_log": self.reps,
            "calories": round(total_kcal, 1),
            "body_weight_kg": self.body_weight_kg,
        }

    def close(self):
        self.pose.close()
