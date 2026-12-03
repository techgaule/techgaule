from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import User, UserProfile
from app.schemas import UserResponse


def user_response(db: Session, user: User) -> UserResponse:
    profile = db.get(UserProfile, user.id)
    if profile is None:
        raise HTTPException(status_code=500, detail="User profile is unavailable.")
    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=profile.full_name,
        profile_picture_url=profile.profile_picture_url,
        biography=profile.biography,
        country=profile.country,
        website=profile.website,
        github_url=profile.github_url,
        linkedin_url=profile.linkedin_url,
        email_verified=user.email_verified_at is not None,
        status=user.status,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )