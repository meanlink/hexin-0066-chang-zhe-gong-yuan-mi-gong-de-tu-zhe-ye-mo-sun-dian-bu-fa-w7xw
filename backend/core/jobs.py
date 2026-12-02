from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb

from core.access import allow
from core.db import transaction
from core.errors import DomainError

router = APIRouter(tags=["Worker"])
JOB_FIELDS = "id, kind, status, result, error, created_at, completed_at"


def enqueue(conn, kind: str, payload: dict) -> dict:
    return conn.execute(
        "INSERT INTO jobs (kind,payload) VALUES (%s,%s) RETURNING id, kind, status",
        (kind, Jsonb(payload)),
    ).fetchone()


@router.get("/jobs/{job_id}")
def detail(job_id: int, _user=Depends(allow())):
    with transaction() as conn:
        row = conn.execute(
            f"SELECT {JOB_FIELDS} FROM jobs WHERE id=%s", (job_id,)
        ).fetchone()
    if row is None:
        raise DomainError(404, "Job not found")
    return row


@router.post("/jobs/{job_id}/retry", status_code=201)
def retry(job_id: int, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        old = conn.execute(
            "SELECT id, kind, payload, status FROM jobs WHERE id=%s", (job_id,)
        ).fetchone()
        if old is None:
            raise DomainError(404, "Job not found")
        if old["status"] != "failed":
            raise DomainError(409, "Only a failed job can be retried")
        new_job = enqueue(conn, old["kind"], old["payload"] or {})
        return {"retried_from": job_id, **dict(new_job)}
