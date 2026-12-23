# Whats_next.io

A full-stack game recommendation app. Rate a few games you've played, get similar ones from a catalog of about 89,000 titles, and ask an AI assistant about any of them.

## Features

- **Recommendations** from vector similarity over game descriptions, tags, publishers and review data
- **Feedback** that adjusts your taste profile with likes and dislikes
- **AI chat** that answers questions using retrieved game data and a local LLM
- **User accounts** with JWT authentication and hashed passwords

## Tech stack

| Layer | Tools |
| --- | --- |
| Frontend | Next.js, React, TypeScript, Tailwind CSS, Zustand |
| Backend | FastAPI, SQLAlchemy, PostgreSQL |
| ML and search | FAISS, ChromaDB, Sentence Transformers, scikit-learn |
| LLM | phi3 through Ollama |

## Project structure

```text
backend/      FastAPI app
frontend/     Next.js app
datasets/     Data cleaning notebooks
the_engine/   Notebooks for embeddings, the FAISS index and RAG
scripts/      Rebuilds the recommendation vectors and FAISS index
dev.sh        Shortcuts for the author's local setup (needs a .local/ folder that isn't in the repo)
```

## Running locally

You need Python 3.12, Node.js 22, PostgreSQL and, for the chat, [Ollama](https://ollama.com).

**Model and data files are not in this repo** because of their size. The backend won't start without these:

```text
backend/saved_artifacts/df_games.csv
backend/saved_artifacts/final_production_vectors.npy
backend/saved_artifacts/games_index.index
backend/db/chroma_db/
```

The notebooks produce `df_games.csv`, the text embeddings and the Chroma database. The vectors and index come from a script, which you can rerun once the backend environment below is set up:

```bash
backend/.venv/bin/python scripts/build_vectors.py
```

### 1. Backend

```bash
createdb game_recommender_db
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r ../requirements.txt
echo "SECRET_KEY=$(openssl rand -hex 32)" > .env
```

Set your PostgreSQL username in `DATABASE_URL` in `app/database.py`, then create the tables and start the API:

```bash
python -c "from app import models, database; database.Base.metadata.create_all(database.engine)"
uvicorn app.main:app --reload
```

The API runs at http://localhost:8000, with interactive docs at `/docs`.

### 2. Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 and register an account.

### 3. AI chat (optional)

With Ollama running:

```bash
ollama pull phi3
```

Everything except the chat works without it.
