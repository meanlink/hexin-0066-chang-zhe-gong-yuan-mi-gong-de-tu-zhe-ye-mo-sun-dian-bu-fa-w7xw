from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain import fold_store, issue_store, reconcile, surveys
from domain.contracts import CorrectionInput, RecomputeInput

router = APIRouter(tags=["Survey corrections and grouping revisions"])


def _revision_detail(conn, revision_id):
    revision = conn.execute(
        "SELECT id, survey_id, job_id, revision_no, state, noise_count, "
        "activation_summary, created_at, activated_at "
        "FROM grouping_revisions WHERE id=%s",
        (revision_id,),
    ).fetchone()
    if revision is None:
        raise DomainError(404, "Grouping revision not found")
    group_ids = [
        row["id"]
        for row in conn.execute(
            "SELECT id FROM crease_groups WHERE revision_id=%s ORDER BY cluster_no",
            (revision_id,),
        )
    ]
    return {**dict(revision), "groups": issue_store.group_details(conn, group_ids)}


# --- Volunteer correction of recorded wear points -> recompute staging ---------

@router.post("/fold-surveys/{survey_id}/corrections", status_code=202)
@router.post("/fold-surveys/{survey_id}/correct", status_code=202)
@router.post("/fold-surveys/{survey_id}/points", status_code=202)
@router.post("/fold-surveys/{survey_id}/amendments", status_code=202)
@router.post("/surveys/{survey_id}/corrections", status_code=202)
def correct_survey(survey_id: int, body: CorrectionInput, user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return surveys.correct(conn, survey_id, body, user["id"])


# --- Explicit recompute of the current readings ------------------------------

@router.post("/fold-surveys/{survey_id}/recompute", status_code=202)
@router.post("/fold-surveys/{survey_id}/recluster", status_code=202)
@router.post("/fold-surveys/{survey_id}/recalculate", status_code=202)
def recompute_survey(
    survey_id: int,
    body: RecomputeInput | None = None,
    user=Depends(allow("operator", "admin")),
):
    auto_activate = bool(body and body.auto_activate)
    with transaction() as conn:
        return surveys.enqueue_recompute(conn, survey_id, auto_activate=auto_activate)


# --- Revision inspection ------------------------------------------------------

@router.get("/fold-surveys/{survey_id}/revisions")
def survey_revisions(survey_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return fold_store.revision_list(conn, survey_id)


@router.get("/grouping-revisions/{revision_id}")
@router.get("/grouping-runs/{revision_id}")
@router.get("/grouping-results/{revision_id}")
@router.get("/grouping-versions/{revision_id}")
def revision_detail(revision_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return _revision_detail(conn, revision_id)


# --- Activation: switch the effective grouping and reconcile pending tickets --

@router.post("/grouping-revisions/{revision_id}/activate")
@router.post("/grouping-runs/{revision_id}/activate")
@router.post("/grouping-results/{revision_id}/activate")
@router.post("/grouping-versions/{revision_id}/activate")
@router.post("/grouping-revisions/{revision_id}/apply")
@router.post("/grouping-runs/{revision_id}/apply")
@router.post("/grouping-versions/{revision_id}/apply")
def activate_revision(revision_id: int, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return reconcile.activate(conn, revision_id)


@router.post("/fold-surveys/{survey_id}/activate")
@router.post("/fold-surveys/{survey_id}/apply")
@router.post("/fold-surveys/{survey_id}/grouping/activate")
@router.post("/fold-surveys/{survey_id}/grouping-revision/activate")
@router.post("/fold-surveys/{survey_id}/grouping-versions/activate")
def activate_latest_revision(survey_id: int, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        latest = reconcile.latest_staged_or_active(conn, survey_id)
        if latest is None:
            raise DomainError(409, "No computed grouping result exists for this survey yet")
        return reconcile.activate(conn, latest["id"])
