from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ColumnProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: str
    column: str
    data_type: str
    is_nullable: bool
    is_primary_key: bool = False
    is_foreign_key: bool = False
    referenced_table: str | None = None
    referenced_column: str | None = None
    row_count: int = Field(ge=0)
    sample_values: list[Any] = Field(default_factory=list)
    deterministic_signals: list[str] = Field(default_factory=list)

    @property
    def identifier(self) -> str:
        return f"{self.table}.{self.column}"

