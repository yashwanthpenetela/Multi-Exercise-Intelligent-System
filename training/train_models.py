"""Train and compare three exercise classifiers: Random Forest, SVM and Gradient Boosting.

All models use the same eleven features (Table 3.2), the same filtered dataset
(19,970 rows) and the same stratified 60/20/20 split, so their results are directly
comparable. Hyper-parameters are chosen on the validation set by macro F1, then each
model is refit on train + validation and evaluated once on the held-out test set.

    python -m training.train_models --data data/exercise_angles.csv
    python -m training.train_models --data data/exercise_angles.csv --models random_forest svm
    python -m training.train_models --data data/exercise_angles.csv --exercises "Jumping Jacks" "Push Ups" Squats

Outputs:
    models/<model>.joblib            pipeline, label encoder, feature order, classes, metrics
    models/model_comparison.json     metrics of every model and the best one
    models/reports/                  dataset figures (Figs 4.1–4.4), per-model confusion
                                     matrices, feature importance and model comparison charts
"""
import argparse
import json
import sys
import time
from itertools import product
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier  # noqa: E402
from sklearn.inspection import permutation_importance  # noqa: E402
from sklearn.metrics import (accuracy_score, classification_report,  # noqa: E402
                             confusion_matrix, f1_score, precision_score, recall_score)
from sklearn.model_selection import train_test_split  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.preprocessing import LabelEncoder, StandardScaler  # noqa: E402
from sklearn.svm import SVC  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

MODELS = {
    "random_forest": {
        "name": "Random Forest",
        "build": lambda p, seed: RandomForestClassifier(
            random_state=seed, n_jobs=-1, class_weight="balanced", **p),
        "grid": {"n_estimators": [100, 200, 300], "max_depth": [None, 20, 30], "min_samples_leaf": [1, 2]},
    },
    "svm": {
        "name": "Support Vector Machine",
        "build": lambda p, seed: SVC(
            kernel="rbf", probability=True, class_weight="balanced", random_state=seed, **p),
        "grid": {"C": [1, 10, 100], "gamma": ["scale", 0.3]},
    },
    "gradient_boosting": {
        "name": "Gradient Boosting",
        "build": lambda p, seed: HistGradientBoostingClassifier(
            random_state=seed, class_weight="balanced", **p),
        "grid": {"learning_rate": [0.05, 0.1], "max_iter": [200, 400], "max_leaf_nodes": [31, 63]},
    },
}


def load_dataset(path, exercises=None):
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    missing = [c for c in config.FEATURE_ORDER + ["Label"] if c not in df.columns]
    if missing:
        raise SystemExit(f"Dataset is missing columns: {missing}")

    canon = {c.lower(): c for c in (exercises or config.EXERCISE_CLASSES)}
    df["Label"] = (df["Label"].astype(str).str.strip().str.lower()
                   .str.replace("[-_]", " ", regex=True).map(canon))
    df = df.dropna(subset=["Label"])
    if not pd.api.types.is_numeric_dtype(df["Side"]):
        df["Side"] = df["Side"].astype(str).str.strip().str.lower().map({"left": 0, "right": 1})
    df = df.dropna(subset=config.FEATURE_ORDER)
    return df[config.FEATURE_ORDER + ["Label"]].reset_index(drop=True)


def split(df, encoder, seed):
    X = df[config.FEATURE_ORDER]
    y = encoder.transform(df["Label"])
    X_train, X_tmp, y_train, y_tmp = train_test_split(X, y, test_size=0.4, stratify=y, random_state=seed)
    X_val, X_test, y_val, y_test = train_test_split(X_tmp, y_tmp, test_size=0.5, stratify=y_tmp, random_state=seed)
    return X_train, X_val, X_test, y_train, y_val, y_test


def make_pipeline(spec, params, seed):
    return Pipeline([("scaler", StandardScaler()), ("clf", spec["build"](params, seed))])


