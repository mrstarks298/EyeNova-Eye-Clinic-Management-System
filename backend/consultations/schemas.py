"""The fields of the prescription sheet. The names match the database columns."""

from pydantic import BaseModel, ConfigDict, Field


# Everything the doctor writes for one visit.
class Notes(BaseModel):
    model_config = ConfigDict(extra='forbid')
    referred_by: str = Field(default='', max_length=1000)
    chief_complaints: str = Field(default='', max_length=2000)
    systemic_history: str = Field(default='', max_length=1000)
    ocular_history: str = Field(default='', max_length=1000)
    pva_od: str = Field(default='', max_length=1000)
    bcva_od: str = Field(default='', max_length=1000)
    pr_od: str = Field(default='', max_length=1000)
    pva_os: str = Field(default='', max_length=1000)
    bcva_os: str = Field(default='', max_length=1000)
    pr_os: str = Field(default='', max_length=1000)
    acc_od_sph: str = Field(default='', max_length=1000)
    acc_od_cyl: str = Field(default='', max_length=1000)
    acc_od_axis: str = Field(default='', max_length=1000)
    acc_os_sph: str = Field(default='', max_length=1000)
    acc_os_cyl: str = Field(default='', max_length=1000)
    acc_os_axis: str = Field(default='', max_length=1000)
    acc_add: str = Field(default='', max_length=1000)
    anterior_od: str = Field(default='', max_length=1000)
    anterior_os: str = Field(default='', max_length=1000)
    fundus_od: str = Field(default='', max_length=1000)
    fundus_os: str = Field(default='', max_length=1000)
    impressions: str = Field(default='', max_length=2000)
    rx: str = Field(default='', max_length=4000)
    advice: str = Field(default='', max_length=4000)


# What the screen sends when the doctor saves.
class SaveNotes(BaseModel):
    model_config = ConfigDict(extra='forbid')
    version: int = Field(ge=0)
    notes: Notes
