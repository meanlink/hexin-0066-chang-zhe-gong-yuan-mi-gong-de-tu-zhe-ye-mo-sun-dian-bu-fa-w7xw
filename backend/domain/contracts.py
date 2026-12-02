from pydantic import BaseModel, ConfigDict, Field


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Point(Body):
    copy_code: str = Field(pattern=r"^[A-Z0-9-]{3,24}$")
    along_mm: float = Field(ge=0, le=1000)
    offset_mm: float = Field(ge=-10, le=10)
    stretch_pct: float = Field(ge=0, le=40)


class SurveyInput(Body):
    edition_id: int = Field(ge=1)
    folio_log: str = Field(pattern=r"^[A-Z0-9-]{3,32}$")
    fold_no: int = Field(ge=1, le=8)
    points: list[Point] = Field(min_length=4, max_length=300)


class IssueInput(Body):
    edition_id: int = Field(ge=1)
    group_ids: list[int] = Field(min_length=1, max_length=30)


class DispatchInput(Body):
    edition_code: str = Field(pattern=r"^[A-Z0-9-]{3,24}$")
    actual_pages: int = Field(ge=1, le=1000)
