"""Pose detection: extracts body landmarks and visibility from frames (MediaPipe Pose)."""
import cv2
import mediapipe as mp

import config

_mp_pose = mp.solutions.pose
_mp_drawing = mp.solutions.drawing_utils
_mp_styles = mp.solutions.drawing_styles

POSE_CONNECTIONS = sorted([tuple(c) for c in _mp_pose.POSE_CONNECTIONS])

# Landmarks used for one body side, in the order the angle calculator expects.
SIDE_LANDMARKS = {
    "left": {
        "shoulder": _mp_pose.PoseLandmark.LEFT_SHOULDER,
        "elbow": _mp_pose.PoseLandmark.LEFT_ELBOW,
        "wrist": _mp_pose.PoseLandmark.LEFT_WRIST,
        "hip": _mp_pose.PoseLandmark.LEFT_HIP,
        "knee": _mp_pose.PoseLandmark.LEFT_KNEE,
        "ankle": _mp_pose.PoseLandmark.LEFT_ANKLE,
        "foot": _mp_pose.PoseLandmark.LEFT_FOOT_INDEX,
    },
    "right": {
        "shoulder": _mp_pose.PoseLandmark.RIGHT_SHOULDER,
        "elbow": _mp_pose.PoseLandmark.RIGHT_ELBOW,
        "wrist": _mp_pose.PoseLandmark.RIGHT_WRIST,
        "hip": _mp_pose.PoseLandmark.RIGHT_HIP,
        "knee": _mp_pose.PoseLandmark.RIGHT_KNEE,
        "ankle": _mp_pose.PoseLandmark.RIGHT_ANKLE,
        "foot": _mp_pose.PoseLandmark.RIGHT_FOOT_INDEX,
    },
}


class PoseDetector:
    def __init__(self, static_image=False):
        self._pose = _mp_pose.Pose(
            static_image_mode=static_image,
            model_complexity=config.POSE_MODEL_COMPLEXITY,
            smooth_landmarks=config.POSE_SMOOTH_LANDMARKS,
            min_detection_confidence=config.POSE_MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=config.POSE_MIN_TRACKING_CONFIDENCE,
        )
        self._last_result = None

    def detect(self, frame_bgr):
        """Run pose detection on a BGR frame.

        Returns (side, points) where side is "left"/"right" and points maps each
        landmark name to (x, y) in pixel coordinates, or (None, None) if no pose.
        """
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        result = self._pose.process(rgb)
        self._last_result = result
        if not result.pose_landmarks:
            return None, None

        lms = result.pose_landmarks.landmark
        h, w = frame_bgr.shape[:2]

        # Choose the side whose selected landmarks are cumulatively more visible.
        visibility = {
            side: sum(lms[idx].visibility for idx in names.values())
            for side, names in SIDE_LANDMARKS.items()
        }
        side = "left" if visibility["left"] >= visibility["right"] else "right"

        points = {
            name: (lms[idx].x * w, lms[idx].y * h)
            for name, idx in SIDE_LANDMARKS[side].items()
        }
        return side, points

    def body_points(self, frame_shape):
        """Both sides' shoulders, wrists, hips, knees and ankles as {name: (x, y, visibility)} in pixels."""
        if self._last_result is None or not self._last_result.pose_landmarks:
            return {}
        h, w = frame_shape[:2]
        lms = self._last_result.pose_landmarks.landmark
        out = {}
        for side in ("left", "right"):
            for part in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle"):
                lm = lms[SIDE_LANDMARKS[side][part]]
                out[f"{side}_{part}"] = (lm.x * w, lm.y * h, lm.visibility)
        return out

    def landmarks(self):
        """All 33 landmarks of the last detection as [x, y, visibility] (normalised 0–1)."""
        if self._last_result is None or not self._last_result.pose_landmarks:
            return []
        return [[round(l.x, 4), round(l.y, 4), round(l.visibility, 3)]
                for l in self._last_result.pose_landmarks.landmark]

    def draw(self, frame_bgr):
        """Draw the skeleton from the most recent detection onto the frame."""
        if self._last_result is not None and self._last_result.pose_landmarks:
            _mp_drawing.draw_landmarks(
                frame_bgr,
                self._last_result.pose_landmarks,
                _mp_pose.POSE_CONNECTIONS,
                landmark_drawing_spec=_mp_styles.get_default_pose_landmarks_style(),
            )
        return frame_bgr

    def close(self):
        self._pose.close()
