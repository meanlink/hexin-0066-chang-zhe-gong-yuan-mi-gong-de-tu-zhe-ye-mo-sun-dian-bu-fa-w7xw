from core.errors import DomainError


def get(conn,key,*,lock=False):
    row = conn.execute("SELECT * FROM replacement_issues WHERE id=%s"+(" FOR UPDATE" if lock else ""),(key,)).fetchone()
    if not row:
        raise DomainError(404,"Replacement issue not found")
    return row


def detail(conn,key):
    return {**get(conn,key), "groups": [row["group_id"] for row in conn.execute(
        "SELECT group_id FROM issue_groups WHERE issue_id=%s ORDER BY group_id",(key,),
    )], "copies":[row["copy_code"] for row in conn.execute(
        "SELECT copy_code FROM replacement_copies WHERE issue_id=%s ORDER BY copy_code",(key,),
    )]}
