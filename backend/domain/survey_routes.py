from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import fold_store, maps, surveys
from domain.contracts import SurveyInput

router=APIRouter(tags=["Information desks and crease surveys"])


@router.get("/desks")
def desks(_user=Depends(allow())):
    with transaction() as conn:
        return maps.desk_list(conn)


@router.post("/desks/{desk_id}/surveys",status_code=202)
def survey(desk_id:int,body:SurveyInput,_user=Depends(allow("operator"))):
    with transaction() as conn:
        return surveys.record(conn,desk_id,body)


@router.get("/fold-surveys/{key}")
def readings(key:int,_user=Depends(allow())):
    with transaction() as conn:
        return fold_store.detail(conn,key)
