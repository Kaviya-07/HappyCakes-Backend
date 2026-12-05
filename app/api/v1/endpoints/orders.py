import json
from collections import defaultdict
from decimal import Decimal
from datetime import date, timedelta
from uuid import uuid4
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session
from app.api.deps import get_current_admin, get_current_user
from app.db.database import get_db
from app.models.address import Address
from app.models.order_line import OrderLine
from app.models.product import Product
from app.models.stock_movement import StockMovement
from app.models.user import User
from app.schemas.order import CheckoutRequest
from app.services.whatsapp_notifications import notify_order_placed

router = APIRouter(prefix="/orders", tags=["Orders"])
ORDER_STATUSES = ("Placed", "Confirmed", "Preparing", "Out for delivery", "Delivered", "Cancelled")

def _serialize(lines):
    first = lines[0]
    items = []
    total = Decimal("0")
    for line in lines:
        unit = Decimal(line.unit_price)
        line_total = unit * line.quantity
        total += line_total
        items.append({
            "product_id": line.product_id,
            "product_name": line.product_name or (line.product.name if line.product else "Bakery item"),
            "weight_grams": line.weight_grams,
            "quantity": line.quantity,
            "unit_price": unit,
            "line_total": line_total,
        })
    try:
        address = json.loads(first.delivery_address_snapshot) if first.delivery_address_snapshot else None
    except (TypeError, ValueError):
        address = None
    if address is None and first.address:
        address = {
            "recipient_name": first.address.recipient_name,
            "phone": first.address.phone,
            "address_line1": first.address.address_line1,
            "address_line2": first.address.address_line2,
            "landmark": first.address.landmark,
            "city": first.address.city,
            "state": first.address.state,
            "postal_code": first.address.postal_code,
            "latitude": first.address.latitude,
            "longitude": first.address.longitude,
            "label": first.address.label,
        }
    return {
        "order_reference": first.order_reference,
        "status": first.status,
        "created_at": first.created_at,
        "total": total,
        "delivery_address": address,
        "customer_name": first.user.name if first.user else "Customer",
        "customer_phone": first.user.phone if first.user else "",
        "items": items,
    }

@router.get("/me")
def my_orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    lines = db.query(OrderLine).filter(OrderLine.user_id == user.id).order_by(OrderLine.created_at.desc()).all()
    grouped = defaultdict(list)
    for line in lines:
        grouped[line.order_reference].append(line)
    return [_serialize(group) for group in grouped.values()]

