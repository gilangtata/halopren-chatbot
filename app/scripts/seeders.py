"""
Database seeder for populating test data.

This module provides idempotent seeding functions for development and testing.
Can be run multiple times without creating duplicates.

Usage:
    From backend root:
    python -m app.scripts.seeders

    Or from Python:
    from app.scripts.seeders import seed_users
    seed_users()
"""

import logging
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError

from app.core.database import SyncSessionLocal
from app.core.security import get_password_hash
from app.models import User

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Test user data with various roles and states
TEST_USERS = [
    {
        "email": "admin@example.com",
        "username": "admin",
        "password": "Admin@12345",
        "full_name": "Administrator",
        "is_active": True,
        "is_superuser": True,
    },
    {
        "email": "user1@example.com",
        "username": "user_001",
        "password": "User1@12345",
        "full_name": "John Doe",
        "is_active": True,
        "is_superuser": False,
    },
    {
        "email": "user2@example.com",
        "username": "user_002",
        "password": "User2@12345",
        "full_name": "Jane Smith",
        "is_active": True,
        "is_superuser": False,
    },
    {
        "email": "user3@example.com",
        "username": "user_003",
        "password": "User3@12345",
        "full_name": "Alice Johnson",
        "is_active": True,
        "is_superuser": False,
    },
    {
        "email": "user4@example.com",
        "username": "user_004",
        "password": "User4@12345",
        "full_name": "Bob Wilson",
        "is_active": True,
        "is_superuser": False,
    },
    {
        "email": "inactive@example.com",
        "username": "inactive_user",
        "password": "Inactive@12345",
        "full_name": "Inactive User",
        "is_active": False,
        "is_superuser": False,
    },
    {
        "email": "test@example.com",
        "username": "testuser",
        "password": "Test@12345",
        "full_name": "Test User",
        "is_active": True,
        "is_superuser": False,
    },
]


def user_exists(session, email: str, username: str) -> bool:
    """
    Check if a user already exists by email or username.

    Args:
        session: SQLAlchemy session
        email: User email to check
        username: User username to check

    Returns:
        bool: True if user exists, False otherwise
    """
    stmt = select(User).where(
        and_(
            User.email == email,
            User.username == username,
        )
    )
    return session.execute(stmt).scalars().first() is not None


def seed_users(
    session: Optional[object] = None,
    test_users: Optional[list] = None,
    clear_existing: bool = False,
) -> dict:
    """
    Seed the users table with test data.

    Idempotent function - safe to run multiple times. Will not create
    duplicate users if they already exist based on email + username.

    Args:
        session: Optional SQLAlchemy session. If None, creates a new one.
        test_users: Optional list of user dicts to seed. If None, uses TEST_USERS.
        clear_existing: If True, deletes all users before seeding. Default False.

    Returns:
        dict: Statistics about seeding operation
            - created: Number of new users created
            - skipped: Number of duplicate users skipped
            - total: Total users in database after seeding

    Raises:
        Exception: If database operation fails
    """
    # Use provided session or create new one
    if session is None:
        session = SyncSessionLocal()
        close_session = True
    else:
        close_session = False

    try:
        users_to_seed = test_users or TEST_USERS

        logger.info(f"Starting user seeding process ({len(users_to_seed)} users)")

        # Clear existing users if requested
        if clear_existing:
            count = session.query(User).delete()
            session.commit()
            logger.info(f"Cleared {count} existing users")

        created_count = 0
        skipped_count = 0

        for user_data in users_to_seed:
            email = user_data.get("email")
            username = user_data.get("username")

            # Check if user already exists
            if user_exists(session, email, username):
                logger.debug(f"User already exists: {email} ({username}) - skipping")
                skipped_count += 1
                continue

            try:
                # Create new user with hashed password
                new_user = User(
                    email=email,
                    username=username,
                    password_hash=get_password_hash(user_data.get("password", "default")),
                    full_name=user_data.get("full_name"),
                    is_active=user_data.get("is_active", True),
                    is_superuser=user_data.get("is_superuser", False),
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow(),
                )

                session.add(new_user)
                session.commit()
                created_count += 1
                logger.info(
                    f"Created user: {email} ({username}) "
                    f"[superuser={new_user.is_superuser}, active={new_user.is_active}]"
                )

            except IntegrityError as e:
                # Handle race conditions or constraint violations
                session.rollback()
                logger.warning(f"Failed to create user {email}: {str(e)} - likely duplicate")
                skipped_count += 1
            except Exception as e:
                session.rollback()
                logger.error(f"Unexpected error creating user {email}: {str(e)}")
                raise

        # Get total count
        total_users = session.query(User).count()

        stats = {
            "created": created_count,
            "skipped": skipped_count,
            "total": total_users,
        }

        logger.info(
            f"User seeding complete: {created_count} created, "
            f"{skipped_count} skipped, {total_users} total users"
        )

        return stats

    finally:
        if close_session:
            session.close()


