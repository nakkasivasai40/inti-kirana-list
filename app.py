import os
import sqlite3
import json
import random
import string
from functools import wraps
from io import BytesIO
from flask import Flask, render_template, request, jsonify, session, redirect, url_for, send_file
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'inti-kirana-secret-key-2026')
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kirana.db')

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('admin', 'shopkeeper', 'dealer', 'customer')),
        full_name TEXT NOT NULL,
        phone TEXT,
        address TEXT DEFAULT '',
        qr_code TEXT UNIQUE NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')

    user_cols = [r[1] for r in c.execute('PRAGMA table_info(users)').fetchall()]
    if 'address' not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN address TEXT DEFAULT ''")

    c.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_code TEXT UNIQUE,
        name TEXT NOT NULL,
        category TEXT DEFAULT 'General',
        unit TEXT DEFAULT 'kg',
        price REAL NOT NULL,
        wholesale_price REAL DEFAULT 0,
        stock_status TEXT DEFAULT 'In Stock' CHECK(stock_status IN ('In Stock', 'Low Stock', 'Out of Stock')),
        owner_username TEXT DEFAULT 'shop1',
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')

    prod_cols = [r[1] for r in c.execute('PRAGMA table_info(products)').fetchall()]
    if 'item_code' not in prod_cols:
        c.execute("ALTER TABLE products ADD COLUMN item_code TEXT")
    if 'owner_username' not in prod_cols:
        c.execute("ALTER TABLE products ADD COLUMN owner_username TEXT DEFAULT 'shop1'")

    c.execute('''CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tracking_code TEXT UNIQUE NOT NULL,
        customer_username TEXT DEFAULT '',
        customer_name TEXT NOT NULL,
        customer_phone TEXT,
        customer_address TEXT DEFAULT '',
        shop_code TEXT NOT NULL,
        shop_phone TEXT DEFAULT '',
        items_json TEXT NOT NULL,
        total_amount REAL NOT NULL,
        status TEXT DEFAULT 'Pending',
        estimated_time TEXT DEFAULT '30 - 45 mins',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')

    order_cols = [r[1] for r in c.execute('PRAGMA table_info(orders)').fetchall()]
    if 'customer_address' not in order_cols:
        c.execute("ALTER TABLE orders ADD COLUMN customer_address TEXT DEFAULT ''")
    if 'customer_username' not in order_cols:
        c.execute("ALTER TABLE orders ADD COLUMN customer_username TEXT DEFAULT ''")
    if 'estimated_time' not in order_cols:
        c.execute("ALTER TABLE orders ADD COLUMN estimated_time TEXT DEFAULT '30 - 45 mins'")
    if 'shop_phone' not in order_cols:
        c.execute("ALTER TABLE orders ADD COLUMN shop_phone TEXT DEFAULT ''")

    c.execute('''CREATE TABLE IF NOT EXISTS dealer_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tracking_code TEXT UNIQUE NOT NULL,
        shop_code TEXT NOT NULL,
        dealer_code TEXT NOT NULL,
        items_json TEXT NOT NULL,
        total_amount REAL NOT NULL,
        status TEXT DEFAULT 'Pending',
        estimated_time TEXT DEFAULT 'Tomorrow Morning',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')

    d_order_cols = [r[1] for r in c.execute('PRAGMA table_info(dealer_orders)').fetchall()]
    if 'estimated_time' not in d_order_cols:
        c.execute("ALTER TABLE dealer_orders ADD COLUMN estimated_time TEXT DEFAULT 'Tomorrow Morning'")

    c.execute('''CREATE TABLE IF NOT EXISTS khata (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        owner_username TEXT NOT NULL,
        party_name TEXT NOT NULL,
        party_phone TEXT,
        entry_type TEXT NOT NULL CHECK(entry_type IN ('credit', 'payment')),
        amount REAL NOT NULL,
        note TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')

    admin_username = os.environ.get('ADMIN_USERNAME', 'admin').strip()
    admin_password = os.environ.get('ADMIN_PASSWORD', 'admin123')
    existing_admin = c.execute("SELECT id FROM users WHERE role = 'admin' LIMIT 1").fetchone()
    if existing_admin:
        c.execute(
            'UPDATE users SET username = ?, password_hash = ? WHERE id = ?',
            (admin_username, generate_password_hash(admin_password), existing_admin['id'])
        )
    else:
        c.execute(
            'INSERT INTO users (username, password_hash, role, full_name, phone, address, qr_code) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (admin_username, generate_password_hash(admin_password), 'admin', 'System Admin', '9000000000', 'HQ Admin Office', 'QR-ADMIN-001')
        )

    default_users = [
        ('shop1', '1234', 'shopkeeper', 'Sri Lakshmi Kirana', '9876543210', 'Main Road, Near Bus Stand', 'QR-SHOP-001'),
        ('dealer1', '1234', 'dealer', 'Annapurna Wholesale', '9123456780', 'Market Yard Godown #4', 'QR-DEALER-001'),
        ('cust1', '1234', 'customer', 'Ramesh Kumar', '9988776655', 'D.No 12-4, Gandhi Nagar', 'QR-CUST-001'),
    ]
    for username, raw_pw, role, full_name, phone, address, qr_code in default_users:
        if not c.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone():
            c.execute(
                'INSERT INTO users (username, password_hash, role, full_name, phone, address, qr_code) VALUES (?, ?, ?, ?, ?, ?, ?)',
                (username, generate_password_hash(raw_pw), role, full_name, phone, address, qr_code)
            )

    if c.execute('SELECT COUNT(*) FROM products').fetchone()[0] == 0:
        sample_products = [
            ('SKU-001', 'Sona Masoori Rice', 'Grains', '25 kg bag', 1350.0, 1220.0, 'In Stock', 'shop1'),
            ('SKU-002', 'Toor Dal (Kandi Pappu)', 'Pulses', '1 kg', 165.0, 148.0, 'In Stock', 'shop1'),
            ('SKU-003', 'Sunflower Oil', 'Oils', '1 L pouch', 132.0, 118.0, 'Low Stock', 'shop1'),
            ('SKU-004', 'Sugar (Panchadara)', 'Essentials', '1 kg', 44.0, 40.0, 'In Stock', 'dealer1'),
            ('SKU-005', 'Red Chilli Powder', 'Spices', '500 g', 180.0, 155.0, 'Out of Stock', 'dealer1'),
        ]
        c.executemany(
            'INSERT INTO products (item_code, name, category, unit, price, wholesale_price, stock_status, owner_username) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            sample_products
        )

    conn.commit()
    conn.close()

init_db()

def generate_code(prefix):
    return f"{prefix}-{''.join(random.choices(string.digits, k=4))}"

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if 'user' not in session or session['user']['role'] not in roles:
                if request.path.startswith('/api/'):
                    return jsonify({'error': 'Unauthorized'}), 401
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return wrapped
    return decorator

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/admin')
def admin_page():
    return render_template('admin.html')

@app.route('/shopkeeper')
def shopkeeper_page():
    return render_template('shopkeeper.html')

@app.route('/dealer')
def dealer_page():
    return render_template('dealer.html')

@app.route('/customer')
def customer_page():
    return render_template('customer.html')

@app.route('/manifest.json')
def manifest():
    return app.send_static_file('manifest.json')

@app.route('/sw.js')
def service_worker():
    response = app.send_static_file('sw.js')
    response.headers['Content-Type'] = 'application/javascript'
    response.headers['Service-Worker-Allowed'] = '/'
    return response

@app.route('/api/logo')
def get_logo():
    return app.send_static_file('logo.png')

# ---------------- Auth & Forgot Password APIs ----------------
@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json() or {}
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''
    expected_role = data.get('role')

    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
    conn.close()

    if not user or not check_password_hash(user['password_hash'], password):
        return jsonify({'error': 'Invalid username or password'}), 401
    if expected_role and user['role'] != expected_role:
        return jsonify({'error': f'This login is for {expected_role} only'}), 403

    user_info = {
        'id': user['id'],
        'username': user['username'],
        'role': user['role'],
        'full_name': user['full_name'],
        'phone': user['phone'],
        'address': user['address'] or '',
        'qr_code': user['qr_code']
    }
    session['user'] = user_info
    return jsonify({'message': 'Login successful', 'user': user_info})

@app.route('/api/forgot-password', methods=['POST'])
def forgot_password():
    data = request.get_json() or {}
    username = (data.get('username') or '').strip()
    phone = (data.get('phone') or '').strip()
    new_password = (data.get('new_password') or '').strip()

    if not username or not phone or not new_password:
        return jsonify({'error': 'Username, phone number, and new password are required'}), 400

    conn = get_db()
    user = conn.execute(
        'SELECT id, role FROM users WHERE username = ? AND phone = ?',
        (username, phone)
    ).fetchone()
    if not user or user['role'] == 'admin':
        conn.close()
        return jsonify({'error': 'Username or registered phone number did not match'}), 404

    conn.execute(
        'UPDATE users SET password_hash = ? WHERE id = ?',
        (generate_password_hash(new_password), user['id'])
    )
    conn.commit()
    conn.close()
    return jsonify({'message': 'Password reset successful! You can now login.'})

@app.route('/api/customer/register', methods=['POST'])
def customer_register():
    data = request.get_json() or {}
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''
    full_name = (data.get('full_name') or '').strip()
    phone = (data.get('phone') or '').strip()
    address = (data.get('address') or '').strip()

    if not username or not password or not full_name:
        return jsonify({'error': 'Name, username, and password are required'}), 400

    qr_code = f"QR-CUST-{''.join(random.choices(string.ascii_uppercase + string.digits, k=5))}"
    conn = get_db()
    try:
        conn.execute(
            'INSERT INTO users (username, password_hash, role, full_name, phone, address, qr_code) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (username, generate_password_hash(password), 'customer', full_name, phone, address, qr_code)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'error': 'Username already exists'}), 409
    user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
    conn.close()

    user_info = {
        'id': user['id'],
        'username': user['username'],
        'role': user['role'],
        'full_name': user['full_name'],
        'phone': user['phone'],
        'address': user['address'] or '',
        'qr_code': user['qr_code']
    }
    session['user'] = user_info
    return jsonify({'message': 'Account created', 'user': user_info})

@app.route('/api/logout', methods=['POST'])
def api_logout():
    session.pop('user', None)
    return jsonify({'message': 'Logged out'})

@app.route('/api/me', methods=['GET'])
def api_me():
    return jsonify({'user': session.get('user')})

# ---------------- Profile API ----------------
@app.route('/api/profile', methods=['GET', 'PUT'])
@role_required('shopkeeper', 'dealer', 'customer', 'admin')
def user_profile():
    conn = get_db()
    user_id = session['user']['id']
    if request.method == 'GET':
        row = conn.execute(
            'SELECT id, username, role, full_name, phone, address, qr_code FROM users WHERE id = ?',
            (user_id,)
        ).fetchone()
        conn.close()
        return jsonify(dict(row)) if row else (jsonify({'error': 'Not found'}), 404)

    data = request.get_json() or {}
    full_name = (data.get('full_name') or '').strip()
    phone = (data.get('phone') or '').strip()
    address = (data.get('address') or '').strip()
    new_password = (data.get('new_password') or '').strip()
    if not full_name:
        conn.close()
        return jsonify({'error': 'Name cannot be empty'}), 400

    if new_password:
        conn.execute(
            'UPDATE users SET full_name=?, phone=?, address=?, password_hash=? WHERE id=?',
            (full_name, phone, address, generate_password_hash(new_password), user_id)
        )
    else:
        conn.execute(
            'UPDATE users SET full_name=?, phone=?, address=? WHERE id=?',
            (full_name, phone, address, user_id)
        )
    conn.commit()
    updated = conn.execute(
        'SELECT id, username, role, full_name, phone, address, qr_code FROM users WHERE id=?',
        (user_id,)
    ).fetchone()
    conn.close()
    session['user'] = dict(updated)
    return jsonify({'message': 'Profile updated', 'user': dict(updated)})

# ---------------- Directory & Admin Stats APIs ----------------
@app.route('/api/directory/<role>', methods=['GET'])
def get_directory_names(role):
    if role not in ('shopkeeper', 'dealer'):
        return jsonify([])
    conn = get_db()
    rows = conn.execute(
        'SELECT username, full_name, phone, address, qr_code FROM users WHERE role = ? ORDER BY full_name ASC',
        (role,)
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/admin/stats', methods=['GET'])
@role_required('admin')
def admin_stats():
    conn = get_db()
    stats = {
        'customers': conn.execute("SELECT COUNT(*) FROM users WHERE role='customer'").fetchone()[0],
        'shopkeepers': conn.execute("SELECT COUNT(*) FROM users WHERE role='shopkeeper'").fetchone()[0],
        'dealers': conn.execute("SELECT COUNT(*) FROM users WHERE role='dealer'").fetchone()[0],
        'products': conn.execute("SELECT COUNT(*) FROM products").fetchone()[0],
        'customer_orders': conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
        'dealer_orders': conn.execute("SELECT COUNT(*) FROM dealer_orders").fetchone()[0],
    }
    conn.close()
    return jsonify(stats)

@app.route('/api/admin/users', methods=['GET'])
@role_required('admin')
def admin_list_users():
    conn = get_db()
    rows = conn.execute(
        'SELECT id, username, role, full_name, phone, address, qr_code, created_at FROM users ORDER BY id DESC'
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/admin/users', methods=['POST'])
@role_required('admin')
def admin_create_user():
    data = request.get_json() or {}
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''
    role = data.get('role')
    full_name = (data.get('full_name') or '').strip()
    phone = (data.get('phone') or '').strip()
    address = (data.get('address') or '').strip()

    if role not in ('shopkeeper', 'dealer'):
        return jsonify({'error': 'Role must be shopkeeper or dealer'}), 400
    if not username or not password or not full_name:
        return jsonify({'error': 'Username, password, and full name are required'}), 400

    prefix = 'QR-SHOP' if role == 'shopkeeper' else 'QR-DEALER'
    qr_code = f"{prefix}-{''.join(random.choices(string.ascii_uppercase + string.digits, k=5))}"

    conn = get_db()
    try:
        conn.execute(
            'INSERT INTO users (username, password_hash, role, full_name, phone, address, qr_code) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (username, generate_password_hash(password), role, full_name, phone, address, qr_code)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'error': 'Username already exists'}), 409
    conn.close()
    return jsonify({'message': f'{role.title()} created', 'qr_code': qr_code})

# ---------------- QR APIs ----------------
@app.route('/api/qr/<qr_code>', methods=['GET'])
def generate_qr_image(qr_code):
    try:
        import qrcode
        img = qrcode.make(qr_code)
        buf = BytesIO()
        img.save(buf, format='PNG')
        buf.seek(0)
        return send_file(buf, mimetype='image/png')
    except Exception:
        return jsonify({'error': 'QR library unavailable'}), 500

@app.route('/api/qr/verify', methods=['POST'])
def verify_qr_code():
    data = request.get_json() or {}
    qr_code = (data.get('qr_code') or '').strip()
    conn = get_db()
    user = conn.execute(
        'SELECT username, role, full_name, phone, address, qr_code FROM users WHERE qr_code = ?',
        (qr_code,)
    ).fetchone()
    conn.close()
    if not user:
        return jsonify({'error': 'QR Code not recognized'}), 404
    return jsonify({'valid': True, 'user': dict(user)})

# ---------------- Products APIs ----------------
@app.route('/api/products', methods=['GET'])
def list_products():
    conn = get_db()
    user = session.get('user')
    if not user or user.get('role') == 'customer':
        rows = conn.execute(
            'SELECT id, item_code, name, category, unit, stock_status, owner_username FROM products ORDER BY id DESC'
        ).fetchall()
    elif user.get('role') == 'admin':
        rows = conn.execute('SELECT * FROM products ORDER BY id DESC').fetchall()
    else:
        rows = conn.execute(
            'SELECT * FROM products WHERE owner_username = ? ORDER BY id DESC',
            (user['username'],)
        ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/products/by-owner/<owner_username>', methods=['GET'])
def products_by_owner(owner_username):
    conn = get_db()
    user = session.get('user')
    if not user or user.get('role') == 'customer':
        rows = conn.execute(
            'SELECT id, item_code, name, category, unit, stock_status, owner_username FROM products WHERE owner_username = ? ORDER BY id DESC',
            (owner_username.strip(),)
        ).fetchall()
    else:
        rows = conn.execute(
            'SELECT * FROM products WHERE owner_username = ? ORDER BY id DESC',
            (owner_username.strip(),)
        ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/products', methods=['POST'])
@role_required('admin', 'shopkeeper', 'dealer')
def add_product():
    data = request.get_json() or {}
    item_code = (data.get('item_code') or '').strip().upper() or f"SKU-{''.join(random.choices(string.digits, k=3))}"
    name = (data.get('name') or '').strip()
    category = (data.get('category') or 'General').strip()
    unit = (data.get('unit') or 'kg').strip()
    price = float(data.get('price') or 0)
    wholesale_price = float(data.get('wholesale_price') or 0)
    stock_status = data.get('stock_status', 'In Stock')
    if stock_status not in ('In Stock', 'Low Stock', 'Out of Stock'):
        stock_status = 'In Stock'
    if not name or price <= 0:
        return jsonify({'error': 'Valid name and price required'}), 400

    conn = get_db()
    try:
        conn.execute(
            'INSERT INTO products (item_code, name, category, unit, price, wholesale_price, stock_status, owner_username) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (item_code, name, category, unit, price, wholesale_price, stock_status, session['user']['username'])
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'error': 'Item code already exists'}), 409
    conn.close()
    return jsonify({'message': 'Product added', 'item_code': item_code})

@app.route('/api/products/<int:product_id>/status', methods=['PUT'])
@role_required('admin', 'shopkeeper', 'dealer')
def toggle_product_status(product_id):
    data = request.get_json() or {}
    new_status = data.get('stock_status', 'In Stock')
    if new_status not in ('In Stock', 'Low Stock', 'Out of Stock'):
        return jsonify({'error': 'Invalid status'}), 400

    conn = get_db()
    conn.execute(
        'UPDATE products SET stock_status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
        (new_status, product_id)
    )
    conn.commit()
    conn.close()
    return jsonify({'message': 'Status updated', 'stock_status': new_status})

@app.route('/api/products/<int:product_id>', methods=['DELETE'])
@role_required('admin', 'shopkeeper', 'dealer')
def delete_product(product_id):
    conn = get_db()
    conn.execute('DELETE FROM products WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Product deleted'})

# ---------------- Orders & Khata APIs ----------------
@app.route('/api/orders/customer', methods=['POST'])
@role_required('customer', 'admin', 'shopkeeper')
def create_customer_order():
    data = request.get_json() or {}
    user = session.get('user')
    customer_username = user['username'] if user['role'] == 'customer' else ''
    customer_name = (data.get('customer_name') or user.get('full_name') or '').strip()
    customer_phone = (data.get('customer_phone') or user.get('phone') or '').strip()
    customer_address = (data.get('customer_address') or user.get('address') or '').strip()
    shop_code = (data.get('shop_code') or 'QR-SHOP-001').strip()
    shop_phone = (data.get('shop_phone') or '').strip()
    raw_items = data.get('items') or []

    conn = get_db()
    if not shop_phone:
        shop_row = conn.execute('SELECT phone FROM users WHERE qr_code=?', (shop_code,)).fetchone()
        if shop_row:
            shop_phone = shop_row['phone'] or ''

    items = []
    total_amount = 0.0
    for it in raw_items:
        mode = it.get('mode', 'qty')
        qty = float(it.get('qty') or 0)
        rupees = float(it.get('rupees') or 0)

        p = conn.execute(
            'SELECT id, item_code, name, unit, price FROM products WHERE id=?',
            (it.get('id'),)
        ).fetchone()
        if not p:
            continue

        if mode == 'rupees' and rupees > 0:
            line_total = round(rupees, 2)
            total_amount += line_total
            items.append({
                'id': p['id'],
                'item_code': p['item_code'],
                'name': p['name'],
                'unit': p['unit'],
                'qty': 0,
                'unit_label': f"₹{int(rupees)} worth",
                'price': float(p['price']),
                'line_total': line_total
            })
        elif qty > 0:
            line_total = round(float(p['price']) * qty, 2)
            total_amount += line_total
            items.append({
                'id': p['id'],
                'item_code': p['item_code'],
                'name': p['name'],
                'unit': p['unit'],
                'qty': qty,
                'unit_label': it.get('unit_label') or f"{qty} × {p['unit']}",
                'price': float(p['price']),
                'line_total': line_total
            })

    if not items:
        conn.close()
        return jsonify({'error': 'No valid items selected'}), 400

    tracking_code = generate_code('ORD')
    conn.execute(
        '''INSERT INTO orders (tracking_code, customer_username, customer_name, customer_phone, customer_address, shop_code, shop_phone, items_json, total_amount, status, estimated_time)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', '30 - 45 mins')''',
        (tracking_code, customer_username, customer_name, customer_phone, customer_address, shop_code, shop_phone, json.dumps(items), round(total_amount, 2))
    )
    conn.commit()
    conn.close()
    return jsonify({'message': 'Order placed', 'tracking_code': tracking_code})

@app.route('/api/orders/dealer', methods=['POST'])
@role_required('shopkeeper', 'admin')
def create_dealer_order():
    data = request.get_json() or {}
    shop_code = (data.get('shop_code') or session['user'].get('qr_code') or 'QR-SHOP-001').strip()
    dealer_code = (data.get('dealer_code') or 'QR-DEALER-001').strip()
    raw_items = data.get('items') or []

    conn = get_db()
    items = []
    total_amount = 0.0
    for it in raw_items:
        qty = float(it.get('qty') or 0)
        if qty <= 0:
            continue
        p = conn.execute(
            'SELECT id, item_code, name, unit, price, wholesale_price FROM products WHERE id=?',
            (it.get('id'),)
        ).fetchone()
        if not p:
            continue
        rate = float(p['wholesale_price'] or p['price'])
        line_total = round(rate * qty, 2)
        total_amount += line_total
        items.append({
            'id': p['id'],
            'item_code': p['item_code'],
            'name': p['name'],
            'unit': p['unit'],
            'qty': qty,
            'unit_label': it.get('unit_label') or f"{qty} × {p['unit']}",
            'price': rate,
            'line_total': line_total
        })

    if not items:
        conn.close()
        return jsonify({'error': 'No valid items selected'}), 400

    tracking_code = generate_code('DORD')
    conn.execute(
        '''INSERT INTO dealer_orders (tracking_code, shop_code, dealer_code, items_json, total_amount, status, estimated_time)
           VALUES (?, ?, ?, ?, ?, 'Pending', 'Tomorrow Morning')''',
        (tracking_code, shop_code, dealer_code, json.dumps(items), round(total_amount, 2))
    )
    conn.commit()
    conn.close()
    return jsonify({'message': 'Dealer order placed', 'tracking_code': tracking_code})

@app.route('/api/customer/my-orders', methods=['GET'])
@role_required('customer')
def customer_my_orders():
    conn = get_db()
    rows = conn.execute(
        'SELECT * FROM orders WHERE customer_username = ? ORDER BY id DESC',
        (session['user']['username'],)
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/orders/<order_type>', methods=['GET'])
@role_required('admin', 'shopkeeper', 'dealer')
def list_orders(order_type):
    table = 'orders' if order_type == 'customer' else 'dealer_orders'
    conn = get_db()
    rows = conn.execute(f'SELECT * FROM {table} ORDER BY id DESC LIMIT 50').fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/order/update-status', methods=['POST'])
@role_required('admin', 'shopkeeper', 'dealer')
def update_order_status():
    data = request.get_json() or {}
    table = 'orders' if data.get('type', 'customer') == 'customer' else 'dealer_orders'
    new_status = data.get('status', 'Pending')
    est_time = (data.get('estimated_time') or '').strip()
    tracking_code = (data.get('tracking_code') or '').strip().upper()

    conn = get_db()
    if est_time:
        conn.execute(
            f'UPDATE {table} SET status=?, estimated_time=?, updated_at=CURRENT_TIMESTAMP WHERE UPPER(tracking_code)=?',
            (new_status, est_time, tracking_code)
        )
    else:
        conn.execute(
            f'UPDATE {table} SET status=?, updated_at=CURRENT_TIMESTAMP WHERE UPPER(tracking_code)=?',
            (new_status, tracking_code)
        )
    conn.commit()
    conn.close()
    return jsonify({'message': 'Status and time updated'})

@app.route('/api/khata', methods=['GET', 'POST'])
@role_required('admin', 'shopkeeper', 'dealer')
def khata_api():
    conn = get_db()
    if request.method == 'GET':
        if session['user']['role'] == 'admin':
            rows = conn.execute('SELECT * FROM khata ORDER BY id DESC').fetchall()
        else:
            rows = conn.execute(
                'SELECT * FROM khata WHERE owner_username=? ORDER BY id DESC',
                (session['user']['username'],)
            ).fetchall()
        conn.close()
        return jsonify([dict(r) for r in rows])

    data = request.get_json() or {}
    conn.execute(
        'INSERT INTO khata (owner_username, party_name, party_phone, entry_type, amount, note) VALUES (?, ?, ?, ?, ?, ?)',
        (
            session['user']['username'],
            data.get('party_name', '').strip(),
            data.get('party_phone', '').strip(),
            data.get('entry_type', 'credit'),
            float(data.get('amount') or 0),
            data.get('note', '').strip()
        )
    )
    conn.commit()
    conn.close()
    return jsonify({'message': 'Khata saved'})

@app.after_request
def add_no_cache_headers(response):
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)
