# FitVision: Multi-Exercise Intelligent System

Implementation of the VNR VJIET Major Project: *Development of a Multi-Exercise Intelligent System
for exercise recognition and correction*. It recognizes **Squats, Push Ups, Jumping Jacks, Pull Ups,
Russian Twists and Biceps Curls**, says **Unknown** for any other movement, counts repetitions, detects form errors and writes a coaching report. It works on a **live
webcam**, **uploaded videos** and **single photos**.

- **Backend:** Python, Flask, MediaPipe, OpenCV and scikit-learn (`app.py`, `services/`).
- **Frontend:** React, Vite, Tailwind CSS and Recharts (`frontend/`).

## Features

| Page | What it does |
|---|---|
| **Dashboard** | Totals for sessions, reps, form score and calories; a progress chart; the active model |
| **Live Coach** | Live webcam analysis with a skeleton overlay and joint-angle labels. Also: rep counter with a target-reps ring, live form alerts, voice feedback, a 3-2-1 countdown, a session timer and a full report when you stop |
| **Video Analysis** | Upload with a progress bar; returns an annotated H.264 video, per-exercise stats, a rep-by-rep chart and an AI coaching report |
| **Photo Check** | Pose recognition with per-class confidence, a form check and joint angles for one image |
| **Models** | Compares Random Forest, SVM and Gradient Boosting: metrics chart, confusion matrices, feature importance, dataset figures, and switching the active model |
| **History** | Every session is saved, with trend charts and totals |
| **AI Coach Setup** | Paste a free Groq or Gemini key; the app tests it, saves it to `.env` and picks the best free model automatically |

Other features:

- **Report download:** any session can be saved as a Markdown report.
- **Form score:** the percentage of reps with no form errors.
- **Rep timing:** the time each rep took.
- **Calorie estimate:** based on MET values and your body weight.
- **Prediction smoothing:** the confidence of each prediction is averaged over 15 frames.

## Form correction

Every error comes with a correction cue. The cue is shown on screen and spoken in live mode.

| Exercise | Error | How it's detected | View |
|---|---|---|---|
| Squats | Squat too deep | knee < 60° (report, Table 4.4) | side |
| Squats | Leaning too far forward | torso > 50° from vertical while knee < 120° | side |
| Squats | Knees caving in | knee width / ankle width < 0.75 while squatting | front |
| Squats | Partial squat | knee went below 130° but not below 90° | any |
| Push Ups | Hip sagging / Hips too high | hip < 160° (report); which one depends on whether the hip is below or above the shoulder–ankle line | side |
| Push Ups | Partial push-up | elbow went below 130° but not below 90° | any |
| Jumping Jacks | Insufficient arm extension | elbow < 130° with arms raised (report) | any |
| Jumping Jacks | Feet not wide enough | ankle width / hip width < 1.4 with arms up | front |
| Jumping Jacks | Arms not raised fully | shoulder went above 75° but not above 110° | any |
| Squats, Push Ups | Rushed rep | rep shorter than 0.8 s | any |

All thresholds are in `config.py`.

The report's rule "knee < 60°" was called *Knee caving* in Table 4.4. A small knee angle actually
means a very deep squat; knee caving is the knees collapsing inward, which can only be seen from
the front. The app therefore names the 60° rule **Squat too deep** and detects real **Knees
caving in** separately. Update Table 4.4 to match.

## Posture-aware classification

The dataset's squats were filmed from the front, and its ground angles carry no orientation
information. As a result, every model labelled side-view squats as push-ups. The app now uses the
torso's angle from vertical, which works from any camera direction, to rule out impossible
classes before taking the model's answer:

- **Horizontal torso:** Push Ups.
- **Seated on the floor** (feet near hip level, hips and knees bent): Russian Twists.
- **Upright torso, hands above the head:** Pull Ups or Jumping Jacks.
- **Upright torso, hands lower:** Squats or Jumping Jacks, and Squats when the knee is clearly bent.
- **Legs out of frame:** Squats and Jumping Jacks are ruled out, because MediaPipe guesses the
  hidden knees and ankles.

`tests/test_analyzer.py` checks this for all three models.

## Changes after testing on real videos

`test/` holds freely licensed exercise videos (see `test/CREDITS.md`). Run
`python scripts/evaluate_videos.py` to see what the app detects in each one. Testing showed:

- **Rep thresholds.** In 2D, straight arms rarely measure as straight as the report's thresholds
  assume. Push-up tops reached only 150–160° (threshold 160°) and overhead arms in jumping jacks
  130–145° (threshold 150°), so most reps were missed. They are now 145° and 110°.
