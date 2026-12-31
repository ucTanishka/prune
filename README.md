# Prune

A multi-user, constraint-based decision engine that prunes out dealbreakers and makes weighted picks for solo routines or friend groups.

## Why Prune?
Pure random pickers ignore real constraints, and group chats stall out on endless back-and-forth. Prune handles both personal and shared lists in one unified app:

1. **Hard Constraint Elimination** — Drops options that violate budgets, distances, cooldown windows (e.g., picked in the last 30 days), or any attendee's personal exclusions.
2. **Constraint-Relaxation Hints** — If zero options survive, explains which single rule blocked the most candidates instead of returning a blank screen.
3. **Weighted Scoring** — Ranks surviving options using attending members' past ratings plus novelty/unvisited bonuses, then samples a winner so picks stay fresh.

## Planned Stack
- **Backend:** Python, Flask, Flask-SQLAlchemy, Flask-Login
- **Database:** SQLite
- **Testing:** pytest
- **Frontend:** HTML, CSS, Jinja2, minimal JavaScript

## Roadmap
- [ ] Database schema & seed data
- [ ] Standalone filtering & scoring engine (`engine.py`)
- [ ] Solo MVP (`v0.1-solo-mvp`)
- [ ] Accounts, private groups & invite codes
- [ ] Attendee-aware exclusions, post-visit ratings & group favourite dishes
- [ ] Unit tests & documentation (`v1.0.0`)
