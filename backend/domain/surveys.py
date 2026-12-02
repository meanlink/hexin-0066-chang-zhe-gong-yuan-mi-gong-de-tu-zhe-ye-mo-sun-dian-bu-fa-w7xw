from datetime import date, datetime

from core.errors import DomainError
from core.jobs import enqueue

from domain import crease_optics, fold_store, maps, reconcile

TASK = "cluster_fold_scuffs"
RECOMPUTE_TASK = "recluster_fold_survey"


def json_safe(value):
    """Make database rows safe for the jobs.result jsonb payload."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    return value


def record(conn, desk_id, body):
    edition = maps.allowed(conn, desk_id, body.edition_id)
    if body.fold_no > edition["fold_count"] or any(p.along_mm > edition["fold_length_mm"] for p in body.points):
        raise DomainError(422, "Wear points must be on a crease of the named edition")
    job = enqueue(conn,TASK,{})
    row = conn.execute("INSERT INTO fold_surveys(desk_id,edition_id,job_id,folio_log,fold_no) "
                       "VALUES (%s,%s,%s,%s,%s) RETURNING *",
                       (desk_id,body.edition_id,job["id"],body.folio_log,body.fold_no)).fetchone()
    conn.execute("UPDATE jobs SET payload=jsonb_build_object('survey_id',%s::bigint) WHERE id=%s",(row["id"],job["id"]))
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO scuffed_points(survey_id,copy_code,along_mm,offset_mm,stretch_pct) "
                           "VALUES (%s,%s,%s,%s,%s)",
                           [(row["id"], p.copy_code,p.along_mm,p.offset_mm,p.stretch_pct) for p in body.points])
    return row


def _cluster_revision(conn, key, revision_no, state, job_id):
    rows = fold_store.active_points(conn, key)
    if not rows:
        raise DomainError(422, "The survey has no active wear points to cluster")
    groups, noise = crease_optics.clusters(rows)
    revision = conn.execute(
        "INSERT INTO grouping_revisions(survey_id,job_id,revision_no,state,noise_count) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING id",
        (key, job_id, revision_no, state, len(noise)),
    ).fetchone()
    revision_id = revision["id"]
    conn.execute("UPDATE scuffed_points SET is_noise=(id=ANY(%s)) "
                 "WHERE survey_id=%s AND COALESCE(retired,false)=false", (noise,key))
    group_ids = []
    for n, records in groups.items():
        positions = [p["along_mm"] for p,_ in records]
        copies = {p["copy_code"] for p,_ in records}
        group = conn.execute(
            "INSERT INTO crease_groups(survey_id,cluster_no,span_from,span_to,copy_count,revision_id) "
            "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (key,n,min(positions),max(positions),len(copies),revision_id),
        ).fetchone()
        group_ids.append(group["id"])
        with conn.cursor() as cursor:
            cursor.executemany("INSERT INTO crease_members(survey_id,group_id,point_id,revision_id,reachability) "
                               "VALUES (%s,%s,%s,%s,%s)",
                               [(key,group["id"],p["id"],revision_id,dist) for p,dist in records])
    return revision_id, sorted(group_ids), len(noise)


def execute(conn,key,job_id=None):
    survey = fold_store.get(conn,key)
    revision_id, _group_ids, noise_count = _cluster_revision(
        conn, key, 1, "active", job_id or survey["job_id"])
    conn.execute(
        "UPDATE fold_surveys SET noise_count=%s,state='clustered',active_revision_id=%s WHERE id=%s",
        (noise_count, revision_id, key),
    )
    return json_safe(fold_store.detail(conn, key))


def recompute_execute(conn,key,job_id=None,auto_activate=False):
    fold_store.get(conn,key)
    next_no = conn.execute(
        "SELECT COALESCE(MAX(revision_no),0)+1 AS next_no FROM grouping_revisions WHERE survey_id=%s",
        (key,),
    ).fetchone()["next_no"]
    revision_id, group_ids, noise_count = _cluster_revision(
        conn, key, next_no, "staged", job_id)
    conn.execute("UPDATE fold_surveys SET state='clustered',noise_count=%s WHERE id=%s",
                 (noise_count,key))
    result = {
        "survey_id": key,
        "revision_id": revision_id,
        "revision_no": next_no,
        "state": "staged",
        "groups": group_ids,
        "noise_count": noise_count,
    }
    if auto_activate:
        result["activation"] = reconcile.activate(conn, revision_id)
    return result


def _apply_point_set(conn, survey_id, points, edition):
    """Replace the authoritative reading set while preserving old rows for history."""
    touched = set()
    for p in points:
        if p.along_mm > edition["fold_length_mm"]:
            raise DomainError(422, "Wear points must be on a crease of the named edition")
        if p.id is not None:
            existing = conn.execute(
                "SELECT id FROM scuffed_points WHERE id=%s AND survey_id=%s",
                (p.id, survey_id),
            ).fetchone()
            if existing is None:
                raise DomainError(404, "A corrected wear point does not belong to this survey")
            conn.execute(
                "UPDATE scuffed_points SET copy_code=%s,along_mm=%s,offset_mm=%s,"
                "stretch_pct=%s,retired=false WHERE id=%s",
                (p.copy_code,p.along_mm,p.offset_mm,p.stretch_pct,p.id),
            )
            touched.add(p.id)
            continue
        matched = conn.execute(
            "SELECT id FROM scuffed_points WHERE survey_id=%s AND copy_code=%s "
            "AND along_mm=%s AND offset_mm=%s ORDER BY id LIMIT 1",
            (survey_id,p.copy_code,p.along_mm,p.offset_mm),
        ).fetchone()
        if matched is not None:
            conn.execute("UPDATE scuffed_points SET stretch_pct=%s,retired=false WHERE id=%s",
                         (p.stretch_pct, matched["id"]))
            touched.add(matched["id"])
        else:
            row = conn.execute(
                "INSERT INTO scuffed_points(survey_id,copy_code,along_mm,offset_mm,stretch_pct) "
                "VALUES (%s,%s,%s,%s,%s) RETURNING id",
                (survey_id,p.copy_code,p.along_mm,p.offset_mm,p.stretch_pct),
            ).fetchone()
            touched.add(row["id"])
    if touched:
        conn.execute(
            "UPDATE scuffed_points SET retired=true WHERE survey_id=%s AND NOT id=ANY(%s) AND retired=false",
            (survey_id, list(touched)),
        )
    return len(touched)


def _apply_patches(conn, survey_id, patches, edition):
    for patch in patches:
        row = conn.execute(
            "SELECT id FROM scuffed_points WHERE id=%s AND survey_id=%s",
            (patch.id, survey_id),
        ).fetchone()
        if row is None:
            raise DomainError(404, "A corrected wear point does not belong to this survey")
        assignments, values = [], []
        for column in ("copy_code", "along_mm", "offset_mm", "stretch_pct"):
            value = getattr(patch, column)
            if value is not None:
                assignments.append(f"{column}=%s")
                values.append(value)
        if patch.along_mm is not None and patch.along_mm > edition["fold_length_mm"]:
            raise DomainError(422, "Wear points must be on a crease of the named edition")
        assignments.append("retired=false")
        values.append(patch.id)
        conn.execute(
            f"UPDATE scuffed_points SET {', '.join(assignments)} WHERE id=%s", values,
        )


def _apply_removals(conn, survey_id, point_ids):
    unique_ids = list(set(point_ids))
    owned = conn.execute(
        "SELECT count(*) AS n FROM scuffed_points WHERE survey_id=%s AND id=ANY(%s)",
        (survey_id, unique_ids),
    ).fetchone()["n"]
    if owned != len(unique_ids):
        raise DomainError(404, "A removed wear point does not belong to this survey")
    conn.execute(
        "UPDATE scuffed_points SET retired=true WHERE survey_id=%s AND id=ANY(%s)",
        (survey_id, unique_ids),
    )


def correct(conn, survey_id, body, actor_id):
    survey = fold_store.get(conn, survey_id)
    edition = maps.allowed(conn, survey["desk_id"], survey["edition_id"])
    if body.points is None and not body.patches and not body.remove_point_ids:
        raise DomainError(422, "A correction must include points, patches, or removed point ids")

    if body.points is not None:
        _apply_point_set(conn, survey_id, body.points, edition)
    if body.patches:
        _apply_patches(conn, survey_id, body.patches, edition)
    if body.remove_point_ids:
        _apply_removals(conn, survey_id, body.remove_point_ids)

    active_count = conn.execute(
        "SELECT count(*) AS n FROM scuffed_points WHERE survey_id=%s AND COALESCE(retired,false)=false",
        (survey_id,),
    ).fetchone()["n"]

    job = enqueue(conn, RECOMPUTE_TASK, {
        "survey_id": survey_id,
        "auto_activate": bool(body.auto_activate),
    })
    correction = conn.execute(
        "INSERT INTO survey_corrections(survey_id,job_id,actor_id,note,point_count) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING id",
        (survey_id, job["id"], actor_id, body.note, active_count),
    ).fetchone()
    return {
        "correction_id": correction["id"],
        "job_id": job["id"],
        "job": {"id": job["id"], "kind": job["kind"], "status": job["status"]},
        "active_point_count": active_count,
        "survey": fold_store.detail(conn, survey_id),
    }


def enqueue_recompute(conn, survey_id, auto_activate=False):
    fold_store.get(conn, survey_id)
    job = enqueue(conn, RECOMPUTE_TASK, {
        "survey_id": survey_id,
        "auto_activate": bool(auto_activate),
    })
    return {"job_id": job["id"], "job": {"id": job["id"], "kind": job["kind"], "status": job["status"]}}
