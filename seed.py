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
    Highlight,
)


def seed_database():
    with app.app_context():
        db.create_all()

        if User.query.first():
            print("Database already seeded — skipping.")
            return

        # 1. Two sample users with different default food exclusions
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

        # 2. Personal lists + one shared friend group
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
        squad_group = DecisionGroup(
            name="Friday Dinner Squad",
            list_type="food",
            invite_code="SQUAD1",
            created_by=demo_user.id,
            is_personal=False,
        )
        db.session.add_all([food_group, outfit_group, alex_group, squad_group])
        db.session.flush()

        db.session.add_all([
            GroupMember(group_id=food_group.id, user_id=demo_user.id, role="admin"),
            GroupMember(group_id=outfit_group.id, user_id=demo_user.id, role="admin"),
            GroupMember(group_id=alex_group.id, user_id=alex_user.id, role="admin"),
            GroupMember(group_id=squad_group.id, user_id=demo_user.id, role="admin"),
            GroupMember(group_id=squad_group.id, user_id=alex_user.id, role="member"),
        ])

        # 3. Sample options across personal and shared groups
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

        squad_options = [
            ("Saravana Corner", "South Indian", 140, 1.2, "veg,quick"),
            ("Crust & Basil", "Italian", 380, 3.8, "veg,dairy"),
            ("Satay Street", "Asian", 310, 3.0, "peanut,non-veg"),
            ("Coastal Grill", "Seafood", 550, 6.2, "seafood,non-veg"),
            ("Paneer Hub", "North Indian", 260, 2.5, "veg,dairy"),
            ("Wok & Bowl", "Asian", 240, 1.8, "spicy,quick"),
        ]

        def add_options(group, rows):
            created = {}
            for name, category, cost, dist, tags in rows:
                item = OptionItem(
                    group_id=group.id,
                    name=name,
                    category=category,
                    estimated_cost=cost,
                    distance_km=dist,
                    tags=tags,
                    is_active=True,
                )
                db.session.add(item)
                created[name] = item
            return created

        food_items = add_options(food_group, food_options)
        outfit_items = add_options(outfit_group, outfit_options)
        squad_items = add_options(squad_group, squad_options)
        db.session.flush()

        # 4. Past picks
        now = datetime.now(timezone.utc)
        events = [
            DecisionEvent(
                group_id=food_group.id,
                chosen_item_id=food_items["Saravana Corner"].id,
                picked_at=now - timedelta(days=5),
                attendee_ids=[demo_user.id],
            ),
            DecisionEvent(
                group_id=food_group.id,
                chosen_item_id=food_items["Wok & Bowl"].id,
                picked_at=now - timedelta(days=18),
                attendee_ids=[demo_user.id],
            ),
            DecisionEvent(
                group_id=food_group.id,
                chosen_item_id=food_items["Bean & Book Cafe"].id,
                picked_at=now - timedelta(days=45),
                attendee_ids=[demo_user.id],
            ),
            DecisionEvent(
                group_id=outfit_group.id,
                chosen_item_id=outfit_items["Black Hoodie + Jeans"].id,
                picked_at=now - timedelta(days=2),
                attendee_ids=[demo_user.id],
            ),
            DecisionEvent(
                group_id=squad_group.id,
                chosen_item_id=squad_items["Crust & Basil"].id,
                picked_at=now - timedelta(days=40),
                attendee_ids=[demo_user.id, alex_user.id],
            ),
        ]
        db.session.add_all(events)
        db.session.flush()

        # 5. Ratings (notice demo_user & alex rate squad spots differently)
        ratings = [
            Rating(item_id=food_items["Saravana Corner"].id, user_id=demo_user.id, event_id=events[0].id, score=5),
            Rating(item_id=food_items["Wok & Bowl"].id, user_id=demo_user.id, event_id=events[1].id, score=4),
            Rating(item_id=food_items["Bean & Book Cafe"].id, user_id=demo_user.id, event_id=events[2].id, score=5),
            Rating(item_id=outfit_items["Black Hoodie + Jeans"].id, user_id=demo_user.id, event_id=events[3].id, score=5),
            Rating(item_id=squad_items["Crust & Basil"].id, user_id=demo_user.id, event_id=events[4].id, score=5),
            Rating(item_id=squad_items["Crust & Basil"].id, user_id=alex_user.id, event_id=events[4].id, score=4),
            Rating(item_id=squad_items["Paneer Hub"].id, user_id=alex_user.id, score=5),
            Rating(item_id=squad_items["Wok & Bowl"].id, user_id=demo_user.id, score=2),
        ]
        db.session.add_all(ratings)

        # 6. Sample favourite dishes (other restaurants stay empty to test "if available")
        highlights = [
            Highlight(item_id=squad_items["Saravana Corner"].id, name="ghee roast dosa", upvotes=3),
            Highlight(item_id=squad_items["Saravana Corner"].id, name="filter coffee", upvotes=2),
            Highlight(item_id=squad_items["Crust & Basil"].id, name="wood-fired margherita", upvotes=4),
            Highlight(item_id=squad_items["Crust & Basil"].id, name="garlic herb bread", upvotes=2),
            Highlight(item_id=food_items["Bean & Book Cafe"].id, name="cold brew tonic", upvotes=2),
        ]
        db.session.add_all(highlights)
        db.session.commit()

        print(
            f"Seeded {User.query.count()} users, "
            f"{DecisionGroup.query.count()} groups, "
            f"{OptionItem.query.count()} options, "
            f"{DecisionEvent.query.count()} events, "
            f"{Rating.query.count()} ratings, "
            f"{Highlight.query.count()} highlights."
        )


if __name__ == "__main__":
    seed_database()