- **Side-view squats.** The model gives them under 5% probability, because the dataset's squats
  were filmed from the front. Posture and movement now decide, and the model only chooses
  between exercises that fit the posture.
- **Push-ups** need a plank: legs visible, a straight body (hip > 110°), and either a horizontal
  torso or hands at floor level, which also catches push-ups filmed from the front. Bending over
  or lying down is not a push-up.
- **Close-ups.** If the shoulder and hip are not clearly inside the picture, the result is Unknown.
- **Stable labels.** A new exercise label must last 0.6 s before it is shown, so one set's reps
  aren't split across exercises.

## Unknown movements and biceps curls

The models are closed-set: they always choose one of the classes they were trained on. Before this
change, a kneeling biceps curl with the legs cut off was reported as **Squats (100%)** and its reps
were counted. The analyzer now checks the label against how the body actually moves over the last
2 seconds:

1. **Biceps Curls** (rule-based, because the dataset has no curls): one elbow goes from straight
   (> 130°) to well bent (< 85°) while that upper arm stays by the side (< 45°), and the knees and
   hips stay still. Reps are counted for each arm separately, so alternating curls work too. Form
   checks: elbow drifting forward, swinging the weight, partial curl and rushed rep.
2. **Unknown** if no supported exercise fits the posture (see above), for example kneeling with
   the legs out of frame, lying down, or a close-up.
3. **Movement decides.** If the predicted exercise's main joint barely moves (< 15°) while the
   main joint of another posture-possible exercise clearly moves (> 35°), that exercise is used
   instead. If only some other joint moves, the result is **Unknown**. The main joints are:
   Squats, knee; Push Ups and Pull Ups, elbow; Jumping Jacks, shoulder; Russian Twists, hand
   side-to-side.

Unknown movements are not counted and get no form checks. Photo mode cannot detect curls, because
a single image has no movement.

## Free AI coaching

Both providers have free tiers that need no credit card:

- **Groq** (primary): https://console.groq.com/keys
- **Google Gemini** (fallback): https://aistudio.google.com/apikey

Open **AI Coach Setup** in the app and paste a key. You can also put it in `.env` as
`GROQ_API_KEY` or `GEMINI_API_KEY`.

The app lists the models your key can use and picks a suitable one, so it keeps working when
providers retire models. To force a specific model, set `GROQ_MODEL` or `GEMINI_MODEL`.

If both providers fail, for example because a free-tier limit was reached, the report falls back
to built-in rules. Only workout numbers are sent to the provider, never images.

## Pipeline

```
Camera / video / photo → MediaPipe Pose (33 landmarks) → 11 biomechanical features
 → classifier (RF / SVM / GB, probabilities averaged over 15 frames)
 → repetition counter + form detector → per-rep log, form score, calories
 → annotated output → coaching (Groq → Gemini → built-in rules) → history
```

| Module | File | Report reference |
|---|---|---|
| Configuration and thresholds | `config.py` | Tables 3.1, 3.2, 4.2, 4.3, 4.4 |
| Pose detection | `services/pose_detector.py` | Sec. 3.3, Table 4.2 |
| Angle calculation | `services/angle_calculator.py` | Sec. 3.3, Table 3.2 |
| Classification and model registry | `services/exercise_classifier.py` | Sec. 3.4 |
| Per-frame session analysis | `services/analyzer.py` | Sec. 4.3 |
| Repetition counting | `services/repetition_counter.py` | Table 4.3 |
| Form detection | `services/form_detector.py` | Table 4.4 |
| Video processing | `services/video_processor.py` | Sec. 4.3 |
| Coaching service | `services/coaching_service.py` | Sec. 4.3 |
| Workout history | `services/history.py` | |
| REST API and static hosting | `app.py` | Sec. 4.3 |
| Model training and comparison | `training/train_models.py` | Sec. 4.4, Table 4.6, Figs. 4.1–4.6 |
| Web interface | `frontend/src/` | |

## Setup

You need Python 3.10 to 3.12, because MediaPipe has no wheels for newer versions, and Node.js 18
or later.

```bash
# backend
python3.11 -m venv .venv            # or: uv venv --python 3.11 .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                # optional: GROQ_API_KEY / GEMINI_API_KEY for AI coaching

# frontend
cd frontend && npm install && npm run build && cd ..
```

FFmpeg comes bundled through `imageio-ffmpeg`.

## Run

```bash
python app.py                       # open http://127.0.0.1:8000
```