@router.get("/admin/dashboard")
def admin_dashboard(db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    lines = db.query(OrderLine).order_by(OrderLine.created_at.desc()).all()
    grouped = defaultdict(list)
    for line in lines:
        grouped[line.order_reference].append(line)
    orders = [_serialize(group) for group in grouped.values()]
    active_orders = [order for order in orders if order["status"] != "Cancelled"]
    today = date.today()
    month_orders = [
        order for order in active_orders
        if order["created_at"].year == today.year and order["created_at"].month == today.month
    ]
    today_orders = [order for order in active_orders if order["created_at"].date() == today]
    status_counts = {status: 0 for status in ORDER_STATUSES}
    for order in orders:
        status_counts[order["status"]] = status_counts.get(order["status"], 0) + 1

    daily_sales = []
    for days_ago in range(6, -1, -1):
        day = today - timedelta(days=days_ago)
        matching = [order for order in active_orders if order["created_at"].date() == day]
        daily_sales.append({
            "date": day.isoformat(),
            "orders": len(matching),
            "revenue": sum((order["total"] for order in matching), Decimal("0.00")),
        })

    product_sales = defaultdict(lambda: {"quantity": 0, "revenue": Decimal("0.00")})
    for order in active_orders:
        for item in order["items"]:
            row = product_sales[item["product_name"]]
            row["quantity"] += item["quantity"]
            row["revenue"] += item["line_total"]
    top_products = [
        {"name": name, **values}
        for name, values in sorted(product_sales.items(), key=lambda entry: entry[1]["quantity"], reverse=True)[:5]
    ]
    low_stock = db.query(Product).filter(
        Product.is_available.is_(True),
        Product.stock_grams <= Product.low_stock_threshold_grams,
    ).count()
    return {
        "total_orders": len(orders),
        "orders_today": len(today_orders),
        "orders_this_month": len(month_orders),
        "pending_orders": status_counts.get("Placed", 0),
        "preparing_orders": status_counts.get("Preparing", 0) + status_counts.get("Confirmed", 0),
        "dispatched_orders": status_counts.get("Out for delivery", 0),
        "delivered_orders": status_counts.get("Delivered", 0),
        "cancelled_orders": status_counts.get("Cancelled", 0),
        "total_revenue": sum((order["total"] for order in active_orders), Decimal("0.00")),
        "revenue_today": sum((order["total"] for order in today_orders), Decimal("0.00")),
        "revenue_this_month": sum((order["total"] for order in month_orders), Decimal("0.00")),
        "low_stock_count": low_stock,
        "product_count": db.query(Product).filter(Product.is_available.is_(True)).count(),
        "status_counts": status_counts,
        "daily_sales": daily_sales,
        "top_products": top_products,
        "recent_orders": orders[:10],
    }

@router.get("/admin/all")
def admin_orders(db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    lines = db.query(OrderLine).order_by(OrderLine.created_at.desc()).all()
    grouped = defaultdict(list)
    for line in lines:
        grouped[line.order_reference].append(line)
    return [_serialize(group) for group in grouped.values()]

@router.post("/checkout")
def checkout(
    data: CheckoutRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    address = db.query(Address).filter(Address.id == data.address_id, Address.user_id == user.id).first()
    if not address:
        raise HTTPException(404, "Choose one of your saved delivery addresses")

    requested_ids = sorted({item.product_id for item in data.items})
    products = {
        p.id: p for p in db.query(Product).filter(Product.id.in_(requested_ids)).order_by(Product.id).with_for_update().all()
    }
    quantities = defaultdict(int)
    for item in data.items:
        quantities[item.product_id] += item.weight_grams * item.quantity
    for product_id, grams in quantities.items():
        product = products.get(product_id)
        if not product or not product.is_available:
            raise HTTPException(409, "A product in your cart is no longer available")
        if product.stock_grams < grams:
            raise HTTPException(409, f"Not enough stock for {product.name}")
    for item in data.items:
        product = products[item.product_id]
        try:
            allowed = json.loads(product.selling_weights_grams or "[100]")
        except (TypeError, ValueError):
            allowed = [100]
        if item.weight_grams not in allowed:
            raise HTTPException(422, f"{item.weight_grams} g is not a configured size for {product.name}")

    reference = str(uuid4())
    address_snapshot = json.dumps({
        "label": address.label,
        "recipient_name": address.recipient_name,
        "phone": address.phone,
        "address_line1": address.address_line1,
        "address_line2": address.address_line2,
        "landmark": address.landmark,
        "city": address.city,
        "state": address.state,
        "postal_code": address.postal_code,
        "latitude": address.latitude,
        "longitude": address.longitude,
    })
    old_stocks = {}
    for product_id, grams in quantities.items():
        product = products[product_id]
        old = product.stock_grams
        old_stocks[product_id] = old
        product.stock_grams = old - grams
        product.stock_quantity = product.stock_grams
        db.add(StockMovement(
            product_id=product_id,
            movement_type="Order Deduction",
            quantity_grams=grams,
            previous_stock_grams=old,
            updated_stock_grams=product.stock_grams,
            reason=f"Order {reference}",
            performed_by_user_id=user.id,
        ))
    notification_items = []
    order_total = Decimal("0")
    for item in data.items:
        product = products[item.product_id]
        price = (
            Decimal(item.weight_grams)
            / Decimal(product.base_unit_grams)
            * Decimal(product.price)
            * (Decimal(100 - product.discount_percent) / Decimal(100))
        ).quantize(Decimal("0.01"))
        order_total += price * item.quantity
        notification_items.append({
            "product_name": product.name,
            "weight_grams": item.weight_grams,
            "quantity": item.quantity,
        })
        db.add(OrderLine(
            order_reference=reference,
            product_id=product.id,
            product_name=product.name,
            user_id=user.id,
            weight_grams=item.weight_grams,
            quantity=item.quantity,
            unit_price=price,
            status="Placed",
            address_id=address.id,
            delivery_address_snapshot=address_snapshot,
        ))
    db.commit()
    background_tasks.add_task(
        notify_order_placed,
        reference=reference,
        customer_name=user.name,
        customer_phone=user.phone,
        address={
            "recipient_name": address.recipient_name,
            "phone": address.phone,
            "address_line1": address.address_line1,
            "address_line2": address.address_line2,
            "city": address.city,
            "postal_code": address.postal_code,
        },
        items=notification_items,
        total=order_total,
        customer_opted_in=data.whatsapp_updates,
    )
    return {"order_reference": reference, "status": "Placed", "message": "Order placed successfully"}

@router.post("/{order_reference}/cancel")
def cancel_order(order_reference: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    lines = db.query(OrderLine).filter(
        OrderLine.order_reference == order_reference,
        OrderLine.user_id == user.id,
    ).with_for_update().all()
    if not lines:
        raise HTTPException(404, "Order not found")
    if any(line.status != "Placed" for line in lines):
        raise HTTPException(409, "Only newly placed orders can be cancelled")
    quantities = defaultdict(int)
    for line in lines:
        quantities[line.product_id] += line.weight_grams * line.quantity
        line.status = "Cancelled"
    for product_id, grams in quantities.items():
        product = db.query(Product).filter(Product.id == product_id).with_for_update().first()
        if product:
            old = product.stock_grams
            product.stock_grams += grams
            product.stock_quantity = product.stock_grams
            db.add(StockMovement(
                product_id=product_id,
                movement_type="Stock In",
                quantity_grams=grams,
                previous_stock_grams=old,
                updated_stock_grams=product.stock_grams,
                reason=f"Cancelled order {order_reference}",
                performed_by_user_id=user.id,
            ))
    db.commit()
    return {"message": "Order cancelled"}

@router.patch("/{order_reference}/status")
def update_order_status(order_reference: str, status: str, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    if status not in ORDER_STATUSES:
        raise HTTPException(422, f"Status must be one of: {', '.join(ORDER_STATUSES)}")
    lines = db.query(OrderLine).filter(OrderLine.order_reference == order_reference).all()
    if not lines:
        raise HTTPException(404, "Order not found")
    if status == "Cancelled" and any(line.status != "Placed" for line in lines):
        raise HTTPException(409, "Only newly placed orders can be cancelled")
    if status == "Cancelled":
        quantities = defaultdict(int)
        for line in lines:
            quantities[line.product_id] += line.weight_grams * line.quantity
        for product_id, grams in quantities.items():
            product = db.query(Product).filter(Product.id == product_id).with_for_update().first()
            if product:
                old = product.stock_grams
                product.stock_grams += grams
                product.stock_quantity = product.stock_grams
                db.add(StockMovement(
                    product_id=product_id,
                    movement_type="Stock In",
                    quantity_grams=grams,
                    previous_stock_grams=old,
                    updated_stock_grams=product.stock_grams,
                    reason=f"Cancelled order {order_reference}",
                    performed_by_user_id=admin.id,
                ))
    for line in lines:
        line.status = status
    db.commit()
    return {"order_reference": order_reference, "status": status}
