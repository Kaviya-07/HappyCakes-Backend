from pathlib import Path
from uuid import uuid4
import json
from decimal import Decimal
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from app.db.database import get_db
from app.models.product import Product
from app.models.category import Category
from app.models.stock_movement import StockMovement
from app.models.order_line import OrderLine
from app.models.product_rating import ProductRating
from app.schemas.product import ProductCreate, ProductUpdate, ProductResponse, ProductRatingCreate
from app.api.deps import get_current_admin, get_current_user

router = APIRouter(prefix="/products", tags=["Products"])
MAX_PRODUCT_IMAGE_BYTES = 5 * 1024 * 1024
PRODUCT_IMAGE_DIR = Path(__file__).resolve().parents[3] / "uploads" / "products"

def response(product, rating_average=0, rating_count=0):
    data = {c.name: getattr(product, c.name) for c in Product.__table__.columns}
    try: data['selling_weights_grams'] = json.loads(product.selling_weights_grams or '[100]')
    except (TypeError, ValueError): data['selling_weights_grams'] = [100]
    data['stock_quantity'] = product.stock_grams
    data['rating_average'] = float(rating_average or 0)
    data['rating_count'] = int(rating_count or 0)
    return data

def rating_summaries(db, products):
    ids = [product.id for product in products]
    if not ids:
        return {}
    rows = db.query(
        ProductRating.product_id,
        func.avg(ProductRating.rating),
        func.count(ProductRating.id),
    ).filter(ProductRating.product_id.in_(ids)).group_by(ProductRating.product_id).all()
    return {product_id: (average, count) for product_id, average, count in rows}

def apply_data(product, data):
    values = data.model_dump()
    product.name = values['name'].strip()
    product.description = values['description']
    product.price = values['price']
    product.discount_percent = values['discount_percent']
    product.category_id = values['category_id']
    product.base_unit_grams = values['base_unit_grams']
    product.stock_grams = values['stock_grams'] if values['stock_grams'] is not None else values['stock_quantity']
    product.stock_quantity = product.stock_grams
    product.low_stock_threshold_grams = values['low_stock_threshold_grams']
    product.selling_weights_grams = json.dumps(values['selling_weights_grams'])
    product.image_url = values['image_url']
    product.is_available = values['is_available']

@router.post('/upload-image')
async def upload_product_image(request: Request, file: UploadFile = File(...), current_admin=Depends(get_current_admin)):
    content = await file.read(MAX_PRODUCT_IMAGE_BYTES + 1)
    if len(content) > MAX_PRODUCT_IMAGE_BYTES: raise HTTPException(413, 'Image must be 5 MB or smaller')
    kinds = {'image/jpeg': ('.jpg', content.startswith(b'\xff\xd8\xff')), 'image/png': ('.png', content.startswith(b'\x89PNG\r\n\x1a\n')), 'image/webp': ('.webp', len(content)>=12 and content[:4]==b'RIFF' and content[8:12]==b'WEBP')}
    kind = kinds.get(file.content_type or '')
    if not kind or not kind[1]: raise HTTPException(400, 'Choose a valid JPEG, PNG, or WebP image')
    PRODUCT_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    filename = f'{uuid4().hex}{kind[0]}'
    (PRODUCT_IMAGE_DIR / filename).write_bytes(content)
    return {'image_url': f"{str(request.base_url).rstrip('/')}/uploads/products/{filename}"}

@router.post('/', response_model=ProductResponse)
def create_product(data: ProductCreate, db: Session=Depends(get_db), admin=Depends(get_current_admin)):
    category = db.query(Category).filter(Category.id==data.category_id, Category.is_active.is_(True)).first()
    if not category: raise HTTPException(404, 'Active category not found')
    product=Product(name='', price=data.price, stock_quantity=0, stock_grams=0, category_id=data.category_id)
    apply_data(product, data)
    db.add(product); db.flush()
    if product.stock_grams:
        db.add(StockMovement(product_id=product.id,movement_type='Stock In',quantity_grams=product.stock_grams,previous_stock_grams=0,updated_stock_grams=product.stock_grams,reason='Opening stock',performed_by_user_id=admin.id))
    db.commit(); db.refresh(product)
    return response(product)

@router.get('/', response_model=list[ProductResponse])
def get_products(search: str|None=None, category_id: int|None=None, db: Session=Depends(get_db)):
    query=db.query(Product)
    query=query.filter(Product.is_available.is_(True))
    if search: query=query.filter(or_(Product.name.ilike(f'%{search.strip()}%'), Product.description.ilike(f'%{search.strip()}%')))
    if category_id: query=query.filter(Product.category_id==category_id)
    products = query.order_by(Product.name).all()
    summaries = rating_summaries(db, products)
    return [response(p, *summaries.get(p.id, (0, 0))) for p in products]

@router.get('/admin/all', response_model=list[ProductResponse])
def get_all_products(db: Session=Depends(get_db), admin=Depends(get_current_admin)):
    products = db.query(Product).order_by(Product.name).all()
    summaries = rating_summaries(db, products)
    return [response(p, *summaries.get(p.id, (0, 0))) for p in products]

@router.get('/{product_id}/my-rating')
def my_product_rating(product_id: int, db: Session=Depends(get_db), user=Depends(get_current_user)):
    rating = db.query(ProductRating).filter_by(product_id=product_id, user_id=user.id).first()
    return {'rating': rating.rating if rating else 0}

