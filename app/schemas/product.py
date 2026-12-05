from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Optional
from decimal import Decimal

class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: Optional[str] = None
    price: Decimal = Field(gt=0)
    discount_percent: int = Field(default=0, ge=0, le=90)
    stock_quantity: int = Field(default=0, ge=0)
    image_url: Optional[str] = None
    category_id: int
    base_unit_grams: int = Field(default=100, gt=0)
    stock_grams: Optional[int] = Field(default=None, ge=0)
    low_stock_threshold_grams: int = Field(default=0, ge=0)
    selling_weights_grams: list[int] = Field(default_factory=lambda: [100])
    is_available: bool = True

    @field_validator('selling_weights_grams')
    @classmethod
    def valid_weights(cls, values):
        if not values or any(v <= 0 for v in values):
            raise ValueError('Selling weights must be greater than zero')
        return sorted(set(values))

class ProductUpdate(ProductCreate):
    pass

class ProductRatingCreate(BaseModel):
    rating: int = Field(ge=1, le=5)

class ProductResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    price: Decimal
    discount_percent: int = 0
    stock_quantity: int
    image_url: Optional[str]
    is_available: bool
    category_id: int
    base_unit_grams: int = 100
    stock_grams: int = 0
    low_stock_threshold_grams: int = 0
    selling_weights_grams: list[int] = Field(default_factory=lambda: [100])
    rating_average: float = 0
    rating_count: int = 0
    model_config = ConfigDict(from_attributes=True)
