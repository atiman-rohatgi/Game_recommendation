import numpy as np
import pandas as pd
import faiss
import random

# -------------------------
# Load Artifacts
# -------------------------
print("Loading FAISS index and vectors...")
index = faiss.read_index("saved_artifacts/games_index.index")
vectors = np.load("saved_artifacts/final_production_vectors.npy")
df_games = pd.read_csv("saved_artifacts/df_games.csv")
df_games['name_cleaned'] = df_games['name'].str.lower().str.strip().str.replace(r'\s+', ' ', regex=True)
title_to_index = pd.Series(df_games.index, index=df_games['name_cleaned'])

print(f"Dataset loaded: {len(df_games)} games.")

# -------------------------
# Metrics
# -------------------------
def precision_at_k(recommended, relevant, k):
    return len(set(recommended[:k]) & set(relevant)) / k

def recall_at_k(recommended, relevant, k):
    return len(set(recommended[:k]) & set(relevant)) / len(relevant) if relevant else 0.0

def ndcg_at_k(recommended, relevant, k):
    dcg = 0.0
    for i, game in enumerate(recommended[:k]):
        if game in relevant:
            dcg += 1 / np.log2(i + 2)
    idcg = sum(1 / np.log2(i + 2) for i in range(min(len(relevant), k)))
    return dcg / idcg if idcg > 0 else 0.0

# -------------------------
# Recommendation Function
# -------------------------
def get_recommendations_from_vector(query_vector, k=5, exclude_titles=None):
    if hasattr(index, 'nprobe'):
        index.nprobe = 10
    distances, indices = index.search(query_vector, k + (len(exclude_titles) if exclude_titles else 0))

    recs = []
    exclude_titles = set(exclude_titles or [])
    for idx in indices[0]:
        if idx >= len(df_games):
            continue
        game_data = df_games.iloc[int(idx)]
        if game_data['name_cleaned'] not in exclude_titles:
            recs.append(game_data['name_cleaned'])
        if len(recs) >= k:
            break
    return recs

# -------------------------
# Feedback-Aware Evaluation
# -------------------------
def simulate_feedback_evaluation(num_users=100, liked_per_user=20, ks=[5, 10, 20], alpha=0.2, beta=0.2):
    all_indices = list(range(len(df_games)))
    baseline = {k: {"precision": [], "recall": [], "ndcg": []} for k in ks}
    feedback = {k: {"precision": [], "recall": [], "ndcg": []} for k in ks}

    for _ in range(num_users):
        # Step 1: pick a random seed game
        seed_idx = random.choice(all_indices)
        seed_vector = vectors[seed_idx].reshape(1, -1).astype('float32')

        # Step 2: nearest neighbors = liked set
        _, indices_nn = index.search(seed_vector, liked_per_user + 1)

        liked_games = []
        for i in indices_nn[0][1:]:  # skip the seed itself
            if int(i) < len(df_games):  # safeguard against out-of-bounds
                liked_games.append(df_games.iloc[int(i)]['name_cleaned'])

        if len(liked_games) < liked_per_user:
            continue  # skip if not enough liked games

        # Step 3: train/test split
        split = int(0.8 * liked_per_user)
        train_games = liked_games[:split]
        test_games = liked_games[split:]

        # Step 4: build profile
        input_vectors = []
        for title in train_games:
            if title in title_to_index:
                idx = title_to_index[title]
                if isinstance(idx, pd.Series):
                    idx = idx.iloc[0]
                input_vectors.append(vectors[int(idx)].astype('float32'))
        if not input_vectors:
            continue

        input_vectors = np.array(input_vectors)
        profile = np.mean(input_vectors, axis=0)
        profile_norm = profile / np.linalg.norm(profile)

        # --- Baseline ---
        for k in ks:
            recs = get_recommendations_from_vector(profile_norm.reshape(1, -1).astype('float32'),
                                                   k=k, exclude_titles=train_games)
            baseline[k]["precision"].append(precision_at_k(recs, test_games, k))
            baseline[k]["recall"].append(recall_at_k(recs, test_games, k))
            baseline[k]["ndcg"].append(ndcg_at_k(recs, test_games, k))

            # --- Feedback simulation ---
            profile_updated = profile_norm.copy()
            for rec in recs:
                idx = title_to_index[rec]
                if isinstance(idx, pd.Series):
                    idx = idx.iloc[0]
                game_vec = vectors[int(idx)].astype('float32')

                if rec in test_games:  # simulate like
                    profile_updated += alpha * game_vec
                else:  # simulate dislike
                    profile_updated -= beta * game_vec

            profile_updated /= np.linalg.norm(profile_updated)

            recs_updated = get_recommendations_from_vector(profile_updated.reshape(1, -1).astype('float32'),
                                                           k=k, exclude_titles=train_games)
            feedback[k]["precision"].append(precision_at_k(recs_updated, test_games, k))
            feedback[k]["recall"].append(recall_at_k(recs_updated, test_games, k))
            feedback[k]["ndcg"].append(ndcg_at_k(recs_updated, test_games, k))

    # Average results
    final_results = {"Baseline": {}, "Post-Feedback": {}}
    for k in ks:
        final_results["Baseline"][k] = {
            "Precision@k": np.mean(baseline[k]["precision"]),
            "Recall@k": np.mean(baseline[k]["recall"]),
            "NDCG@k": np.mean(baseline[k]["ndcg"]),
        }
        final_results["Post-Feedback"][k] = {
            "Precision@k": np.mean(feedback[k]["precision"]),
            "Recall@k": np.mean(feedback[k]["recall"]),
            "NDCG@k": np.mean(feedback[k]["ndcg"]),
        }
    return final_results

# -------------------------
# Run Evaluation
# -------------------------
if __name__ == "__main__":
    for alpha, beta in [(0.1, 0.1), (0.2, 0.2), (0.5, 0.2)]:
        print(f"\n=== Running with alpha={alpha}, beta={beta} ===")
        results = simulate_feedback_evaluation(num_users=200, liked_per_user=20, ks=[5, 10, 20],
                                               alpha=alpha, beta=beta)
        for phase in ["Baseline", "Post-Feedback"]:
            print(f"\n--- {phase} ---")
            for k, metrics in results[phase].items():
                print(f"Top-{k} → P: {metrics['Precision@k']:.4f}, R: {metrics['Recall@k']:.4f}, NDCG: {metrics['NDCG@k']:.4f}")