def seed_users_with_login_history(session: Optional[object] = None) -> dict:
    """
    Seed users and set last_login timestamps for some users.

    Useful for testing authentication and login tracking features.

    Args:
        session: Optional SQLAlchemy session

    Returns:
        dict: Seeding statistics
    """
    # Seed base users first
    stats = seed_users(session)

    if session is None:
        session = SyncSessionLocal()
        close_session = True
    else:
        close_session = False

    try:
        # Update last_login for some users to simulate login history
        users_with_login = [
            ("admin@example.com", 0),  # Admin logged in today
            ("user1@example.com", 1),  # User logged in yesterday
            ("user3@example.com", 7),  # User logged in a week ago
        ]

        for email, days_ago in users_with_login:
            user = session.execute(
                select(User).where(User.email == email)
            ).scalars().first()

            if user:
                user.last_login = datetime.utcnow() - timedelta(days=days_ago)
                session.commit()
                logger.info(f"Set last_login for {email}: {user.last_login}")

        return stats

    finally:
        if close_session:
            session.close()


def get_user_count(session: Optional[object] = None) -> int:
    """
    Get total number of users in database.

    Args:
        session: Optional SQLAlchemy session

    Returns:
        int: Total user count
    """
    if session is None:
        session = SyncSessionLocal()
        close_session = True
    else:
        close_session = False

    try:
        return session.query(User).count()
    finally:
        if close_session:
            session.close()


def get_user_summary(session: Optional[object] = None) -> dict:
    """
    Get summary statistics about users in database.

    Args:
        session: Optional SQLAlchemy session

    Returns:
        dict: User statistics
            - total_users: Total number of users
            - active_users: Number of active users
            - inactive_users: Number of inactive users
            - superusers: Number of superusers
            - regular_users: Number of regular (non-superuser) users
    """
    if session is None:
        session = SyncSessionLocal()
        close_session = True
    else:
        close_session = False

    try:
        total = session.query(User).count()
        active = session.query(User).filter(User.is_active.is_(True)).count()
        inactive = session.query(User).filter(User.is_active.is_(False)).count()
        superusers = session.query(User).filter(User.is_superuser.is_(True)).count()
        regular = session.query(User).filter(User.is_superuser.is_(False)).count()

        return {
            "total_users": total,
            "active_users": active,
            "inactive_users": inactive,
            "superusers": superusers,
            "regular_users": regular,
        }

    finally:
        if close_session:
            session.close()


def main():
    """
    Main entry point for the seeder script.

    Run from backend root:
        python -m app.scripts.seeders
    """
    print("\n" + "=" * 60)
    print("RAG Factory Database User Seeder")
    print("=" * 60 + "\n")

    # Check current state
    print("Current database state:")
    summary = get_user_summary()
    for key, value in summary.items():
        print(f"  {key}: {value}")

    # Run seeding
    print("\nStarting seeding process...")
    stats = seed_users()

    # Show results
    print("\nSeeding complete!")
    print(f"  Created: {stats['created']}")
    print(f"  Skipped: {stats['skipped']}")
    print(f"  Total users in database: {stats['total']}")

    # Show summary after seeding
    print("\nFinal database state:")
    summary = get_user_summary()
    for key, value in summary.items():
        print(f"  {key}: {value}")

    print("\n" + "=" * 60)
    print("Test User Credentials")
    print("=" * 60)
    for user_data in TEST_USERS:
        print(f"\nEmail:    {user_data['email']}")
        print(f"Username: {user_data['username']}")
        print(f"Password: {user_data['password']}")
        print(f"Full Name: {user_data['full_name']}")
        print(f"Active: {user_data['is_active']}, Superuser: {user_data['is_superuser']}")
    print("\n" + "=" * 60 + "\n")


if __name__ == "__main__":
    main()
