from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from app.db.database import get_db
from app.models.category import Category
from app.models.product import Product
from app.schemas.category import CategoryCreate, CategoryUpdate, CategoryResponse
from app.api.deps import get_current_admin
router=APIRouter(prefix='/categories',tags=['Categories'])
def duplicate(db,name,exclude=None):
    q=db.query(Category).filter(func.lower(func.trim(Category.name))==name.strip().lower())
    if exclude is not None:q=q.filter(Category.id!=exclude)
    return q.first()
@router.post('/',response_model=CategoryResponse)
def create_category(data:CategoryCreate,db:Session=Depends(get_db),admin=Depends(get_current_admin)):
    name=data.name.strip()
    if not name:raise HTTPException(422,'Category name is required')
    if duplicate(db,name):raise HTTPException(409,'A category with this name already exists')
    category=Category(name=name,name_key=name.lower(),description=data.description.strip() if data.description else None)
    db.add(category)
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409,'A category with this name already exists')
    db.refresh(category);return category
@router.get('/',response_model=list[CategoryResponse])
def get_categories(db:Session=Depends(get_db)):
    q=db.query(Category)
    q=q.filter(Category.is_active.is_(True))
    return q.order_by(Category.name).all()
@router.get('/admin/all',response_model=list[CategoryResponse])
def get_all_categories(db:Session=Depends(get_db),admin=Depends(get_current_admin)):
    return db.query(Category).order_by(Category.name).all()
@router.put('/{category_id}',response_model=CategoryResponse)
def update_category(category_id:int,data:CategoryUpdate,db:Session=Depends(get_db),admin=Depends(get_current_admin)):
    c=db.query(Category).filter(Category.id==category_id).first()
    if not c:raise HTTPException(404,'Category not found')
    name=data.name.strip()
    if not name:raise HTTPException(422,'Category name is required')
    if duplicate(db,name,category_id):raise HTTPException(409,'A category with this name already exists')
    c.name=name;c.name_key=name.lower();c.description=data.description.strip() if data.description else None;c.is_active=data.is_active
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409,'A category with this name already exists')
    db.refresh(c);return c
@router.delete('/{category_id}')
def delete_category(category_id:int,deactivate:bool=False,db:Session=Depends(get_db),admin=Depends(get_current_admin)):
    c=db.query(Category).filter(Category.id==category_id).first()
    if not c:raise HTTPException(404,'Category not found')
    has_products=db.query(Product.id).filter(Product.category_id==category_id).first() is not None
    if has_products or deactivate:
        c.is_active=False;db.commit();return {'message':'Category deactivated because it is linked to products' if has_products else 'Category deactivated'}
    db.delete(c);db.commit();return {'message':'Category deleted'}
