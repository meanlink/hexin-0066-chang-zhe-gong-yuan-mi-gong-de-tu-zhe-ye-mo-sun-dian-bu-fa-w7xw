from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain import issue_store, supplement
from domain.contracts import DispatchInput, IssueInput

router=APIRouter(tags=["Edition-specific replacement pages"])


@router.post("/desks/{desk_id}/replacement-tickets",status_code=201)
def hold(desk_id:int,body:IssueInput,user=Depends(allow("operator"))):
    with transaction() as conn:
        return supplement.hold(conn,desk_id,body,user["id"])


@router.get("/replacement-tickets")
def list_tickets(
    desk_id: int | None = Query(default=None, ge=1),
    state: str | None = Query(default=None, pattern=r"^(held|issued|voided)$"),
    _user=Depends(allow()),
):
    with transaction() as conn:
        return issue_store.list_tickets(conn, desk_id, state)


@router.get("/replacement-tickets/{key}")
def ticket(key:int,_user=Depends(allow())):
    with transaction() as conn:
        return issue_store.detail(conn,key)


@router.get("/replacement-tickets/{key}/grouping")
def ticket_grouping(key:int,_user=Depends(allow())):
    with transaction() as conn:
        detail = issue_store.detail(conn,key)
        return {
            "issue_id": key,
            "state": detail["state"],
            "groups": detail["group_snapshot"],
            "copies": detail["copies"],
        }


@router.post("/replacement-tickets/{key}/dispatch")
def send(key:int,body:DispatchInput,user=Depends(allow("admin"))):
    with transaction() as conn:
        return supplement.dispatch(conn,key,body,user["id"])
