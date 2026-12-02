from core.errors import DomainError

from domain import surveys


def run(conn, kind, payload, job_id=None):
    if kind == surveys.TASK:
        return surveys.execute(conn, payload["survey_id"], job_id=job_id)
    if kind == surveys.RECOMPUTE_TASK:
        return surveys.recompute_execute(
            conn,
            payload["survey_id"],
            job_id=job_id,
            auto_activate=bool(payload.get("auto_activate")),
        )
    raise DomainError(422, "Unknown crease analysis task")
