import os
import secrets
from dotenv import load_dotenv
from flask import Flask, abort, flash, redirect, render_template, request, url_for
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from werkzeug.security import check_password_hash, generate_password_hash

from engine import pick_option
from models import (
    DecisionEvent,
    DecisionGroup,
    GroupMember,
    Highlight,
    OptionItem,
    Rating,
    User,
    db,
)

load_dotenv()

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///prune.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.secret_key = os.getenv("SECRET_KEY", "dev-fallback-key")

db.init_app(app)

login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.login_message_category = "error"
login_manager.init_app(app)

VALID_LIST_TYPES = {"food", "spots", "outfits", "general"}

HIGHLIGHT_LABELS = {
    "food": ("Group favourite dishes", "Any dish you'd recommend here?"),
    "spots": ("Must-do highlights", "Any tip or highlight worth remembering?"),
    "outfits": ("Pairing tips", "Any styling or pairing note?"),
    "general": ("Group highlights", "Any highlight worth remembering?"),
}


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# --- Helpers ---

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


def generate_invite_code():
    while True:
        code = secrets.token_hex(3).upper()
        if not DecisionGroup.query.filter_by(invite_code=code).first():
            return code


def get_membership(group_id, user_id):
    return GroupMember.query.filter_by(group_id=group_id, user_id=user_id).first()


def get_user_groups(user_id):
    return (
        DecisionGroup.query.join(GroupMember)
        .filter(GroupMember.user_id == user_id)
        .order_by(DecisionGroup.is_personal.desc(), DecisionGroup.id.asc())
        .all()
    )


def parse_attendee_ids(raw_ids, valid_member_ids, fallback_user_id):
    selected = []
    for raw in raw_ids:
        uid = parse_int(raw)
        if uid in valid_member_ids and uid not in selected:
            selected.append(uid)
    return selected if selected else [fallback_user_id]


# --- Auth Routes ---

@app.route("/")
def home():
    if not current_user.is_authenticated:
        return redirect(url_for("login"))

    groups = get_user_groups(current_user.id)
    if not groups:
        return redirect(url_for("manage_groups"))
    return redirect(url_for("view_group", group_id=groups[0].id))


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        default_exclusions = request.form.get("default_exclusions", "").strip().lower()

        if not username or not email or len(password) < 6:
            flash("Enter a username, email, and a password of at least 6 characters.", "error")
            return render_template("register.html")

        if User.query.filter((User.username == username) | (User.email == email)).first():
            flash("That username or email is already registered.", "error")
            return render_template("register.html")

        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            default_exclusions=default_exclusions,
        )
        db.session.add(user)
        db.session.flush()

        personal_group = DecisionGroup(
            name="My Spots",
            list_type="food",
            invite_code=generate_invite_code(),
            created_by=user.id,
            is_personal=True,
        )
        db.session.add(personal_group)
        db.session.flush()

        db.session.add(
            GroupMember(group_id=personal_group.id, user_id=user.id, role="admin")
        )
        db.session.commit()

        login_user(user)
        flash(f"Welcome to Prune, {user.username}!", "success")
        return redirect(url_for("view_group", group_id=personal_group.id))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()

        if not user or not check_password_hash(user.password_hash, password):
            flash("Invalid email or password.", "error")
            return render_template("login.html")

        login_user(user)
        flash(f"Logged in as {user.username}.", "success")
        return redirect(url_for("home"))

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


# --- Group Management Routes ---

@app.route("/groups")
@login_required
def manage_groups():
    memberships = (
        GroupMember.query.filter_by(user_id=current_user.id)
        .join(DecisionGroup)
        .order_by(DecisionGroup.is_personal.desc(), DecisionGroup.id.asc())
        .all()
    )
    return render_template("groups.html", memberships=memberships)


