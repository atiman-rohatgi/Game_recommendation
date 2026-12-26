from fastapi import FastAPI, HTTPException, Depends, Body
from pydantic import BaseModel, Field
from contextlib import asynccontextmanager
import numpy as np
import pandas as pd
import faiss
import ast
import os
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
import chromadb
import re
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from fastapi.security import OAuth2PasswordRequestForm
from . import crud, models, schemas, security, database
import requests


# --- 1. Pydantic Models ---
class UserInput(BaseModel):
    app_ids: list[int] = Field(..., example=[1174180, 292030])  # Steam app IDs
    ratings: list[int] = Field(..., example=[10, 10])

class PlatformInfo(BaseModel):
    windows: bool
    mac: bool
    linux: bool
    ps4: bool
    ps5: bool
    xbox: bool

class RecommendedGame(BaseModel):
    appid: int
    name: str
    platforms: PlatformInfo

class RecommendationResponse(BaseModel):
    recommendations: list[RecommendedGame]

class ChatInput(BaseModel):
    query: str = Field(..., example="What is the game [Ready or Not] about?")

class ChatResponse(BaseModel):
    answer: str

class SearchResult(BaseModel):
    appid: int
    name: str
    year: str       # year and publisher tell apart games that share a name
    publisher: str

class SearchResponse(BaseModel):
    results: list[SearchResult]

# --- 2. Global Object ---
ml_models = {}

# --- 3. Lifespan ---
def check_artifacts(df_games, vectors, index):
    """Games, vectors and index entries are matched by row, so their counts must be equal."""
    if not (len(df_games) == len(vectors) == index.ntotal):
        raise RuntimeError(
            f"Mismatched artifacts: {len(df_games)} games, {len(vectors)} vectors, "
            f"{index.ntotal} index entries. Run scripts/build_vectors.py to rebuild them."
        )
    if vectors.shape[1] != index.d:
        raise RuntimeError(
            f"Mismatched artifacts: vectors have {vectors.shape[1]} dimensions, the index has {index.d}. "
            "Run scripts/build_vectors.py to rebuild them."
        )

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("INFO:     Loading all machine learning artifacts...")
    try:
        # Load FAISS index
        ml_models["faiss_index"] = faiss.read_index("saved_artifacts/games_index.index")
        ml_models["vectors"] = np.load("saved_artifacts/final_production_vectors.npy")

        # Load game metadata
        df_games = pd.read_csv("saved_artifacts/df_games.csv")
        check_artifacts(df_games, ml_models["vectors"], ml_models["faiss_index"])
        df_games['name_cleaned'] = df_games['name'].str.lower().str.strip().str.replace(r'\s+', ' ', regex=True)
        ml_models["df_games"] = df_games
        # Names aren't unique, so games are looked up by Steam app ID
        ml_models["appid_to_row"] = {int(appid): row for row, appid in enumerate(df_games['appid'])}

        ml_models["quality"] = get_quality(df_games)

        # Load embedding model (needed for semantic search)
        ml_models["embedding_model"] = SentenceTransformer('all-MiniLM-L6-v2')

        # Load Chroma collection
        load_dotenv()
        db_client = chromadb.PersistentClient(path="db/chroma_db")
        ml_models["game_collection"] = db_client.get_collection(name="games")

        # Per-user profiles (kept so feedback can still work, but /recommend now rebuilds when input provided)
        ml_models["user_profiles"] = {}

        print("INFO:     All artifacts loaded successfully.")
    except Exception as e:
        print(f"CRITICAL ERROR: Could not load model files. {e}")
        raise   # <-- re-raise so you see what failed
    yield
    ml_models.clear()
    print("INFO:     Cleaned up ML models.")

# --- 4. App Instance ---
app = FastAPI(lifespan=lifespan, title="Game Discovery API")

