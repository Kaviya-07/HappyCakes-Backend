from pydantic import BaseModel, ConfigDict, Field
from typing import Optional

class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = None
    @classmethod
    def normalize(cls, values):
        if isinstance(values, dict) and isinstance(values.get('name'), str): values['name'] = values['name'].strip()
        return values
    from pydantic import model_validator
    _normalize = model_validator(mode='before')(normalize)

class CategoryUpdate(CategoryCreate):
    is_active: bool = True

class CategoryResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    is_active: bool
    model_config = ConfigDict(from_attributes=True)
