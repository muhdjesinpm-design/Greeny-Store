import os
import sqlite3
from datetime import datetime
from functools import wraps

from flask import Flask, render_template, redirect, url_for, request, flash, session, g
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, 'grocery.db')

app = Flask(__name__)
app.config['SECRET_KEY'] = 'grocery-store-demo-secret-key'


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys = ON')
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript('''
        CREATE TABLE IF NOT EXISTS user (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS product (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            unit TEXT NOT NULL DEFAULT 'item',
            stock INTEGER NOT NULL DEFAULT 0,
            icon TEXT NOT NULL DEFAULT '🛒',
            description TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS cart_item (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
            product_id INTEGER NOT NULL REFERENCES product(id) ON DELETE CASCADE,
            quantity INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS "order" (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
            total REAL NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Completed'
        );

        CREATE TABLE IF NOT EXISTS order_item (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL REFERENCES "order"(id) ON DELETE CASCADE,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            price REAL NOT NULL
        );
    ''')
    db.commit()
    db.close()


def seed_data():
    db = sqlite3.connect(DB_PATH)
    count = db.execute('SELECT COUNT(*) FROM product').fetchone()[0]

    if count == 0:
        demo_products = [
            ('Fresh Apples', 'Fruits', 2.99, 'kg', 50, '🍎', 'Crisp and juicy red apples.'),
            ('Bananas', 'Fruits', 1.49, 'kg', 60, '🍌', 'Naturally ripened bananas.'),
            ('Oranges', 'Fruits', 3.29, 'kg', 40, '🍊', 'Sweet and tangy oranges.'),
            ('Strawberries', 'Fruits', 4.99, 'box', 25, '🍓', 'Farm-fresh strawberries.'),
            ('Broccoli', 'Vegetables', 2.49, 'kg', 35, '🥦', 'Freshly harvested broccoli.'),
            ('Carrots', 'Vegetables', 1.79, 'kg', 45, '🥕', 'Crunchy organic carrots.'),
            ('Tomatoes', 'Vegetables', 2.19, 'kg', 50, '🍅', 'Vine-ripened tomatoes.'),
            ('Potatoes', 'Vegetables', 1.29, 'kg', 70, '🥔', 'Farm-fresh potatoes.'),
            ('Whole Milk', 'Dairy', 3.49, 'liter', 30, '🥛', 'Fresh whole milk.'),
            ('Cheddar Cheese', 'Dairy', 5.99, 'block', 20, '🧀', 'Aged cheddar cheese.'),
            ('Free-range Eggs', 'Dairy', 4.29, 'dozen', 40, '🥚', 'Farm fresh free-range eggs.'),
            ('Greek Yogurt', 'Dairy', 3.99, 'tub', 25, '🍶', 'Creamy Greek yogurt.'),
            ('Sourdough Bread', 'Bakery', 3.79, 'loaf', 20, '🍞', 'Freshly baked sourdough.'),
            ('Croissants', 'Bakery', 4.49, 'pack of 4', 15, '🥐', 'Buttery, flaky croissants.'),
            ('Orange Juice', 'Beverages', 3.99, 'liter', 30, '🧃', 'Freshly squeezed orange juice.'),
            ('Sparkling Water', 'Beverages', 1.99, 'bottle', 60, '💧', 'Refreshing sparkling water.'),
            ('Coffee Beans', 'Beverages', 8.99, 'bag', 20, '☕', 'Premium roasted coffee beans.'),
            ('Potato Chips', 'Snacks', 2.49, 'pack', 45, '🍿', 'Crispy salted potato chips.'),
            ('Mixed Nuts', 'Snacks', 6.49, 'bag', 25, '🥜', 'Roasted mixed nuts.'),
            ('Chicken Breast', 'Meat', 7.99, 'kg', 30, '🍗', 'Fresh boneless chicken breast.'),
            ('Salmon Fillet', 'Meat', 12.99, 'kg', 15, '🐟', 'Fresh Atlantic salmon fillet.'),
            ('Brown Rice', 'Grains', 3.29, 'kg', 50, '🌾', 'Wholesome brown rice.'),
            ('Pasta', 'Grains', 1.99, 'pack', 55, '🍝', 'Durum wheat pasta.'),
            ('Rolled Oats', 'Grains', 2.79, 'kg', 40, '🥣', 'Hearty rolled oats.'),
        ]
        db.executemany(
            'INSERT INTO product (name, category, price, unit, stock, icon, description) VALUES (?,?,?,?,?,?,?)',
            demo_products
        )

    user_count = db.execute('SELECT COUNT(*) FROM user WHERE email = ?', ('demo@example.com',)).fetchone()[0]
    if user_count == 0:
        db.execute(
            'INSERT INTO user (name, email, password_hash, created_at) VALUES (?,?,?,?)',
            ('Demo User', 'demo@example.com', generate_password_hash('demo1234'), datetime.utcnow().isoformat())
        )

    db.commit()
    db.close()


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please sign in to continue.', 'error')
            return redirect(url_for('login', next=request.path))
        return view(*args, **kwargs)
    return wrapped


