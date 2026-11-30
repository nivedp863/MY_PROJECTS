"""Social Media vs Productivity - Streamlit app (converted from ML_PROJECT.ipynb)."""
import os

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import streamlit as st
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
from sklearn.tree import DecisionTreeRegressor

try:
    from importlib import import_module

    XGBRegressor = import_module("xgboost").XGBRegressor
except ImportError:  # xgboost optional
    XGBRegressor = None

TARGET = "actual_productivity_score"
BOOL_COLS = ["uses_focus_apps", "has_digital_wellbeing_enabled"]
DEFAULT_CSV = "social_media_vs_productivity.csv"

st.set_page_config(page_title="Social Media vs Productivity", page_icon="📱", layout="wide")
st.title("📱 Social Media vs Productivity")
st.caption("Data cleaning, EDA and productivity-score prediction.")


# ---------------------------------------------------------------- data
@st.cache_data(show_spinner=False)
def load_csv(file):
    return pd.read_csv(file)


@st.cache_data(show_spinner=False)
def clean(raw: pd.DataFrame):
    """Mode imputation + IQR clipping, exactly as in the notebook."""
    df = raw.copy()
    for c in BOOL_COLS:
        if c in df:
            df[c] = df[c].astype("object")
    for col in df.columns:
        mode = df[col].mode()
        if not mode.empty:
            df[col] = df[col].fillna(mode[0])
    num_cols = df.select_dtypes(include=np.number).columns
    for c in num_cols:
        q1, q3 = df[c].quantile(0.25), df[c].quantile(0.75)
        iqr = q3 - q1
        df[c] = df[c].clip(q1 - 1.5 * iqr, q3 + 1.5 * iqr)
    return df


def encode(df: pd.DataFrame):
    enc, out = {}, df.copy()
    for c in out.select_dtypes(include=object).columns:
        le = LabelEncoder()
        out[c] = le.fit_transform(out[c].astype(str))
        enc[c] = le
    return out, enc


with st.sidebar:
    st.header("Data")
    up = st.file_uploader("Upload social_media_vs_productivity.csv", type="csv")

