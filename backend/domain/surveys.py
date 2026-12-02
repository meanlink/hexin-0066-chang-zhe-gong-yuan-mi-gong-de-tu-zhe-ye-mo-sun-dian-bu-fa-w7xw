from core.errors import DomainError
from core.jobs import enqueue

from domain import crease_optics, fold_store, maps

TASK = "cluster_fold_scuffs"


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


def execute(conn,key):
    groups, noise = crease_optics.clusters(fold_store.points(conn,key))
    conn.execute("UPDATE scuffed_points SET is_noise=(id=ANY(%s)) WHERE survey_id=%s",(noise,key))
    for n, records in groups.items():
        positions = [p["along_mm"] for p,_ in records]
        copies = {p["copy_code"] for p,_ in records}
        group = conn.execute(
            "INSERT INTO crease_groups(survey_id,cluster_no,span_from,span_to,copy_count) "
            "VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (key,n,min(positions),max(positions),len(copies)),
        ).fetchone()
        with conn.cursor() as cursor:
            cursor.executemany("INSERT INTO crease_members(survey_id,group_id,point_id,reachability) "
                               "VALUES (%s,%s,%s,%s)",
                               [(key,group["id"],p["id"],dist) for p,dist in records])
    conn.execute("UPDATE fold_surveys SET noise_count=%s,state='clustered' WHERE id=%s",(len(noise),key))
    return fold_store.detail(conn,key)