def train_one(key, data, encoder, seed, n_samples, dataset_name):
    spec = MODELS[key]
    X_train, X_val, X_test, y_train, y_val, y_test = data
    print(f"\n=== {spec['name']} ===")

    best_params, best_f1 = None, -1.0
    keys = list(spec["grid"])
    for values in product(*spec["grid"].values()):
        params = dict(zip(keys, values))
        model = make_pipeline(spec, params, seed).fit(X_train, y_train)
        f1 = f1_score(y_val, model.predict(X_val), average="macro")
        print(f"  {params} -> val macro F1 = {f1:.4f}")
        if f1 > best_f1:
            best_params, best_f1 = params, f1

    t0 = time.perf_counter()
    pipeline = make_pipeline(spec, best_params, seed).fit(
        pd.concat([X_train, X_val]), np.concatenate([y_train, y_val]))
    train_seconds = time.perf_counter() - t0

    y_pred = pipeline.predict(X_test)
    # Single-row latency, which is what live mode needs (one worker, as in the app).
    if hasattr(pipeline.steps[-1][1], "n_jobs"):
        pipeline.steps[-1][1].n_jobs = 1
    row = X_test.iloc[[0]]
    pipeline.predict_proba(row)
    t0 = time.perf_counter()
    for _ in range(50):
        pipeline.predict_proba(row)
    latency_ms = (time.perf_counter() - t0) / 50 * 1000

    classes = list(encoder.classes_)
    metrics = {
        "model": spec["name"],
        "test_accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "test_macro_precision": round(float(precision_score(y_test, y_pred, average="macro")), 4),
        "test_macro_recall": round(float(recall_score(y_test, y_pred, average="macro")), 4),
        "test_macro_f1": round(float(f1_score(y_test, y_pred, average="macro")), 4),
        "val_macro_f1": round(float(best_f1), 4),
        "best_params": best_params,
        "train_seconds": round(train_seconds, 2),
        "latency_ms_per_frame": round(latency_ms, 2),
        "n_samples": n_samples,
        "split": {"train": len(X_train), "val": len(X_val), "test": len(X_test)},
        "dataset": dataset_name,
        "confusion_matrix": confusion_matrix(y_test, y_pred).tolist(),
        "classification_report": classification_report(y_test, y_pred, target_names=classes, output_dict=True),
    }
    print(classification_report(y_test, y_pred, target_names=classes, digits=4))
    print(f"Best {best_params} | test acc {metrics['test_accuracy']:.4f} | macro F1 {metrics['test_macro_f1']:.4f} "
          f"| {latency_ms:.2f} ms/frame")
    return pipeline, metrics, y_pred


# --------------------------------------------------------------------------- figures
def plot_dataset_figures(df, out_dir):
    numeric = [c for c in config.FEATURE_ORDER if c != "Side"]

    counts = df["Label"].value_counts()
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(counts.index, counts.values, color="#4C78A8")
    ax.set_title("Target class distribution")
    ax.set_ylabel("Samples")
    for i, v in enumerate(counts.values):
        ax.text(i, v, str(v), ha="center", va="bottom")
    fig.tight_layout()
    fig.savefig(out_dir / "class_distribution.png", dpi=150)
    plt.close(fig)

    labels = sorted(df["Label"].unique())
    fig, axes = plt.subplots(2, 5, figsize=(18, 7))
    for ax, col in zip(axes.ravel(), numeric):
        ax.boxplot([df.loc[df["Label"] == lab, col] for lab in labels])
        ax.set_xticks(range(1, len(labels) + 1), labels, rotation=20, fontsize=8)
        ax.set_title(col, fontsize=10)
    fig.suptitle("Feature distributions across the three exercises")
    fig.tight_layout()
    fig.savefig(out_dir / "feature_distributions.png", dpi=150)
    plt.close(fig)

    corr = df[numeric].corr()
    fig, ax = plt.subplots(figsize=(9, 7.5))
    im = ax.imshow(corr.fillna(0), cmap="coolwarm", vmin=-1, vmax=1)
    ax.set_xticks(range(len(numeric)), numeric, rotation=60, ha="right", fontsize=8)
    ax.set_yticks(range(len(numeric)), numeric, fontsize=8)
    for i in range(len(numeric)):
        for j in range(len(numeric)):
            v = corr.iloc[i, j]
            ax.text(j, i, "–" if np.isnan(v) else f"{v:.2f}", ha="center", va="center", fontsize=7)
    ax.set_title("Correlation matrix of the numeric features")
    fig.colorbar(im)
    fig.tight_layout()
    fig.savefig(out_dir / "correlation_matrix.png", dpi=150)
    plt.close(fig)

    side_counts = df["Side"].map({0: "left", 1: "right"}).value_counts()
    fig, ax = plt.subplots(figsize=(4.5, 3.5))
    ax.bar(side_counts.index, side_counts.values, color="#4C78A8")
    ax.set_title("Distribution of the Side feature")
    for i, v in enumerate(side_counts.values):
        ax.text(i, v, str(v), ha="center", va="bottom")
    fig.tight_layout()
    fig.savefig(out_dir / "side_distribution.png", dpi=150)
    plt.close(fig)


