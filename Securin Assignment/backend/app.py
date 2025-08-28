# backend/app.py
"""
FastAPI + SQLAlchemy single-file application.
- Loads recipes from a JSON file into SQLite.
- Provides REST endpoints with pagination, sorting, filtering.
- Provides ML TF-IDF search endpoint for content-based ranking.
Run: uvicorn app:app --reload --port 8000
"""

import os
import json
from typing import List, Optional, Dict, Any

from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from sqlalchemy import create_engine, Column, Integer, String, Float, Text, or_
from sqlalchemy import JSON as SAJSON
from sqlalchemy.orm import sessionmaker, declarative_base, Session

# Simple TF-IDF based search
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

# ---------- Configuration ----------
RECIPE_JSON_PATH = os.environ.get("RECIPE_JSON_PATH", "./US_recipes.json")
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./recipes.db")

# ---------- SQLAlchemy setup ----------
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


class Recipe(Base):
    __tablename__ = "recipes"
    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(String, index=True)
    title = Column(String, index=True)
    cuisine = Column(String, index=True)
    continent = Column(String)
    country_state = Column(String)
    url = Column(String)
    rating = Column(Float)
    total_time = Column(Integer)
    prep_time = Column(Integer)
    cook_time = Column(Integer)
    description = Column(Text)
    ingredients = Column(Text)   
    instructions = Column(Text)  
    nutrients = Column(Text)
    serves = Column(String)
    search_text = Column(Text, index=True)


# ---------- Pydantic models ----------
class RecipeOut(BaseModel):
    id: int
    title: Optional[str]
    cuisine: Optional[str]
    rating: Optional[float]
    total_time: Optional[int]
    description: Optional[str]
    ingredients: Optional[List[str]]

    model_config = {
        "from_attributes": True
    }


