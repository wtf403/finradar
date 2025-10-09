import numpy as np
import pandas as pd
import polars as pl
import pickle
from pathlib import Path
from catboost import CatBoostClassifier
from sklearn.model_selection import train_test_split, StratifiedKFold
from sklearn.metrics import f1_score
import logging

from src.worker.repositories.transaction_repository import TransactionRepository


class MLService:
    """Machine Learning service for fraud detection using CatBoost."""

    MODEL_PATH = Path("fraud_model.cbm")
    CATEGORICALS_PATH = Path("categoricals.pkl")

    def __init__(self, use_gpu: bool = True):
        self.model: CatBoostClassifier | None = None
        self.logger = logging.getLogger(__name__)
        self.categoricals: list[str] | None = None
        self.all_features: list[str] | None = None
        self.use_gpu = use_gpu
        self._load_model()

    # =====================================================
    # =================== CORE METHODS =====================
    # =====================================================

    def _load_model(self):
        """Load CatBoost model and feature metadata from disk."""
        if self.MODEL_PATH.exists():
            self.model = CatBoostClassifier()
            self.model.load_model(str(self.MODEL_PATH))
            self.logger.info("Model loaded successfully from disk.")
        else:
            self.train_model()
            self.logger.info("Model started training")

        if self.CATEGORICALS_PATH.exists():
            with open(self.CATEGORICALS_PATH, "rb") as f:
                metadata = pickle.load(f)
                self.categoricals = metadata.get("categoricals", [])
                self.all_features = metadata.get("all_features", [])
            self.logger.info("Categorical feature metadata and feature list loaded.")

    def _save_model(self, model: CatBoostClassifier, cats: list[str], all_features: list[str]):
        """Save trained model and feature metadata."""
        model.save_model(str(self.MODEL_PATH))
        with open(self.CATEGORICALS_PATH, "wb") as f:
            pickle.dump({"categoricals": cats, "all_features": all_features}, f)
        self.logger.info("Model and metadata saved successfully.")

    # =====================================================
    # =================== TRAINING =========================
    # =====================================================

    def train_model(self):
        """Train a CatBoost model on all transactions from the repository."""
        repo = TransactionRepository()
        transactions = repo.get_all_transactions()
        if not transactions:
            raise ValueError("No transactions found for training.")

        df = pl.DataFrame(transactions)
        df = df.with_columns(
            pl.when(pl.col("status").is_in(["ALERT", "ERROR"]))
            .then(0)
            .otherwise(1)
            .alias("fraud_true")
        )

        model, top_features, f1, cv_scores, cats, all_features = self._catboost_analyse(
            df,
            target_col="fraud_true",
            hyperparams={
                "iterations": 500,
                "learning_rate": 0.03,
                "depth": 7,
            },
            use_cv=True,
            cv_folds=5,
            use_gpu=self.use_gpu,
        )

        # Save results
        self._save_model(model, cats, all_features)
        self.model = model
        self.categoricals = cats
        self.all_features = all_features

        self.logger.info("Model trained and ready for inference.")

        return {
            "message": "Model trained successfully",
            "f1_score": f1,
            "cv_mean_f1": cv_scores["mean_f1"] if cv_scores else None,
            "top_features": top_features,
            "all_features": all_features,
        }

    # =====================================================
    # =================== INFERENCE ========================
    # =====================================================

    def predict(self, transaction: dict) -> dict:
        if not self.model:
            raise RuntimeError("Model not loaded.")

        if not self.all_features:
            raise RuntimeError("Feature list not available. Train or load model first.")

        df = pd.DataFrame([transaction])

        # Add any missing columns
        for col in self.all_features:
            if col not in df.columns:
                if col in self.categoricals:
                    df[col] = "unknown"
                else:
                    df[col] = 0

        # Ensure same column order as training
        df = df[self.all_features]

        prob = self.model.predict_proba(df)[0][1]
        return {"is_fraud": bool(prob > 0.5), "probability": float(prob)}

    # =====================================================
    # ============ INTERNAL TRAINING LOGIC ================
    # =====================================================

    def _catboost_analyse(
        self,
        df: pl.DataFrame,
        target_col: str = "fraud_true",
        cat_features_nuniques: int = 30,
        hyperparams: dict | None = None,
        random_state: int = 42,
        use_cv: bool = True,
        cv_folds: int = 5,
        use_gpu: bool = False,
    ):
        """Core CatBoost training pipeline."""

        df_pd = df.to_pandas()

        # --- Cleanup ---
        list_columns = []
        for col in df_pd.columns:
            if df_pd[col].dtype == object:
                sample_val = df_pd[col].dropna().iloc[0] if len(df_pd[col].dropna()) > 0 else None
                if isinstance(sample_val, (list, np.ndarray)):
                    list_columns.append(col)

        if list_columns:
            df_pd = df_pd.drop(columns=list_columns)

        to_drop = []
        for col in df_pd.columns:
            col_lower = col.lower()
            if any(x in col_lower for x in ["id", "ip", "hash", "datetime", "timestamp", "status", "fraud_type"]):
                to_drop.append(col)

        to_drop = list(set(to_drop) - {target_col})
        if to_drop:
            df_pd = df_pd.drop(columns=to_drop, errors="ignore")

        # --- Handle missing values ---
        df_pd = df_pd.replace({None: np.nan}).infer_objects(copy=False)
        df_pd = df_pd.fillna(-9999)  # placeholder for missing numeric values

        feature_cols = [col for col in df_pd.columns if col != target_col]

        categoricals, numerics = [], []
        for col in feature_cols:
            dtype = df_pd[col].dtype
            try:
                nunique = df_pd[col].nunique()
                if dtype in ["object", "category", "string"] or dtype == "bool":
                    if nunique <= cat_features_nuniques:
                        categoricals.append(col)
                elif dtype in ["int64", "float64", "int32", "float32"]:
                    numerics.append(col)
            except Exception:
                continue

        for col in numerics:
            df_pd[col] = pd.to_numeric(df_pd[col], errors="coerce").fillna(-9999)

        all_features = categoricals + numerics
        X = df_pd[all_features].copy()
        y = df_pd[target_col].astype(int)

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.25, shuffle=True, stratify=y, random_state=random_state
        )

        params = {
            "iterations": 500,
            "learning_rate": 0.05,
            "depth": 6,
            "l2_leaf_reg": 3,
            "eval_metric": "F1",
            "random_seed": random_state,
            "logging_level": "Silent",
            "task_type": "GPU" if use_gpu else "CPU",
        }
        if hyperparams:
            params.update(hyperparams)

        # --- Cross-validation ---
        cv_scores = None
        if use_cv:
            skf = StratifiedKFold(n_splits=cv_folds, shuffle=True, random_state=random_state)
            cv_f1_scores = []
            for fold, (train_idx, val_idx) in enumerate(skf.split(X_train, y_train), 1):
                X_fold_train, X_fold_val = X_train.iloc[train_idx], X_train.iloc[val_idx]
                y_fold_train, y_fold_val = y_train.iloc[train_idx], y_train.iloc[val_idx]

                fold_model = CatBoostClassifier(**params)
                categorical_indices = [X_train.columns.get_loc(c) for c in categoricals]
                fold_model.fit(
                    X_fold_train,
                    y_fold_train,
                    cat_features=categorical_indices,
                    eval_set=(X_fold_val, y_fold_val),
                    verbose=0
                )

                y_pred = fold_model.predict(X_fold_val)
                f1 = f1_score(y_fold_val, y_pred)
                cv_f1_scores.append(f1)
                self.logger.info(f"Fold {fold}: F1 = {f1:.4f}")

            cv_scores = {
                "mean_f1": np.mean(cv_f1_scores),
                "std_f1": np.std(cv_f1_scores),
                "fold_scores": cv_f1_scores,
            }

        # --- Train final model ---
        model = CatBoostClassifier(**params)
        categorical_indices = [X_train.columns.get_loc(c) for c in categoricals]
        model.fit(
            X_train,
            y_train,
            cat_features=categorical_indices,
            eval_set=(X_test, y_test),
            verbose=0
        )

        y_pred = model.predict(X_test)
        f1 = f1_score(y_test, y_pred)

        importances_df = pd.DataFrame({
            "feature": all_features,
            "importance": model.feature_importances_,
        }).sort_values("importance", ascending=False)

        top_features = list(importances_df.head(10)["feature"])

        self.logger.info(f"Training complete. F1={f1:.4f}")
        return model, top_features, f1, cv_scores, categoricals, all_features