# --- CORS ---
origins = ["http://localhost:3000"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 5. Recommendation Logic ---
NEUTRAL_RATING = 5
DISLIKE_STRENGTH = 0.5   # "not like this" is a vaguer signal than "like this"
MAX_DISLIKE_SHARE = 0.5  # all dislikes together push at most half as hard as the likes pull
FEEDBACK_STRENGTH = 0.3  # pull of one liked recommendation, next to 1.0 for the picked games together
QUALITY_BOOST = 0.2      # how much good reviews count, next to a similarity of 0 to 1
CANDIDATES = 1000        # closest games considered before quality is added

def rating_to_weight(rating):
    """Above 5 pulls towards similar games, 5 does nothing, below 5 pushes away at half strength."""
    weight = float(rating - NEUTRAL_RATING)
    return weight if weight > 0 else weight * DISLIKE_STRENGTH

def limit_dislikes(weights, base_pull=0.0):
    """Scale negative weights down if together they would drown out the positive ones."""
    weights = np.array(weights, dtype="float32")
    pull = base_pull + weights[weights > 0].sum()
    push = -weights[weights < 0].sum()
    if push > MAX_DISLIKE_SHARE * pull:
        weights[weights < 0] *= MAX_DISLIKE_SHARE * pull / push
    return weights

def normalize(vector):
    return vector / (np.linalg.norm(vector) + 1e-8)

def profile_vector(profile):
    """The taste profile from the picked games, adjusted by likes and dislikes on recommendations."""
    feedback = profile["feedback"]
    if not feedback:
        return profile["base"]
    weights = limit_dislikes(
        [FEEDBACK_STRENGTH if action == "like" else -FEEDBACK_STRENGTH * DISLIKE_STRENGTH
         for action in feedback.values()],
        base_pull=1.0,
    )
    return normalize(profile["base"] + weights @ ml_models["vectors"][list(feedback)])

def get_quality(df):
    """Share of positive reviews (0 to 1), pulled towards 0.7 for games with few reviews."""
    reviews = df['num_reviews_total'].fillna(0).to_numpy()
    positive = df['pct_pos_total'].fillna(0).to_numpy() / 100
    return (positive * reviews + 0.7 * 50) / (reviews + 50)

def get_platforms(game):
    return {p: bool(game[p]) for p in ("windows", "mac", "linux", "ps4", "ps5", "xbox")}

def get_recommendations_from_vector(query_vector, k=5, exclude_rows=()):
    index = ml_models["faiss_index"]
    df = ml_models["df_games"]
    if hasattr(index, 'nprobe'):
        index.nprobe = 10
    distances, indices = index.search(query_vector, min(CANDIDATES, index.ntotal))

    # Vectors are normalized, so similarity = 1 - squared distance / 2
    scores = 1 - distances[0] / 2 + QUALITY_BOOST * ml_models["quality"][indices[0]]
    ranked = indices[0][np.argsort(-scores, kind="stable")]
    rows = [int(row) for row in ranked if row not in exclude_rows][:k]
    return [
        {"appid": int(game['appid']), "name": game['name'], "platforms": get_platforms(game)}
        for _, game in df.iloc[rows].iterrows()
    ]

# --- 6. RAG Chatbot ---
# Each rag_document is: metadata header -> short summary -> long store-page text.
# Trimming from the end keeps the facts answers depend on while cutting prompt size
# (prompt reading time dominates phi3 latency). Limits are in characters.
DOC_CHAR_LIMIT_SEMANTIC = 1500   # 5 docs -> ~2k tokens; median doc (~1.5k chars) kept whole
DOC_CHAR_LIMIT_DIRECT = 4000     # single named game -> keep ~95% of docs whole

OLLAMA_URL = "http://localhost:11434/api/chat"
# phi3 sometimes skips its end-of-turn token and starts inventing a new "task"
# ("## Your task:", "You are a ..."). These phrases end generation when that happens.
DERAIL_MARKERS = ["## ", "<|endoftext|>", "Your task", "Question:", "QUESTION:",
                  "Instruction:", "CONTEXT:", "\n\n\n"]
OLLAMA_OPTIONS = {
    "num_predict": 200,   # hard cap on answer length (~3-4 sentences); prevents runaway generations
    "temperature": 0.2,   # low randomness -> sticks closer to the provided context
    "num_ctx": 4096,
    # Passing "stop" replaces the model's defaults, so re-include phi3's own turn markers.
    "stop": ["<|end|>", "<|user|>", "<|assistant|>"] + DERAIL_MARKERS,
}
OLLAMA_TIMEOUT = (5, 120)  # (connect, read) seconds
MAX_ANSWER_SENTENCES = 3

SYSTEM_PROMPT = (
    "You are a concise video game expert. Answer the user's question using ONLY the game "
    "information they provide. If that information does not contain the answer, reply exactly: "
    "\"I'm sorry, I don't have that information in my database.\" "
    "Answer in at most 3 short sentences. Do not speculate and do not add anything after the answer."
)


def clean_answer(text: str) -> str:
    """Remove any derailed continuation and keep at most MAX_ANSWER_SENTENCES complete sentences."""
    for marker in DERAIL_MARKERS:
        pos = text.find(marker)
        if pos > 0:
            text = text[:pos]
    text = text.strip()
    sentences = re.split(r'(?<=[.!?])\s+', text)
    # Drop a trailing fragment (cut off by num_predict) if we have at least one full sentence.
    if len(sentences) > 1 and not sentences[-1].rstrip().endswith(('.', '!', '?', '"')):
        sentences = sentences[:-1]
    return " ".join(sentences[:MAX_ANSWER_SENTENCES]).strip()


def trim_document(doc: str, limit: int) -> str:
    """Cut a document to `limit` chars, ending on a sentence boundary when possible."""
    if len(doc) <= limit:
        return doc
    cut = doc[:limit]
    end = cut.rfind(". ")
    if end > limit * 0.6:
        cut = cut[: end + 1]
    return cut + " ..."


def retrieve_context(query, n_results=5):
    df = ml_models["df_games"]
    embedding_model = ml_models["embedding_model"]
    game_collection = ml_models["game_collection"]
    bracketed_titles = re.findall(r'\[(.*?)\]', query)
    if bracketed_titles:
        print(f"INFO: Found specific title queries for: {bracketed_titles}")
        all_docs = []
        for title in bracketed_titles:
            cleaned_title = title.lower().strip()
            game_match = df[df['name_cleaned'] == cleaned_title]
            if not game_match.empty:
                doc = game_match.iloc[0]['rag_document']
                if isinstance(doc, str) and doc.strip():
                    all_docs.append(trim_document(doc, DOC_CHAR_LIMIT_DIRECT))
        return all_docs
    else:
        print("INFO: No specific title found. Using semantic search.")
        query_embedding = embedding_model.encode([query])
        results = game_collection.query(
            query_embeddings=query_embedding,
            n_results=n_results
        )
        return [trim_document(d, DOC_CHAR_LIMIT_SEMANTIC) for d in results['documents'][0]]

def generate_answer(query, context, model="phi3"):
    """
    Generates an answer using a local Ollama LLM.
    """
    if not context:
        return "I'm sorry, I couldn't find any information about that in my database."

    context_str = "\n---\n".join(context)
    user_message = f"Game information:\n{context_str}\n\nQuestion: {query}"

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_message},
                ],
                "stream": False,
                "options": OLLAMA_OPTIONS,
                "keep_alive": "15m",  # keep phi3 loaded between questions (avoids reload delay)
            },
            timeout=OLLAMA_TIMEOUT,
        )
        response.raise_for_status()
        answer = clean_answer(response.json()["message"]["content"])
        return answer or "I'm sorry, I don't have that information in my database."
    except requests.exceptions.Timeout:
        print("Error querying Ollama: request timed out")
        return "Sorry, the AI assistant took too long to respond. Please try again."
    except Exception as e:
        print(f"Error querying Ollama: {e}")
        return "I'm sorry, an error occurred while generating the response."

