"""Records passed between the steps of the pipeline."""

from datetime import time
from typing import Literal

from pydantic import BaseModel, Field

Slot = Literal["morning", "afternoon", "night"]
Food = Literal["before", "after", "with", "any"]


class FieldConfidence(BaseModel):
    """How sure the reader is about each field, from 0 to 1."""

    name: float = Field(ge=0, le=1)
    dose: float = Field(ge=0, le=1)
    timing: float = Field(ge=0, le=1)
    duration: float = Field(ge=0, le=1)


class MedicineRecord(BaseModel):
    """One line of a prescription, as the doctor wrote it."""

    name_as_written: str = Field(description="Medicine name exactly as written, with strength")
    dose: str | None = Field(None, description="Amount per dose, e.g. '1 tablet', '5 ml'")
    morning: int = Field(0, ge=0, description="Doses in the morning, from patterns like 1-0-1")
    afternoon: int = Field(0, ge=0, description="Doses in the afternoon")
    night: int = Field(0, ge=0, description="Doses at night")
    as_needed: bool = Field(False, description="True for SOS or 'when required'")
    food: Food | None = Field(None, description="Before, after or with food, if written")
    duration_days: int | None = Field(None, ge=1, description="Number of days, if written")
    notes: str | None = Field(None, description="Any other instruction written for this line")
    confidence: FieldConfidence

    def uncertain_fields(self, threshold: float) -> list[str]:
        return [k for k, v in self.confidence.model_dump().items() if v < threshold]


class Prescription(BaseModel):
    """Everything read from one prescription image. Patient details are not kept."""

    is_prescription: bool = Field(description="False if the image is not a prescription")
    medicines: list[MedicineRecord] = Field(default_factory=list)


class Salt(BaseModel):
    name: str
    strength: str | None = None


class Product(BaseModel):
    """A branded or generic medicine from the database."""

    id: str
    name: str
    manufacturer: str | None = None
    price: float | None = None
    pack: str | None = None
    units: int | None = None
    form: str | None = None
    salts: list[Salt]
    composition_complete: bool = True
    discontinued: bool = False

    @property
    def price_per_unit(self) -> float | None:
        if self.price is None or not self.units:
            return None
        return self.price / self.units


class Match(BaseModel):
    record: MedicineRecord
    candidates: list[Product]
    chosen: Product | None = None
    score: float = 0.0
    confirmed_by_user: bool = False


class Source(BaseModel):
    """A document retrieved during a run. Claims may only cite these."""

    id: str
    kind: Literal["medicine-entry", "fda-label", "jan-aushadhi", "product", "prescription"]
    title: str
    text: str
    url: str | None = None


class Claim(BaseModel):
    text: str
    source_id: str


class ScheduleItem(BaseModel):
    """One dose time of one medicine, repeated daily for `days` days (or ongoing)."""

    medicine: str
    slot: Slot
    at: time
    amount: str | None = None
    food: Food | None = None
    days: int | None = None


class Alternative(BaseModel):
    product: Product
    saving_per_unit: float | None = None
    saving_for_course: float | None = None


class JanAushadhiItem(BaseModel):
    drug_code: str
    name: str
    unit_size: str | None = None


class Line(BaseModel):
    """One prescription line as it moves through the pipeline."""

    record: MedicineRecord
    candidates: list[Product] = Field(default_factory=list)
    chosen: Product | None = None
    match_confidence: float = 0.0
    check: list[str] = Field(default_factory=list, description="Fields to show for checking")

    @property
    def label(self) -> str:
        return self.chosen.name if self.chosen else self.record.name_as_written


class Warning(BaseModel):
    kind: Literal["duplicate", "interaction", "incomplete"]
    text: str
    source_ids: list[str]


class Explanation(BaseModel):
    """Short statements about one medicine, each citing a source it came from."""

    claims: list[Claim] = Field(
        description="3 to 6 short sentences, each with the id of the source it comes from"
    )
