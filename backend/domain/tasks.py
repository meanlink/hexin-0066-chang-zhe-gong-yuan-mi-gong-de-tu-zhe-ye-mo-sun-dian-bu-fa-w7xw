from core.errors import DomainError

from domain import surveys


def run(conn,kind,payload):
    if kind!=surveys.TASK:
        raise DomainError(422,"Unknown crease analysis task")
    return surveys.execute(conn,payload["survey_id"])
