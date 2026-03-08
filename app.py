import os
import json
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, send_from_directory
import sqlite3
from datetime import datetime
from werkzeug.utils import secure_filename
import requests
import base64
import uuid

app = Flask(__name__, template_folder='.')
app.secret_key = 'hussain_super_secret_pos_key' # For session support
app.config['UPLOAD_FOLDER'] = 'static/uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# --- GitHub Upload Helper ---
GITHUB_TOKEN = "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"
GITHUB_REPO = "7m1118172/lifephoto"

def upload_to_github(file_stream, filename):
    unique_name = f"{uuid.uuid4().hex}_{filename}"
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/menu-images/{unique_name}"
    
    content = base64.b64encode(file_stream.read()).decode()
    
    data = {
        "message": f"Upload menu item: {filename}",
        "content": content
    }
    
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Content-Type": "application/json"
    }
    
    res = requests.put(url, json=data, headers=headers)
    if res.status_code in [200, 201]:
        # Return the raw URL
        return f"https://raw.githubusercontent.com/{GITHUB_REPO}/main/menu-images/{unique_name}"
    return None

def get_db_connection():
    conn = sqlite3.connect('pos_system.db')
    conn.row_factory = sqlite3.Row
    return conn

# Security Helper
def check_auth(business_id):
    """Checks if the logged-in session belongs to this business_id"""
    s_id = session.get('business_id')
    print(f"DEBUG: Checking Auth for {business_id}. Session business_id: {s_id}") # Debug Log
    if not s_id: 
        return False
    return str(s_id) == str(business_id)

