from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Sensitivity


class ClassificationCategory(StrEnum):
    DIRECT_IDENTIFIER = "direct_identifier"
    CONTACT_DATA = "contact_data"
    ADDRESS_LOCATION_DATA = "address_location_data"
    DATE_RELATED_PERSONAL_DATA = "date_related_personal_data"
    FREE_TEXT_RISK = "free_text_risk"
    IMAGE_OR_PHOTO_DATA = "image_or_photo_data"
    EMPLOYEE_IDENTIFIER = "employee_identifier"
    BUSINESS_IDENTIFIER = "business_identifier"
    QUASI_IDENTIFIER = "quasi_identifier"
    NON_PERSONAL = "non_personal"
    UNKNOWN = "unknown"


class ClassificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: str
    column: str
    category: ClassificationCategory
    personal_data: bool
    sensitivity: Sensitivity
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: dict[str, Any] = Field(default_factory=dict)
    reason: str
    requires_human_review: bool = False

    @property
    def identifier(self) -> str:
        return f"{self.table}.{self.column}"

