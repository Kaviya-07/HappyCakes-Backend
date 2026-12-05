from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.api.deps import get_current_user
from app.db.database import get_db
from app.models.address import Address
from app.models.user import User
from app.schemas.address import AddressCreate, AddressResponse
from app.schemas.auth import UserResponse
from pydantic import BaseModel, Field

router = APIRouter(prefix="/users", tags=["Customer Profile"])

class ProfileUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=10, max_length=15)

@router.get("/me", response_model=UserResponse)
def get_my_profile(current_user: User = Depends(get_current_user)):
    return current_user

@router.put("/me", response_model=UserResponse)
def update_my_profile(data: ProfileUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    user.name = data.name.strip()
    user.phone = data.phone.strip()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That phone number is already in use")
    db.refresh(user)
    return user

@router.get("/me/addresses", response_model=list[AddressResponse])
def list_addresses(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(Address).filter(Address.user_id == user.id).order_by(Address.is_default.desc(), Address.id.desc()).all()

@router.post("/me/addresses", response_model=AddressResponse)
def create_address(data: AddressCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    values = data.model_dump()
    has_addresses = db.query(Address.id).filter(Address.user_id == user.id).first() is not None
    if values["is_default"] or not has_addresses:
        db.query(Address).filter(Address.user_id == user.id).update({"is_default": False})
        values["is_default"] = True
    address = Address(user_id=user.id, **values)
    db.add(address)
    db.commit()
    db.refresh(address)
    return address

@router.put("/me/addresses/{address_id}", response_model=AddressResponse)
def update_address(address_id: int, data: AddressCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    address = db.query(Address).filter(Address.id == address_id, Address.user_id == user.id).first()
    if not address:
        raise HTTPException(404, "Address not found")
    values = data.model_dump()
    was_default = address.is_default
    if values["is_default"]:
        db.query(Address).filter(Address.user_id == user.id, Address.id != address_id).update({"is_default": False})
    for key, value in values.items():
        setattr(address, key, value)
    if was_default and not values["is_default"]:
        next_address = db.query(Address).filter(Address.user_id == user.id, Address.id != address_id).first()
        if next_address:
            next_address.is_default = True
        else:
            address.is_default = True
    db.commit()
    db.refresh(address)
    return address

@router.delete("/me/addresses/{address_id}")
def delete_address(address_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    address = db.query(Address).filter(Address.id == address_id, Address.user_id == user.id).first()
    if not address:
        raise HTTPException(404, "Address not found")
    was_default = address.is_default
    db.delete(address)
    db.flush()
    if was_default:
        next_address = db.query(Address).filter(Address.user_id == user.id).first()
        if next_address:
            next_address.is_default = True
    db.commit()
    return {"message": "Address removed"}
