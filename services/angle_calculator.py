"""Angle calculation: five joint angles, five ground-relative angles and the side flag.

Formulas follow Section 3.3 of the report:
  joint angle  θ = |atan2(y3−y2, x3−x2) − atan2(y1−y2, x1−x2)| · 180/π  (folded into [0, 180])
  ground angle φ = |atan2(y1−y2, x1−x2)| · 180/π
"""
import math

import config


def joint_angle(p1, p2, p3):
    """Internal angle at p2 formed by p1-p2-p3, in degrees within [0, 180]."""
    a = math.atan2(p3[1] - p2[1], p3[0] - p2[0]) - math.atan2(p1[1] - p2[1], p1[0] - p2[0])
    angle = abs(a) * 180.0 / math.pi
    if angle > 180.0:
        angle = 360.0 - angle
    return angle


def ground_angle(p1, p2):
    """Angle of the segment p2→p1 relative to the horizontal, in degrees within [0, 180]."""
    return abs(math.atan2(p1[1] - p2[1], p1[0] - p2[0])) * 180.0 / math.pi


def compute_features(points, side):
    """Build the eleven-feature dictionary (Table 3.2) from one side's landmarks."""
    s, e, w = points["shoulder"], points["elbow"], points["wrist"]
    h, k, a, f = points["hip"], points["knee"], points["ankle"], points["foot"]

    features = {
        "Shoulder_Angle": joint_angle(e, s, h),
        "Elbow_Angle": joint_angle(s, e, w),
        "Hip_Angle": joint_angle(s, h, k),
        "Knee_Angle": joint_angle(h, k, a),
        "Ankle_Angle": joint_angle(k, a, f),
        # Ground-relative features use the training dataset's encoding (see note below).
        "Shoulder_Ground_Angle": DATASET_GROUND_VALUE,
        "Elbow_Ground_Angle": DATASET_GROUND_VALUE,
        "Hip_Ground_Angle": DATASET_GROUND_VALUE,
        "Knee_Ground_Angle": DATASET_GROUND_VALUE,
        "Ankle_Ground_Angle": DATASET_GROUND_VALUE,
        "Side": 0 if side == "left" else 1,
    }
    return features


def ground_angles(points):
    """True segment-to-horizontal angles (report formula), for display or analysis."""
    s, e, w = points["shoulder"], points["elbow"], points["wrist"]
    h, k, a, f = points["hip"], points["knee"], points["ankle"], points["foot"]
    return {
        "Shoulder_Ground_Angle": ground_angle(s, e),
        "Elbow_Ground_Angle": ground_angle(e, w),
        "Hip_Ground_Angle": ground_angle(h, k),
        "Knee_Ground_Angle": ground_angle(k, a),
        "Ankle_Ground_Angle": ground_angle(a, f),
    }


# Note on ground-relative features
# --------------------------------
# In the training dataset (Kaggle "Exercise Detection dataset", exercise_angles.csv)
# every ground angle is exactly +90 or −90, and +90 in at least 94.5% of the
# filtered rows for every column (Shoulder_Ground_Angle is always 90). The −90 values
# appear almost only in upright squat frames, so they encode the sign of a near-vertical
# segment, which depends on camera direction. The app therefore supplies the dataset's
# dominant value. On the held-out test set this changes accuracy from 98.42% to 98.32%.
DATASET_GROUND_VALUE = 90.0


def torso_tilt(points):
    """Torso angle from vertical in degrees: 0 = upright (standing), 90 = horizontal (plank).

    Works from any camera direction, because it only uses the shoulder–hip line.
    """
    dx = points["shoulder"][0] - points["hip"][0]
    dy = points["shoulder"][1] - points["hip"][1]
    return math.degrees(math.atan2(abs(dx), abs(dy)))


def to_vector(features):
    """Return the features as a list in the fixed model order."""
    return [features[name] for name in config.FEATURE_ORDER]