@router.post('/{product_id}/ratings')
def rate_product(product_id: int, data: ProductRatingCreate, db: Session=Depends(get_db), user=Depends(get_current_user)):
    product = db.query(Product).filter(Product.id == product_id, Product.is_available.is_(True)).first()
    if not product:
        raise HTTPException(404, 'Product not found')
    rating = db.query(ProductRating).filter_by(product_id=product_id, user_id=user.id).first()
    if rating:
        rating.rating = data.rating
    else:
        db.add(ProductRating(product_id=product_id, user_id=user.id, rating=data.rating))
    db.commit()
    summary = db.query(func.avg(ProductRating.rating), func.count(ProductRating.id)).filter(ProductRating.product_id == product_id).one()
    return {'rating_average': float(summary[0] or 0), 'rating_count': int(summary[1] or 0), 'my_rating': data.rating}

@router.get('/{product_id}', response_model=ProductResponse)
def get_product(product_id: int, db: Session=Depends(get_db)):
    p=db.query(Product).filter(Product.id==product_id, Product.is_available.is_(True)).first()
    if not p: raise HTTPException(404,'Product not found')
    return response(p, *rating_summaries(db, [p]).get(p.id, (0, 0)))

@router.put('/{product_id}', response_model=ProductResponse)
def update_product(product_id:int, data:ProductUpdate, db:Session=Depends(get_db), admin=Depends(get_current_admin)):
    p=db.query(Product).filter(Product.id==product_id).first()
    if not p: raise HTTPException(404,'Product not found')
    if not db.query(Category).filter(Category.id==data.category_id,Category.is_active.is_(True)).first(): raise HTTPException(404,'Active category not found')
    old=p.stock_grams; apply_data(p,data)
    if old != p.stock_grams: db.add(StockMovement(product_id=p.id,movement_type='Adjustment',quantity_grams=abs(p.stock_grams-old),previous_stock_grams=old,updated_stock_grams=p.stock_grams,reason='Product edit stock adjustment',performed_by_user_id=admin.id))
    db.commit();db.refresh(p);return response(p)

@router.delete('/{product_id}')
def delete_product(product_id:int, db:Session=Depends(get_db), admin=Depends(get_current_admin)):
    p=db.query(Product).filter(Product.id==product_id).first()
    if not p: raise HTTPException(404,'Product not found')
    # Keep product records inactive to preserve links and historical prices.
    p.is_available=False;db.commit();return {'message':'Product deactivated'}

@router.post('/{product_id}/stock')
def adjust_stock(product_id:int, movement_type:str, quantity_grams:int, reason:str|None=None, db:Session=Depends(get_db), admin=Depends(get_current_admin)):
    if movement_type not in ('Stock In','Stock Out','Adjustment'): raise HTTPException(422,'Use Stock In, Stock Out, or Adjustment')
    if quantity_grams < 0: raise HTTPException(422,'Quantity must be zero or greater')
    p=db.query(Product).filter(Product.id==product_id).with_for_update().first()
    if not p: raise HTTPException(404,'Product not found')
    prev=p.stock_grams
    updated=prev+quantity_grams if movement_type=='Stock In' else prev-quantity_grams if movement_type=='Stock Out' else quantity_grams
    if updated<0: raise HTTPException(409,'Insufficient stock')
    p.stock_grams=updated;p.stock_quantity=updated
    db.add(StockMovement(product_id=p.id,movement_type=movement_type,quantity_grams=abs(updated-prev),previous_stock_grams=prev,updated_stock_grams=updated,reason=reason,performed_by_user_id=admin.id));db.commit()
    return {'stock_grams':updated}

@router.get('/{product_id}/stock-history')
def stock_history(product_id:int, db:Session=Depends(get_db), admin=Depends(get_current_admin)):
    rows=db.query(StockMovement).filter(StockMovement.product_id==product_id).order_by(StockMovement.created_at.desc()).all()
    return [{'id':r.id,'product_id':r.product_id,'movement_type':r.movement_type,'quantity_grams':r.quantity_grams,'previous_stock_grams':r.previous_stock_grams,'updated_stock_grams':r.updated_stock_grams,'reason':r.reason,'performed_by_user_id':r.performed_by_user_id,'performed_by_name':r.performed_by.name if r.performed_by else None,'created_at':r.created_at} for r in rows]

@router.post('/{product_id}/order')
def order_weight(product_id:int, weight_grams:int, db:Session=Depends(get_db), user=Depends(get_current_user)):
    if weight_grams<=0: raise HTTPException(422,'Weight must be greater than zero')
    p=db.query(Product).filter(Product.id==product_id).with_for_update().first()
    if not p or not p.is_available: raise HTTPException(404,'Product not available')
    allowed=json.loads(p.selling_weights_grams or '[100]')
    if weight_grams not in allowed: raise HTTPException(422,'This selling weight is not configured')
    prev=p.stock_grams
    if prev < weight_grams: raise HTTPException(409,'Insufficient stock')
    price=(Decimal(weight_grams)/Decimal(p.base_unit_grams)*Decimal(p.price) * (Decimal(100 - p.discount_percent) / Decimal(100))).quantize(Decimal('0.01'))
    p.stock_grams=prev-weight_grams;p.stock_quantity=p.stock_grams
    order=OrderLine(order_reference=str(uuid4()),product_id=p.id,product_name=p.name,user_id=user.id,weight_grams=weight_grams,unit_price=price,status='Placed')
    db.add(order);db.flush()
    db.add(StockMovement(product_id=p.id,movement_type='Order Deduction',quantity_grams=weight_grams,previous_stock_grams=prev,updated_stock_grams=p.stock_grams,reason=f'Order {order.order_reference}',performed_by_user_id=user.id))
    db.commit()
    return {'order_reference':order.order_reference,'product_id':p.id,'weight_grams':weight_grams,'unit_price':price,'remaining_stock_grams':p.stock_grams}
