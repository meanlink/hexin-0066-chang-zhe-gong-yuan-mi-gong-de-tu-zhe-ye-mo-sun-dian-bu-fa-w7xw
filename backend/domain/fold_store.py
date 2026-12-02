from core.errors import DomainError


def get(conn, key):
    row = conn.execute("SELECT * FROM fold_surveys WHERE id=%s", (key,)).fetchone()
    if not row:
        raise DomainError(404, "Crease inspection not found")
    return row


def points(conn, key):
    return conn.execute("SELECT * FROM scuffed_points WHERE survey_id=%s ORDER BY id", (key,)).fetchall()


def active_points(conn, key):
    """Readings that participate in clustering (corrected-out points are retired)."""
    return conn.execute(
        "SELECT * FROM scuffed_points WHERE survey_id=%s AND COALESCE(retired,false)=false ORDER BY id",
        (key,),
    ).fetchall()


def group_list(conn, key, revision_id=None):
    if revision_id is None:
        row = get(conn, key)
        revision_id = row["active_revision_id"]
    if revision_id is None:
        return []
    return conn.execute(
        "SELECT * FROM crease_groups WHERE survey_id=%s AND revision_id=%s ORDER BY cluster_no",
        (key, revision_id),
    ).fetchall()


def revision_list(conn, key):
    return conn.execute(
        "SELECT id, survey_id, job_id, revision_no, state, noise_count, "
        "created_at, activated_at FROM grouping_revisions "
        "WHERE survey_id=%s ORDER BY revision_no",
        (key,),
    ).fetchall()


def detail(conn, key):
    row = get(conn, key)
    return {
        **row,
        "groups": group_list(conn, key),
        "points": points(conn, key),
        "revisions": revision_list(conn, key),
    }
