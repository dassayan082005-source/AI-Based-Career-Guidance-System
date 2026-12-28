import os
import hashlib
import re
import joblib
import pandas as pd
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, top_k_accuracy_score, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

import json

CATALOG_PATH = os.path.join(os.path.dirname(__file__), "career_catalog.csv")
_catalog = pd.read_csv(CATALOG_PATH, keep_default_na=False)
CAREER_INFO = {}
INTERESTS = list(dict.fromkeys(_catalog["category"].tolist()))
for _, row in _catalog.iterrows():
    CAREER_INFO[row["career"]] = {
        "name": row["career"],
        "category": row["category"],
        "salary": row["salary"],
        "subjects": json.loads(row["subjects"]),
        "skills": json.loads(row["skills"]),
        "entrance": row["entrance"],
        "colleges": json.loads(row["colleges"]),
        "growth": float(row["growth"]),
        "mu": float(row["mu"]),
        "keywords": json.loads(row["keywords"]),
    }

ALL_KEYWORDS = sorted({word for career in CAREER_INFO.values() for word in career["keywords"]})

# Dataset + Model settings

DATASET_PATH = os.path.join(os.path.dirname(__file__), "career_dataset.csv")
with open(DATASET_PATH, "rb") as dataset:
    dataset_id = hashlib.sha256(dataset.read()).hexdigest()[:16]
MODEL_PATH = os.path.join(os.path.dirname(__file__), f"career_model_{dataset_id}.pkl")
FEATURES = ["marks", "age"] + ["int_" + i for i in INTERESTS] + ["skills_text"]


def show_evaluation(model, X_test, y_test):
    predictions = model.predict(X_test)
    accuracy = accuracy_score(y_test, predictions)
    labels = model.classes_
    matrix = confusion_matrix(y_test, predictions, labels=labels)

    print(f"Accuracy: {accuracy:.2%}")
    print("Confusion Matrix (rows = actual, columns = predicted)")
    codes = [f"{i:02d}" for i in range(1, len(labels) + 1)]
    print(pd.DataFrame(matrix, index=codes, columns=codes).to_string())
    for code, career in zip(codes, labels):
        print(f"{code} = {career}")
    return accuracy


def train_model():
    df = pd.read_csv(DATASET_PATH, keep_default_na=False)
    for career, group in df.groupby("career"):
        category = CAREER_INFO[career]["category"]
        if not group["int_" + category].eq(1).all():
            raise ValueError(f"Interest mismatch for {career}")

    #  Features and Target
    X = df[FEATURES]
    y = df["career"]

    # ...Split 
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y)

    # Model 
    prep = ColumnTransformer([
        ("num", StandardScaler(), ["marks", "age"]),
        ("interest", "passthrough", ["int_" + i for i in INTERESTS]),
        ("skills", TfidfVectorizer(ngram_range=(1, 2), min_df=2), "skills_text"),
    ])
    model = Pipeline([
        ("prep", prep),
        ("clf", RandomForestClassifier(n_estimators=200, min_samples_leaf=2,
                                       n_jobs=-1, random_state=42)),
    ])
    model.fit(X_train, y_train)

    # ---------- Evaluation ----------
    proba = model.predict_proba(X_test)
    acc = show_evaluation(model, X_test, y_test)
    top3 = top_k_accuracy_score(y_test, proba, k=3, labels=model.classes_)
    # ---------- Save ----------
    bundle = {"model": model, "accuracy": round(float(acc), 4), "top3": round(float(top3), 4)}
    joblib.dump(bundle, MODEL_PATH)
    return bundle


# Server start e: model thakle load, na thakle train
if os.path.exists(MODEL_PATH):
    bundle = joblib.load(MODEL_PATH)
    # Recreate the original test split when loading a saved model.
    df = pd.read_csv(DATASET_PATH, keep_default_na=False)
    _, X_test, _, y_test = train_test_split(
        df[FEATURES], df["career"], test_size=0.2,
        random_state=42, stratify=df["career"]
    )
    show_evaluation(bundle["model"], X_test, y_test)
else:
    bundle = train_model()

model = bundle["model"]


# Prediction


def predict_careers(marks, age, interests, skills, top_n=5):
    row = {"marks": marks, "age": age, "skills_text": skills.lower()}
    for i in INTERESTS:
        row["int_" + i] = int(i in interests)
    X = pd.DataFrame([row])[FEATURES]

    proba = model.predict_proba(X)[0]
    ranked = np.argsort(-proba, kind="stable")
    top_idx = [
        idx for idx in ranked
        if CAREER_INFO[model.classes_[idx]]["category"] in interests
    ][:top_n]

    results = []
    for rank, idx in enumerate(top_idx, 1):
        name = model.classes_[idx]
        p = float(proba[idx])
        info = CAREER_INFO[name]
        results.append({
            "rank": rank,
            "name": name,
            "salary": info["salary"],
            "subjects": info["subjects"],
            "skills": info["skills"],
            "entrance": info["entrance"],
            "colleges": info["colleges"],
            "growth": info["growth"],
            "confidence": round(p * 100, 1),                       # real model probability
            "adjustedMatch": int(min(99, round(40 + 150 * p))),    # user-friendly score
            "interestMatch": info["category"],
        })
    return results


def generate_tips(marks, interests, skills, top_careers):
    top = top_careers[0]
    info = CAREER_INFO[top["name"]]
    low = skills.lower()
    missing = [k for k in info["keywords"] if k not in low][:3]

    tips = [f"🎯 Top AI prediction: {top['name']} ({top['confidence']}% confidence). "
            f"Exam: {top['entrance']}, Colleges: {', '.join(top['colleges'])}"]
    tips.append("Check the current eligibility requirements of each course you are considering.")
    if missing:
        tips.append("🛠 Skills to add: " + ", ".join(missing))
    if len(top_careers) > 1:
        tips.append(f"🔁 Backup option: {top_careers[1]['name']} ({top_careers[1]['salary']})")
    tips.append("🤝 Build a portfolio of your skills")
    return tips


def salary_min(sal):
    nums = re.findall(r"\d+", sal)
    return float(nums[0]) if nums else 0.0