@app.route("/groups/create", methods=["POST"])
@login_required
def create_group():
    name = request.form.get("name", "").strip()
    list_type = request.form.get("list_type", "general").strip().lower()
    is_personal = request.form.get("scope") == "personal"

    if not name:
        flash("Please enter a name for the list or group.", "error")
        return redirect(url_for("manage_groups"))

    if list_type not in VALID_LIST_TYPES:
        list_type = "general"

    group = DecisionGroup(
        name=name,
        list_type=list_type,
        invite_code=generate_invite_code(),
        created_by=current_user.id,
        is_personal=is_personal,
    )
    db.session.add(group)
    db.session.flush()

    db.session.add(
        GroupMember(group_id=group.id, user_id=current_user.id, role="admin")
    )
    db.session.commit()

    flash(f"Created '{group.name}'!", "success")
    return redirect(url_for("view_group", group_id=group.id))


@app.route("/groups/join", methods=["POST"])
@login_required
def join_group():
    code = request.form.get("invite_code", "").strip().upper()
    group = DecisionGroup.query.filter_by(invite_code=code).first()

    if not group or group.is_personal:
        flash("No shared group matches that invite code.", "error")
        return redirect(url_for("manage_groups"))

    if get_membership(group.id, current_user.id):
        flash(f"You are already a member of '{group.name}'.", "success")
        return redirect(url_for("view_group", group_id=group.id))

    db.session.add(
        GroupMember(group_id=group.id, user_id=current_user.id, role="member")
    )
    db.session.commit()
    flash(f"Joined '{group.name}'!", "success")
    return redirect(url_for("view_group", group_id=group.id))


@app.route("/group/<int:group_id>/remove-member/<int:member_id>", methods=["POST"])
@login_required
def remove_member(group_id, member_id):
    my_membership = get_membership(group_id, current_user.id)
    if not my_membership or my_membership.role != "admin":
        abort(403)

    target = GroupMember.query.filter_by(id=member_id, group_id=group_id).first_or_404()
    if target.user_id == current_user.id:
        flash("You cannot remove yourself as admin.", "error")
        return redirect(url_for("view_group", group_id=group_id))

    removed_name = target.user.username
    db.session.delete(target)
    db.session.commit()
    flash(f"Removed {removed_name} from the group.", "success")
    return redirect(url_for("view_group", group_id=group_id))


@app.route("/group/<int:group_id>/delete", methods=["POST"])
@login_required
def delete_group(group_id):
    group = db.get_or_404(DecisionGroup, group_id)
    my_membership = get_membership(group.id, current_user.id)

    if not my_membership or my_membership.role != "admin":
        abort(403)

    if group.is_personal:
        flash("Personal lists cannot be deleted here.", "error")
        return redirect(url_for("view_group", group_id=group.id))

    item_ids = [item.id for item in OptionItem.query.filter_by(group_id=group.id).all()]
    if item_ids:
        Highlight.query.filter(Highlight.item_id.in_(item_ids)).delete(synchronize_session=False)
        Rating.query.filter(Rating.item_id.in_(item_ids)).delete(synchronize_session=False)
    DecisionEvent.query.filter_by(group_id=group.id).delete(synchronize_session=False)
    OptionItem.query.filter_by(group_id=group.id).delete(synchronize_session=False)
    GroupMember.query.filter_by(group_id=group.id).delete(synchronize_session=False)

    group_name = group.name
    db.session.delete(group)
    db.session.commit()
    flash(f"Deleted group '{group_name}'.", "success")
    return redirect(url_for("manage_groups"))


# --- Group Decision Routes ---