def current_user():
    if 'user_id' not in session:
        return None
    db = get_db()
    return db.execute('SELECT * FROM user WHERE id = ?', (session['user_id'],)).fetchone()


def cart_count(user_id):
    db = get_db()
    row = db.execute('SELECT COALESCE(SUM(quantity), 0) AS c FROM cart_item WHERE user_id = ?', (user_id,)).fetchone()
    return row['c']


@app.context_processor
def inject_globals():
    user = current_user()
    return {
        'current_user': user,
        'cart_count': cart_count(user['id']) if user else 0,
    }


# ---------------------------------------------------------------------------
# Auth routes
# ---------------------------------------------------------------------------

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        db = get_db()

        if not name or not email or not password:
            flash('Please fill in all fields.', 'error')
        elif password != confirm:
            flash('Passwords do not match.', 'error')
        elif len(password) < 6:
            flash('Password must be at least 6 characters.', 'error')
        elif db.execute('SELECT id FROM user WHERE email = ?', (email,)).fetchone():
            flash('An account with that email already exists.', 'error')
        else:
            db.execute(
                'INSERT INTO user (name, email, password_hash, created_at) VALUES (?,?,?,?)',
                (name, email, generate_password_hash(password), datetime.utcnow().isoformat())
            )
            db.commit()
            flash('Account created! Please sign in.', 'success')
            return redirect(url_for('login'))

    return render_template('signup.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        db = get_db()
        user = db.execute('SELECT * FROM user WHERE email = ?', (email,)).fetchone()

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            flash(f"Welcome back, {user['name']}!", 'success')
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard'))
        else:
            flash('Invalid email or password.', 'error')

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('You have been signed out.', 'success')
    return redirect(url_for('login'))


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@app.route('/dashboard')
@login_required
def dashboard():
    db = get_db()
    user = current_user()

    total_products = db.execute('SELECT COUNT(*) AS c FROM product').fetchone()['c']
    items_in_cart = cart_count(user['id'])
    total_orders = db.execute('SELECT COUNT(*) AS c FROM "order" WHERE user_id = ?', (user['id'],)).fetchone()['c']
    amount_spent = db.execute(
        'SELECT COALESCE(SUM(total), 0) AS s FROM "order" WHERE user_id = ?', (user['id'],)
    ).fetchone()['s']
    recent_orders = db.execute(
        'SELECT * FROM "order" WHERE user_id = ? ORDER BY created_at DESC LIMIT 3', (user['id'],)
    ).fetchall()
    categories = [r['category'] for r in db.execute('SELECT DISTINCT category FROM product ORDER BY category')]

    return render_template(
        'dashboard.html',
        total_products=total_products,
        items_in_cart=items_in_cart,
        total_orders=total_orders,
        amount_spent=amount_spent,
        recent_orders=recent_orders,
        categories=categories,
    )


# ---------------------------------------------------------------------------
# Product listing
# ---------------------------------------------------------------------------

@app.route('/products')
@login_required
def products():
    db = get_db()
    search = request.args.get('q', '').strip()
    category = request.args.get('category', '').strip()

    query = 'SELECT * FROM product WHERE 1=1'
    params = []
    if search:
        query += ' AND name LIKE ?'
        params.append(f'%{search}%')
    if category:
        query += ' AND category = ?'
        params.append(category)
    query += ' ORDER BY category, name'

    items = db.execute(query, params).fetchall()
    categories = [r['category'] for r in db.execute('SELECT DISTINCT category FROM product ORDER BY category')]

    return render_template(
        'products.html',
        products=items,
        categories=categories,
        search=search,
        selected_category=category,
    )


@app.route('/cart/add/<int:product_id>', methods=['POST'])
@login_required
def add_to_cart(product_id):
    db = get_db()
    user = current_user()
    product = db.execute('SELECT * FROM product WHERE id = ?', (product_id,)).fetchone()

    if not product:
        flash('Product not found.', 'error')
        return redirect(url_for('products'))

    try:
        qty = max(1, int(request.form.get('quantity', 1)))
    except ValueError:
        qty = 1

    existing = db.execute(
        'SELECT * FROM cart_item WHERE user_id = ? AND product_id = ?', (user['id'], product_id)
    ).fetchone()
    current_qty = existing['quantity'] if existing else 0

    if current_qty + qty > product['stock']:
        flash(f"Only {product['stock']} of \"{product['name']}\" available in stock.", 'error')
        return redirect(request.referrer or url_for('products'))

    if existing:
        db.execute('UPDATE cart_item SET quantity = ? WHERE id = ?', (current_qty + qty, existing['id']))
    else:
        db.execute(
            'INSERT INTO cart_item (user_id, product_id, quantity) VALUES (?,?,?)',
            (user['id'], product_id, qty)
        )
    db.commit()
    flash(f"Added {qty} x {product['name']} to your cart.", 'success')
    return redirect(request.referrer or url_for('products'))


# ---------------------------------------------------------------------------
# Cart & checkout
# ---------------------------------------------------------------------------

@app.route('/cart')
@login_required
def cart():
    db = get_db()
    user = current_user()
    rows = db.execute('''
        SELECT ci.id AS cart_item_id, ci.quantity AS quantity,
               p.id AS product_id, p.name, p.price, p.icon, p.stock
        FROM cart_item ci
        JOIN product p ON p.id = ci.product_id
        WHERE ci.user_id = ?
        ORDER BY ci.id
    ''', (user['id'],)).fetchall()

    total = sum(r['price'] * r['quantity'] for r in rows)
    return render_template('cart.html', items=rows, total=total)


@app.route('/cart/update/<int:item_id>', methods=['POST'])
@login_required
def update_cart(item_id):
    db = get_db()
    user = current_user()
    item = db.execute(
        'SELECT ci.*, p.name AS product_name, p.stock AS stock FROM cart_item ci '
        'JOIN product p ON p.id = ci.product_id WHERE ci.id = ?', (item_id,)
    ).fetchone()

    if not item or item['user_id'] != user['id']:
        flash('Not authorized.', 'error')
        return redirect(url_for('cart'))

    try:
        qty = int(request.form.get('quantity', 1))
    except ValueError:
        qty = 1

    if qty <= 0:
        db.execute('DELETE FROM cart_item WHERE id = ?', (item_id,))
        flash('Item removed from cart.', 'success')
    elif qty > item['stock']:
        flash(f"Only {item['stock']} of \"{item['product_name']}\" available.", 'error')
    else:
        db.execute('UPDATE cart_item SET quantity = ? WHERE id = ?', (qty, item_id))
        flash('Cart updated.', 'success')

    db.commit()
    return redirect(url_for('cart'))


@app.route('/cart/remove/<int:item_id>', methods=['POST'])
@login_required
def remove_from_cart(item_id):
    db = get_db()
    user = current_user()
    item = db.execute('SELECT * FROM cart_item WHERE id = ?', (item_id,)).fetchone()

    if item and item['user_id'] == user['id']:
        db.execute('DELETE FROM cart_item WHERE id = ?', (item_id,))
        db.commit()
        flash('Item removed from cart.', 'success')

    return redirect(url_for('cart'))


@app.route('/checkout', methods=['POST'])
@login_required
def checkout():
    db = get_db()
    user = current_user()
    rows = db.execute('''
        SELECT ci.id AS cart_item_id, ci.quantity AS quantity,
               p.id AS product_id, p.name, p.price, p.stock
        FROM cart_item ci
        JOIN product p ON p.id = ci.product_id
        WHERE ci.user_id = ?
    ''', (user['id'],)).fetchall()

    if not rows:
        flash('Your cart is empty.', 'error')
        return redirect(url_for('cart'))

    for r in rows:
        if r['quantity'] > r['stock']:
            flash(f"Not enough stock for \"{r['name']}\".", 'error')
            return redirect(url_for('cart'))

    total = sum(r['price'] * r['quantity'] for r in rows)
    cur = db.execute(
        'INSERT INTO "order" (user_id, total, created_at, status) VALUES (?,?,?,?)',
        (user['id'], total, datetime.utcnow().isoformat(), 'Completed')
    )
    order_id = cur.lastrowid

    for r in rows:
        db.execute(
            'INSERT INTO order_item (order_id, product_name, quantity, price) VALUES (?,?,?,?)',
            (order_id, r['name'], r['quantity'], r['price'])
        )
        db.execute('UPDATE product SET stock = stock - ? WHERE id = ?', (r['quantity'], r['product_id']))
        db.execute('DELETE FROM cart_item WHERE id = ?', (r['cart_item_id'],))

    db.commit()
    flash(f'Order placed successfully! Total ${total:.2f}.', 'success')
    return redirect(url_for('orders'))


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------

@app.route('/orders')
@login_required
def orders():
    db = get_db()
    user = current_user()
    order_rows = db.execute(
        'SELECT * FROM "order" WHERE user_id = ? ORDER BY created_at DESC', (user['id'],)
    ).fetchall()

    order_list = []
    for o in order_rows:
        line_items = db.execute('SELECT * FROM order_item WHERE order_id = ?', (o['id'],)).fetchall()
        order_list.append({'order': o, 'line_items': line_items})

    return render_template('orders.html', orders=order_list)


# ---------------------------------------------------------------------------
# Template filters
# ---------------------------------------------------------------------------

@app.template_filter('datetime')
def format_datetime(value, fmt='%b %d, %Y %I:%M %p'):
    try:
        return datetime.fromisoformat(value).strftime(fmt)
    except (ValueError, TypeError):
        return value


init_db()
seed_data()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
