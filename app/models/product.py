from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Numeric,
    Boolean,
    ForeignKey
)
from sqlalchemy.orm import relationship

from app.db.database import Base


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)

    price = Column(Numeric(10, 2), nullable=False)
    discount_percent = Column(Integer, nullable=False, default=0)
    stock_quantity = Column(Integer, default=0)
    base_unit_grams = Column(Integer, nullable=False, default=100)
    stock_grams = Column(Integer, nullable=False, default=0)
    low_stock_threshold_grams = Column(Integer, nullable=False, default=0)
    selling_weights_grams = Column(Text, nullable=False, default='[100]')

    image_url = Column(String(500), nullable=True)
    is_available = Column(Boolean, default=True)

    category_id = Column(
        Integer,
        ForeignKey("categories.id"),
        nullable=False
    )

    category = relationship("Category")