# ---------- App & CORS ----------
app = FastAPI(title="Recipes API (FastAPI + SQLAlchemy + TF-IDF search)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # for local dev only; restrict in prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- Globals for ML index ----------
tfidf_vectorizer = None
tfidf_matrix = None
index_to_id: List[int] = []  # index (row) -> recipe.id


# ---------- DB helpers ----------
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def initialize_db_from_json(json_path: str, db: Session):
    """
    Create tables and populate from JSON file if DB empty.
    """
    Base.metadata.create_all(bind=engine)
    any_row = db.query(Recipe).first()
    if any_row:
        print("Database already has rows; skipping initial load.")
        return

    if not os.path.exists(json_path):
        print(f"JSON file not found at {json_path}. Please provide it.")
        return

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    print(f"Loading {len(data)} entries from JSON into database...")
    for key, rec in data.items():
        try:
            ingredients = rec.get("ingredients") or []
            instructions = rec.get("instructions") or []
            title = rec.get("title")
            description = rec.get("description")
            # Combine fields for TF-IDF/search
            combined = " ".join(
                filter(
                    None,
                    [
                        str(title or ""),
                        str(description or ""),
                        " ".join(ingredients) if isinstance(ingredients, list) else str(ingredients),
                        " ".join(instructions) if isinstance(instructions, list) else str(instructions),
                    ],
                )
            )
            r = Recipe(
                source_id=str(key),
                title=title,
                cuisine=rec.get("cuisine"),
                continent=rec.get("Contient"),
                country_state=rec.get("Country_State"),
                url=rec.get("URL"),
                rating=rec.get("rating"),
                total_time=rec.get("total_time"),
                prep_time=rec.get("prep_time"),
                cook_time=rec.get("cook_time"),
                description=description,
                ingredients=json.dumps(ingredients),       
                instructions=json.dumps(instructions),     
                nutrients=json.dumps(rec.get("nutrients")),
                serves=rec.get("serves"),
                search_text=combined,
            )

            db.add(r)
        except Exception as e:
            print("Skipping record", key, "due to error:", e)

    db.commit()
    print("Initial load complete.")


def build_tfidf_index(db: Session):
    """
    Build TF-IDF vectorizer & matrix over recipe.search_text field.
    """
    global tfidf_vectorizer, tfidf_matrix, index_to_id
    recipes = db.query(Recipe).order_by(Recipe.id).all()
    index_to_id = [r.id for r in recipes]
    corpus = [r.search_text or "" for r in recipes]
    if len(corpus) == 0:
        tfidf_vectorizer = None
        tfidf_matrix = None
        return
    tfidf_vectorizer = TfidfVectorizer(stop_words="english", max_features=20000)
    tfidf_matrix = tfidf_vectorizer.fit_transform(corpus)
    print("TF-IDF index built for", len(corpus), "documents.")


# ---------- Startup event ----------
@app.on_event("startup")
def on_startup():
    db = SessionLocal()
    initialize_db_from_json(RECIPE_JSON_PATH, db)
    build_tfidf_index(db)
    db.close()


# ---------- API endpoints ----------
@app.get("/recipes")
def list_recipes(
    page: int = 1,
    per_page: int = 10,
    sort_by: Optional[str] = "rating",
    order: str = "desc",
    cuisine: Optional[str] = None,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    query = db.query(Recipe)
    if cuisine:
        query = query.filter(Recipe.cuisine.ilike(f"%{cuisine}%"))
    if q:
        query = query.filter(Recipe.search_text.ilike(f"%{q}%"))

    # Sorting
    if sort_by in {"rating", "title", "total_time"}:
        col = getattr(Recipe, sort_by)
        query = query.order_by(col.desc() if order == "desc" else col.asc())
    else:
        query = query.order_by(Recipe.id.asc())

    total = query.count()
    items = query.offset((page - 1) * per_page).limit(per_page).all()

    result = []
    for r in items:
        rec = RecipeOut.model_validate(r).model_dump()
        # Decode JSON strings back into lists
        rec["ingredients"] = json.loads(r.ingredients) if r.ingredients else []
        result.append(rec)

    return {"page": page, "per_page": per_page, "total": total, "items": result}


from fastapi.encoders import jsonable_encoder

@app.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: int, db: Session = Depends(get_db)):
    r = db.query(Recipe).filter(Recipe.id == recipe_id).one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Recipe not found")
    rec = RecipeOut.model_validate(r).model_dump()
    rec["ingredients"] = json.loads(r.ingredients) if r.ingredients else []
    return rec


@app.get("/search_ml")
def search_ml(q: str = Query(..., min_length=1), top_n: int = 10, db: Session = Depends(get_db)):
    """
    ML-powered TF-IDF search.
    Returns top_n recipes ranked by cosine similarity between the query and recipe corpus.
    """
    global tfidf_vectorizer, tfidf_matrix, index_to_id
    if tfidf_vectorizer is None or tfidf_matrix is None:
        # try to (re)build
        build_tfidf_index(db)
        if tfidf_vectorizer is None:
            return {"query": q, "total": 0, "items": []}

    q_vec = tfidf_vectorizer.transform([q])
    sims = linear_kernel(q_vec, tfidf_matrix).flatten()
    best_idx = sims.argsort()[::-1][:top_n]
    results = []
    for idx in best_idx:
        rid = index_to_id[idx]
        score = float(sims[idx])
        r = db.query(Recipe).filter(Recipe.id == rid).one_or_none()
        if r:
            rec = RecipeOut.model_validate(r).model_dump()
            rec["_score"] = score
            results.append(rec)
    return {"query": q, "total": len(results), "items": results}


@app.post("/rebuild")
def rebuild_index_and_db(db: Session = Depends(get_db)):
    """
    Rebuild the DB from the JSON file and rebuild TF-IDF index.
    Use with caution — this deletes existing rows first.
    """
    # Drop & re-create (simple approach)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    initialize_db_from_json(RECIPE_JSON_PATH, db)
    build_tfidf_index(db)
    return {"status": "ok", "message": "Rebuilt DB and TF-IDF index from JSON."}
