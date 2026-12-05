from app.db.database import Base, engine

# Import all models so SQLAlchemy registers them
from app.models import User, Category, Product

Base.metadata.create_all(bind=engine)

print("Happy Cakes tables created successfully!")