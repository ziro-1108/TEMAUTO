from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Ellipse(StrictModel):
    id: str = Field(pattern=r'^[A-Za-z][A-Za-z0-9_-]{0,31}$')
    type: Literal['ellipse']
    kind: Literal['hole']
    cx: FiniteFloat
    cy: FiniteFloat
    rx: Annotated[FiniteFloat, Field(gt=0)]
    ry: Annotated[FiniteFloat, Field(gt=0)]


class Polygon(StrictModel):
    id: str = Field(pattern=r'^[A-Za-z][A-Za-z0-9_-]{0,31}$')
    type: Literal['polygon']
    kind: Literal['hole']
    points: list[tuple[FiniteFloat, FiniteFloat]] = Field(min_length=3, max_length=3000)


class Polyline(StrictModel):
    id: str = Field(pattern=r'^[A-Za-z][A-Za-z0-9_-]{0,31}$')
    type: Literal['polyline']
    kind: Literal['wave']
    points: list[tuple[FiniteFloat, FiniteFloat]] = Field(min_length=2, max_length=3000)


Annotation = Annotated[Ellipse | Polygon | Polyline, Field(discriminator='type')]


class Draft(StrictModel):
    image_id: str = Field(pattern=r'^[a-f0-9]{32}$')
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default='', max_length=20000)
    annotations: list[Annotation] = Field(default_factory=list, max_length=100)
    source_id: str | None = Field(default=None, max_length=32)
    target_id: str | None = Field(default=None, max_length=32)
    nm_per_pixel: Annotated[FiniteFloat, Field(gt=0)] | None = None

    @model_validator(mode='after')
    def unique_annotations(self):
        if len({a.id for a in self.annotations}) != len(self.annotations):
            raise ValueError('Annotation IDs must be unique.')
        if sum(len(a.points) for a in self.annotations if hasattr(a, 'points')) > 10000:
            raise ValueError('Too many annotation points.')
        if not self.title.strip():
            raise ValueError('Title is required.')
        return self


class DraftUpdate(Draft):
    version: int = Field(ge=1)


class Submit(StrictModel):
    version: int = Field(ge=1)
