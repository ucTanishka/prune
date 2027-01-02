from datetime import datetime, timedelta, timezone
from werkzeug.security import generate_password_hash
from app import app
from models import (
    db,
    User,
    DecisionGroup,
    GroupMember,
    OptionItem,
    DecisionEvent,
    Rating,
)


def seed_database():
    with app.app_context():
        db.create_all()

        if User.query.first():
            print("Database already seeded — skipping.")
            return

        # 1. Two sample users with real hashed passwords
        demo_user = User(
            username="demo_user",
            email="demo@example.com",
            password_hash=generate_password_hash("demo1234"),
            default_exclusions="peanut",
        )
        alex_user = User(
            username="alex",
            email="alex@example.com",
            password_hash=generate_password_hash("alex1234"),
            default_exclusions="seafood",
        )
        db.session.add_all([demo_user, alex_user])
        db.session.flush()

        # 2. Personal lists
        food_group = DecisionGroup(
            name="My Food Spots",
            list_type="food",
            invite_code="PERSONAL-FOOD-1",
            created_by=demo_user.id,
            is_personal=True,
        )
        outfit_group = DecisionGroup(
            name="My Outfits",
            list_type="outfits",
            invite_code="PERSONAL-OUTFITS-1",
            created_by=demo_user.id,
            is_personal=True,
        )
        alex_group = DecisionGroup(
            name="Alex's Spots",
            list_type="food",
            invite_code="PERSONAL-ALEX-1",
            created_by=alex_user.id,
            is_personal=True,
        )
        db.session.add_all([food_group, outfit_group, alex_group])
        db.session.flush()

        db.session.add_all([
            GroupMember(group_id=food_group.id, user_id=demo_user.id, role="admin"),
            GroupMember(group_id=outfit_group.id, user_id=demo_user.id, role="admin"),
            GroupMember(group_id=alex_group.id, user_id=alex_user.id, role="admin"),
        ])

        # 3. Sample food & outfit options for demo_user
        food_options = [
            ("Saravana Corner", "South Indian", 140, 1.2, "veg,quick"),
            ("Pepper Dosa House", "South Indian", 180, 2.0, "veg,spicy"),
            ("Spice Route Biryani", "North Indian", 280, 3.5, "non-veg,spicy"),
            ("Paneer Hub", "North Indian", 260, 2.5, "veg,dairy"),
            ("Wok & Bowl", "Asian", 240, 1.8, "spicy,quick"),
            ("Satay Street", "Asian", 310, 3.0, "peanut,non-veg"),
            ("Crust & Basil", "Italian", 380, 3.8, "veg,dairy"),
            ("Bean & Book Cafe", "Cafe", 220, 0.9, "veg,dairy,quick"),
            ("Coastal Grill", "Seafood", 550, 6.2, "seafood,non-veg"),
            ("Chaat Junction", "Street Food", 120, 0.7, "veg,spicy,quick"),
        ]

        outfit_options = [
            ("Black Hoodie + Jeans", "Casual", None, None, "warm,casual,no-iron"),
            ("Cotton Kurti + Palazzo", "Everyday", None, None, "light,breathable,casual"),
            ("Oversized Tee + Joggers", "Comfy", None, None, "light,casual,no-iron"),
            ("Blazer + Trousers", "Formal", None, None, "formal,needs-iron"),
            ("Denim Jacket + Midi Dress", "Smart Casual", None, None, "warm,evening"),
        ]

        items = {}
        for name, category, cost, dist, tags in food_options:
            item = OptionItem(
                group_id=food_group.id,
                name=name,
                category=category,
                estimated_cost=cost,
                distance_km=dist,
                tags=tags,
                is_active=True,
            )
            db.session.add(item)
            items[name] = item

        for name, category, cost, dist, tags in outfit_options:
            item = OptionItem(
                group_id=outfit_group.id,
                name=name,
                category=category,
                estimated_cost=cost,
                distance_km=dist,
                tags=tags,
                is_active=True,
            )
            db.session.add(item)
            items[name] = item

        db.session.flush()

        # 4. Past picks for cooldown testing
        now = datetime.now(timezone.utc)
        events = [
            DecisionEvent(
                group_id=food_group.id,
                chosen_item_id=items["Saravana Corner"].id,
                picked_at=now - timedelta(days=5),
                attendee_ids=[demo_user.id],
            ),
            DecisionEvent(
                group_id=food_group.id,
                chosen_item_id=items["Wok & Bowl"].id,
                picked_at=now - timedelta(days=18),
                attendee_ids=[demo_user.id],
            ),
            DecisionEvent(
                group_id=food_group.id,
                chosen_item_id=items["Bean & Book Cafe"].id,
                picked_at=now - timedelta(days=45),
                attendee_ids=[demo_user.id],
            ),
            DecisionEvent(
                group_id=outfit_group.id,
                chosen_item_id=items["Black Hoodie + Jeans"].id,
                picked_at=now - timedelta(days=2),
                attendee_ids=[demo_user.id],
            ),
        ]
        db.session.add_all(events)
        db.session.flush()

        # 5. Sample ratings
        ratings = [
            Rating(item_id=items["Saravana Corner"].id, user_id=demo_user.id, event_id=events[0].id, score=5),
            Rating(item_id=items["Wok & Bowl"].id, user_id=demo_user.id, event_id=events[1].id, score=4),
            Rating(item_id=items["Bean & Book Cafe"].id, user_id=demo_user.id, event_id=events[2].id, score=5),
            Rating(item_id=items["Crust & Basil"].id, user_id=demo_user.id, score=4),
            Rating(item_id=items["Black Hoodie + Jeans"].id, user_id=demo_user.id, event_id=events[3].id, score=5),
        ]
        db.session.add_all(ratings)
        db.session.commit()

        print(
            f"Seeded {User.query.count()} users, "
            f"{DecisionGroup.query.count()} groups, "
            f"{OptionItem.query.count()} options, "
            f"{DecisionEvent.query.count()} events, "
            f"{Rating.query.count()} ratings."
        )


if __name__ == "__main__":
    seed_database()
