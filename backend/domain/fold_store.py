from core.errors import DomainError


def get(conn, key):
    row = conn.execute("SELECT * FROM fold_surveys WHERE id=%s", (key,)).fetchone()
    if not row:
        raise DomainError(404, "Crease inspection not found")
    return row


def points(conn, key):
    return conn.execute("SELECT * FROM scuffed_points WHERE survey_id=%s ORDER BY id", (key,)).fetchall()


def group_list(conn, key):
    return conn.execute("SELECT * FROM crease_groups WHERE survey_id=%s ORDER BY cluster_no", (key,)).fetchall()


def detail(conn,key):
    return {**get(conn,key), "groups": group_list(conn,key), "points": points(conn,key)}
