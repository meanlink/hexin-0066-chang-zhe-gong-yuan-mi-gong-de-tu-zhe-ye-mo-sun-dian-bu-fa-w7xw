from psycopg.types.json import Jsonb

from core.errors import DomainError

from domain import issue_store, maps


def hold(conn,desk_id,body,operator):
    keys = list(set(body.group_ids))
    if len(keys) != len(body.group_ids):
        raise DomainError(422, "A crease group can occur only once in a ticket")
    edition = maps.allowed(conn,desk_id,body.edition_id,lock=True)
    groups = conn.execute(
        "SELECT g.id,g.survey_id,g.revision_id,s.desk_id AS survey_desk,s.edition_id AS survey_edition,"
        "s.active_revision_id FROM crease_groups g JOIN fold_surveys s ON s.id=g.survey_id "
        "WHERE g.id=ANY(%s)",(keys,),
    ).fetchall()
    if len(groups) != len(keys):
        raise DomainError(404,"A requested wear group is missing")
    if any(x["survey_desk"]!=desk_id or x["survey_edition"]!=body.edition_id for x in groups):
        raise DomainError(409,"A replacement ticket cannot combine fold groups from another edition or desk")
    if any(x["revision_id"] is None or x["revision_id"] != x["active_revision_id"] for x in groups):
        raise DomainError(
            409,
            "Only groups from the currently effective grouping can open a new replacement ticket; "
            "the previous grouping has been superseded",
        )
    affected = [p["copy_code"] for p in conn.execute(
        "SELECT DISTINCT p.copy_code FROM crease_members m JOIN scuffed_points p ON p.id=m.point_id "
        "WHERE m.group_id=ANY(%s) ORDER BY p.copy_code",(keys,),
    )]
    repeated = conn.execute(
        "SELECT copy_code FROM replacement_copies WHERE desk_id=%s AND edition_id=%s AND copy_code=ANY(%s) LIMIT 1",
        (desk_id,body.edition_id,affected),
    ).fetchone()
    if repeated:
        raise DomainError(409,"A damaged original already has a replacement ticket for this edition and desk")
    if len(affected) > edition["on_hand"]:
        raise DomainError(409,"The desk cannot cover all distinct worn copies with current stock")
    ticket = conn.execute(
        "INSERT INTO replacement_issues(desk_id,edition_id,operator_id,page_count) VALUES (%s,%s,%s,%s) RETURNING id",
        (desk_id,body.edition_id,operator,len(affected)),
    ).fetchone()["id"]
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO issue_groups(issue_id,group_id) VALUES (%s,%s)",[(ticket,g) for g in keys])
        cursor.executemany("INSERT INTO replacement_copies(desk_id,edition_id,issue_id,copy_code) VALUES (%s,%s,%s,%s)",
                           [(desk_id,body.edition_id,ticket,copy) for copy in affected])
    snapshot = issue_store.group_details(conn, keys)
    conn.execute("UPDATE replacement_issues SET grouping_snapshot=%s WHERE id=%s",
                 (Jsonb(snapshot), ticket))
    conn.execute("UPDATE desk_stock SET on_hand=on_hand-%s WHERE desk_id=%s AND edition_id=%s",
                 (len(affected),desk_id,body.edition_id))
    return issue_store.detail(conn,ticket)


def dispatch(conn,key,body,actor):
    row = issue_store.get(conn,key,lock=True)
    if row["state"]=="issued":
        return issue_store.detail(conn,key)
    if row["state"]=="voided":
        raise DomainError(
            409,
            "This ticket was voided and its stock returned when the revised grouping took effect; "
            "it cannot be dispatched",
        )
    edition = maps.allowed(conn,row["desk_id"],row["edition_id"])
    if row["operator_id"]==actor:
        raise DomainError(409,"A separate desk supervisor must verify replacement packing")
    if body.edition_code!=edition["edition_code"] or body.actual_pages!=row["page_count"]:
        raise DomainError(409,"Packet edition and count must match this desk's held ticket")
    conn.execute("UPDATE replacement_issues SET state='issued',dispatched_by=%s WHERE id=%s",(actor,key))
    return issue_store.detail(conn,key)
