import os
import sys

from sqlalchemy.exc import IntegrityError

# Add parent directory to path so we can import from root
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app_db import User, db
from flask_server import app


def create_admin(username, email, password):
    with app.app_context():
        # Prefer email lookup because the DB enforces a unique email constraint.
        user_by_email = User.query.filter_by(email=email).first()
        user_by_username = User.query.filter_by(username=username).first()

        if user_by_email is not None:
            # Email already exists, promote that row.
            user = user_by_email
            if user.username != username:
                # Update username only if it won't violate the unique constraint.
                username_taken = user_by_username is not None and user_by_username.id != user.id
                if not username_taken:
                    user.username = username
                else:
                    print(
                        f"Email {email} already exists under username '{user.username}'. "
                        "Not changing username to avoid a conflict."
                    )

            print(
                f"Admin email already exists ({email}). Promoting to admin and resetting password..."
            )
            user.set_role("admin")
            user.set_password(password)

        elif user_by_username is not None:
            # Username already exists but email does not (or differs). Promote that row.
            user = user_by_username
            if user.email != email:
                # Only update email if it's not owned by another user.
                email_taken = user_by_email is not None and user_by_email.id != user.id
                if not email_taken:
                    user.email = email
                else:
                    print(
                        f"Username '{username}' exists but email {email} is already in use. "
                        "Not changing email to avoid a conflict."
                    )

            print(f"User {username} already exists. Promoting to admin and resetting password...")
            user.set_role("admin")
            user.set_password(password)

        else:
            # Brand new admin.
            user = User(username=username, email=email)
            user.set_role("admin")
            user.set_password(password)
            db.session.add(user)
            print(f"Creating new admin for username '{username}' and email '{email}'...")

        try:
            db.session.commit()
        except IntegrityError as e:
            db.session.rollback()
            # Best-effort idempotency: if the failure is due to the email constraint,
            # re-fetch by email and retry the promotion.
            user_retry = User.query.filter_by(email=email).first()
            if user_retry is not None:
                user_retry.set_role("admin")
                user_retry.set_password(password)
                db.session.commit()
                print(f"Successfully set {user_retry.username} as Admin (email matched existing).")
                return
            raise e

        print(f"Successfully set {user.username} as Admin.")


def list_users():
    with app.app_context():
        users = User.query.all()
        print("\n--- User List ---")
        for u in users:
            role = (u.role or "viewer").lower()
            status = "[ADMIN]" if role == "admin" else "[USER]"
            active = "ACTIVE" if u.is_active else "SUSPENDED"
            print(
                f"ID: {u.id} | Username: {u.username} | Email: {u.email} | Role: {role} | Status: {status} | {active}"
            )
        print("-----------------\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python manage_admin.py create <username> <email> <password>")
        print("  python manage_admin.py list")
        sys.exit(1)

    command = sys.argv[1]

    if command == "create":
        if len(sys.argv) != 5:
            print("Error: Missing arguments for create.")
            print("Usage: python manage_admin.py create <username> <email> <password>")
            sys.exit(1)
        create_admin(sys.argv[2], sys.argv[3], sys.argv[4])
    elif command == "list":
        list_users()
    else:
        print(f"Unknown command: {command}")
