def seed(conn):
    a = conn.execute("INSERT INTO map_editions(code,fold_count,fold_length_mm) VALUES ('MAZE-S22',3,160) "
                     "ON CONFLICT DO NOTHING RETURNING id").fetchone()
    if not a:
        return
    b = conn.execute("INSERT INTO map_editions(code,fold_count,fold_length_mm) VALUES ('MAZE-S24',4,174) RETURNING id").fetchone()
    north = conn.execute("INSERT INTO information_desks(code,park_gate) VALUES ('NORTH-KIOSK','竹园北门') RETURNING id").fetchone()
    east = conn.execute("INSERT INTO information_desks(code,park_gate) VALUES ('EAST-KIOSK','溪桥东门') RETURNING id").fetchone()
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO desk_stock(desk_id,edition_id,on_hand) VALUES (%s,%s,%s)",
                           [(north["id"],a["id"],12),(north["id"],b["id"],8),(east["id"],b["id"],10)])
