from pydantic import BaseModel, Field

class CheckoutItem(BaseModel):
    product_id: int = Field(gt=0)
    weight_grams: int = Field(gt=0)
    quantity: int = Field(gt=0, le=99)

class CheckoutRequest(BaseModel):
    address_id: int = Field(gt=0)
    items: list[CheckoutItem] = Field(min_length=1, max_length=30)
    whatsapp_updates: bool = False
