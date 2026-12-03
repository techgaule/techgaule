from fastapi import HTTPException, status

from app.schemas import CtfdChallengeSummary


DIFFICULTY_TAG_PREFIX = "difficulty:"
SUPPORTED_DIFFICULTIES = {"beginner", "easy", "intermediate", "advanced", "expert"}
LEGACY_DIFFICULTY_TAGS = {"medium": "intermediate", "hard": "advanced"}


def ctfd_tags(value: object) -> list[str]:
    if not isinstance(value, list):
        raise ValueError("Invalid challenge tags.")
    tags = []
    for tag in value:
        text = tag if isinstance(tag, str) else tag.get("value") if isinstance(tag, dict) else None
        if not isinstance(tag, (str, dict)) or (isinstance(tag, dict) and not isinstance(text, str)):
            raise ValueError("Invalid challenge tags.")
        if isinstance(text, str) and text.strip():
            tags.append(text.strip())
    return tags


def challenge_difficulty(challenge: dict, tags: list[str]) -> str | None:
    value = challenge.get("difficulty")
    if isinstance(value, str) and value.strip():
        return value.strip().title()
    for tag in tags:
        if tag.lower().startswith(DIFFICULTY_TAG_PREFIX):
            candidate = tag[len(DIFFICULTY_TAG_PREFIX):].strip().lower()
            candidate = LEGACY_DIFFICULTY_TAGS.get(candidate, candidate)
            if candidate in SUPPORTED_DIFFICULTIES:
                return candidate.title()
    return None


def challenge_summary(value: object) -> CtfdChallengeSummary:
    if not isinstance(value, dict):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned an invalid challenge.",
        )
    try:
        raw_tags = value.get("tags", [])
        if not isinstance(raw_tags, list):
            raise ValueError("Invalid challenge tags.")
        tags = ctfd_tags(raw_tags)
        solves = value.get("solves")
        challenge_id = value["id"]
        challenge_name = value["name"]
        challenge_category = value.get("category") or ""
        challenge_value = value["value"]
        challenge_type = value.get("type") or ""
        solved_by_me = value["solved_by_me"]
        if (
            isinstance(challenge_id, bool)
            or not isinstance(challenge_id, int)
            or challenge_id <= 0
            or not isinstance(challenge_name, str)
            or not challenge_name
            or not isinstance(challenge_category, str)
            or isinstance(challenge_value, bool)
            or not isinstance(challenge_value, int)
            or challenge_value < 0
            or not isinstance(challenge_type, str)
            or not isinstance(solved_by_me, bool)
            or (
                solves is not None
                and (
                    isinstance(solves, bool)
                    or not isinstance(solves, int)
                    or solves < 0
                )
            )
        ):
            raise ValueError("Invalid challenge data.")
        return CtfdChallengeSummary(
            id=challenge_id,
            name=challenge_name,
            category=challenge_category,
            value=challenge_value,
            type=challenge_type,
            solves=solves,
            solved_by_me=solved_by_me,
            tags=tags,
            difficulty=challenge_difficulty(value, tags),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned an invalid challenge.",
        ) from error