def plot_confusion(cm, classes, title, path):
    cm = np.array(cm)
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(classes)), classes, rotation=20)
    ax.set_yticks(range(len(classes)), classes)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title(title)
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(j, i, cm[i, j], ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black")
    fig.colorbar(im)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_importance(values, title, path):
    order = np.argsort(values)
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    ax.barh(np.array(config.FEATURE_ORDER)[order], np.array(values)[order], color="#4C78A8")
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_comparison(results, path):
    names = [m["model"] for m in results]
    metric_keys = [("test_accuracy", "Accuracy"), ("test_macro_precision", "Macro precision"),
                   ("test_macro_recall", "Macro recall"), ("test_macro_f1", "Macro F1")]
    x = np.arange(len(names))
    width = 0.2
    colors = ["#4C78A8", "#72B7B2", "#F58518", "#54A24B"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for i, (k, label) in enumerate(metric_keys):
        vals = [m[k] * 100 for m in results]
        bars = ax.bar(x + (i - 1.5) * width, vals, width, label=label, color=colors[i])
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.05, f"{v:.1f}", ha="center", va="bottom", fontsize=7)
    lo = min(m[k] for m in results for k, _ in metric_keys) * 100
    ax.set_ylim(max(0, lo - 3), 100.5)
    ax.set_xticks(x, names)
    ax.set_ylabel("Score (%)")
    ax.set_title("Model comparison on the test set")
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    ap.add_argument("--out-dir", default=str(config.MODELS_DIR))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--exercises", nargs="+", default=config.EXERCISE_CLASSES, choices=config.EXERCISE_CLASSES,
                    help="classes to train on (report Phase I: \"Jumping Jacks\" \"Push Ups\" Squats)")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    report_dir = out_dir / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)

    df = load_dataset(args.data, args.exercises)
    print(f"Filtered dataset: {len(df)} samples")
    print(df["Label"].value_counts().to_string())
    plot_dataset_figures(df, report_dir)

    encoder = LabelEncoder().fit(args.exercises)
    data = split(df, encoder, args.seed)
    print(f"Split: train={len(data[0])} val={len(data[1])} test={len(data[2])}")
    classes = list(encoder.classes_)

    results = {}
    for key in args.models:
        pipeline, metrics, _ = train_one(key, data, encoder, args.seed, len(df), Path(args.data).name)
        X_test, y_test = data[2], data[5]

        if key == "random_forest":
            importance = pipeline.named_steps["clf"].feature_importances_
            imp_title = "Random Forest feature importance"
        else:
            importance = permutation_importance(pipeline, X_test, y_test, n_repeats=5,
                                                random_state=args.seed, n_jobs=-1).importances_mean
            imp_title = f"{metrics['model']} permutation importance"
        metrics["feature_importance"] = dict(zip(config.FEATURE_ORDER, np.round(importance, 4).tolist()))

        joblib.dump({
            "key": key,
            "pipeline": pipeline,
            "label_encoder": encoder,
            "feature_order": config.FEATURE_ORDER,
            "classes": classes,
            "metrics": metrics,
        }, out_dir / f"{key}.joblib")
        plot_confusion(metrics["confusion_matrix"], classes, f"{metrics['model']} — confusion matrix",
                       report_dir / f"confusion_matrix_{key}.png")
        plot_importance(importance, imp_title, report_dir / f"feature_importance_{key}.png")
        results[key] = metrics

    # Merge with previously trained models so a partial run keeps the others.
    comp_path = out_dir / "model_comparison.json"
    previous = json.loads(comp_path.read_text())["models"] if comp_path.exists() else {}
    previous.update(results)
    previous = {k: v for k, v in previous.items() if (out_dir / f"{k}.joblib").exists()}
    best = max(previous, key=lambda k: (previous[k]["test_macro_f1"], previous[k]["test_accuracy"]))
    comp_path.write_text(json.dumps({"best": best, "models": previous}, indent=2))
    plot_comparison([previous[k] for k in previous], report_dir / "model_comparison.png")

    print("\n=== Summary (test set) ===")
    print(f"{'Model':<26}{'Accuracy':>10}{'Macro F1':>10}{'ms/frame':>10}")
    for k, m in previous.items():
        flag = "  <- best" if k == best else ""
        print(f"{m['model']:<26}{m['test_accuracy']*100:>9.2f}%{m['test_macro_f1']*100:>9.2f}%"
              f"{m['latency_ms_per_frame']:>10.2f}{flag}")


if __name__ == "__main__":
    main()
