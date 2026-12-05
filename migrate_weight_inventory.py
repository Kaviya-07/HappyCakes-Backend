"""Additive bakery inventory, offer and rating migration; preserves records.
Run from backend in its virtualenv: python migrate_weight_inventory.py
Legacy stock counts are carried forward unchanged as grams; reconcile them in
Inventory because the old count unit did not identify a weight.
"""
from sqlalchemy import inspect, text
from app.db.database import Base, engine
from app import models  # register every model

with engine.begin() as conn:
    inspector = inspect(conn)
    columns = {c['name'] for c in inspector.get_columns('products')}
    additions = {
        'base_unit_grams': 'INTEGER NOT NULL DEFAULT 100',
        'stock_grams': 'INTEGER NOT NULL DEFAULT 0',
        'low_stock_threshold_grams': 'INTEGER NOT NULL DEFAULT 0',
        'selling_weights_grams': "TEXT NOT NULL DEFAULT '[100]'",
        'discount_percent': 'INTEGER NOT NULL DEFAULT 0',
    }
    for name, definition in additions.items():
        if name not in columns:
            conn.execute(text(f'ALTER TABLE products ADD COLUMN {name} {definition}'))
    conn.execute(text('UPDATE products SET stock_grams = stock_quantity WHERE stock_grams = 0 AND stock_quantity > 0'))
    conn.execute(text("UPDATE products SET selling_weights_grams = '[100]' WHERE selling_weights_grams IS NULL OR selling_weights_grams = ''"))

    category_columns = {c['name'] for c in inspect(conn).get_columns('categories')}
    if 'name_key' not in category_columns:
        conn.execute(text('ALTER TABLE categories ADD COLUMN name_key VARCHAR(100) NULL'))
    rows = conn.execute(text('SELECT id, name FROM categories')).all()
    counts = {}
    for row in rows:
        key = row.name.strip().lower()
        counts[key] = counts.get(key, 0) + 1
    for row in rows:
        key = row.name.strip().lower()
        conn.execute(text('UPDATE categories SET name_key=:key WHERE id=:id'), {'key': key if counts[key] == 1 else None, 'id': row.id})
    if not any(i.get('name') == 'uq_categories_name_key' for i in inspect(conn).get_indexes('categories')):
        conn.execute(text('CREATE UNIQUE INDEX uq_categories_name_key ON categories (name_key)'))

Base.metadata.create_all(bind=engine)

# Existing order_lines tables need additive columns; a fresh database gets
# these fields directly from the SQLAlchemy model above.
with engine.begin() as conn:
    address_columns = {c['name'] for c in inspect(conn).get_columns('customer_addresses')}
    for name in ('latitude', 'longitude'):
        if name not in address_columns:
            conn.execute(text(f'ALTER TABLE customer_addresses ADD COLUMN {name} FLOAT NULL'))
    order_columns = {c['name'] for c in inspect(conn).get_columns('order_lines')}
    order_additions = {
        'quantity': 'INTEGER NOT NULL DEFAULT 1',
        'product_name': 'VARCHAR(150) NULL',
        'status': "VARCHAR(40) NOT NULL DEFAULT 'Placed'",
        'address_id': 'INTEGER NULL',
        'delivery_address_snapshot': 'TEXT NULL',
    }
    for name, definition in order_additions.items():
        if name not in order_columns:
            conn.execute(text(f'ALTER TABLE order_lines ADD COLUMN {name} {definition}'))
    foreign_keys = inspect(conn).get_foreign_keys('order_lines')
    if conn.dialect.name != 'sqlite' and not any('address_id' in fk.get('constrained_columns', []) for fk in foreign_keys):
        conn.execute(text(
            'ALTER TABLE order_lines ADD CONSTRAINT fk_order_lines_address '
            'FOREIGN KEY (address_id) REFERENCES customer_addresses(id) ON DELETE SET NULL'
        ))

print('Weight pricing and inventory migration complete; existing records preserved.')
