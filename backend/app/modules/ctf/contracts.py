from typing import Protocol, TypedDict


class CtfdIdentity(TypedDict):
    ctfd_subject: int
    ctfd_user_id: int
    ctfd_team_id: int


class PersonalStatisticsClient(Protocol):
    def request_json(self, endpoint: str, payload: dict) -> object: ...


class AdminStatisticsClient(Protocol):
    def get_json(self, endpoint: str) -> object: ...