from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import issue_store, supplement
from domain.contracts import DispatchInput, IssueInput

router=APIRouter(tags=["Edition-specific replacement pages"])


@router.post("/desks/{desk_id}/replacement-tickets",status_code=201)
def hold(desk_id:int,body:IssueInput,user=Depends(allow("operator"))):
    with transaction() as conn:
        return supplement.hold(conn,desk_id,body,user["id"])


@router.get("/replacement-tickets/{key}")
def ticket(key:int,_user=Depends(allow())):
    with transaction() as conn:
        return issue_store.detail(conn,key)


@router.post("/replacement-tickets/{key}/dispatch")
def send(key:int,body:DispatchInput,user=Depends(allow("admin"))):
    with transaction() as conn:
        return supplement.dispatch(conn,key,body,user["id"])
