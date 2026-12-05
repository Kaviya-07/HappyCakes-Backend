from sqlalchemy import Column, Integer, String, Boolean

from app.db.database import Base


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    name_key = Column(String(100), unique=True, nullable=True)
    description = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True)