# --- 7. API Endpoints ---
def format_publishers(value):
    """Publishers are stored as text like "['Valve', 'Hidden Path']"."""
    try:
        return ", ".join(ast.literal_eval(value))
    except (ValueError, SyntaxError, TypeError):
        return ""

@app.get("/search", response_model=SearchResponse)
def search_games(q: str):
    df = ml_models["df_games"]
    query = q.lower().strip()
    matches = df[df['name_cleaned'].str.contains(query, regex=False, na=False)]
    # Exact names first, so short names like "Escape" aren't buried under longer ones
    exact = matches['name_cleaned'] == query
    matches = pd.concat([matches[exact], matches[~exact]]).head(10)
    return {"results": [
        {
            "appid": int(game['appid']),
            "name": game['name'],
            "year": str(game['release_date'])[:4],
            "publisher": format_publishers(game['publishers']),
        }
        for _, game in matches.iterrows()
    ]}

@app.post("/register", response_model=schemas.User)
def register_user(user: schemas.UserCreate, db: Session = Depends(database.get_db)):
    db_user = crud.get_user_by_username(db, username=user.username)
    if db_user:
        raise HTTPException(status_code=400, detail="Username already registered")
    return crud.create_user(db=db, user=user)

@app.post("/login", response_model=schemas.Token)
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(database.get_db)):
    user = crud.get_user_by_username(db, username=form_data.username)
    if not user or not security.verify_password(form_data.password, user.hashed_pw):
        raise HTTPException(status_code=401, detail="Incorrect username or password", headers={"WWW-Authenticate": "Bearer"})
    access_token = security.create_access_token(data={"sub": user.username})
    return {"access_token": access_token, "token_type": "bearer"}

