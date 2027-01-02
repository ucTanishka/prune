# Prune

A multi-user, constraint-based decision engine that prunes out dealbreakers and makes weighted picks for solo routines (meals, outfits, hangouts) or private friend groups.

## Key Features
- **Unified Solo & Group Model:** Personal lists and invite-code friend groups share the same relational schema, filtering pipeline, and UI—adapting labels and fields by list type (`food`, `spots`, `outfits`, `general`).
- **Two-Stage Decision Pipeline (`engine.py`):**
  1. **Hard Constraint Elimination** — Drops options violating max budget, max distance, excluded categories, cooldown windows, or the union of all attending members' exclusions.
  2. **Constraint-Relaxation Hints** — When zero options survive, identifies which single rule eliminated the most candidates instead of showing a blank error.
  3. **Attendee-Weighted Scoring** — Scores surviving items using ratings from *only* the members attending today (with a `3.0` neutral prior for unrated spots), plus an unvisited or recency-capped novelty bonus, then samples a winner via weighted selection.
- **Closed-Loop Feedback & Group Favourites:** Confirming a pick logs a `DecisionEvent` to start its cooldown timer. Afterward, members can rate visits (1–5) and upvote or add favourite dishes/highlights, which automatically appear on the winner card when available.
- **Auth & Role Guards:** Hashed passwords (`Werkzeug`), session auth (`Flask-Login`), private 6-character invite codes, and server-side membership/admin checks (`403` protection).

## Tech Stack
- **Backend:** Python, Flask, Flask-SQLAlchemy, Flask-Login, python-dotenv
- **Database:** SQLite (7 normalized tables: `User`, `DecisionGroup`, `GroupMember`, `OptionItem`, `DecisionEvent`, `Rating`, `Highlight`)
- **Frontend:** HTML, CSS, Jinja2
- **Testing:** pytest (10 unit tests covering constraints, boundaries, naive datetimes, and scoring math)

## Run Locally (Windows Command Prompt)

```bat
git clone [https://github.com/ucTanishka/prune.git](https://github.com/ucTanishka/prune.git)
cd prune
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file in the project root (copied from `.env.example`):

```text
SECRET_KEY=replace-with-a-random-local-secret
```

Seed sample data and start the app:

```bat
python seed.py
python app.py
```

Open `http://127.0.0.1:5000` and log in with either seeded demo account:
- `demo@example.com` / `demo1234` *(default exclusion: `peanut`)*
- `alex@example.com` / `alex1234` *(default exclusion: `seafood`)*

## Run Tests

```bat
pytest -v
```

## Roadmap
- [x] Database schema & seed data
- [x] Standalone filtering & scoring engine (`engine.py`)
- [x] Solo MVP (`v0.1-solo-mvp`)
- [x] Accounts, private groups & invite codes
- [x] Attendee-aware exclusions, post-visit ratings & group favourite dishes
- [x] Unit tests & documentation (`v1.0.0`)