The default port is **8000**, not 5000, because macOS AirPlay Receiver takes port 5000. To
change it, set `PORT` in `.env`.

The browser only allows camera access on `localhost` / `127.0.0.1` or over HTTPS.

**Frontend development with hot reload:** keep `python app.py` running, then run
`cd frontend && npm run dev` and open http://localhost:5173. API calls are proxied to Flask.

## Dataset and training

`data/exercise_angles.csv` comes from the Kaggle
[Exercise Detection dataset](https://www.kaggle.com/datasets/mrigaankjaswal/exercise-detection-dataset).
It has 31,033 samples: Push Ups 9,764, Pull Ups 6,659, Jumping Jacks 5,209, Squats 4,997 and
Russian Twists 4,404. The app uses all five classes. Keeping only the report's three exercises
(`--exercises "Squats" "Push Ups" "Jumping Jacks"`) gives the report's **19,970 samples**. Those
models and their figures are archived in `models/three_class/`.

To download it again:

```bash
curl -L -o data/ds.zip https://www.kaggle.com/api/v1/datasets/download/mrigaankjaswal/exercise-detection-dataset
unzip -o data/ds.zip -d data && rm data/ds.zip
```

To train:

```bash
python -m training.train_models --data data/exercise_angles.csv                 # all three models
python -m training.train_models --data data/exercise_angles.csv --models svm    # just one
```

Every model uses the same stratified 60/20/20 split: 18,619 train, 6,207 validation and 6,207 test
(three-class: 11,982 / 3,994 / 3,994).
Hyper-parameters are grid-searched on the validation set by macro F1. Each model is then refit on
train plus validation and evaluated once on the test set.

Outputs:

- `models/<model>.joblib` for each model.
- `models/model_comparison.json`, which also names the best model.
- `models/reports/`: dataset figures 4.1–4.4, plus a confusion matrix and feature importance for
  each model, and `model_comparison.png`.

### Results (test set, seed 42)

Five classes (used by the app):

| Model | Accuracy | Precision | Recall | Macro F1 | ms / frame |
|---|---|---|---|---|---|
| **Gradient Boosting** (default) | 96.79% | 96.66% | 96.52% | 96.59% | 12.71 |
| Random Forest | 96.78% | 96.73% | 96.45% | 96.58% | 3.23 |
| Support Vector Machine | 94.41% | 93.94% | 93.95% | 93.93% | 0.39 |

Three classes (the report's setup, `models/three_class/`):

| Model | Accuracy | Precision | Recall | Macro F1 | ms / frame |
|---|---|---|---|---|---|
| **Random Forest** | **98.42%** | 98.28% | 98.11% | **98.20%** | 4.34 |
| Gradient Boosting | 98.40% | 98.30% | 98.08% | 98.19% | 2.20 |
| Support Vector Machine | 97.57% | 97.17% | 97.15% | 97.16% | 0.31 |
| *Report, Random Forest (Table 4.6)* | *98.10%* | | | *97.85%* | |

The ground angles in this dataset are only ever +90° or −90°, so the app always supplies 90°. On
the test set this lowers Random Forest accuracy from 98.42% to 98.32%. See the note in
`services/angle_calculator.py`.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Status, loaded models, coaching providers |
| GET | `/api/models` | Metrics of every model and the default |
| POST | `/api/analyze` | `video`, `model`, `weight` → annotated video URL, summary, coaching |
| POST | `/api/image` | `image`, `model` → exercise, probabilities, angles, errors, annotated image |
| POST | `/api/live/start` | `model`, `weight` → `session_id` |
| POST | `/api/live/frame` | `session_id`, `frame` (JPEG) → landmarks, exercise, reps, errors, angles |
| POST | `/api/live/stop` | `session_id` → summary and coaching (saved to history) |
| GET / DELETE | `/api/history` | List or clear workout history |
| GET / POST / DELETE | `/api/settings/ai` | AI provider status / save (verified) key / remove key |
| POST | `/api/settings/ai/test` | Send a test prompt with the saved key |

## Tests

```bash
python -m pytest -q
```

## Notes and limitations

- Angles are measured in the 2D image plane. A side view works best for squats and push-ups, and a
  front view for jumping jacks.
- The Jumping Jacks elbow check only runs while the arms are raised (shoulder > 90°).
- Keep your whole body in frame. When the legs are cut off, only upper-body exercises are
  recognized.
- Biceps curls are recognized by rules, not by a trained model.
- Calories are rough estimates.
- This is general fitness guidance, not medical advice.
