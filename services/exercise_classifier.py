"""Exercise classification with the trained models (Random Forest, SVM, Gradient Boosting)."""
import json
from collections import deque

import joblib
import numpy as np
import pandas as pd

import config


class ModelArtifactError(RuntimeError):
    pass


def load_artifact(path):
    """Load and validate one serialized model artifact."""
    if not path.exists():
        raise ModelArtifactError(f"Model artifact not found at {path}.")
    artifact = joblib.load(path)
    for key in ("pipeline", "label_encoder", "feature_order", "classes"):
        if key not in artifact:
            raise ModelArtifactError(f"{path.name} is missing '{key}'.")
    if list(artifact["feature_order"]) != config.FEATURE_ORDER:
        raise ModelArtifactError(
            f"Feature order in {path.name} does not match the application: "
            f"{artifact['feature_order']} vs {config.FEATURE_ORDER}"
        )
    return artifact


class ModelRegistry:
    """All trained models found in models/, plus which one is the default (best)."""

    def __init__(self, models_dir=config.MODELS_DIR):
        self.models = {}
        self.errors = []
        for key in config.MODEL_KEYS:
            path = models_dir / f"{key}.joblib"
            if not path.exists():
                continue
            try:
                artifact = load_artifact(path)
                # Predicting one frame at a time: parallel workers only add overhead.
                clf = artifact["pipeline"].steps[-1][1]
                if hasattr(clf, "n_jobs"):
                    clf.n_jobs = 1
                self.models[key] = artifact
            except Exception as exc:  # keep loading the others
                self.errors.append(str(exc))

        comp_path = models_dir / "model_comparison.json"
        best = json.loads(comp_path.read_text()).get("best") if comp_path.exists() else None
        self.default = best if best in self.models else next(iter(self.models), None)

        if not self.models:
            self.errors.insert(0, "No trained model found. Run "
                                  "`python -m training.train_models --data data/exercise_angles.csv`.")

    def get(self, key=None):
        key = key if key in self.models else self.default
        return key, self.models.get(key)

    def describe(self):
        return [
            {"key": k, "name": a["metrics"]["model"], "default": k == self.default,
             **{m: a["metrics"].get(m) for m in ("test_accuracy", "test_macro_f1", "latency_ms_per_frame")}}
            for k, a in self.models.items()
        ]


class ExerciseClassifier:
    """Per-frame classifier; class probabilities are averaged over a short window."""

    def __init__(self, artifact, window=config.PREDICTION_WINDOW):
        self._pipeline = artifact["pipeline"]
        self._classes = list(artifact["label_encoder"].classes_)
        self._history = deque(maxlen=max(1, window))
        self.last_allowed = set(self._classes)  # posture-possible classes of the last frame

    def allowed_classes(self, features, metrics):
        """Classes physically possible for this posture (see config: posture-aware classification)."""
        everything = set(self._classes)
        if not metrics:
            return everything
        tilt = metrics["torso_tilt"]
        if not metrics.get("body_visible", True):
            return set()  # close-up / body not in the picture
        if metrics.get("plank", tilt >= config.POSTURE_HORIZONTAL_TILT):
            allowed = {"Push Ups"}
        elif tilt >= config.POSTURE_HORIZONTAL_TILT:
            allowed = set()  # horizontal but not a plank: lying down or bending over
        elif metrics.get("seated"):
            allowed = {"Russian Twists"}
        elif tilt <= config.POSTURE_UPRIGHT_TILT:
            if metrics.get("wrists_up"):
                allowed = {"Pull Ups", "Jumping Jacks"}
            elif metrics.get("legs_visible", True) and features["Knee_Angle"] < config.POSTURE_SQUAT_KNEE_ANGLE:
                allowed = {"Squats"}
            else:  # hands below the head: can't be hanging from a pull-up bar
                allowed = {"Squats", "Jumping Jacks"}
        else:
            allowed = everything
        if not metrics.get("legs_visible", True):
            allowed = allowed - {"Squats", "Jumping Jacks"}  # leg exercises can't be judged without legs
        # A model trained on fewer classes keeps its own classes. An empty set means no
        # supported exercise fits this posture (the analyzer then reports Unknown).
        return allowed & everything

    def predict(self, features, metrics=None):
        """Return (label, confidence, {class: probability}) for one frame.

        metrics are the body measurements from services.analyzer.body_metrics; when given,
        physically impossible classes are removed before smoothing.
        """
        row = pd.DataFrame([[features[n] for n in config.FEATURE_ORDER]], columns=config.FEATURE_ORDER)
        probs = self._pipeline.predict_proba(row)[0]
        allowed = self.allowed_classes(features, metrics)
        self.last_allowed = allowed
        if not allowed:
            self._history.append(probs)
            probs = np.mean(self._history, axis=0)
            idx = int(np.argmax(probs))
            return self._classes[idx], float(probs[idx]), dict(zip(self._classes, map(float, probs)))
        mask = np.array([c in allowed for c in self._classes], dtype=float)
        if mask.sum() < len(mask):
            probs = probs * mask
            probs = probs / probs.sum() if probs.sum() > 0 else mask / mask.sum()
        self._history.append(probs)
        probs = np.mean(self._history, axis=0)
        idx = int(np.argmax(probs))
        return self._classes[idx], float(probs[idx]), dict(zip(self._classes, map(float, probs)))
