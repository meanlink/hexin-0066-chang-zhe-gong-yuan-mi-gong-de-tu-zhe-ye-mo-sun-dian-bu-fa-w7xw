"""Activation of a grouping revision and reconciliation of pending tickets.

When a corrected survey's new grouping becomes effective, every still-held ticket
that references the survey is checked against the *active* grouping of all the
surveys it cites.  If any original on the ticket has no clustered wear point in any
of those referenced surveys, the whole ticket is voided and its pages are returned
to desk stock.  The transition and the stock return are guarded so retries never
return stock twice, and row locks make the outcome mutually exclusive with a
supervisor's dispatch confirmation.
"""

import logging

from psycopg.types.json import Jsonb

from core.errors import DomainError

from domain import issue_store

log = logging.getLogger(__name__)

VOID_REASON = "Revised grouping found an original without a grouped wear point in the referenced surveys"


def _copy_has_grouped_point(conn, copy_code, survey_ids):
    return conn.execute(
        """
        SELECT 1
        FROM crease_members m
        JOIN crease_groups g ON g.id = m.group_id
        JOIN fold_surveys s ON s.id = g.survey_id
        JOIN scuffed_points p ON p.id = m.point_id
        WHERE p.copy_code = %s
          AND g.survey_id = ANY(%s)
          AND g.revision_id = s.active_revision_id
          AND COALESCE(p.retired, false) = false
        LIMIT 1
        """,
        (copy_code, list(survey_ids)),
    ).fetchone() is not None


def _void_ticket(conn, ticket, invalid_copies):
    key = ticket["id"]
    copies = issue_store.copy_codes(conn, key)
    group_ids = issue_store.group_ids(conn, key)
    snapshot = {
        "issue_id": key,
        "desk_id": ticket["desk_id"],
        "edition_id": ticket["edition_id"],
        "page_count": ticket["page_count"],
        "copies": copies,
        "group_ids": group_ids,
        "groups": issue_store.group_details(conn, group_ids),
        "invalid_copies": invalid_copies,
    }

    # State transition first; the ticket row is locked for this sweep transaction,
    # so a concurrent dispatch can only serialize behind us.
    updated = conn.execute(
        """
        UPDATE replacement_issues
        SET state='voided', voided_at=now(), void_reason=%s, void_snapshot=%s
        WHERE id=%s AND state='held'
        """,
        (VOID_REASON, Jsonb(snapshot), key),
    )
    if updated.rowcount != 1:
        return None

    # Ledger row is the exactly-once marker for the stock return.
    returned = conn.execute(
        """
        INSERT INTO issue_stock_returns
            (issue_id, desk_id, edition_id, copies, reason, detail)
        VALUES (%s, %s, %s, %s, 'grouping_revised', %s)
        ON CONFLICT (issue_id) DO NOTHING
        RETURNING issue_id
        """,
        (key, ticket["desk_id"], ticket["edition_id"], ticket["page_count"],
         Jsonb({"invalid_copies": invalid_copies})),
    ).fetchone()

    stock_after = None
    if returned is not None:
        stock_row = conn.execute(
            "UPDATE desk_stock SET on_hand = on_hand + %s "
            "WHERE desk_id=%s AND edition_id=%s RETURNING on_hand",
            (ticket["page_count"], ticket["desk_id"], ticket["edition_id"]),
        ).fetchone()
        stock_after = stock_row["on_hand"] if stock_row else None

    # Release the copy/group claims so the still-worn originals can be invoiced
    # again against the new grouping; the snapshot above keeps the history.
    conn.execute("DELETE FROM issue_groups WHERE issue_id=%s", (key,))
    conn.execute("DELETE FROM replacement_copies WHERE issue_id=%s", (key,))

    return {
        "issue_id": key,
        "desk_id": ticket["desk_id"],
        "edition_id": ticket["edition_id"],
        "page_count": ticket["page_count"],
        "copies": copies,
        "invalid_copies": invalid_copies,
        "returned_copies": ticket["page_count"] if returned is not None else 0,
        "stock_on_hand_after": stock_after,
    }


