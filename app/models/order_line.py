from sqlalchemy import Column, Integer, String, Numeric, DateTime, ForeignKey, Text
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.db.database import Base

class OrderLine(Base):
    __tablename__ = "order_lines"
    id = Column(Integer, primary_key=True, index=True)
    order_reference = Column(String(36), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    weight_grams = Column(Integer, nullable=False)
    unit_price = Column(Numeric(10, 2), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    product_name = Column(String(150), nullable=True)
    status = Column(String(40), nullable=False, default="Placed")
    address_id = Column(Integer, ForeignKey("customer_addresses.id", ondelete="SET NULL"), nullable=True)
    delivery_address_snapshot = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    product = relationship("Product")
    address = relationship("Address")
    user = relationship("User")
