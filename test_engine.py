from datetime import datetime, timedelta, timezone
from engine import parse_tags, pick_option

FIXED_NOW = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)


def make_item(
    item_id,
    name="Option",
    category="Food",
    cost=200,
    distance=2.0,
    tags="",
    is_active=True,
):
    return {
        "id": item_id,
        "name": name,
        "category": category,
        "estimated_cost": cost,
        "distance_km": distance,
        "tags": tags,
        "is_active": is_active,
    }


def test_parse_tags_normalizes_case_and_whitespace():
    assert parse_tags(" Veg, SPICY , quick, ") == {"veg", "spicy", "quick"}
    assert parse_tags("") == set()
    assert parse_tags(None) == set()


def test_hard_filters_eliminate_every_constraint_type():
    options = [
        make_item(1, "Over Budget", cost=500, distance=1.0),
        make_item(2, "Too Far", cost=150, distance=8.0),
        make_item(3, "Blocked Category", category="Seafood", cost=150, distance=1.0),
        make_item(4, "Has Peanut", cost=150, distance=1.0, tags="peanut,spicy"),
        make_item(5, "Picked Recently", cost=150, distance=1.0),
        make_item(6, "Valid Survivor", cost=150, distance=1.0, tags="veg"),
    ]
    rules = {
        "max_budget": 300,
        "max_distance": 5.0,
        "excluded_categories": ["seafood"],
        "excluded_tags": ["Peanut"],
        "cooldown_days": 30,
    }
    last_picked = {5: FIXED_NOW - timedelta(days=10)}

    result = pick_option(options, rules, last_picked_map=last_picked, now=FIXED_NOW)

    assert result["pick"]["id"] == 6
    assert result["survivor_count"] == 1
    assert result["eliminated_by"] == {
        "budget": 1,
        "distance": 1,
        "category": 1,
        "exclusion": 1,
        "cooldown": 1,
    }
    assert result["suggest_relax"] is None


def test_inactive_items_are_ignored():
    options = [
        make_item(1, "Archived Spot", is_active=False),
        make_item(2, "Active Spot", is_active=True),
    ]
    result = pick_option(options, {}, now=FIXED_NOW)

    assert result["pick"]["id"] == 2
    assert result["survivor_count"] == 1


def test_cooldown_exact_boundary():
    options = [make_item(1, "Boundary Spot")]
    rules = {"cooldown_days": 30}

    # 29 days, 23 hours ago -> still inside 30-day cooldown
    too_soon = {1: FIXED_NOW - timedelta(days=29, hours=23)}
    blocked = pick_option(options, rules, last_picked_map=too_soon, now=FIXED_NOW)
    assert blocked["pick"] is None
    assert blocked["eliminated_by"]["cooldown"] == 1

    # Exactly 30 days ago -> eligible again
    eligible_time = {1: FIXED_NOW - timedelta(days=30)}
    allowed = pick_option(options, rules, last_picked_map=eligible_time, now=FIXED_NOW)
    assert allowed["pick"]["id"] == 1
    assert allowed["survivor_count"] == 1


def test_sqlite_naive_datetime_does_not_crash():
    options = [make_item(1, "Naive Timestamp Spot")]
    # SQLite drops tzinfo when reading DateTime rows back
    naive_last_picked = {1: datetime(2026, 12, 30, 12, 0)}

    result = pick_option(
        options,
        {"cooldown_days": 14},
        last_picked_map=naive_last_picked,
        now=FIXED_NOW,
    )

    assert result["pick"] is None
    assert result["eliminated_by"]["cooldown"] == 1


def test_none_cost_and_distance_supported_for_non_food_lists():
    options = [
        make_item(1, "Blazer", category="Formal", cost=None, distance=None, tags="formal"),
        make_item(2, "Hoodie", category="Casual", cost=None, distance=None, tags="casual"),
    ]
    rules = {
        "max_budget": 100,
        "max_distance": 1.0,
        "excluded_tags": ["formal"],
    }

    result = pick_option(options, rules, now=FIXED_NOW)

    assert result["pick"]["id"] == 2
    assert result["eliminated_by"]["budget"] == 0
    assert result["eliminated_by"]["distance"] == 0
    assert result["eliminated_by"]["exclusion"] == 1


def test_zero_survivors_suggests_top_blocker():
    options = [
        make_item(1, "Spot A", cost=400, distance=1.0),
        make_item(2, "Spot B", cost=450, distance=1.0),
        make_item(3, "Spot C", cost=500, distance=9.0),
    ]
    rules = {"max_budget": 200, "max_distance": 5.0}

    result = pick_option(options, rules, now=FIXED_NOW)

    assert result["pick"] is None
    assert result["survivor_count"] == 0
    assert result["eliminated_by"]["budget"] == 3
    assert result["eliminated_by"]["distance"] == 1
    assert result["suggest_relax"] == "budget"


def test_empty_options_returns_none_gracefully():
    result = pick_option([], {"max_budget": 200}, now=FIXED_NOW)

    assert result["pick"] is None
    assert result["survivor_count"] == 0
    assert result["suggest_relax"] is None


def test_cold_start_unrated_unvisited_score():
    options = [make_item(1, "Brand New Spot")]
    result = pick_option(options, {}, last_picked_map={}, ratings_map={}, now=FIXED_NOW)

    # Neutral rating prior (3.0) + unvisited bonus (1.5) = 4.5
    assert result["pick"]["id"] == 1
    assert result["winner_score"] == 4.5


def test_novelty_bonus_caps_at_two_points():
    options = [make_item(1, "Old Favorite")]
    # Visited 120 days ago -> raw 120/30 = 4.0, should cap at 2.0
    last_picked = {1: FIXED_NOW - timedelta(days=120)}
    ratings = {1: 4.0}

    result = pick_option(
        options,
        {"cooldown_days": 30},
        last_picked_map=last_picked,
        ratings_map=ratings,
        now=FIXED_NOW,
    )

    # Rating (4.0) + capped novelty bonus (2.0) = 6.0
    assert result["pick"]["id"] == 1
    assert result["winner_score"] == 6.0
