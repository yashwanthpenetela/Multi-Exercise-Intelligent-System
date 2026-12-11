"""Run every test video through the analyzer and print what the app detects.

    python scripts/evaluate_videos.py                 # all videos in test/
    python scripts/evaluate_videos.py test/squats_1.mp4 --seconds 30

For each video: share of frames per label, reps and partial reps per exercise, and a
timeline with one label per second (".." = no person, "Un" = Unknown).
"""
import argparse
import collections
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services.analyzer import SessionAnalyzer  # noqa: E402
from services.exercise_classifier import ModelRegistry  # noqa: E402


def evaluate(path, artifact, key, seconds):
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    an = SessionAnalyzer(artifact, key)
    labels, timeline, i = collections.Counter(), [], 0
    while i < fps * seconds:
        ok, frame = cap.read()
        if not ok:
            break
        if frame.shape[1] > 960:  # faster, same result
            frame = cv2.resize(frame, (960, int(frame.shape[0] * 960 / frame.shape[1])))
        r = an.process(frame, i / fps)
        if i % int(fps) == 0:
            timeline.append(r["exercise"][:2] if r.get("pose") else "..")
        if r.get("pose"):
            labels[r["exercise"]] += 1
        i += 1
    an.close()
    s = an.summary()
    total = sum(labels.values()) or 1
    found = ", ".join(f"{k} {v * 100 / total:.0f}%" for k, v in labels.most_common(3)) or "no person"
    reps = {k: v for k, v in s["repetitions"].items() if v}
    print(f"{path.name}  ({i / fps:.0f}s)\n  labels: {found}\n  reps: {reps or 'none'}"
          f"  partial: {s['partial_reps'] or 'none'}\n  timeline: {' '.join(timeline)}\n", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("videos", nargs="*", type=Path)
    ap.add_argument("--seconds", type=float, default=60, help="analyse at most this much of each video")
    ap.add_argument("--model", default=None, help="random_forest, svm or gradient_boosting (default: best)")
    args = ap.parse_args()
    videos = args.videos or sorted((Path(__file__).resolve().parents[1] / "test").glob("*.mp4"))
    key, artifact = ModelRegistry().get(args.model)
    print(f"Model: {key}\n")
    for v in videos:
        evaluate(v, artifact, key, args.seconds)


if __name__ == "__main__":
    main()