def init_db():
    conn = get_db_connection()
    # 1. Create businesses table with initial structure
    conn.execute('''CREATE TABLE IF NOT EXISTS businesses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        slug TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        email TEXT DEFAULT '',
        password TEXT DEFAULT '',
        admin_password TEXT DEFAULT '',
        business_type TEXT,
        plan_type TEXT DEFAULT 'standard',
        logo_url TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')
    
    # --- Safe Migration: Check and add columns individually ---
    db_cols = [row['name'] for row in conn.execute('PRAGMA table_info(businesses)').fetchall()]
    
    for col, type_def in [('email', 'TEXT'), ('password', 'TEXT'), ('admin_password', 'TEXT'), 
                         ('plan_type', "TEXT DEFAULT 'standard'"), ('loyalty_config', 'TEXT')]:
        if col not in db_cols:
            try: conn.execute(f'ALTER TABLE businesses ADD COLUMN {col} {type_def}')
            except: pass

    # Loyalty Cards Table
    conn.execute('''CREATE TABLE IF NOT EXISTS loyalty_cards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        business_id INTEGER,
        customer_phone TEXT,
        stamps_count INTEGER DEFAULT 0,
        last_updated DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')

    # Categories and Items
    for table in ['categories', 'items']:
        cols = [row['name'] for row in conn.execute(f'PRAGMA table_info({table})').fetchall()]
        if cols and 'business_id' not in cols:
            try: conn.execute(f'ALTER TABLE {table} ADD COLUMN business_id INTEGER')
            except: pass

    conn.execute('''CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        business_id INTEGER,
        name_ar TEXT NOT NULL,
        name_en TEXT NOT NULL
    )''')
    
    conn.execute('''CREATE TABLE IF NOT EXISTS items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        business_id INTEGER,
        category_id INTEGER,
        name_ar TEXT NOT NULL,
        name_en TEXT NOT NULL,
        price REAL NOT NULL,
        image_url TEXT
    )''')
    
    conn.execute('''CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        business_id INTEGER,
        customer_info TEXT,
        total_price REAL NOT NULL,
        status TEXT DEFAULT 'pending',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')
    
    conn.execute('''CREATE TABLE IF NOT EXISTS order_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER,
        item_name TEXT,
        quantity INTEGER,
        price REAL
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS managers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS site_settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )''')
    
    defaults = {
        'about_text': 'حياة POS هو مشروع تأسس بهدف تمكين أصحاب المشاريع الصغيرة والمتوسطة من إدارة أعمالهم بأحدث التقنيات الرقمية وسهولة تامة.',
        'price_basic': '5',
        'price_standard': '29',
        'price_premium': '59',
        'ai_api_key': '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',
        'ai_model': 'llama-3.3-70b-versatile',
        'ai_api_url': 'https://api.groq.com/openai/v1/chat/completions',
        'name_basic': 'باقة الانطلاق',
        'name_standard': 'باقة النمو المتكاملة',
        'name_premium': 'باقة النخبة الذكية'
    }
    for k, v in defaults.items():
        conn.execute('INSERT OR IGNORE INTO site_settings (key, value) VALUES (?, ?)', (k, v))
    
    # Force update sensitive AI/Price settings if they exist to match requested defaults
    forced_updates = ['ai_api_key', 'ai_model', 'ai_api_url']
    for k in forced_updates:
        conn.execute('UPDATE site_settings SET value = ? WHERE key = ?', (defaults[k], k))
        
    conn.commit()
    conn.close()

def get_site_settings():
    try:
        conn = get_db_connection()
        rows = conn.execute('SELECT * FROM site_settings').fetchall()
        conn.close()
        return {row['key']: row['value'] for row in rows}
    except:
        return {}

# --- Landing & Registration ---
@app.route('/')
def landing():
    settings = get_site_settings()
    return render_template('register.html', settings=settings)

@app.route('/api/register', methods=['POST'])
def register_business():
    name = request.form.get('name')
    email = request.form.get('email')
    password = request.form.get('password')
    b_type = request.form.get('business_type')
    plan_type = request.form.get('plan_type', 'standard')
    slug = name.lower().replace(" ", "-")
    
    logo = request.files.get('logo')
    logo_filename = "default_logo.png"
    if logo:
        logo_filename = secure_filename(logo.filename)
        logo.save(os.path.join(app.config['UPLOAD_FOLDER'], logo_filename))
    
    conn = get_db_connection()
    try:
        cursor = conn.execute('INSERT INTO businesses (slug, name, email, password, business_type, plan_type, logo_url) VALUES (?, ?, ?, ?, ?, ?, ?)',
                     (slug, name, email, password, b_type, plan_type, f'/static/uploads/{logo_filename}'))
        biz_id = cursor.lastrowid
        conn.commit()
        conn.close()
        session['business_id'] = biz_id
        return jsonify({'status': 'success', 'redirect': f'/{slug}', 'slug': slug})
    except Exception as e:
        import traceback
        traceback.print_exc()
        conn.close()
        return jsonify({'status': 'error', 'message': f'فشل التسجيل: {str(e)}'}), 400

@app.route('/login')
def global_login():
    return render_template('business_login_search.html')

@app.route('/<slug>/login')
def login_page(slug):
    return render_template('business_login.html', slug=slug)

@app.route('/api/login', methods=['POST'])
def api_business_login():
    data = request.json
    slug = data.get('slug')
    password = data.get('password')
    conn = get_db_connection()
    business = conn.execute('SELECT * FROM businesses WHERE slug = ? AND password = ?', (slug, password)).fetchone()
    conn.close()
    if business:
        session['business_id'] = business['id']
        return jsonify({'status': 'success'})
    return jsonify({'status': 'error', 'message': 'كلمة المرور خاطئة'}), 401

@app.route('/api/<int:business_id>/admin-auth', methods=['POST'])
def admin_auth(business_id):
    data = request.json
    password = data.get('password')
    mode = data.get('mode') # 'check' or 'set'
    
    conn = get_db_connection()
    business = conn.execute('SELECT * FROM businesses WHERE id = ?', (business_id,)).fetchone()
    
    if mode == 'set':
        conn.execute('UPDATE businesses SET admin_password = ? WHERE id = ?', (password, business_id))
        conn.commit()
        conn.close()
        return jsonify({'status': 'success'})
    
    # Check if password is not set yet
    if not business['admin_password'] or business['admin_password'] == '':
        conn.close()
        return jsonify({'status': 'not_set'}), 404 # 404 means password doesn't exist yet
    
    if business['admin_password'] == password:
        conn.close()
        return jsonify({'status': 'success'})
    
    conn.close()
    return jsonify({'status': 'error', 'message': 'كلمة مرور المدير غير صحيحة'}), 401

# --- Super Admin Actions ---
@app.route('/api/super/delete/<int:id>', methods=['DELETE'])
def delete_business(id):
    if not session.get('super_admin'):
        return jsonify({'error': 'Unauthorized'}), 401
    
    try:
        conn = get_db_connection()
        # Delete dependencies
        conn.execute('DELETE FROM order_items WHERE order_id IN (SELECT id FROM orders WHERE business_id = ?)', (id,))
        conn.execute('DELETE FROM orders WHERE business_id = ?', (id,))
        conn.execute('DELETE FROM items WHERE business_id = ?', (id,))
        conn.execute('DELETE FROM categories WHERE business_id = ?', (id,))
        # Finally delete business
        conn.execute('DELETE FROM businesses WHERE id = ?', (id,))
        conn.commit()
        conn.close()
        return jsonify({'status': 'success'})
    except Exception as e:
        print(f"Delete error: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/super/update-pass', methods=['POST'])
def super_update_pass():
    if not session.get('super_admin'):
        return jsonify({'error': 'Unauthorized'}), 401
    data = request.json
    field = 'password' if data.get('type') == 'login' else 'admin_password'
    
    conn = get_db_connection()
    conn.execute(f'UPDATE businesses SET {field} = ? WHERE id = ?', (data['password'], data['id']))
    conn.commit()
    conn.close()
    return jsonify({'status': 'success'})# --- Loyalty Settings ---
@app.route('/api/<int:business_id>/loyalty-settings', methods=['POST'])
def save_loyalty_settings(business_id):
    data = request.json
    conn = get_db_connection()
    conn.execute('UPDATE businesses SET loyalty_config = ? WHERE id = ?', 
                (json.dumps(data), business_id))
    conn.commit()
    conn.close()
    return jsonify({"status": "success"})

@app.route('/api/super/managers', methods=['GET', 'POST'])
def super_managers():
    if not session.get('super_admin'):
        return jsonify({'error': 'Unauthorized'}), 401
    conn = get_db_connection()
    if request.method == 'POST':
        data = request.json
        try:
            conn.execute('INSERT INTO managers (username, password) VALUES (?, ?)', (data['username'], data['password']))
            conn.commit()
            conn.close()
            return jsonify({'status': 'success'})
        except Exception as e:
            conn.close()
            return jsonify({'status': 'error', 'message': str(e)}), 400
    
    managers = conn.execute('SELECT id, username, created_at FROM managers').fetchall()
    conn.close()
    return jsonify([dict(m) for m in managers])

@app.route('/api/super/managers/<int:id>', methods=['DELETE'])
def delete_manager(id):
    if not session.get('super_admin'):
        return jsonify({'error': 'Unauthorized'}), 401
    conn = get_db_connection()
    conn.execute('DELETE FROM managers WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'success'})

# --- Store Routes (Dynamic Slug) ---
@app.route('/<slug>')
def store_index(slug):
    conn = get_db_connection()
    business = conn.execute('SELECT * FROM businesses WHERE slug = ?', (slug,)).fetchone()
    conn.close()
    if not business:
        return "Business not found", 404
    return render_template('index.html', business=business)

@app.route('/<slug>/menu')
def customer_menu(slug):
    conn = get_db_connection()
    business = conn.execute('SELECT * FROM businesses WHERE slug = ?', (slug,)).fetchone()
    conn.close()
    if not business:
        return "Business not found", 404
        
    if business['plan_type'] == 'basic':
        return render_template('register.html', settings=get_site_settings(), error="عذراً، المنيو الإلكتروني متوفر فقط في باقات النمو والنخبة. يرجى ترقية الباقة.")
        
    return render_template('customer.html', business=business)

# --- Super Admin ---
@app.route('/super-admin/login', methods=['GET', 'POST'])
def super_login():
    if request.method == 'POST':
        data = request.json
        u = data.get('username')
        p = data.get('password')
        
        # Check master admin
        if u == 'hussainmohd' and p == 'hussain123':
            session['super_admin'] = True
            return jsonify({'status': 'success'})
            
        # Check other managers
        conn = get_db_connection()
        manager = conn.execute('SELECT * FROM managers WHERE username = ? AND password = ?', (u, p)).fetchone()
        conn.close()
        
        if manager:
            session['super_admin'] = True
            return jsonify({'status': 'success'})
            
        return jsonify({'status': 'error', 'message': 'بيانات الدخول غير صحيحة'}), 401
    return render_template('super_admin_login.html')

@app.route('/api/super/settings', methods=['GET', 'POST'])
def super_settings():
    if not session.get('super_admin'):
        return jsonify({'error': 'Unauthorized'}), 401
    conn = get_db_connection()
    if request.method == 'POST':
        data = request.json
        for k, v in data.items():
            conn.execute('INSERT OR REPLACE INTO site_settings (key, value) VALUES (?, ?)', (k, v))
        conn.commit()
        conn.close()
        return jsonify({'status': 'success'})
    
    settings = get_site_settings()
    conn.close()
    return jsonify(settings)

@app.route('/api/ai/chat', methods=['POST'])
def ai_chat():
    data = request.json
    user_msg = data.get('message')
    business_id = data.get('business_id')
    
    # Business Context
    business_id = data.get('business_id')
    biz_context = ""
    if business_id:
        conn = get_db_connection()
        biz = conn.execute('SELECT * FROM businesses WHERE id = ?', (business_id,)).fetchone()
        items = conn.execute('SELECT * FROM items WHERE business_id = ?', (business_id,)).fetchall()
        conn.close()
        if biz:
            items_list = ", ".join([f"{i['name_ar']} ({i['price']} ر.س)" for i in items])
            biz_context = f" أنت تعمل في محل اسمه '{biz['name']}'. قائمة الأصناف لديهم: {items_list}."

    # System Prompt for the AI
    system_prompt = f"أنت مساعد ذكي ونشيط لنظام حياة POS. {biz_context} أجب باختصار وودود جداً باللغة العربية. ساعد المستخدم في إدارة محله بذكاء."
    
    settings = get_site_settings()
    API_KEY = settings.get('ai_api_key', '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')
    MODEL = settings.get('ai_model', 'llama-3.3-70b-versatile')
    url = settings.get('ai_api_url', 'https://api.groq.com/openai/v1/chat/completions')
    
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_msg}
        ]
    }
    
    try:
        res = requests.post(url, json=payload, headers=headers)
        res_data = res.json()
        print(f"DEBUG AI RESPONSE: {res_data}") # Log for user to see in terminal
        if 'choices' in res_data:
            ai_reply = res_data['choices'][0]['message']['content']
        else:
            error_msg = res_data.get('error', {}).get('message', 'Busy or Invalid Request')
            ai_reply = f"عذراً، مساعدي الذكي مشغول حالياً. (السبب: {error_msg})"
        return jsonify({'reply': ai_reply})
    except Exception as e:
        print(f"AI Hub Connection Error: {e}")
        return jsonify({'reply': f'عذراً، واجهت مشكلة في الاتصال بذكائي الاصطناعي حالياً. ({str(e)})'}), 500

@app.route('/api/ai/analyze-menu', methods=['POST'])
def analyze_menu_ai():
    if 'image' not in request.files:
        return jsonify({'error': 'No image uploaded'}), 400
    
    image_file = request.files['image']
    image_data = base64.b64encode(image_file.read()).decode('utf-8')
    
    settings = get_site_settings()
    API_KEY = settings.get('ai_api_key', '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')
    
    # We use a vision-capable prompt. Note: Groq currently supports Llama 3 Vision or similar.
    # If using standard Llama-3, we can only describe, but let's assume Vision capability or a multimodal proxy.
    url = "https://api.groq.com/openai/v1/chat/completions"
    
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": "llama-3.2-11b-vision-preview", # Vision model
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Extract all menu items and their prices from this image. Return ONLY a JSON array of objects like this: [{\"name_ar\": \"...\", \"name_en\": \"...\", \"price\": 12.5, \"category\": \"...\"}]. Avoid any other text."},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_data}"}}
                ]
            }
        ],
        "temperature": 0.1
    }
    
    try:
        res = requests.post(url, json=payload, headers=headers)
        res_data = res.json()
        raw_json = res_data['choices'][0]['message']['content']
        print(f"AI Raw Content: {raw_json}")
        
        # Clean JSON from Markdown blocks
        if "```json" in raw_json:
            raw_json = raw_json.split("```json")[1].split("```")[0].strip()
        elif "```" in raw_json:
            raw_json = raw_json.split("```")[1].split("```")[0].strip()
        
        # Additional cleaning for stray text
        start_idx = raw_json.find('[')
        end_idx = raw_json.rfind(']') + 1
        if start_idx != -1 and end_idx != 0:
            raw_json = raw_json[start_idx:end_idx]
            
        items = json.loads(raw_json)
        return jsonify(items)
    except Exception as e:
        print(f"Vision AI Error: {e}")
        return jsonify({'error': 'فشل تحليل المنيو. حاول التقاط صورة أوضح.', 'details': str(e)}), 500

@app.route('/api/<int:business_id>/bulk-add-items', methods=['POST'])
def bulk_add_items(business_id):
    if not check_auth(business_id): return jsonify({'error': 'Unauthorized'}), 403
    data = request.json # Expected: list of {name_ar, name_en, price, category}
    if not data or not isinstance(data, list):
        return jsonify({'error': 'Invalid data format'}), 400
        
    conn = get_db_connection()
    try:
        # 1. Get existing categories for this business
        existing_cats = conn.execute('SELECT id, name_ar FROM categories WHERE business_id = ?', (business_id,)).fetchall()
        cat_map = {c['name_ar']: c['id'] for c in existing_cats}
        
        for entry in data:
            cat_name = entry.get('category', 'عام')
            # 2. Assign or create category
            if cat_name not in cat_map:
                cursor = conn.execute('INSERT INTO categories (business_id, name_ar, name_en) VALUES (?, ?, ?)',
                                     (business_id, cat_name, cat_name))
                cat_id = cursor.lastrowid
                cat_map[cat_name] = cat_id
            else:
                cat_id = cat_map[cat_name]
            
            # 3. Add item
            conn.execute('INSERT INTO items (business_id, category_id, name_ar, name_en, price) VALUES (?, ?, ?, ?, ?)',
                         (business_id, cat_id, entry.get('name_ar'), entry.get('name_en'), entry.get('price', 0)))
        
        conn.commit()
        conn.close()
        return jsonify({'status': 'success', 'count': len(data)})
    except Exception as e:
        conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/admin-secure')
def super_admin_page():
    if not session.get('super_admin'):
        return redirect(url_for('super_login'))
    
    conn = get_db_connection()
    businesses = [dict(row) for row in conn.execute('SELECT * FROM businesses ORDER BY created_at DESC').fetchall()]
    managers = [dict(row) for row in conn.execute('SELECT * FROM managers ORDER BY created_at DESC').fetchall()]
    settings = get_site_settings()
    conn.close()
    return render_template('super_admin.html', businesses=businesses, managers=managers, settings=settings)

# --- Dynamic API Endpoints (Filtering by Business) ---
@app.route('/api/<int:business_id>/categories', methods=['GET', 'POST'])
def api_categories(business_id):
    if not check_auth(business_id): return jsonify({'error': 'Unauthorized'}), 403
    conn = get_db_connection()
    if request.method == 'POST':
        data = request.json
        conn.execute('INSERT INTO categories (business_id, name_ar, name_en) VALUES (?, ?, ?)',
                     (business_id, data['name_ar'], data['name_en']))
        conn.commit()
    
    rows = conn.execute('SELECT * FROM categories WHERE business_id = ?', (business_id,)).fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])

@app.route('/api/check-business/<slug>')
def check_biz_status(slug):
    conn = get_db_connection()
    biz = conn.execute('SELECT id FROM businesses WHERE slug = ?', (slug,)).fetchone()
    conn.close()
    if biz:
        return jsonify({'status': 'exists'})
    return jsonify({'status': 'not_found'}), 404

# --- Item API Scoped ---
@app.route('/api/<int:business_id>/items', methods=['GET', 'POST'])
def api_items(business_id):
    if not check_auth(business_id): return jsonify({'error': 'Unauthorized'}), 403
    conn = get_db_connection()
    if request.method == 'POST':
        # Now handling multipart/form-data
        name_ar = request.form.get('name_ar')
        name_en = request.form.get('name_en')
        price = request.form.get('price')
        category_id = request.form.get('category_id')
        
        image_file = request.files.get('image_file')
        image_url = request.form.get('image_url') # Fallback to URL if manual
        
        if image_file:
            uploaded_url = upload_to_github(image_file, secure_filename(image_file.filename))
            if uploaded_url:
                image_url = uploaded_url

        conn.execute('INSERT INTO items (business_id, category_id, name_ar, name_en, price, image_url) VALUES (?, ?, ?, ?, ?, ?)',
                     (business_id, category_id, name_ar, name_en, price, image_url))
        conn.commit()
        conn.close()
        return jsonify({'status': 'success'})
    
    items = conn.execute('''
        SELECT i.*, c.name_ar as category_name 
        FROM items i 
        LEFT JOIN categories c ON i.category_id = c.id 
        WHERE i.business_id = ?
    ''', (business_id,)).fetchall()
    conn.close()
    return jsonify([dict(ix) for ix in items])

@app.route('/api/<int:business_id>/orders', methods=['GET', 'POST'])
def api_orders(business_id):
    if request.method == 'GET':
        if not check_auth(business_id): return jsonify({'error': 'Unauthorized'}), 403
    
    conn = get_db_connection()
    if request.method == 'POST':
        data = request.json
        business = conn.execute('SELECT * FROM businesses WHERE id = ?', (business_id,)).fetchone()
        
        # Loyalty Logic
        loyalty_update = None
        customer_phone = data.get('customer_phone')
        if customer_phone and business['plan_type'] != 'basic':
            # Get or create loyalty card
            card = conn.execute('SELECT * FROM loyalty_cards WHERE business_id = ? AND customer_phone = ?', 
                                (business_id, customer_phone)).fetchone()
            
            config = json.loads(business['loyalty_config']) if business['loyalty_config'] else {"max_stamps": 5, "min_amount": 5}
            
            if data['total_price'] >= config.get('min_amount', 0):
                if not card:
                    conn.execute('INSERT INTO loyalty_cards (business_id, customer_phone, stamps_count) VALUES (?, ?, ?)',
                                (business_id, customer_phone, 1))
                    stamps = 1
                else:
                    stamps = card['stamps_count'] + 1
                    if stamps > config.get('max_stamps', 5):
                        stamps = 1 # Reset after reward
                    conn.execute('UPDATE loyalty_cards SET stamps_count = ?, last_updated = CURRENT_TIMESTAMP WHERE id = ?',
                                (stamps, card['id']))
                
                loyalty_update = {
                    "stamps_count": stamps,
                    "max_stamps": config.get('max_stamps', 5),
                    "is_reward": stamps == config.get('max_stamps', 5)
                }

        # Save Order
        total_price = data.get('total_price') or data.get('total') or 0
        customer_info = data.get('customer_info') or data.get('customer_phone') or 'Walk-in'
        
        cursor = conn.execute('''INSERT INTO orders (business_id, customer_info, total_price, status)
                                 VALUES (?, ?, ?, ?)''', 
                               (business_id, customer_info, total_price, 'pending'))
        order_id = cursor.lastrowid
        
        for item in data['items']:
            item_name = item.get('name') or item.get('name_ar') or item.get('name_en') or 'Item'
            conn.execute('INSERT INTO order_items (order_id, item_name, quantity, price) VALUES (?, ?, ?, ?)',
                        (order_id, item_name, item['qty'], item['price']))
        
        conn.commit()
        conn.close()
        return jsonify({"status": "success", "order_id": order_id, "loyalty_update": loyalty_update})
    
    # GET: Fetch pending orders for staff dashboard
    orders = conn.execute('SELECT * FROM orders WHERE business_id = ? AND status = "pending" ORDER BY created_at DESC', (business_id,)).fetchall()
    result = []
    for order in orders:
        items = conn.execute('SELECT * FROM order_items WHERE order_id = ?', (order['id'],)).fetchall()
        order_dict = dict(order)
        order_dict['items'] = [dict(i) for i in items]
        result.append(order_dict)
    conn.close()
    return jsonify(result)

@app.route('/api/<int:business_id>/loyalty-check', methods=['GET'])
def loyalty_check(business_id):
    phone = request.args.get('phone')
    conn = get_db_connection()
    card = conn.execute('SELECT * FROM loyalty_cards WHERE business_id = ? AND customer_phone = ?', (business_id, phone)).fetchone()
    business = conn.execute('SELECT * FROM businesses WHERE id = ?', (business_id,)).fetchone()
    conn.close()
    
    if not card or not business:
        return jsonify(None)
        
    config = json.loads(business['loyalty_config']) if business['loyalty_config'] else {"max_stamps": 5}
    return jsonify({
        "stamps_count": card['stamps_count'],
        "max_stamps": config.get('max_stamps', 5)
    })

@app.route('/api/<int:business_id>/loyalty-list', methods=['GET'])
def get_loyalty_list(business_id):
    if not check_auth(business_id): return jsonify({'error': 'Unauthorized'}), 403
    conn = get_db_connection()
    cards = conn.execute('SELECT * FROM loyalty_cards WHERE business_id = ?', (business_id,)).fetchall()
    conn.close()
    return jsonify([dict(card) for card in cards])

@app.route('/api/<int:business_id>/loyalty-update-stamps', methods=['POST'])
def update_loyalty_stamps(business_id):
    if not check_auth(business_id): return jsonify({'error': 'Unauthorized'}), 403
    data = request.json
    phone = data.get('phone')
    delta = data.get('delta', 0)
    stamps = data.get('stamps') # absolute
    
    conn = get_db_connection()
    if stamps is not None:
        conn.execute('UPDATE loyalty_cards SET stamps_count = ? WHERE business_id = ? AND customer_phone = ?', (stamps, business_id, phone))
    else:
        conn.execute('UPDATE loyalty_cards SET stamps_count = stamps_count + ? WHERE business_id = ? AND customer_phone = ?', (delta, business_id, phone))
        
    conn.commit()
    conn.close()
    return jsonify({"status": "success"})

@app.route('/api/<int:business_id>/loyalty-delete', methods=['DELETE'])
def delete_loyalty_card(business_id):
    phone = request.args.get('phone')
    conn = get_db_connection()
    conn.execute('DELETE FROM loyalty_cards WHERE business_id = ? AND customer_phone = ?', (business_id, phone))
    conn.commit()
    conn.close()
    return jsonify({"status": "success"})


@app.route('/api/orders/<int:order_id>/complete', methods=['POST'])
def complete_order(order_id):
    conn = get_db_connection()
    conn.execute('UPDATE orders SET status = "completed" WHERE id = ?', (order_id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'success'})

@app.route('/api/<int:business_id>/items/<int:item_id>', methods=['PUT', 'DELETE'])
def update_item(business_id, item_id):
    if not check_auth(business_id): return jsonify({'error': 'Unauthorized'}), 403
    conn = get_db_connection()
    if request.method == 'DELETE':
        conn.execute('DELETE FROM items WHERE id = ? AND business_id = ?', (item_id, business_id))
        conn.commit()
    elif request.method == 'PUT':
        # Now handling multipart/form-data for image updates too if needed
        name_ar = request.form.get('name_ar')
        name_en = request.form.get('name_en')
        price = request.form.get('price')
        category_id = request.form.get('category_id')
        image_url = request.form.get('image_url')
        
        # Check for new file
        image_file = request.files.get('image_file')
        if image_file:
            uploaded = upload_to_github(image_file, secure_filename(image_file.filename))
            if uploaded: image_url = uploaded

        conn.execute('UPDATE items SET name_ar=?, name_en=?, price=?, category_id=?, image_url=? WHERE id=? AND business_id=?',
                     (name_ar, name_en, price, category_id, image_url, item_id, business_id))
        conn.commit()
    conn.close()
    return jsonify({'status': 'success'})

@app.route('/api/<int:business_id>/analytics', methods=['GET'])
def get_analytics(business_id):
    if not check_auth(business_id): return jsonify({'error': 'Unauthorized'}), 403
    date_str = request.args.get('date') or 'now'
    month_str = date_str[:7] if date_str != 'now' else None
    conn = get_db_connection()
    
    # Revenue Today or Specific Date
    if date_str == 'now':
        day_rev = conn.execute('SELECT SUM(total_price) as rev FROM orders WHERE business_id = ? AND date(created_at) = date("now", "localtime")', (business_id,)).fetchone()['rev'] or 0
        month_rev = conn.execute('SELECT SUM(total_price) as rev FROM orders WHERE business_id = ? AND strftime("%Y-%m", created_at, "localtime") = strftime("%Y-%m", "now", "localtime")', (business_id,)).fetchone()['rev'] or 0
        
        # Best Seller Today
        best_day = conn.execute('''
            SELECT item_name, SUM(quantity) as total FROM order_items 
            JOIN orders ON orders.id = order_items.order_id
            WHERE orders.business_id = ? AND date(orders.created_at) = date("now", "localtime")
            GROUP BY item_name ORDER BY total DESC LIMIT 1
        ''', (business_id,)).fetchone()
        
        # Best Seller Month
        best_month = conn.execute('''
            SELECT item_name, SUM(quantity) as total FROM order_items 
            JOIN orders ON orders.id = order_items.order_id
            WHERE orders.business_id = ? AND strftime("%Y-%m", orders.created_at, "localtime") = strftime("%Y-%m", "now", "localtime")
            GROUP BY item_name ORDER BY total DESC LIMIT 1
        ''', (business_id,)).fetchone()
    else:
        day_rev = conn.execute('SELECT SUM(total_price) as rev FROM orders WHERE business_id = ? AND date(created_at) = ?', (business_id, date_str)).fetchone()['rev'] or 0
        month_rev = conn.execute('SELECT SUM(total_price) as rev FROM orders WHERE business_id = ? AND strftime("%Y-%m", created_at) = ?', (business_id, month_str)).fetchone()['rev'] or 0
        
        best_day = conn.execute('''
            SELECT item_name, SUM(quantity) as total FROM order_items 
            JOIN orders ON orders.id = order_items.order_id
            WHERE orders.business_id = ? AND date(orders.created_at) = ?
            GROUP BY item_name ORDER BY total DESC LIMIT 1
        ''', (business_id, date_str)).fetchone()
        
        best_month = conn.execute('''
            SELECT item_name, SUM(quantity) as total FROM order_items 
            JOIN orders ON orders.id = order_items.order_id
            WHERE orders.business_id = ? AND strftime("%Y-%m", orders.created_at) = ?
            GROUP BY item_name ORDER BY total DESC LIMIT 1
        ''', (business_id, month_str)).fetchone()

    conn.close()
    return jsonify({
        'day_rev': day_rev,
        'month_rev': month_rev,
        'best_day': best_day['item_name'] if best_day else 'لا يوجد حالياً',
        'best_month': best_month['item_name'] if best_month else 'لا يوجد حالياً'
    })

@app.route('/api/admin/reset-data', methods=['POST'])
def reset_data():
    data = request.json
    if data.get('password') == '12':
        conn = get_db_connection()
        conn.execute('DELETE FROM order_items')
        conn.execute('DELETE FROM orders')
        conn.commit()
        conn.close()
        return jsonify({'status': 'success'})
    return jsonify({'status': 'error', 'message': 'Incorrect password'}), 401

if __name__ == '__main__':
    init_db()
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