def sweep_tickets(conn, survey_id, revision_id):
    candidate_ids = [
        row["id"]
        for row in conn.execute(
            """
            SELECT t.id
            FROM replacement_issues t
            WHERE t.state = 'held'
              AND EXISTS (
                  SELECT 1
                  FROM issue_groups ig
                  JOIN crease_groups g ON g.id = ig.group_id
                  WHERE ig.issue_id = t.id AND g.survey_id = %s
              )
            ORDER BY t.id
            FOR UPDATE OF t
            """,
            (survey_id,),
        ).fetchall()
    ]

    voided, kept, skipped, stock_returns = [], [], [], []
    for key in candidate_ids:
        ticket = issue_store.get(conn, key, lock=True)
        if ticket["state"] != "held":
            skipped.append({"issue_id": key, "state": ticket["state"]})
            continue

        referenced_surveys = [
            row["survey_id"]
            for row in conn.execute(
                """
                SELECT DISTINCT g.survey_id AS survey_id
                FROM issue_groups ig
                JOIN crease_groups g ON g.id = ig.group_id
                WHERE ig.issue_id = %s
                """,
                (key,),
            ).fetchall()
        ]
        copies = issue_store.copy_codes(conn, key)
        invalid = [
            code for code in copies
            if not _copy_has_grouped_point(conn, code, referenced_surveys)
        ]

        if not invalid:
            kept.append({"issue_id": key, "copies": copies})
            continue

        result = _void_ticket(conn, ticket, invalid)
        if result is None:
            skipped.append({"issue_id": key, "state": "issued"})
            continue
        voided.append(result)
        stock_returns.append({
            "issue_id": result["issue_id"],
            "desk_id": result["desk_id"],
            "edition_id": result["edition_id"],
            "copies": result["returned_copies"],
            "stock_on_hand_after": result["stock_on_hand_after"],
        })

    return {
        "revision_id": revision_id,
        "survey_id": survey_id,
        "state": "active",
        "voided": voided,
        "voided_tickets": voided,
        "kept": kept,
        "skipped": skipped,
        "stock_returns": stock_returns,
        "counts": {
            "voided": len(voided),
            "kept": len(kept),
            "skipped": len(skipped),
        },
    }


def activate(conn, revision_id):
    revision = conn.execute(
        "SELECT * FROM grouping_revisions WHERE id=%s FOR UPDATE", (revision_id,),
    ).fetchone()
    if revision is None:
        raise DomainError(404, "Grouping revision not found")

    if revision["state"] == "active":
        # Repeated activation (retry) must not re-run the sweep or return stock.
        summary = revision["activation_summary"]
        if summary is None:
            return {
                "revision_id": revision_id,
                "survey_id": revision["survey_id"],
                "state": "active",
                "idempotent": True,
                "voided": [],
                "voided_tickets": [],
                "kept": [],
                "skipped": [],
                "stock_returns": [],
                "counts": {"voided": 0, "kept": 0, "skipped": 0},
            }
        return {**summary, "idempotent": True}
    if revision["state"] == "superseded":
        raise DomainError(409, "That grouping revision has been superseded and cannot be activated")

    survey_id = revision["survey_id"]
    conn.execute(
        "UPDATE grouping_revisions SET state='superseded' "
        "WHERE survey_id=%s AND state='active'",
        (survey_id,),
    )
    conn.execute(
        "UPDATE grouping_revisions SET state='active', activated_at=now() WHERE id=%s",
        (revision_id,),
    )
    conn.execute(
        "UPDATE fold_surveys SET active_revision_id=%s WHERE id=%s",
        (revision_id, survey_id),
    )

    summary = sweep_tickets(conn, survey_id, revision_id)
    conn.execute(
        "UPDATE grouping_revisions SET activation_summary=%s WHERE id=%s",
        (Jsonb(summary), revision_id),
    )
    return summary


def latest_staged_or_active(conn, survey_id):
    return conn.execute(
        "SELECT id FROM grouping_revisions WHERE survey_id=%s ORDER BY revision_no DESC LIMIT 1",
        (survey_id,),
    ).fetchone()
