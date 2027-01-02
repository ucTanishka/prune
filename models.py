from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin


db = SQLAlchemy()


def utc_now():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "user"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(60), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    # Placeholder in seed.py until Step 4 adds Werkzeug password hashing
    password_hash = db.Column(db.String(256), nullable=False)
    # Comma-separated tags, e.g. "peanut,seafood"
    default_exclusions = db.Column(db.String(255), default="", nullable=False)

    memberships = db.relationship("GroupMember", backref="user", lazy=True)
    ratings = db.relationship("Rating", backref="user", lazy=True)


class DecisionGroup(db.Model):
    __tablename__ = "decision_group"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    # "food", "spots", "outfits", or "general"
    list_type = db.Column(db.String(30), default="general", nullable=False)
    invite_code = db.Column(db.String(20), unique=True, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    is_personal = db.Column(db.Boolean, default=False, nullable=False)

    members = db.relationship("GroupMember", backref="group", lazy=True)
    items = db.relationship("OptionItem", backref="group", lazy=True)
    events = db.relationship("DecisionEvent", backref="group", lazy=True)


class GroupMember(db.Model):
    __tablename__ = "group_member"
    __table_args__ = (
        db.UniqueConstraint("group_id", "user_id", name="uq_group_user"),
    )

    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(
        db.Integer, db.ForeignKey("decision_group.id"), nullable=False
    )
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    role = db.Column(db.String(20), default="member", nullable=False)  # "admin" or "member"


class OptionItem(db.Model):
    __tablename__ = "option_item"

    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(
        db.Integer, db.ForeignKey("decision_group.id"), nullable=False
    )
    name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(60), nullable=False)
    estimated_cost = db.Column(db.Integer, nullable=True)  # optional for outfits / free spots
    distance_km = db.Column(db.Float, nullable=True)       # optional for non-location lists
    # Comma-separated lowercase tags, e.g. "veg,spicy" or "casual,rain-safe"
    tags = db.Column(db.String(255), default="", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    events = db.relationship("DecisionEvent", backref="chosen_item", lazy=True)
    ratings = db.relationship("Rating", backref="item", lazy=True)
    highlights = db.relationship(
        "Highlight", backref="item", lazy=True, cascade="all, delete-orphan"
    )


class DecisionEvent(db.Model):
    __tablename__ = "decision_event"

    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(
        db.Integer, db.ForeignKey("decision_group.id"), nullable=False
    )
    chosen_item_id = db.Column(
        db.Integer, db.ForeignKey("option_item.id"), nullable=False
    )
    picked_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    # List of user IDs who attended, e.g. [1, 2]
    attendee_ids = db.Column(db.JSON, default=list, nullable=False)


class Rating(db.Model):
    __tablename__ = "rating"

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("option_item.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    event_id = db.Column(
        db.Integer, db.ForeignKey("decision_event.id"), nullable=True
    )
    score = db.Column(db.Integer, nullable=False)  # 1 to 5
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)


class Highlight(db.Model):
    __tablename__ = "highlight"
    __table_args__ = (
        db.UniqueConstraint("item_id", "name", name="uq_item_highlight_name"),
    )

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(
        db.Integer, db.ForeignKey("option_item.id"), nullable=False
    )
    # Stored lowercase (e.g. "masala dosa") to prevent duplicates; displayed title-cased
    name = db.Column(db.String(120), nullable=False)
    upvotes = db.Column(db.Integer, default=1, nullable=False)
