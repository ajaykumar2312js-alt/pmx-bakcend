from datetime import datetime, timezone, timedelta
from typing import Optional
from jose import jwt, JWTError
import bcrypt as _bcrypt
from bson import ObjectId
from app.database import get_database
from app.config.settings import settings


def hash_password(plain: str) -> str:
    return _bcrypt.hashpw(plain.encode(), _bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _bcrypt.checkpw(plain.encode(), hashed.encode())
    except Exception:
        return False


def create_access_token(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(
        {"sub": user_id, "exp": expire, "type": "access"},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def create_refresh_token(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    return jwt.encode(
        {"sub": user_id, "exp": expire, "type": "refresh"},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError as e:
        raise ValueError(f"Invalid or expired token: {e}")


async def authenticate_user(email: str, password: str) -> dict:
    db = get_database()
    user = await db.users.find_one({"email": email.lower().strip()})
    if not user:
        raise ValueError("Invalid credentials")

    stored_hash = user.get("passwordHash")
    if not stored_hash:
        raise ValueError("This account uses SSO — please sign in with Microsoft.")

    if not verify_password(password, stored_hash):
        raise ValueError("Invalid credentials")

    if user.get("status") == "Inactive":
        raise ValueError("Account deactivated — contact your administrator.")

    await db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"lastActiveAt": datetime.now(timezone.utc)}},
    )
    return user


async def get_user_from_token(token: str) -> dict:
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise ValueError("Invalid token type")

    user_id = payload.get("sub")
    if not user_id:
        raise ValueError("Malformed token")

    db = get_database()
    user = await db.users.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise ValueError("User not found")
    return user


def format_me_response(user: dict) -> dict:
    """Shape the /auth/me payload: { user, roles, permissions }."""
    return {
        "user": {
            "id":        str(user["_id"]),
            "email":     user["email"],
            "firstName": user.get("firstName", ""),
            "lastName":  user.get("lastName", ""),
            "status":    user.get("status", "Active"),
            "avatarUrl": user.get("avatarUrl"),
            "roles":     user.get("roles", []),
        },
        "roles":       user.get("roles", []),
        "permissions": [],   # Placeholder — RBAC will populate this later
    }
