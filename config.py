"""Central configuration for the Multi-Exercise Intelligent System.

All thresholds below come from the Phase-I report (Tables 4.2, 4.3 and 4.4).
Values can be overridden through environment variables (see .env.example).
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# --- Paths -----------------------------------------------------------------
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
MODELS_DIR = Path(os.getenv("MODELS_DIR", BASE_DIR / "models"))
MODEL_KEYS = ["random_forest", "svm", "gradient_boosting"]
HISTORY_PATH = BASE_DIR / "data" / "history.jsonl"

# --- Upload handling (Table 3.1) ---------------------------------------------
ALLOWED_EXTENSIONS = {"mp4", "mov", "avi", "mkv"}
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "200"))

# --- Feature vector (Table 3.2) — order MUST match the trained model ----------
FEATURE_ORDER = [
    "Shoulder_Angle",
    "Elbow_Angle",
    "Hip_Angle",
    "Knee_Angle",
    "Ankle_Angle",
    "Shoulder_Ground_Angle",
    "Elbow_Ground_Angle",
    "Hip_Ground_Angle",
    "Knee_Ground_Angle",
    "Ankle_Ground_Angle",
    "Side",
]
# The report (Phase I) covers the first three; Pull Ups and Russian Twists come from the same
# Kaggle dataset and were added afterwards.
EXERCISE_CLASSES = ["Jumping Jacks", "Push Ups", "Squats", "Pull Ups", "Russian Twists"]
# Recognised from the movement pattern with rules, because no training data exists for them.
RULE_BASED_EXERCISES = ["Biceps Curls"]
ALL_EXERCISES = EXERCISE_CLASSES + RULE_BASED_EXERCISES
UNKNOWN = "Unknown"

# --- MediaPipe Pose (Table 4.2) ----------------------------------------------
POSE_MODEL_COMPLEXITY = 1
POSE_SMOOTH_LANDMARKS = True
POSE_MIN_DETECTION_CONFIDENCE = 0.5
POSE_MIN_TRACKING_CONFIDENCE = 0.5

# --- Repetition counting (Table 4.3) ------------------------------------------
# start/end thresholds are from the report. "partial_*" marks the start of an attempt:
# a movement that passes it but returns without reaching the full threshold is a
# partial (incomplete-range) repetition and triggers a "go lower / higher" correction.
REP_THRESHOLDS = {
    "Squats": {"angle": "Knee_Angle", "start_below": 90.0, "end_above": 160.0, "partial_below": 130.0},
    # Report values were end_above 160 (push-ups) and start_above 150 (jumping jacks). Tested on
    # real videos (test/), arms rarely measure that straight in 2D: push-up tops reach 150–160°
    # and overhead arms 130–145°, so most reps were missed.
    "Push Ups": {"angle": "Elbow_Angle", "start_below": 90.0, "end_above": 145.0, "partial_below": 130.0},
    "Jumping Jacks": {"angle": "Shoulder_Angle", "start_above": 110.0, "end_below": 45.0, "partial_above": 75.0},
    # Pull-ups: elbows bend while pulling up, then straighten again when lowering.
    "Pull Ups": {"angle": "Elbow_Angle", "start_below": 90.0, "end_above": 140.0, "partial_below": 120.0},
    # Russian twists: hands move from one side of the hips to the other; every side touch is a rep.
    # twist_offset = horizontal hand position relative to the hips, in torso lengths (front view).
    "Russian Twists": {"metric": "twist_offset", "alternate": 0.30, "partial_alternate": 0.15},
    # Biceps curls: either arm, counted separately (alternating curls work too).
    "Biceps Curls": {"arms": ["elbow_left", "elbow_right"], "start_below": 60.0, "end_above": 140.0,
                     "partial_below": 100.0},
}

# --- Open-set recognition ("Unknown") ----------------------------------------------------
# The models only know their trained exercises, so anything else (e.g. a biceps curl) would
# be forced into the closest class. A label is only accepted if:
#   * some supported exercise fits the posture (see POSTURE_* below), and
#   * the exercise's main joint is actually moving: if it moved less than MOTION_PRIMARY_MIN
#     degrees over the last MOTION_WINDOW_SECONDS while another joint moved more than
#     MOTION_OTHER_MAX, the movement belongs to a different exercise -> "Unknown".
LABEL_SWITCH_SECONDS = 0.6      # a new exercise label must last this long before it is shown
MOTION_WINDOW_SECONDS = 2.0
MOTION_PRIMARY_MIN = 15.0
MOTION_OTHER_MAX = 35.0
CURL_MIN_ELBOW_RANGE = 50.0     # elbow must bend/straighten this much for a curl
CURL_BENT_ELBOW = 85.0          # ...reaching at least this bent
CURL_STRAIGHT_ELBOW = 130.0     # ...and at least this straight
CURL_MAX_UPPER_ARM = 45.0       # upper arm stays close to the torso (angle at the shoulder)
CURL_MAX_BODY_RANGE = 20.0      # knees, hips and shoulders stay still

# --- Form correction (Table 4.4, extended) ----------------------------------------
# Report rules: squat knee < 60°, push-up hip < 160°, jumping-jack elbow < 130°.
SQUAT_TOO_DEEP_KNEE = 60.0          # report rule (Table 4.4)
SQUAT_MAX_TORSO_LEAN = 50.0         # degrees from vertical at the bottom of a squat (side view)
SQUAT_VALGUS_RATIO = 0.75           # knee width / ankle width below this = knees caving in (front view)
PUSHUP_MIN_HIP_ANGLE = 160.0        # report rule (Table 4.4); direction decides sag vs pike
JJ_MIN_ELBOW_ANGLE = 130.0          # report rule (Table 4.4), checked while arms are raised
JJ_MIN_FEET_RATIO = 1.4             # ankle width / hip width with arms up (front view)
RUSHED_REP_SECONDS = 0.8            # squat / push-up / pull-up / curl reps faster than this are "rushed"
CURL_MAX_UPPER_ARM_DRIFT = 35.0     # upper arm angle while curling above this = elbow drifting forward
CURL_MAX_LEAN = 20.0                # torso leaning back while curling = swinging the weight
PULLUP_MAX_SWING_TILT = 25.0        # torso angle from vertical while hanging = swinging / kipping
PULLUP_FULL_EXTENSION = 155.0       # elbow angle that counts as a full dead hang between reps
TWIST_MIN_LEAN = 20.0               # Russian twist: torso lean back from vertical (side view)
TWIST_MAX_LEAN = 65.0
FRONT_VIEW_SHOULDER_RATIO = 0.45    # shoulder width / torso length above this = facing the camera

# --- Prediction smoothing -------------------------------------------------------
# Per-frame predictions are noisy; class probabilities are averaged over the last N frames.
PREDICTION_WINDOW = int(os.getenv("PREDICTION_WINDOW", "15"))

# --- Posture-aware classification ----------------------------------------------------
# The training data has no usable body-orientation feature (its ground angles are only
# ±90°) and its squats were filmed from the front, so a side-view squat looks like a
# push-up to every model. Torso orientation, which works from any camera direction,
# rules out impossible classes before the model's probabilities are used:
#   torso >= HORIZONTAL_TILT from vertical -> only Push Ups (the only floor exercise)
#   torso <= UPRIGHT_TILT                   -> Squats or Jumping Jacks
#   seated (hips near foot level)          -> Russian Twists
#   upright, hands above the head          -> Pull Ups or Jumping Jacks
#   upright and knee < SQUAT_KNEE_ANGLE     -> Squats (knees stay ~straight in jumping jacks)
POSTURE_HORIZONTAL_TILT = 70.0
POSTURE_UPRIGHT_TILT = 55.0
POSTURE_SQUAT_KNEE_ANGLE = 130.0
PLANK_MIN_HIP_ANGLE = 110.0      # push-up body line; bending over (hip ~50°) is not a push-up
PLANK_MIN_KNEE_ANGLE = 100.0     # legs roughly straight (a sit-up has knees at ~70°)
PLANK_WRIST_BELOW_SHOULDER = 0.15  # hands support the body: below the shoulders (torso lengths)
HANDS_ON_FLOOR_RATIO = 0.5       # wrists within this many torso lengths of the ankles' height
SEATED_MAX_ANKLE_DROP = 0.4         # ankle no more than 0.4 torso lengths below the hip = sitting

# --- Live camera mode ------------------------------------------------------------
LIVE_SESSION_TIMEOUT_SECONDS = 600  # idle live sessions are closed after this

# --- Calorie estimate (Compendium of Physical Activities MET values) ---------------
# kcal = MET × body weight (kg) × active time (hours). An estimate only.
MET_VALUES = {"Squats": 5.0, "Push Ups": 8.0, "Jumping Jacks": 8.0, "Pull Ups": 8.0, "Russian Twists": 3.8,
              "Biceps Curls": 3.5}
DEFAULT_BODY_WEIGHT_KG = 70.0

# --- Coaching service (Groq primary, Gemini fallback) ----------------------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "")  # empty = choose automatically
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "")  # empty = choose automatically
LLM_TIMEOUT_SECONDS = int(os.getenv("LLM_TIMEOUT_SECONDS", "30"))

FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-me")
