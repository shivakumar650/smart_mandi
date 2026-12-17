from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from preprocessing import CATEGORICAL, NUMERIC


def build_model():
    prep = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
        ("num", SimpleImputer(strategy="median"), NUMERIC),
    ])
    # Kept small on purpose: this model ships inside a serverless function.
    return Pipeline([("preprocess", prep), ("regressor", RandomForestRegressor(n_estimators=60, max_depth=10, min_samples_leaf=3, random_state=42, n_jobs=-1))])


def build_baseline():
    return Pipeline([("preprocess", build_model().named_steps["preprocess"]), ("regressor", DummyRegressor(strategy="mean"))])
