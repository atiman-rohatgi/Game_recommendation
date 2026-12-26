"""Rebuild the recommendation vectors and FAISS index from the saved text embeddings.

Run from any directory:  backend/.venv/bin/python scripts/build_vectors.py

Reads   backend/saved_artifacts/df_games.csv and the_engine/embeddings_matrix.npy
Writes  backend/saved_artifacts/final_production_vectors.npy and games_index.index

Nothing is overwritten unless every check passes. See JOURNAL.md (E1 and E2) for the reasons.
"""
import os
from pathlib import Path

import faiss
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, hstack
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import StandardScaler, normalize

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "backend" / "saved_artifacts"
GAMES_PATH = ARTIFACTS / "df_games.csv"
EMBEDDINGS_PATH = ROOT / "the_engine" / "embeddings_matrix.npy"
VECTORS_PATH = ARTIFACTS / "final_production_vectors.npy"
INDEX_PATH = ARTIFACTS / "games_index.index"

# Embedding rows of two blank-name games (app IDs 1034230 and 1467600) that were
# later removed from df_games.csv. Valid only for the current embeddings_matrix.npy.
LEFTOVER_ROWS = [66265, 80161]

NUMERICAL_FEATURES = ["game_age", "reviews_per_year", "quality_score"]
NUMERICAL_WEIGHT = 0.3
KEYWORD_WEIGHT = 2.0
PUBLISHER_WEIGHT = 1.0
SEMANTIC_WEIGHT = 1.5
DIMENSIONS = 300


def check(condition, message):
    if not condition:
        raise SystemExit(f"ERROR: {message} Nothing was overwritten.")


def load_inputs():
    games = pd.read_csv(GAMES_PATH, usecols=NUMERICAL_FEATURES + ["keyword_soup", "publisher_cleaned"])
    text_columns = ["keyword_soup", "publisher_cleaned"]
    games[text_columns] = games[text_columns].fillna("")

    embeddings = np.load(EMBEDDINGS_PATH)
    expected = len(games) + len(LEFTOVER_ROWS)
    check(len(embeddings) == expected,
          f"expected {expected} embedding rows for {len(games)} games, found {len(embeddings)}.")
    return games, np.delete(embeddings, LEFTOVER_ROWS, axis=0)


def build_vectors(games, embeddings):
    # A few huge games have extreme review counts, so compress the scale.
    games["reviews_per_year"] = np.log1p(games["reviews_per_year"])

    features = ColumnTransformer(
        [
            ("num", StandardScaler(), NUMERICAL_FEATURES),
            ("keywords", TfidfVectorizer(max_features=1000, stop_words="english",
                                         ngram_range=(1, 2), min_df=5), "keyword_soup"),
            ("publisher", TfidfVectorizer(max_features=500), "publisher_cleaned"),
        ],
        transformer_weights={
            "num": NUMERICAL_WEIGHT,
            "keywords": KEYWORD_WEIGHT,
            "publisher": PUBLISHER_WEIGHT,
        },
    ).fit_transform(games)

    combined = hstack([features, csr_matrix(embeddings * SEMANTIC_WEIGHT)], format="csr", dtype="float32")
    reduced = TruncatedSVD(n_components=DIMENSIONS, random_state=42).fit_transform(combined)
    return normalize(reduced).astype("float32")


def main():
    print("Loading games and embeddings...")
    games, embeddings = load_inputs()

    print(f"Building vectors for {len(games)} games...")
    vectors = build_vectors(games, embeddings)
    check(vectors.shape == (len(games), DIMENSIONS), f"unexpected vector shape {vectors.shape}.")
    check(np.isfinite(vectors).all(), "some vectors contain invalid numbers.")
    check(np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-3), "some vectors are not normalized.")

    index = faiss.IndexFlatL2(DIMENSIONS)
    index.add(vectors)
    check(index.ntotal == len(games), f"index has {index.ntotal} entries for {len(games)} games.")

    # Write both files in full before replacing either one.
    vectors_tmp = VECTORS_PATH.with_suffix(".npy.tmp")
    index_tmp = INDEX_PATH.with_suffix(".index.tmp")
    with open(vectors_tmp, "wb") as f:
        np.save(f, vectors)
    faiss.write_index(index, str(index_tmp))
    os.replace(vectors_tmp, VECTORS_PATH)
    os.replace(index_tmp, INDEX_PATH)
    print(f"Saved {len(games)} vectors and index entries to {ARTIFACTS}")


if __name__ == "__main__":
    main()
