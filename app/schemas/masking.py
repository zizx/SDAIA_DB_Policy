from pydantic import BaseModel, ConfigDict

from app.schemas.policy import MaskingAction


class MaskingPlanItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: str
    column: str
    action: MaskingAction
    method: str
    reason: str
    example_before: str | None = None
    example_after: str | None = None
    modifies_original_database: bool = False

