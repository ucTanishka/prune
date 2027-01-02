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
        code = secrets.token_hex(3).upper()  # e.g. "A4F9C2"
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

        # Automatically create one personal list for every new account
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

    # Personal lists cannot be joined by invite code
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

    # Delete child rows in foreign-key order before removing the group
    item_ids = [item.id for item in OptionItem.query.filter_by(group_id=group.id).all()]
    if item_ids:
        Rating.query.filter(Rating.item_id.in_(item_ids)).delete(synchronize_session=False)
    DecisionEvent.query.filter_by(group_id=group.id).delete(synchronize_session=False)
    OptionItem.query.filter_by(group_id=group.id).delete(synchronize_session=False)
    GroupMember.query.filter_by(group_id=group.id).delete(synchronize_session=False)

    group_name = group.name
    db.session.delete(group)
    db.session.commit()
    flash(f"Deleted group '{group_name}'.", "success")
    return redirect(url_for("manage_groups"))


# --- Group Decision Routes (Protected by Membership) ---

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

    default_exclusions = (
        current_user.default_exclusions if group.list_type == "food" else ""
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
        membership=membership,
        group_members=group_members,
        all_groups=all_groups,
        items=active_items,
        recent_events=recent_events,
        form_values=form_values,
        result=result,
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

    event = DecisionEvent(
        group_id=group.id,
        chosen_item_id=item.id,
        attendee_ids=[current_user.id],
    )
    db.session.add(event)
    db.session.commit()
    flash(f"Confirmed '{item.name}' — logged to history and cooldown started!", "success")
    return redirect(url_for("view_group", group_id=group.id))


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