@app.route("/group/<int:group_id>", methods=["GET", "POST"])
@login_required
def view_group(group_id):
    group = db.get_or_404(DecisionGroup, group_id)
    membership = get_membership(group.id, current_user.id)
    if not membership:
        abort(403)

    all_groups = get_user_groups(current_user.id)
    group_members = (
        GroupMember.query.filter_by(group_id=group.id)
        .order_by(GroupMember.role.asc(), GroupMember.id.asc())
        .all()
    )
    valid_member_ids = {gm.user_id for gm in group_members}
    members_by_id = {gm.user_id: gm.user for gm in group_members}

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

    # Check which recent visits current_user has already rated
    recent_event_ids = [ev.id for ev in recent_events]
    user_ratings_by_event = {}
    if recent_event_ids:
        for r in Rating.query.filter(
            Rating.user_id == current_user.id,
            Rating.event_id.in_(recent_event_ids),
        ).all():
            user_ratings_by_event[r.event_id] = r.score

    # By default, everyone in the group is checked as attending
    selected_attendee_ids = [gm.user_id for gm in group_members]
    form_values = {
        "max_budget": "",
        "max_distance": "",
        "cooldown_days": "7" if group.list_type == "outfits" else "30",
        "excluded_tags": "",
        "excluded_categories": "",
    }

    result = None
    winner_highlights = []
    auto_exclusions = []
    highlight_heading, _ = HIGHLIGHT_LABELS.get(group.list_type, HIGHLIGHT_LABELS["general"])

    if request.method == "POST":
        form_values = {
            "max_budget": request.form.get("max_budget", "").strip(),
            "max_distance": request.form.get("max_distance", "").strip(),
            "cooldown_days": request.form.get("cooldown_days", "").strip(),
            "excluded_tags": request.form.get("excluded_tags", "").strip(),
            "excluded_categories": request.form.get("excluded_categories", "").strip(),
        }

        if len(group_members) > 1:
            selected_attendee_ids = parse_attendee_ids(
                request.form.getlist("attendee_ids"),
                valid_member_ids,
                current_user.id,
            )
        else:
            selected_attendee_ids = [current_user.id]

        # Union saved dietary exclusions for all selected attendees on food lists
        if group.list_type == "food":
            merged_auto = set()
            for uid in selected_attendee_ids:
                user_obj = members_by_id.get(uid)
                if user_obj and user_obj.default_exclusions:
                    for tag in parse_csv(user_obj.default_exclusions):
                        merged_auto.add(tag.lower())
            auto_exclusions = sorted(merged_auto)

        combined_exclusions = list(set(auto_exclusions) | set(parse_csv(form_values["excluded_tags"])))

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

        last_picked_map = {}
        for event in all_events:
            if event.chosen_item_id not in last_picked_map:
                last_picked_map[event.chosen_item_id] = event.picked_at

        # Average ratings ONLY from the members attending today
        item_ids = [item.id for item in active_items]
        ratings_map = {}
        if item_ids and selected_attendee_ids:
            buckets = {}
            attendee_ratings = Rating.query.filter(
                Rating.item_id.in_(item_ids),
                Rating.user_id.in_(selected_attendee_ids),
            ).all()
            for rating in attendee_ratings:
                buckets.setdefault(rating.item_id, []).append(rating.score)
            ratings_map = {
                item_id: sum(scores) / len(scores)
                for item_id, scores in buckets.items()
            }

        rules = {
            "max_budget": parse_int(form_values["max_budget"]),
            "max_distance": parse_float(form_values["max_distance"]),
            "cooldown_days": parse_int(form_values["cooldown_days"]),
            "excluded_tags": combined_exclusions,
            "excluded_categories": parse_csv(form_values["excluded_categories"]),
        }

        result = pick_option(options_data, rules, last_picked_map, ratings_map)

        # Fetch top group highlights/dishes ONLY if a winner was picked
        if result["pick"]:
            winner_highlights = (
                Highlight.query.filter_by(item_id=result["pick"]["id"])
                .order_by(Highlight.upvotes.desc(), Highlight.name.asc())
                .limit(5)
                .all()
            )

    return render_template(
        "group.html",
        group=group,
        membership=membership,
        group_members=group_members,
        all_groups=all_groups,
        items=active_items,
        recent_events=recent_events,
        user_ratings_by_event=user_ratings_by_event,
        selected_attendee_ids=selected_attendee_ids,
        auto_exclusions=auto_exclusions,
        form_values=form_values,
        result=result,
        winner_highlights=winner_highlights,
        highlight_heading=highlight_heading,
    )


@app.route("/group/<int:group_id>/add", methods=["POST"])
@login_required
def add_item(group_id):
    group = db.get_or_404(DecisionGroup, group_id)
    if not get_membership(group.id, current_user.id):
        abort(403)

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
@login_required
def archive_item(item_id):
    item = db.get_or_404(OptionItem, item_id)
    if not get_membership(item.group_id, current_user.id):
        abort(403)

    group_id = item.group_id
    item.is_active = False
    db.session.commit()
    flash(f"Removed '{item.name}' from active options.", "success")
    return redirect(url_for("view_group", group_id=group_id))


