from flask import Flask, flash, redirect, render_template, request, url_for
from engine import pick_option
from models import DecisionEvent, DecisionGroup, OptionItem, Rating, User, db

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///prune.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
# Temporary key for Step 3 flash messages — moves into .env in Step 4
app.secret_key = "dev-solo-mvp-key"

db.init_app(app)


def parse_int(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return max(0, int(value))
    except ValueError:
        return None


def parse_float(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None


def parse_csv(value):
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


@app.route("/")
def home():
    first_group = DecisionGroup.query.order_by(DecisionGroup.id).first()
    if not first_group:
        return "No lists found yet. Stop the server and run 'python seed.py' first."
    return redirect(url_for("view_group", group_id=first_group.id))


@app.route("/group/<int:group_id>", methods=["GET", "POST"])
def view_group(group_id):
    group = db.get_or_404(DecisionGroup, group_id)
    all_groups = DecisionGroup.query.order_by(DecisionGroup.id).all()
    demo_user = User.query.first()

    active_items = (
        OptionItem.query.filter_by(group_id=group.id, is_active=True)
        .order_by(OptionItem.name)
        .all()
    )

    all_events = (
        DecisionEvent.query.filter_by(group_id=group.id)
        .order_by(DecisionEvent.picked_at.desc())
        .all()
    )
    recent_events = all_events[:5]

    # Default filter inputs adapt to the list type
    default_exclusions = (
        demo_user.default_exclusions
        if demo_user and group.list_type == "food"
        else ""
    )
    form_values = {
        "max_budget": "",
        "max_distance": "",
        "cooldown_days": "7" if group.list_type == "outfits" else "30",
        "excluded_tags": default_exclusions,
        "excluded_categories": "",
    }

    result = None

    if request.method == "POST":
        form_values = {
            "max_budget": request.form.get("max_budget", "").strip(),
            "max_distance": request.form.get("max_distance", "").strip(),
            "cooldown_days": request.form.get("cooldown_days", "").strip(),
            "excluded_tags": request.form.get("excluded_tags", "").strip(),
            "excluded_categories": request.form.get("excluded_categories", "").strip(),
        }

        # Convert SQLAlchemy rows into plain dicts for engine.py
        options_data = [
            {
                "id": item.id,
                "name": item.name,
                "category": item.category,
                "estimated_cost": item.estimated_cost,
                "distance_km": item.distance_km,
                "tags": item.tags,
                "is_active": item.is_active,
            }
            for item in active_items
        ]

        # Most recent visit per item (all_events is already sorted newest-first)
        last_picked_map = {}
        for event in all_events:
            if event.chosen_item_id not in last_picked_map:
                last_picked_map[event.chosen_item_id] = event.picked_at

        # Average rating per item
        item_ids = [item.id for item in active_items]
        ratings_map = {}
        if item_ids:
            buckets = {}
            for rating in Rating.query.filter(Rating.item_id.in_(item_ids)).all():
                buckets.setdefault(rating.item_id, []).append(rating.score)
            ratings_map = {
                item_id: sum(scores) / len(scores)
                for item_id, scores in buckets.items()
            }

        rules = {
            "max_budget": parse_int(form_values["max_budget"]),
            "max_distance": parse_float(form_values["max_distance"]),
            "cooldown_days": parse_int(form_values["cooldown_days"]),
            "excluded_tags": parse_csv(form_values["excluded_tags"]),
            "excluded_categories": parse_csv(form_values["excluded_categories"]),
        }

        result = pick_option(options_data, rules, last_picked_map, ratings_map)

    return render_template(
        "group.html",
        group=group,
        all_groups=all_groups,
        items=active_items,
        recent_events=recent_events,
        form_values=form_values,
        result=result,
    )


@app.route("/group/<int:group_id>/add", methods=["POST"])
def add_item(group_id):
    group = db.get_or_404(DecisionGroup, group_id)
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "").strip()

    if not name or not category:
        flash("Please enter both a name and a category.", "error")
        return redirect(url_for("view_group", group_id=group.id))

    new_item = OptionItem(
        group_id=group.id,
        name=name,
        category=category,
        estimated_cost=parse_int(request.form.get("estimated_cost")),
        distance_km=parse_float(request.form.get("distance_km")),
        tags=request.form.get("tags", "").strip().lower(),
        is_active=True,
    )
    db.session.add(new_item)
    db.session.commit()
    flash(f"Added '{name}' to {group.name}.", "success")
    return redirect(url_for("view_group", group_id=group.id))


@app.route("/item/<int:item_id>/archive", methods=["POST"])
def archive_item(item_id):
    item = db.get_or_404(OptionItem, item_id)
    group_id = item.group_id
    # Soft delete keeps past DecisionEvent history intact
    item.is_active = False
    db.session.commit()
    flash(f"Removed '{item.name}' from active options.", "success")
    return redirect(url_for("view_group", group_id=group_id))


@app.route("/group/<int:group_id>/confirm", methods=["POST"])
def confirm_pick(group_id):
    group = db.get_or_404(DecisionGroup, group_id)
    item_id = parse_int(request.form.get("item_id"))
    item = OptionItem.query.filter_by(id=item_id, group_id=group.id).first()

    if not item:
        flash("Could not confirm that option.", "error")
        return redirect(url_for("view_group", group_id=group.id))

    demo_user = User.query.first()
    event = DecisionEvent(
        group_id=group.id,
        chosen_item_id=item.id,
        attendee_ids=[demo_user.id] if demo_user else [],
    )
    db.session.add(event)
    db.session.commit()
    flash(f"Confirmed '{item.name}' — logged to history and cooldown started!", "success")
    return redirect(url_for("view_group", group_id=group.id))


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
