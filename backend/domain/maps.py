from core.errors import DomainError


def allowed(conn, desk_id, edition_id, *, lock=False):
    sql = (
        "SELECT s.*,e.code AS edition_code,e.fold_count,e.fold_length_mm FROM desk_stock s "
        "JOIN map_editions e ON e.id=s.edition_id WHERE s.desk_id=%s AND s.edition_id=%s"
    )
    row = conn.execute(sql+(" FOR UPDATE OF s" if lock else ""), (desk_id, edition_id)).fetchone()
    if not row:
        raise DomainError(404, "This information desk does not carry that map edition")
    return row


def desk_list(conn):
    return conn.execute(
        "SELECT d.code,d.park_gate,s.*,e.code AS edition_code FROM desk_stock s JOIN information_desks d ON d.id=s.desk_id "
        "JOIN map_editions e ON e.id=s.edition_id ORDER BY d.code,e.code",
    ).fetchall()