# --- UPDATED: Recommend to ALWAYS rebuild when selections are provided ---
@app.post("/recommend", response_model=RecommendationResponse)
def recommend_games_endpoint(user_input: UserInput, current_user: schemas.User = Depends(security.get_current_user)):
    user_id = current_user.id
    vectors = ml_models["vectors"]
    appid_to_row = ml_models["appid_to_row"]

    # If client provided any selections, ALWAYS rebuild profile (overwriting any cached one)
    if user_input.app_ids:
        if len(user_input.app_ids) != len(user_input.ratings):
            raise HTTPException(status_code=400, detail="Number of games and ratings must match.")
        picks = [
            (appid_to_row[appid], rating)
            for appid, rating in zip(user_input.app_ids, user_input.ratings)
            if appid in appid_to_row
        ]
        seeds = [row for row, _ in picks]
        ratings = [rating for _, rating in picks]
        if not any(rating > NEUTRAL_RATING for rating in ratings):
            raise HTTPException(status_code=400, detail="Rate at least one game above 5 to get recommendations.")
        weights = limit_dislikes([rating_to_weight(rating) for rating in ratings])

        # Overwrite cached profile so feedback (if used) reflects the latest seeds
        ml_models["user_profiles"][user_id] = {
            "base": normalize(weights @ vectors[seeds]),
            "seeds": seeds,
            "feedback": {},  # row -> "like" or "dislike"
        }
    # If no selections were provided, only then fall back to cached profile (for true re-recommend)
    elif user_id not in ml_models["user_profiles"]:
        raise HTTPException(status_code=400, detail="No profile exists yet. Provide games to seed recommendations.")

    profile = ml_models["user_profiles"][user_id]
    query_vector = profile_vector(profile).reshape(1, -1).astype('float32')
    # Never repeat a picked game, or one the user has already liked or disliked
    seen = {*profile["seeds"], *profile["feedback"]}
    recs = get_recommendations_from_vector(query_vector, k=5, exclude_rows=seen)
    return {"recommendations": recs}

# --- Feedback endpoint ---
@app.post("/feedback")
def update_feedback(app_id: int = Body(...), action: str = Body(...),
                    current_user: schemas.User = Depends(security.get_current_user)):
    user_id = current_user.id
    row = ml_models["appid_to_row"].get(app_id)

    if user_id not in ml_models["user_profiles"]:
        raise HTTPException(status_code=400, detail="No profile exists yet. Please get recommendations first.")
    if row is None:
        raise HTTPException(status_code=404, detail="Game not found")

    # One answer per game: a new one replaces the old one, and "clear" removes it
    feedback = ml_models["user_profiles"][user_id]["feedback"]
    if action in ("like", "dislike"):
        feedback[row] = action
    elif action == "clear":
        feedback.pop(row, None)
    else:
        raise HTTPException(status_code=400, detail="Invalid action")

    return {"message": "Feedback updated"}

@app.post("/chat", response_model=ChatResponse)
def handle_chat(chat_input: ChatInput, current_user: schemas.User = Depends(security.get_current_user)):
    context = retrieve_context(chat_input.query)
    answer = generate_answer(chat_input.query, context)
    return {"answer": answer}

@app.get("/game-details/{app_id}")
def get_game_details(app_id: int):
    row = ml_models["appid_to_row"].get(app_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Game not found")
    return {"platforms": get_platforms(ml_models["df_games"].iloc[row])}