@app.route("/group/<int:group_id>/confirm", methods=["POST"])
@login_required
def confirm_pick(group_id):
    group = db.get_or_404(DecisionGroup, group_id)
    if not get_membership(group.id, current_user.id):
        abort(403)

    item_id = parse_int(request.form.get("item_id"))
    item = OptionItem.query.filter_by(id=item_id, group_id=group.id).first()

    if not item:
        flash("Could not confirm that option.", "error")
        return redirect(url_for("view_group", group_id=group.id))

    valid_member_ids = {
        gm.user_id for gm in GroupMember.query.filter_by(group_id=group.id).all()
    }
    attendee_ids = parse_attendee_ids(
        request.form.getlist("attendee_ids"),
        valid_member_ids,
        current_user.id,
    )

    event = DecisionEvent(
        group_id=group.id,
        chosen_item_id=item.id,
        attendee_ids=attendee_ids,
    )
    db.session.add(event)
    db.session.commit()
    flash(f"Confirmed '{item.name}' — you can rate it anytime under Recent Confirmed Picks!", "success")
    return redirect(url_for("view_group", group_id=group.id))


# --- Post-Visit Feedback Route (1-5 Rating + Favourite Dishes/Highlights) ---

@app.route("/event/<int:event_id>/feedback", methods=["GET", "POST"])
@login_required
def event_feedback(event_id):
    event = db.get_or_404(DecisionEvent, event_id)
    if not get_membership(event.group_id, current_user.id):
        abort(403)

    item = event.chosen_item
    group = event.group
    existing_rating = Rating.query.filter_by(
        event_id=event.id, user_id=current_user.id
    ).first()
    existing_highlights = (
        Highlight.query.filter_by(item_id=item.id)
        .order_by(Highlight.upvotes.desc(), Highlight.name.asc())
        .all()
    )
    highlight_heading, highlight_prompt = HIGHLIGHT_LABELS.get(
        group.list_type, HIGHLIGHT_LABELS["general"]
    )

    if request.method == "POST":
        score = parse_int(request.form.get("score"))
        if score is None or score < 1 or score > 5:
            flash("Please choose a rating between 1 and 5.", "error")
            return redirect(url_for("event_feedback", event_id=event.id))

        # 1. Save or update this user's rating for the visit
        if existing_rating:
            existing_rating.score = score
        else:
            db.session.add(
                Rating(
                    item_id=item.id,
                    user_id=current_user.id,
                    event_id=event.id,
                    score=score,
                )
            )

        # 2. Upvote any existing favourite dishes/highlights checked by the user
        upvoted_names = set()
        for raw_hid in request.form.getlist("highlight_ids"):
            hid = parse_int(raw_hid)
            if hid is not None:
                hl = Highlight.query.filter_by(id=hid, item_id=item.id).first()
                if hl:
                    hl.upvotes += 1
                    upvoted_names.add(hl.name)

        # 3. Add any new recommended dishes/highlights (comma-separated, normalized lowercase)
        for raw_name in parse_csv(request.form.get("new_highlights", "")):
            clean_name = " ".join(raw_name.lower().split())
            if not clean_name or clean_name in upvoted_names:
                continue
            existing_hl = Highlight.query.filter_by(
                item_id=item.id, name=clean_name
            ).first()
            if existing_hl:
                existing_hl.upvotes += 1
            else:
                db.session.add(
                    Highlight(item_id=item.id, name=clean_name, upvotes=1)
                )
            upvoted_names.add(clean_name)

        db.session.commit()
        flash(f"Thanks! Saved your feedback for '{item.name}'.", "success")
        return redirect(url_for("view_group", group_id=group.id))

    return render_template(
        "feedback.html",
        event=event,
        item=item,
        group=group,
        existing_rating=existing_rating,
        existing_highlights=existing_highlights,
        highlight_heading=highlight_heading,
        highlight_prompt=highlight_prompt,
    )


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