def main(up):
    raw = None
    if up is not None:
        raw = load_csv(up)
    elif os.path.exists(DEFAULT_CSV):
        raw = load_csv(DEFAULT_CSV)

    if raw is None:
        st.info("👈 Upload the CSV in the sidebar to begin (or place it next to app.py).")
        return
    if TARGET not in raw.columns:
        st.error(f"Column '{TARGET}' not found in the uploaded file.")
        return
    st.sidebar.success(f"{raw.shape[0]:,} rows × {raw.shape[1]} columns")

    df = clean(raw)
    tab_data, tab_eda, tab_model, tab_pred = st.tabs(
        ["📄 Data", "📊 EDA", "🤖 Models", "🔮 Predict"]
    )

    # ---------------------------------------------------------------- data
    with tab_data:
        st.subheader("Raw data")
        st.dataframe(raw.head(100), use_container_width=True)
        c1, c2, c3 = st.columns(3)
        c1.metric("Rows", f"{raw.shape[0]:,}")
        c2.metric("Columns", raw.shape[1])
        c3.metric("Duplicates", int(raw.duplicated().sum()))
        l, r = st.columns(2)
        with l:
            st.subheader("Missing values (%)")
            miss = (raw.isnull().mean() * 100).sort_values(ascending=False)
            st.dataframe(miss.rename("missing %"), use_container_width=True)
        with r:
            st.subheader("Descriptive statistics")
            st.dataframe(raw.describe(include="all").T, use_container_width=True)
        st.caption("Cleaning applied: missing values → column mode; numeric outliers clipped with the 1.5×IQR rule.")

    # ---------------------------------------------------------------- EDA
    with tab_eda:
        num_cols = df.select_dtypes(include=np.number).columns.tolist()
        st.subheader("Outliers: before vs after clipping")
        col = st.selectbox("Numeric column", [c for c in raw.select_dtypes(include=np.number).columns])
        a, b = st.columns(2)
        for ax_col, data, title in ((a, raw[col].dropna(), "Before"), (b, df[col], "After")):
            fig, ax = plt.subplots(figsize=(6, 2.5))
            sns.boxplot(x=data, ax=ax)
            ax.set_title(f"{title}: {col}")
            ax_col.pyplot(fig)
            plt.close(fig)

        st.subheader("Distribution")
        col2 = st.selectbox("Column", df.columns, key="dist")
        fig, ax = plt.subplots(figsize=(8, 3.5))
        if df[col2].dtype == object or df[col2].nunique() < 12:
            sns.countplot(x=df[col2].astype(str), ax=ax)
        else:
            sns.histplot(df[col2], kde=True, ax=ax)
        st.pyplot(fig)
        plt.close(fig)

        st.subheader("Correlation heatmap")
        fig, ax = plt.subplots(figsize=(12, 8))
        sns.heatmap(df.corr(numeric_only=True), annot=True, fmt=".2f", cmap="coolwarm", ax=ax)
        st.pyplot(fig)
        plt.close(fig)

    # ---------------------------------------------------------------- models
    MODELS = {
        "Linear Regression": lambda: LinearRegression(),
        "Decision Tree": lambda: DecisionTreeRegressor(random_state=41),
        "Random Forest (30 trees, depth 3)": lambda: RandomForestRegressor(
            n_estimators=30, max_depth=3, random_state=41),
    }
    if XGBRegressor is not None:
        MODELS["XGBoost"] = lambda: XGBRegressor()

    enc_df, encoders = encode(df)
    X = enc_df.drop(columns=[TARGET])
    y = enc_df[TARGET]


    @st.cache_resource(show_spinner="Training models…")
    def train_all(X, y, test_size):
        xtr, xte, ytr, yte = train_test_split(X, y, test_size=test_size, random_state=41)
        fitted, rows, preds = {}, [], {}
        for name, make in MODELS.items():
            m = make().fit(xtr, ytr)
            p = m.predict(xte)
            fitted[name], preds[name] = m, p
            rows.append({"Model": name, "R²": r2_score(yte, p),
                         "MAE": mean_absolute_error(yte, p),
                         "MSE": mean_squared_error(yte, p)})
        res = pd.DataFrame(rows).sort_values("R²", ascending=False).reset_index(drop=True)
        return fitted, res, preds, yte


    with tab_model:
        test_size = st.slider("Test size", 0.1, 0.4, 0.2, 0.05)
        fitted, results, preds, yte = train_all(X, y, test_size)
        st.subheader("Model comparison")
        st.dataframe(results.style.format({"R²": "{:.4f}", "MAE": "{:.4f}", "MSE": "{:.4f}"}),
                     use_container_width=True)
        best = results.loc[0, "Model"]
        st.success(f"Best model by R²: **{best}**")

        choice = st.selectbox("Actual vs predicted for", list(MODELS), index=list(MODELS).index(best))
        fig, ax = plt.subplots(figsize=(7, 5))
        ax.scatter(yte, preds[choice], alpha=0.4, label="Predictions")
        lim = [yte.min(), yte.max()]
        ax.plot(lim, lim, "r--", lw=2, label="Perfect fit")
        ax.set(xlabel="Actual Productivity Score", ylabel="Predicted Productivity Score",
               title=f"Actual vs Predicted - {choice}")
        ax.legend()
        st.pyplot(fig)
        plt.close(fig)

        m = fitted[choice]
        imp = getattr(m, "feature_importances_", None)
        if imp is None and hasattr(m, "coef_"):
            imp = np.abs(m.coef_)
        if imp is not None:
            st.subheader("Feature importance")
            st.bar_chart(pd.Series(imp, index=X.columns).sort_values(ascending=False))

    # ---------------------------------------------------------------- predict
    with tab_pred:
        st.subheader("Predict actual productivity score")
        model_name = st.selectbox("Model", list(MODELS), index=list(MODELS).index(best), key="pm")
        model = fitted[model_name]
        raw_features = df.drop(columns=[TARGET])
        vals = {}
        cols = st.columns(3)
        for i, c in enumerate(raw_features.columns):
            with cols[i % 3]:
                s = raw_features[c]
                if c in encoders:
                    opts = list(encoders[c].classes_)
                    vals[c] = st.selectbox(c, opts)
                elif pd.api.types.is_integer_dtype(s) or (s.dropna() % 1 == 0).all():
                    vals[c] = st.number_input(c, float(s.min()), float(s.max()), float(s.median()), step=1.0)
                else:
                    vals[c] = st.number_input(c, float(s.min()), float(s.max()), float(s.median()))
        if st.button("Predict", type="primary"):
            row = pd.DataFrame([vals])
            for c, le in encoders.items():
                if c in row:
                    row[c] = le.transform(row[c].astype(str))
            row = row[X.columns]
            pred = float(model.predict(row)[0])
            st.metric("Predicted productivity score", f"{pred:.2f}")


main(up)
