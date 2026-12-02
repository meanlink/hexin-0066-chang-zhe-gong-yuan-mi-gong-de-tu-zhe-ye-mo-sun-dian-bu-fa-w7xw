from core.errors import DomainError


def get(conn, key, *, lock=False):
    row = conn.execute("SELECT * FROM replacement_issues WHERE id=%s" + (" FOR UPDATE" if lock else ""), (key,)).fetchone()
    if not row:
        raise DomainError(404, "Replacement issue not found")
    return row


def group_ids(conn, key):
    return [row["group_id"] for row in conn.execute(
        "SELECT group_id FROM issue_groups WHERE issue_id=%s ORDER BY group_id", (key,),
    )]


def copy_codes(conn, key):
    return [row["copy_code"] for row in conn.execute(
        "SELECT copy_code FROM replacement_copies WHERE issue_id=%s ORDER BY copy_code", (key,),
    )]


def group_details(conn, group_id_list):
    """Full historical view of crease groups with their member points."""
    if not group_id_list:
        return []
    return conn.execute(
        """
        SELECT g.id, g.survey_id, g.cluster_no, g.span_from, g.span_to, g.copy_count,
               g.revision_id, r.revision_no, r.state AS revision_state,
               jsonb_agg(
                   jsonb_build_object(
                       'point_id', m.point_id,
                       'copy_code', p.copy_code,
                       'along_mm', p.along_mm,
                       'offset_mm', p.offset_mm,
                       'stretch_pct', p.stretch_pct,
                       'reachability', m.reachability
                   ) ORDER BY m.point_id
               ) AS members
        FROM crease_groups g
        LEFT JOIN grouping_revisions r ON r.id = g.revision_id
        LEFT JOIN crease_members m ON m.group_id = g.id
        LEFT JOIN scuffed_points p ON p.id = m.point_id
        WHERE g.id = ANY(%s)
        GROUP BY g.id, r.revision_no, r.state
        ORDER BY g.id
        """,
        (list(group_id_list),),
    ).fetchall()


def detail(conn, key):
    row = get(conn, key)
    ids = group_ids(conn, key)
    copies = copy_codes(conn, key)
    result = dict(row)
    result["groups"] = ids
    result["copies"] = copies
    result["copy_codes"] = copies

    if row["state"] == "voided" and row.get("void_snapshot"):
        snapshot = row["void_snapshot"]
        result["groups"] = snapshot.get("group_ids", ids)
        result["copies"] = snapshot.get("copies", copies)
        result["copy_codes"] = result["copies"]
        result["group_details"] = snapshot.get("groups", [])
        result["group_snapshot"] = snapshot.get("groups", [])
        result["voided"] = True
    else:
        details = group_details(conn, ids)
        # The grouping frozen at issue time is the authoritative "当时的分群".
        frozen = row.get("grouping_snapshot")
        result["group_details"] = details
        result["group_snapshot"] = frozen if frozen is not None else details
        result["voided"] = False
    return result


def list_tickets(conn, desk_id=None, state=None):
    sql = (
        "SELECT t.id, t.desk_id, t.edition_id, t.operator_id, t.page_count, t.state, "
        "t.dispatched_by, t.voided_at, t.void_reason, "
        "d.code AS desk_code, e.code AS edition_code "
        "FROM replacement_issues t "
        "JOIN information_desks d ON d.id=t.desk_id "
        "JOIN map_editions e ON e.id=t.edition_id "
        "WHERE 1=1"
    )
    params = []
    if desk_id is not None:
        sql += " AND t.desk_id=%s"
        params.append(desk_id)
    if state is not None:
        sql += " AND t.state=%s"
        params.append(state)
    sql += " ORDER BY t.id DESC"
    return conn.execute(sql, params).fetchall()
