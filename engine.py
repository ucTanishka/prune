from datetime import datetime, timezone
import random


def parse_tags(tag_string):
    """Turn 'veg, Spicy, quick ' into {'veg', 'spicy', 'quick'}."""
    if not tag_string:
        return set()
    return {tag.strip().lower() for tag in tag_string.split(",") if tag.strip()}


def to_utc(dt):
    """Ensure a datetime is timezone-aware UTC (SQLite strips tzinfo on read)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def pick_option(options, rules, last_picked_map=None, ratings_map=None, now=None):
    """
    Two-stage decision engine:
      Stage 1: Eliminate options that break any hard rule.
      Stage 2: Score surviving options and make a weighted random pick.
    """
    last_picked_map = last_picked_map or {}
    ratings_map = ratings_map or {}
    now = to_utc(now) if now else datetime.now(timezone.utc)

    max_budget = rules.get("max_budget")
    max_distance = rules.get("max_distance")
    cooldown_days = rules.get("cooldown_days")
    excluded_tags = {
        t.strip().lower() for t in rules.get("excluded_tags", []) if t.strip()
    }
    excluded_categories = {
        c.strip().lower() for c in rules.get("excluded_categories", []) if c.strip()
    }

    survivors = []
    eliminated_by = {
        "budget": 0,
        "distance": 0,
        "category": 0,
        "exclusion": 0,
        "cooldown": 0,
    }

    # --- STAGE 1: Hard Constraint Elimination ---
    for item in options:
        if not item.get("is_active", True):
            continue

        reasons = []
        cost = item.get("estimated_cost")
        distance = item.get("distance_km")
        category = (item.get("category") or "").strip().lower()
        item_tags = parse_tags(item.get("tags", ""))
        last_picked = last_picked_map.get(item["id"])

        if max_budget is not None and cost is not None and cost > max_budget:
            reasons.append("budget")

        if max_distance is not None and distance is not None and distance > max_distance:
            reasons.append("distance")

        if excluded_categories and category in excluded_categories:
            reasons.append("category")

        if excluded_tags and (item_tags & excluded_tags):
            reasons.append("exclusion")

        if cooldown_days and last_picked is not None:
            days_since = (now - to_utc(last_picked)).total_seconds() / 86400
            if days_since < cooldown_days:
                reasons.append("cooldown")

        if reasons:
            for reason in reasons:
                eliminated_by[reason] += 1
            continue

        survivors.append(item)

    # Edge case: nothing survived — suggest relaxing the biggest blocker
    if not survivors:
        top_blocker = max(eliminated_by, key=eliminated_by.get)
        suggest_relax = top_blocker if eliminated_by[top_blocker] > 0 else None
        return {
            "pick": None,
            "survivor_count": 0,
            "eliminated_by": eliminated_by,
            "suggest_relax": suggest_relax,
            "winner_score": None,
        }

    # --- STAGE 2: Weighted Scoring & Sampling ---
    weights = []
    for item in survivors:
        item_id = item["id"]
        avg_rating = ratings_map.get(item_id, 3.0)  # neutral default if unrated
        last_picked = last_picked_map.get(item_id)

        if last_picked is None:
            novelty_bonus = 0.0
            unvisited_bonus = 1.5
        else:
            days_since = max(0.0, (now - to_utc(last_picked)).total_seconds() / 86400)
            novelty_bonus = min(days_since / 30.0, 2.0)  # caps at +2.0 after 60 days
            unvisited_bonus = 0.0

        score = avg_rating + novelty_bonus + unvisited_bonus
        weights.append(max(score, 0.1))

    chosen_index = random.choices(range(len(survivors)), weights=weights, k=1)[0]
    winner = survivors[chosen_index]

    return {
        "pick": winner,
        "survivor_count": len(survivors),
        "eliminated_by": eliminated_by,
        "suggest_relax": None,
        "winner_score": round(weights[chosen_index], 2),
    }


if __name__ == "__main__":
    from datetime import timedelta

    now = datetime.now(timezone.utc)

    # Test 1: Food list (checks budget, distance, peanut exclusion, and 30-day cooldown)
    food_items = [
        {"id": 1, "name": "Saravana Corner", "category": "South Indian", "estimated_cost": 140, "distance_km": 1.2, "tags": "veg,quick", "is_active": True},
        {"id": 2, "name": "Satay Street", "category": "Asian", "estimated_cost": 310, "distance_km": 3.0, "tags": "peanut,non-veg", "is_active": True},
        {"id": 3, "name": "Coastal Grill", "category": "Seafood", "estimated_cost": 550, "distance_km": 6.2, "tags": "seafood,non-veg", "is_active": True},
        {"id": 4, "name": "Bean & Book Cafe", "category": "Cafe", "estimated_cost": 220, "distance_km": 0.9, "tags": "veg,dairy", "is_active": True},
        {"id": 5, "name": "Pepper Dosa House", "category": "South Indian", "estimated_cost": 180, "distance_km": 2.0, "tags": "veg,spicy", "is_active": True},
    ]
    food_rules = {
        "max_budget": 350,
        "max_distance": 4.0,
        "excluded_tags": ["peanut"],
        "excluded_categories": [],
        "cooldown_days": 30,
    }
    food_history = {
        1: now - timedelta(days=5),   # blocked by 30-day cooldown
        4: now - timedelta(days=45),  # eligible + novelty bonus
    }
    food_ratings = {4: 5.0}  # item 5 stays unrated (defaults to 3.0 + unvisited bonus)

    print("Test 1 (Food):", pick_option(food_items, food_rules, food_history, food_ratings, now))

    # Test 2: Outfits list (cost & distance are None — engine skips those checks)
    outfit_items = [
        {"id": 10, "name": "Black Hoodie + Jeans", "category": "Casual", "estimated_cost": None, "distance_km": None, "tags": "warm,casual", "is_active": True},
        {"id": 11, "name": "Blazer + Trousers", "category": "Formal", "estimated_cost": None, "distance_km": None, "tags": "formal", "is_active": True},
        {"id": 12, "name": "Cotton Kurti + Palazzo", "category": "Everyday", "estimated_cost": None, "distance_km": None, "tags": "light,casual", "is_active": True},
    ]
    outfit_rules = {
        "max_budget": None,
        "max_distance": None,
        "excluded_tags": ["formal"],
        "excluded_categories": [],
        "cooldown_days": 7,
    }
    outfit_history = {10: now - timedelta(days=2)}  # worn 2 days ago -> blocked

    print("Test 2 (Outfits):", pick_option(outfit_items, outfit_rules, outfit_history, {}, now))

    # Test 3: Impossible budget -> triggers zero-survivor relaxation hint
    strict_rules = {"max_budget": 50, "excluded_tags": [], "cooldown_days": 30}
    print("Test 3 (No Match):", pick_option(food_items, strict_rules, food_history, food_ratings, now))
