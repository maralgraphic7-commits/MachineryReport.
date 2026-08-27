from flask import Flask, render_template_string, request, redirect, url_for, session, flash, Response
import sqlite3
import datetime
import csv
import io
import os
from functools import wraps
import jdatetime
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'sdf98s7df98s7df98s7f8s9d7f98sdf'  # یک رشته طولانی و بی‌معنا

# ========== پیکربندی آپلود لوگو ==========
UPLOAD_FOLDER = 'static'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'svg'}
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# ========== لیست واحدها (بخش‌ها) ==========
UNIT_TYPES = [
    'پشتیبانی', 'ماشین آلات', 'کنترل کیفی', 'کارخانه', 'ایمنی',
    'معدن', 'نقشه برداری', 'فنی', 'ای تی', 'متفرقه',
    'پیمانکاران', 'برق', 'انبار', 'اداری', 'انتظامات',
    'اکتشافات استخراج', 'معدن جور'
]

# ========== توابع تاریخ شمسی ==========
def to_jalali(date_obj):
    if isinstance(date_obj, str):
        date_obj = datetime.datetime.strptime(date_obj, "%Y-%m-%d").date()
    return jdatetime.date.fromgregorian(date=date_obj).strftime("%Y/%m/%d")

def to_gregorian(jalali_str):
    try:
        year, month, day = map(int, jalali_str.split('/'))
        g_date = jdatetime.date(year, month, day).togregorian()
        return g_date.strftime("%Y-%m-%d")
    except:
        return None

# ========== مقداردهی اولیه دیتابیس ==========
def init_db():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    # جدول کاربران
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        username TEXT UNIQUE,
        password TEXT,
        unit_name TEXT,
        unit_type TEXT
    )''')

    # جدول انواع ماشین‌ها
    c.execute('''CREATE TABLE IF NOT EXISTS vehicle_types (
        id INTEGER PRIMARY KEY,
        name TEXT UNIQUE
    )''')

    # جدول آیتم‌های چک‌لیست با ستون status_options
    c.execute('''CREATE TABLE IF NOT EXISTS checklist_items (
        id INTEGER PRIMARY KEY,
        name TEXT UNIQUE,
        status_options TEXT
    )''')

    # جدول گزارشات اصلی
    c.execute('''CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY,
        unit_id INTEGER,
        report_date TEXT,
        plate1 TEXT,
        plate2 TEXT,
        plate3 TEXT,
        vehicle_type_id INTEGER,
        kilometers REAL,
        fuel_liters REAL DEFAULT 0,
        description TEXT,
        FOREIGN KEY(unit_id) REFERENCES users(id),
        FOREIGN KEY(vehicle_type_id) REFERENCES vehicle_types(id)
    )''')

    # جدول پاسخ‌های چک‌لیست
    c.execute('''CREATE TABLE IF NOT EXISTS report_checklist (
        report_id INTEGER,
        item_id INTEGER,
        status TEXT,
        action TEXT,
        PRIMARY KEY(report_id, item_id),
        FOREIGN KEY(report_id) REFERENCES reports(id),
        FOREIGN KEY(item_id) REFERENCES checklist_items(id)
    )''')

    # جدول تنظیمات (لوگو و متن‌های صفحه ورود)
    c.execute('''CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )''')

    # ===== دیتای پیش‌فرض =====
    # کاربران
    c.execute("INSERT OR IGNORE INTO users (id, username, password, unit_name, unit_type) VALUES (1, 'admin', '1234', 'مدیریت', 'اداری')")
    c.execute("INSERT OR IGNORE INTO users (id, username, password, unit_name, unit_type) VALUES (2, 'unit1', '1234', 'واحد تولید ۱', 'کارخانه')")
    c.execute("INSERT OR IGNORE INTO users (id, username, password, unit_name, unit_type) VALUES (3, 'unit2', '1234', 'واحد معدن ۱', 'معدن')")

    # انواع ماشین‌ها (پیش‌فرض)
    default_vehicles = ['پراید وانت', 'پراید', 'پژو', 'مزدا', 'پادرا', 'هایما', 'کاپرا', 'پاترول']
    for v in default_vehicles:
        c.execute("INSERT OR IGNORE INTO vehicle_types (name) VALUES (?)", (v,))

    # آیتم‌های چک‌لیست با گزینه‌های وضعیت اختصاصی
    default_items = [
        ('تجهیزات ایمنی', 'دارد,ندارد'),
        ('رادیاتور و جنت', 'سالم,معیوب,نیاز به تعویض'),
        ('روشنایی', 'سالم,معیوب'),
        ('سطح روغن موتور', 'فول,کم,خالی'),
        ('سطح روغن ترمز', 'فول,کم,خالی'),
        ('سطح روغن هیدرولیک', 'فول,کم,خالی'),
        ('میزان سوخت‌گیری (لیتر)', 'انجام شده,انجام نشده'),
        ('چرخ و لاستیک', 'سالم,نیاز به تعویض'),
        ('نظافت کابین و بدنه', 'انجام شده,انجام نشده'),
        ('وضعیت بدنه', 'سالم,خوردگی,به تازگی ضربه خورده')
    ]
    for name, opts in default_items:
        c.execute("INSERT OR IGNORE INTO checklist_items (name, status_options) VALUES (?, ?)", (name, opts))

    # تنظیمات پیش‌فرض صفحه ورود
    c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('login_title', '🔐 ورود به سامانه')")
    c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('login_subtitle', 'پیش‌فرض: admin / 1234  یا  unit1 / 1234')")
    c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('login_welcome', 'خوش آمدید! لطفاً وارد شوید.')")

    conn.commit()
    conn.close()

init_db()

# ========== دکوریتور ورود اجباری ==========
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('لطفاً ابتدا وارد شوید.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# ========== دریافت تنظیمات ==========
def get_setting(key):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key=?", (key,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else ''

def get_logo():
    return get_setting('logo')

# ========== صفحه لاگین ==========
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("SELECT id, unit_name, unit_type FROM users WHERE username=? AND password=?", (username, password))
        user = c.fetchone()
        conn.close()
        if user:
            session['user_id'] = user[0]
            session['unit_name'] = user[1]
            session['unit_type'] = user[2] if user[2] else 'سایر'
            session['username'] = username
            if username == 'admin':
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('index'))
        else:
            flash('نام کاربری یا رمز عبور اشتباه است!', 'danger')
            return redirect(url_for('login'))
    logo = get_logo()
    login_title = get_setting('login_title') or '🔐 ورود به سامانه'
    login_subtitle = get_setting('login_subtitle') or 'پیش‌فرض: admin / 1234  یا  unit1 / 1234'
    login_welcome = get_setting('login_welcome') or 'خوش آمدید! لطفاً وارد شوید.'
    return render_template_string(LOGIN_HTML, logo=logo, login_title=login_title, login_subtitle=login_subtitle, login_welcome=login_welcome)

# ========== صفحه ثبت گزارش ==========
@app.route('/', methods=['GET', 'POST'])
@login_required
def index():
    if session.get('username') == 'admin':
        return redirect(url_for('admin_dashboard'))

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    today_miladi = datetime.date.today().isoformat()
    c.execute("SELECT id FROM reports WHERE unit_id=? AND report_date=?", (session['user_id'], today_miladi))
    existing = c.fetchone()

    c.execute("SELECT id, name FROM vehicle_types ORDER BY name")
    vehicles = c.fetchall()
    c.execute("SELECT id, name, status_options FROM checklist_items ORDER BY name")
    items = c.fetchall()

    if request.method == 'POST':
        if existing:
            flash('شما امروز قبلاً گزارش خود را ثبت کرده‌اید!', 'warning')
            return redirect(url_for('index'))

        plate1 = request.form.get('plate1', '').strip()
        plate2 = request.form.get('plate2', '').strip()
        plate3 = request.form.get('plate3', '').strip()
        vehicle_id = request.form.get('vehicle_type_id')
        kilometers = request.form.get('kilometers', 0)
        fuel_liters = request.form.get('fuel_liters', 0)
        description = request.form.get('description', '')

        checklist_data = {}
        for item in items:
            item_id = item[0]
            item_name = item[1]
            if item_name == 'میزان سوخت‌گیری (لیتر)':
                status = request.form.get(f'fuel_status', '').strip()
                action = str(fuel_liters) if fuel_liters else ''
            else:
                status = request.form.get(f'status_{item_id}', '').strip()
                action = request.form.get(f'action_{item_id}', '').strip()
            checklist_data[item_id] = {'status': status, 'action': action}

        try:
            kilometers = float(kilometers) if kilometers else 0
            fuel_liters = float(fuel_liters) if fuel_liters else 0
        except:
            kilometers = 0
            fuel_liters = 0

        c.execute("""INSERT INTO reports 
                    (unit_id, report_date, plate1, plate2, plate3, vehicle_type_id, kilometers, fuel_liters, description)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                  (session['user_id'], today_miladi, plate1, plate2, plate3, vehicle_id, kilometers, fuel_liters, description))
        report_id = c.lastrowid

        for item_id, data in checklist_data.items():
            c.execute("INSERT INTO report_checklist (report_id, item_id, status, action) VALUES (?, ?, ?, ?)",
                      (report_id, item_id, data['status'], data['action']))

        conn.commit()
        flash('✅ گزارش شما با موفقیت ثبت شد.', 'success')
        conn.close()
        return redirect(url_for('index'))

    conn.close()
    today_jalali = to_jalali(datetime.date.today())
    logo = get_logo()
    return render_template_string(USER_FORM_HTML,
                                  existing=existing,
                                  today_jalali=today_jalali,
                                  unit_type=session.get('unit_type', ''),
                                  vehicles=vehicles,
                                  items=items,
                                  logo=logo)

# ========== پنل مدیریت ==========
@app.route('/admin')
@login_required
def admin_dashboard():
    if session.get('username') != 'admin':
        flash('دسترسی غیرمجاز!', 'danger')
        return redirect(url_for('index'))

    filter_date_from = request.args.get('date_from', '')
    filter_date_to = request.args.get('date_to', '')
    filter_unit = request.args.get('unit', '')
    filter_unit_type = request.args.get('unit_type', '')
    filter_vehicle = request.args.get('vehicle', '')

    date_from_miladi = to_gregorian(filter_date_from) if filter_date_from else None
    date_to_miladi = to_gregorian(filter_date_to) if filter_date_to else None

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    query = """
        SELECT reports.id, users.unit_name, users.unit_type, reports.report_date,
               reports.plate1, reports.plate2, reports.plate3,
               vehicle_types.name, reports.kilometers, reports.fuel_liters, reports.description
        FROM reports
        JOIN users ON reports.unit_id = users.id
        JOIN vehicle_types ON reports.vehicle_type_id = vehicle_types.id
        WHERE 1=1
    """
    params = []
    if date_from_miladi:
        query += " AND reports.report_date >= ?"
        params.append(date_from_miladi)
    if date_to_miladi:
        query += " AND reports.report_date <= ?"
        params.append(date_to_miladi)
    if filter_unit:
        query += " AND users.unit_name LIKE ?"
        params.append(f"%{filter_unit}%")
    if filter_unit_type:
        query += " AND users.unit_type = ?"
        params.append(filter_unit_type)
    if filter_vehicle:
        query += " AND vehicle_types.name LIKE ?"
        params.append(f"%{filter_vehicle}%")

    query += " ORDER BY reports.report_date DESC, reports.id DESC"
    c.execute(query, params)
    reports = c.fetchall()

    c.execute("SELECT unit_name FROM users WHERE username != 'admin' ORDER BY unit_name")
    units = [row[0] for row in c.fetchall()]

    conn.close()

    reports_display = []
    for r in reports:
        r_list = list(r)
        if r_list[3]:
            r_list[3] = to_jalali(r_list[3])
        reports_display.append(r_list)

    logo = get_logo()
    return render_template_string(ADMIN_HTML,
                                  reports=reports_display,
                                  units=units,
                                  unit_types=UNIT_TYPES,
                                  filter_date_from=filter_date_from,
                                  filter_date_to=filter_date_to,
                                  filter_unit=filter_unit,
                                  filter_unit_type=filter_unit_type,
                                  filter_vehicle=filter_vehicle,
                                  logo=logo)

# ========== مدیریت واحدها ==========
@app.route('/admin/units', methods=['GET', 'POST'])
@login_required
def manage_units():
    if session.get('username') != 'admin':
        flash('دسترسی غیرمجاز!', 'danger')
        return redirect(url_for('admin_dashboard'))

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        unit_name = request.form['unit_name']
        unit_type = request.form['unit_type']
        try:
            c.execute("INSERT INTO users (username, password, unit_name, unit_type) VALUES (?, ?, ?, ?)",
                      (username, password, unit_name, unit_type))
            conn.commit()
            flash(f'✅ واحد "{unit_name}" با موفقیت اضافه شد!', 'success')
        except sqlite3.IntegrityError:
            flash('⚠️ این نام کاربری یا نام واحد قبلاً وجود دارد!', 'danger')
        conn.close()
        return redirect(url_for('manage_units'))

    c.execute("SELECT id, username, unit_name, unit_type FROM users WHERE username != 'admin' ORDER BY unit_name")
    units = c.fetchall()
    conn.close()
    logo = get_logo()
    return render_template_string(UNITS_HTML, units=units, unit_types=UNIT_TYPES, logo=logo)

@app.route('/admin/delete_unit/<int:unit_id>')
@login_required
def delete_unit(unit_id):
    if session.get('username') != 'admin':
        flash('دسترسی غیرمجاز!', 'danger')
        return redirect(url_for('admin_dashboard'))

    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("DELETE FROM reports WHERE unit_id=?", (unit_id,))
    c.execute("DELETE FROM users WHERE id=? AND username != 'admin'", (unit_id,))
    conn.commit()
    conn.close()
    flash('✅ واحد با موفقیت حذف شد!', 'success')
    return redirect(url_for('manage_units'))

# ========== مدیریت ماشین‌ها ==========
@app.route('/admin/vehicles', methods=['GET', 'POST'])
@login_required
def manage_vehicles():
    if session.get('username') != 'admin':
        flash('دسترسی غیرمجاز!', 'danger')
        return redirect(url_for('admin_dashboard'))

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    if request.method == 'POST':
        name = request.form['name'].strip()
        if name:
            try:
                c.execute("INSERT INTO vehicle_types (name) VALUES (?)", (name,))
                conn.commit()
                flash(f'✅ ماشین "{name}" اضافه شد.', 'success')
            except sqlite3.IntegrityError:
                flash('⚠️ این ماشین قبلاً وجود دارد.', 'danger')
        conn.close()
        return redirect(url_for('manage_vehicles'))

    c.execute("SELECT id, name FROM vehicle_types ORDER BY name")
    vehicles = c.fetchall()
    conn.close()
    logo = get_logo()
    return render_template_string(VEHICLES_HTML, vehicles=vehicles, logo=logo)

@app.route('/admin/delete_vehicle/<int:vehicle_id>')
@login_required
def delete_vehicle(vehicle_id):
    if session.get('username') != 'admin':
        flash('دسترسی غیرمجاز!', 'danger')
        return redirect(url_for('admin_dashboard'))

    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("DELETE FROM vehicle_types WHERE id=?", (vehicle_id,))
    conn.commit()
    conn.close()
    flash('✅ ماشین با موفقیت حذف شد!', 'success')
    return redirect(url_for('manage_vehicles'))

# ========== مدیریت آیتم‌های چک‌لیست ==========
@app.route('/admin/checklist', methods=['GET', 'POST'])
@login_required
def manage_checklist():
    if session.get('username') != 'admin':
        flash('دسترسی غیرمجاز!', 'danger')
        return redirect(url_for('admin_dashboard'))

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    if request.method == 'POST':
        name = request.form['name'].strip()
        status_options = request.form.get('status_options', '').strip()
        if name:
            try:
                c.execute("INSERT INTO checklist_items (name, status_options) VALUES (?, ?)", (name, status_options))
                conn.commit()
                flash(f'✅ آیتم "{name}" اضافه شد.', 'success')
            except sqlite3.IntegrityError:
                flash('⚠️ این آیتم قبلاً وجود دارد.', 'danger')
        conn.close()
        return redirect(url_for('manage_checklist'))

    c.execute("SELECT id, name, status_options FROM checklist_items ORDER BY name")
    items = c.fetchall()
    conn.close()
    logo = get_logo()
    return render_template_string(CHECKLIST_HTML, items=items, logo=logo)

@app.route('/admin/delete_checklist/<int:item_id>')
@login_required
def delete_checklist(item_id):
    if session.get('username') != 'admin':
        flash('دسترسی غیرمجاز!', 'danger')
        return redirect(url_for('admin_dashboard'))

    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("DELETE FROM checklist_items WHERE id=?", (item_id,))
    conn.commit()
    conn.close()
    flash('✅ آیتم با موفقیت حذف شد!', 'success')
    return redirect(url_for('manage_checklist'))

# ========== مدیریت متن صفحه ورود ==========
@app.route('/admin/login_settings', methods=['GET', 'POST'])
@login_required
def login_settings():
    if session.get('username') != 'admin':
        flash('دسترسی غیرمجاز!', 'danger')
        return redirect(url_for('admin_dashboard'))

    if request.method == 'POST':
        title = request.form.get('login_title', '').strip()
        subtitle = request.form.get('login_subtitle', '').strip()
        welcome = request.form.get('login_welcome', '').strip()
        
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('login_title', ?)", (title,))
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('login_subtitle', ?)", (subtitle,))
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('login_welcome', ?)", (welcome,))
        conn.commit()
        conn.close()
        flash('✅ متن صفحه ورود با موفقیت به‌روزرسانی شد!', 'success')
        return redirect(url_for('login_settings'))

    login_title = get_setting('login_title') or '🔐 ورود به سامانه'
    login_subtitle = get_setting('login_subtitle') or 'پیش‌فرض: admin / 1234  یا  unit1 / 1234'
    login_welcome = get_setting('login_welcome') or 'خوش آمدید! لطفاً وارد شوید.'
    logo = get_logo()
    return render_template_string(LOGIN_SETTINGS_HTML, 
                                  login_title=login_title, 
                                  login_subtitle=login_subtitle, 
                                  login_welcome=login_welcome,
                                  logo=logo)

# ========== آپلود لوگو ==========
@app.route('/admin/logo', methods=['GET', 'POST'])
@login_required
def upload_logo():
    if session.get('username') != 'admin':
        flash('دسترسی غیرمجاز!', 'danger')
        return redirect(url_for('admin_dashboard'))

    if request.method == 'POST':
        if 'logo' not in request.files:
            flash('هیچ فایلی انتخاب نشده.', 'danger')
            return redirect(url_for('upload_logo'))

        file = request.files['logo']
        if file.filename == '':
            flash('هیچ فایلی انتخاب نشده.', 'danger')
            return redirect(url_for('upload_logo'))

        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)

            conn = sqlite3.connect('database.db')
            c = conn.cursor()
            c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('logo', ?)", (filepath,))
            conn.commit()
            conn.close()
            flash('✅ لوگو با موفقیت آپلود شد.', 'success')
        else:
            flash('فرمت فایل مجاز نیست (png, jpg, jpeg, gif, svg).', 'danger')
        return redirect(url_for('upload_logo'))

    logo = get_logo()
    return render_template_string(LOGO_HTML, logo=logo)

# ========== خروجی اکسل ==========
@app.route('/admin/export')
@login_required
def export_csv():
    if session.get('username') != 'admin':
        return "دسترسی غیرمجاز", 403

    filter_date_from = request.args.get('date_from', '')
    filter_date_to = request.args.get('date_to', '')
    filter_unit = request.args.get('unit', '')
    filter_unit_type = request.args.get('unit_type', '')
    filter_vehicle = request.args.get('vehicle', '')

    date_from_miladi = to_gregorian(filter_date_from) if filter_date_from else None
    date_to_miladi = to_gregorian(filter_date_to) if filter_date_to else None

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("SELECT id, name FROM checklist_items ORDER BY name")
    items = c.fetchall()
    item_ids = [item[0] for item in items]
    item_names = [item[1] for item in items]

    query = """
        SELECT users.unit_name, users.unit_type, reports.report_date,
               reports.plate1, reports.plate2, reports.plate3,
               vehicle_types.name, reports.kilometers, reports.fuel_liters, reports.description,
               reports.id
        FROM reports
        JOIN users ON reports.unit_id = users.id
        JOIN vehicle_types ON reports.vehicle_type_id = vehicle_types.id
        WHERE 1=1
    """
    params = []
    if date_from_miladi:
        query += " AND reports.report_date >= ?"
        params.append(date_from_miladi)
    if date_to_miladi:
        query += " AND reports.report_date <= ?"
        params.append(date_to_miladi)
    if filter_unit:
        query += " AND users.unit_name LIKE ?"
        params.append(f"%{filter_unit}%")
    if filter_unit_type:
        query += " AND users.unit_type = ?"
        params.append(filter_unit_type)
    if filter_vehicle:
        query += " AND vehicle_types.name LIKE ?"
        params.append(f"%{filter_vehicle}%")

    query += " ORDER BY reports.report_date DESC"
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()

    headers = ['واحد', 'نوع واحد', 'تاریخ (شمسی)', 'پلاک (۲ رقمی)', 'پلاک (۳ رقمی)', 'پلاک (۲ رقمی)',
               'نوع ماشین', 'کیلومتر', 'توضیحات']
    for name in item_names:
        if name == 'میزان سوخت‌گیری (لیتر)':
            headers.append(f'{name} - وضعیت')
            headers.append(f'{name} - مقدار (لیتر)')
        else:
            headers.append(f'{name} - وضعیت')
            headers.append(f'{name} - اقدام')

    output = io.StringIO()
    writer = csv.writer(output, delimiter=';')
    writer.writerow(headers)

    for row in rows:
        report_id = row[10]
        fuel_liters = row[8]

        conn2 = sqlite3.connect('database.db')
        c2 = conn2.cursor()
        checklist_map = {}
        for item_id in item_ids:
            c2.execute("SELECT status, action FROM report_checklist WHERE report_id=? AND item_id=?", (report_id, item_id))
            res = c2.fetchone()
            if res:
                checklist_map[item_id] = {'status': res[0] or '', 'action': res[1] or ''}
            else:
                checklist_map[item_id] = {'status': '', 'action': ''}
        conn2.close()

        row_list = list(row[:10])
        if row_list[2]:
            row_list[2] = to_jalali(row_list[2])
        for item in items:
            item_id = item[0]
            item_name = item[1]
            if item_name == 'میزان سوخت‌گیری (لیتر)':
                status = checklist_map.get(item_id, {}).get('status', '')
                row_list.append(status)
                row_list.append(fuel_liters if fuel_liters else '')
            else:
                status = checklist_map.get(item_id, {}).get('status', '')
                action = checklist_map.get(item_id, {}).get('action', '')
                row_list.append(status)
                row_list.append(action)
        writer.writerow(row_list)

    return Response(output.getvalue().encode('utf-8-sig'),
                    mimetype='text/csv; charset=utf-8',
                    headers={"Content-Disposition": "attachment;filename=reports_export.csv"})

# ========== خروج ==========
@app.route('/logout')
def logout():
    session.clear()
    flash('شما خارج شدید.', 'info')
    return redirect(url_for('login'))

# =============================================================
# ==================== HTML ====================================
# =============================================================

LOGIN_HTML = '''
<!DOCTYPE html>
<html dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ login_title }}</title>
    <style>
        *{box-sizing:border-box;margin:0;padding:0}
        body{font-family:Tahoma,sans-serif;background:#f0f2f5;display:flex;justify-content:center;align-items:center;min-height:100vh;padding:15px}
        .container{background:#fff;padding:30px 25px;border-radius:12px;box-shadow:0 4px 20px rgba(0,0,0,0.1);width:100%;max-width:400px;text-align:center}
        .logo{max-width:150px;margin-bottom:15px}
        h2{color:#1a73e8;margin-bottom:5px;font-size:24px}
        .welcome{color:#555;font-size:15px;margin-bottom:20px}
        label{display:block;margin-bottom:5px;font-weight:bold;font-size:14px;text-align:right}
        input[type="text"],input[type="password"]{width:100%;padding:12px;border:1px solid #ddd;border-radius:8px;margin-bottom:20px;font-size:16px}
        button{width:100%;padding:14px;background:#1a73e8;color:#fff;border:none;border-radius:8px;font-size:18px;cursor:pointer}
        .alert{padding:10px;border-radius:6px;margin-bottom:15px;font-size:14px}
        .alert-danger{background:#f8d7da;color:#721c24;border:1px solid #f5c6cb}
        .alert-success{background:#d4edda;color:#155724;border:1px solid #c3e6cb}
        .alert-warning{background:#fff3cd;color:#856404;border:1px solid #ffeeba}
        .alert-info{background:#d1ecf1;color:#0c5460;border:1px solid #bee5eb}
        .subtitle{font-size:12px;color:#888;margin-top:15px}
    </style>
</head>
<body>
<div class="container">
    {% if logo %}<img src="/{{ logo }}" class="logo" alt="لوگو">{% endif %}
    <h2>{{ login_title }}</h2>
    <div class="welcome">{{ login_welcome }}</div>
    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <div class="alert alert-{{ category }}">{{ message }}</div>
        {% endfor %}
    {% endwith %}
    <form method="post">
        <label>نام کاربری</label>
        <input type="text" name="username" required placeholder="نام کاربری">
        <label>رمز عبور</label>
        <input type="password" name="password" required placeholder="رمز عبور">
        <button type="submit">ورود</button>
    </form>
    <div class="subtitle">{{ login_subtitle }}</div>
</div>
</body>
</html>
'''

USER_FORM_HTML = '''
<!DOCTYPE html>
<html dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ثبت گزارش</title>
    <style>
        *{box-sizing:border-box;margin:0;padding:0}
        body{font-family:Tahoma,sans-serif;background:#f0f2f5;padding:15px}
        .container{max-width:900px;margin:0 auto;background:#fff;padding:20px;border-radius:12px;box-shadow:0 4px 20px rgba(0,0,0,0.1)}
        .logo{max-width:120px;display:block;margin:0 auto 10px}
        h2{color:#1a73e8;text-align:center;margin-bottom:5px}
        .sub-info{text-align:center;color:#555;margin-bottom:20px;font-size:14px}
        label{display:block;margin:10px 0 4px 0;font-weight:bold;font-size:14px}
        input,select,textarea{width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:14px}
        input[type="number"]{-moz-appearance:textfield}
        .plate-group{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
        .plate-group input{width:70px;text-align:center;font-size:18px}
        .plate-group span{font-size:20px;font-weight:bold;color:#333}
        .checklist-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:10px 0}
        .checklist-item{background:#f9f9f9;padding:10px 12px;border-radius:6px;border:1px solid #eee}
        .checklist-item .item-name{font-weight:bold;display:block;margin-bottom:5px;font-size:14px}
        .checklist-item select{width:100%;padding:5px;border-radius:4px;border:1px solid #ddd;margin-bottom:4px}
        .checklist-item input{width:100%;padding:5px;border-radius:4px;border:1px solid #ddd;font-size:12px}
        .fuel-special{background:#e3f2fd;border:2px solid #1a73e8}
        button{width:100%;padding:14px;background:#28a745;color:#fff;border:none;border-radius:8px;font-size:18px;cursor:pointer;margin-top:20px}
        .alert{padding:12px;border-radius:6px;margin-bottom:15px;font-size:14px}
        .alert-success{background:#d4edda;color:#155724;border:1px solid #c3e6cb}
        .alert-danger{background:#f8d7da;color:#721c24;border:1px solid #f5c6cb}
        .alert-warning{background:#fff3cd;color:#856404;border:1px solid #ffeeba}
        .alert-info{background:#d1ecf1;color:#0c5460;border:1px solid #bee5eb}
        .logout{text-align:center;margin-top:20px}
        .logout a{color:#dc3545;text-decoration:none}
        hr{margin:20px 0;border:1px dashed #eee}
        @media (max-width:600px){.checklist-grid{grid-template-columns:1fr}.plate-group input{width:55px}}
    </style>
</head>
<body>
<div class="container">
    {% if logo %}<img src="/{{ logo }}" class="logo" alt="لوگو">{% endif %}
    <h2>📝 گزارش روزانه</h2>
    <div class="sub-info">
        👤 {{ session.unit_name }} | 🏢 {{ session.unit_type }} | 📅 {{ today_jalali }}
    </div>

    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <div class="alert alert-{{ category }}">{{ message }}</div>
        {% endfor %}
    {% endwith %}

    {% if existing %}
        <div class="alert alert-info">✅ شما امروز گزارش خود را ثبت کرده‌اید. ثبت مجدد از فردا امکان‌پذیر است.</div>
    {% else %}
        <form method="post">
            <label>🚗 شماره پلاک</label>
            <div class="plate-group">
                <input type="text" name="plate1" maxlength="2" placeholder="۱۲" required pattern="[0-9]{2}">
                <span>-</span>
                <input type="text" name="plate2" maxlength="3" placeholder="۵۸۹" required pattern="[0-9]{3}">
                <span>-</span>
                <input type="text" name="plate3" maxlength="2" placeholder="۳۴" required pattern="[0-9]{2}">
            </div>

            <label>🚜 نوع ماشین</label>
            <select name="vehicle_type_id" required>
                <option value="">-- انتخاب کنید --</option>
                {% for v in vehicles %}
                    <option value="{{ v[0] }}">{{ v[1] }}</option>
                {% endfor %}
            </select>

            <label>📏 کیلومتر ماشین (عدد)</label>
            <input type="number" step="0.1" name="kilometers" placeholder="مثلاً 1250.5">

            <hr>
            <label>🔧 بازرسی‌های فنی</label>
            <div class="checklist-grid">
                {% for item in items %}
                    {% if item[1] == 'میزان سوخت‌گیری (لیتر)' %}
                        <div class="checklist-item fuel-special">
                            <span class="item-name">{{ item[1] }}</span>
                            <select name="fuel_status">
                                <option value="">-- وضعیت --</option>
                                <option value="انجام شده">انجام شده</option>
                                <option value="انجام نشده">انجام نشده</option>
                            </select>
                            <input type="number" name="fuel_liters" step="1" min="0" placeholder="مقدار (لیتر)" style="margin-top:4px;">
                        </div>
                    {% else %}
                        <div class="checklist-item">
                            <span class="item-name">{{ item[1] }}</span>
                            <select name="status_{{ item[0] }}">
                                <option value="">-- وضعیت --</option>
                                {% for opt in item[2].split(',') %}
                                    <option value="{{ opt }}">{{ opt }}</option>
                                {% endfor %}
                            </select>
                            <input type="text" name="action_{{ item[0] }}" placeholder="اقدام انجام‌شده...">
                        </div>
                    {% endif %}
                {% endfor %}
            </div>

            <label>📝 توضیحات تکمیلی</label>
            <textarea name="description" rows="2" placeholder="هر نکته اضافه..."></textarea>

            <button type="submit">✅ ثبت گزارش</button>
        </form>
    {% endif %}
    <div class="logout"><a href="/logout">🚪 خروج</a></div>
</div>
</body>
</html>
'''

ADMIN_HTML = '''
<!DOCTYPE html>
<html dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>پنل مدیریت</title>
    <style>
        *{box-sizing:border-box}
        body{font-family:Tahoma,sans-serif;background:#f0f2f5;margin:15px}
        .container{max-width:100%;overflow-x:auto;background:#fff;padding:20px;border-radius:12px;box-shadow:0 4px 20px rgba(0,0,0,0.1)}
        h2{color:#1a73e8;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center}
        .links a{margin:0 8px;color:#1a73e8;text-decoration:none;font-size:14px}
        .filter-box{background:#f8f9fa;padding:15px;border-radius:8px;margin:15px 0}
        .filter-box form{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
        .filter-box input,.filter-box select{padding:8px;border:1px solid #ddd;border-radius:6px;flex:1;min-width:120px}
        .filter-box button{padding:8px 20px;background:#1a73e8;color:#fff;border:none;border-radius:6px;cursor:pointer}
        .filter-box a{color:#dc3545;margin-right:10px}
        .btn-export{background:#28a745;color:#fff;padding:8px 20px;border-radius:6px;text-decoration:none;display:inline-block;margin:10px 0}
        table{width:100%;border-collapse:collapse;font-size:13px;min-width:600px}
        th{background:#1a73e8;color:#fff;padding:8px 5px;text-align:center;white-space:nowrap}
        td{padding:8px 5px;border-bottom:1px solid #eee;text-align:center}
        tr:hover{background:#f5f5f5}
        .empty{text-align:center;color:#888;padding:30px}
        .alert{padding:10px;border-radius:6px;margin-bottom:15px}
        .alert-success{background:#d4edda;color:#155724;border:1px solid #c3e6cb}
        .alert-danger{background:#f8d7da;color:#721c24;border:1px solid #f5c6cb}
        .alert-warning{background:#fff3cd;color:#856404;border:1px solid #ffeeba}
        .alert-info{background:#d1ecf1;color:#0c5460;border:1px solid #bee5eb}
        @media (max-width:600px){.filter-box form{flex-direction:column}}
    </style>
</head>
<body>
<div class="container">
    <h2>
        <span>📊 پنل مدیریت</span>
        <span style="font-size:14px;">
            <a href="/admin/units">👥 واحدها</a> |
            <a href="/admin/vehicles">🚗 ماشین‌ها</a> |
            <a href="/admin/checklist">✅ چک‌لیست</a> |
            <a href="/admin/login_settings">📝 متن ورود</a> |
            <a href="/admin/logo">🖼 لوگو</a> |
            <a href="/logout" style="color:#dc3545;">خروج</a>
        </span>
    </h2>

    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <div class="alert alert-{{ category }}">{{ message }}</div>
        {% endfor %}
    {% endwith %}

    <div class="filter-box">
        <form method="get" action="/admin">
            <input type="text" name="date_from" placeholder="از تاریخ (شمسی)" value="{{ filter_date_from }}">
            <input type="text" name="date_to" placeholder="تا تاریخ (شمسی)" value="{{ filter_date_to }}">
            <input type="text" name="unit" placeholder="نام واحد" value="{{ filter_unit }}">
            <select name="unit_type">
                <option value="">همه واحدها</option>
                {% for ut in unit_types %}
                    <option value="{{ ut }}" {% if ut == filter_unit_type %}selected{% endif %}>{{ ut }}</option>
                {% endfor %}
            </select>
            <input type="text" name="vehicle" placeholder="نام ماشین" value="{{ filter_vehicle }}">
            <button type="submit">🔍 فیلتر</button>
            <a href="/admin">پاک کردن</a>
        </form>
    </div>

    <a href="/admin/export?date_from={{ filter_date_from }}&date_to={{ filter_date_to }}&unit={{ filter_unit }}&unit_type={{ filter_unit_type }}&vehicle={{ filter_vehicle }}" class="btn-export">⬇️ دانلود اکسل (CSV)</a>

    <div style="overflow-x:auto;">
        <table>
            <thead>
                <tr>
                    <th>#</th><th>واحد</th><th>نوع</th><th>تاریخ</th>
                    <th>پلاک</th><th>ماشین</th><th>کیلومتر</th><th>سوخت (لیتر)</th><th>توضیحات</th>
                </tr>
            </thead>
            <tbody>
                {% if reports %}
                    {% for row in reports %}
                    <tr>
                        <td>{{ row[0] }}</td>
                        <td>{{ row[1] }}</td>
                        <td>{{ row[2] }}</td>
                        <td>{{ row[3] }}</td>
                        <td>{{ row[4] }}-{{ row[5] }}-{{ row[6] }}</td>
                        <td>{{ row[7] }}</td>
                        <td>{{ row[8] or '-' }}</td>
                        <td>{{ row[9] or '-' }}</td>
                        <td>{{ row[10] or '-' }}</td>
                    </tr>
                    {% endfor %}
                {% else %}
                    <tr><td colspan="9" class="empty">هیچ گزارشی یافت نشد</td></tr>
                {% endif %}
            </tbody>
        </table>
    </div>
</div>
</body>
</html>
'''

UNITS_HTML = '''
<!DOCTYPE html>
<html dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>مدیریت واحدها</title>
    <style>
        *{box-sizing:border-box}
        body{font-family:Tahoma,sans-serif;background:#f0f2f5;margin:15px}
        .container{max-width:700px;margin:0 auto;background:#fff;padding:20px;border-radius:12px;box-shadow:0 4px 20px rgba(0,0,0,0.1)}
        .logo{max-width:100px;display:block;margin:0 auto 10px}
        h2{color:#1a73e8;display:flex;justify-content:space-between;flex-wrap:wrap}
        .form-box{background:#f8f9fa;padding:20px;border-radius:8px;margin:15px 0}
        .form-box input,.form-box select{width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;margin-bottom:10px}
        .form-box button{background:#28a745;color:#fff;border:none;padding:12px;border-radius:6px;width:100%;font-size:16px;cursor:pointer}
        table{width:100%;border-collapse:collapse;margin-top:15px}
        th{background:#1a73e8;color:#fff;padding:10px}
        td{padding:10px;border-bottom:1px solid #eee;text-align:center}
        .btn-delete{background:#dc3545;color:#fff;padding:4px 12px;border-radius:4px;text-decoration:none}
        .alert{padding:10px;border-radius:6px;margin-bottom:15px}
        .alert-success{background:#d4edda;color:#155724;border:1px solid #c3e6cb}
        .alert-danger{background:#f8d7da;color:#721c24;border:1px solid #f5c6cb}
        .alert-warning{background:#fff3cd;color:#856404;border:1px solid #ffeeba}
    </style>
</head>
<body>
<div class="container">
    {% if logo %}<img src="/{{ logo }}" class="logo" alt="لوگو">{% endif %}
    <h2>👥 مدیریت واحدها <a href="/admin" style="font-size:16px;">🔙 بازگشت</a></h2>

    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <div class="alert alert-{{ category }}">{{ message }}</div>
        {% endfor %}
    {% endwith %}

    <div class="form-box">
        <h3>➕ افزودن واحد جدید</h3>
        <form method="post">
            <input type="text" name="username" placeholder="نام کاربری" required>
            <input type="text" name="password" placeholder="رمز عبور" required>
            <input type="text" name="unit_name" placeholder="نام واحد" required>
            <select name="unit_type" required>
                <option value="">-- نوع واحد --</option>
                {% for ut in unit_types %}
                    <option value="{{ ut }}">{{ ut }}</option>
                {% endfor %}
            </select>
            <button type="submit">افزودن</button>
        </form>
    </div>

    <h3>📋 لیست واحدها</h3>
    {% if units %}
    <table>
        <tr><th>#</th><th>کاربری</th><th>نام واحد</th><th>نوع</th><th>عملیات</th></tr>
        {% for u in units %}
        <tr>
            <td>{{ u[0] }}</td>
            <td>{{ u[1] }}</td>
            <td>{{ u[2] }}</td>
            <td>{{ u[3] or '-' }}</td>
            <td><a href="/admin/delete_unit/{{ u[0] }}" class="btn-delete" onclick="return confirm('حذف شود؟')">🗑️</a></td>
        </tr>
        {% endfor %}
    </table>
    {% else %}
        <p style="text-align:center;color:#888;">هیچ واحدی ثبت نشده</p>
    {% endif %}
</div>
</body>
</html>
'''

VEHICLES_HTML = '''
<!DOCTYPE html>
<html dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>مدیریت ماشین‌ها</title>
    <style>
        *{box-sizing:border-box}
        body{font-family:Tahoma,sans-serif;background:#f0f2f5;margin:15px}
        .container{max-width:600px;margin:0 auto;background:#fff;padding:20px;border-radius:12px;box-shadow:0 4px 20px rgba(0,0,0,0.1)}
        .logo{max-width:100px;display:block;margin:0 auto 10px}
        h2{color:#1a73e8}
        .form-box{background:#f8f9fa;padding:20px;border-radius:8px;margin:15px 0}
        .form-box input{width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;margin-bottom:10px}
        .form-box button{background:#28a745;color:#fff;border:none;padding:12px;border-radius:6px;width:100%;font-size:16px;cursor:pointer}
        table{width:100%;border-collapse:collapse;margin-top:15px}
        th{background:#1a73e8;color:#fff;padding:10px}
        td{padding:10px;border-bottom:1px solid #eee;text-align:center}
        .btn-delete{background:#dc3545;color:#fff;padding:4px 12px;border-radius:4px;text-decoration:none}
        .alert{padding:10px;border-radius:6px;margin-bottom:15px}
        .alert-success{background:#d4edda;color:#155724;border:1px solid #c3e6cb}
        .alert-danger{background:#f8d7da;color:#721c24;border:1px solid #f5c6cb}
    </style>
</head>
<body>
<div class="container">
    {% if logo %}<img src="/{{ logo }}" class="logo" alt="لوگو">{% endif %}
    <h2>🚗 مدیریت ماشین‌ها <a href="/admin" style="font-size:14px;">🔙 بازگشت</a></h2>

    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <div class="alert alert-{{ category }}">{{ message }}</div>
        {% endfor %}
    {% endwith %}

    <div class="form-box">
        <h3>➕ افزودن ماشین جدید</h3>
        <form method="post">
            <input type="text" name="name" placeholder="نام ماشین (مثلاً تویوتا)" required>
            <button type="submit">افزودن</button>
        </form>
    </div>

    <h3>📋 لیست ماشین‌ها</h3>
    {% if vehicles %}
    <table>
        <tr><th>#</th><th>نام</th><th>عملیات</th></tr>
        {% for v in vehicles %}
        <tr>
            <td>{{ v[0] }}</td>
            <td>{{ v[1] }}</td>
            <td><a href="/admin/delete_vehicle/{{ v[0] }}" class="btn-delete" onclick="return confirm('حذف شود؟')">🗑️</a></td>
        </tr>
        {% endfor %}
    </table>
    {% else %}
        <p style="text-align:center;color:#888;">هیچ ماشینی ثبت نشده</p>
    {% endif %}
</div>
</body>
</html>
'''

CHECKLIST_HTML = '''
<!DOCTYPE html>
<html dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>مدیریت چک‌لیست</title>
    <style>
        *{box-sizing:border-box}
        body{font-family:Tahoma,sans-serif;background:#f0f2f5;margin:15px}
        .container{max-width:700px;margin:0 auto;background:#fff;padding:20px;border-radius:12px;box-shadow:0 4px 20px rgba(0,0,0,0.1)}
        .logo{max-width:100px;display:block;margin:0 auto 10px}
        h2{color:#1a73e8}
        .form-box{background:#f8f9fa;padding:20px;border-radius:8px;margin:15px 0}
        .form-box input{width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;margin-bottom:10px}
        .form-box button{background:#28a745;color:#fff;border:none;padding:12px;border-radius:6px;width:100%;font-size:16px;cursor:pointer}
        table{width:100%;border-collapse:collapse;margin-top:15px}
        th{background:#1a73e8;color:#fff;padding:10px}
        td{padding:10px;border-bottom:1px solid #eee;text-align:center}
        .btn-delete{background:#dc3545;color:#fff;padding:4px 12px;border-radius:4px;text-decoration:none}
        .alert{padding:10px;border-radius:6px;margin-bottom:15px}
        .alert-success{background:#d4edda;color:#155724;border:1px solid #c3e6cb}
        .alert-danger{background:#f8d7da;color:#721c24;border:1px solid #f5c6cb}
        .hint{font-size:12px;color:#888;margin-top:5px}
    </style>
</head>
<body>
<div class="container">
    {% if logo %}<img src="/{{ logo }}" class="logo" alt="لوگو">{% endif %}
    <h2>✅ مدیریت چک‌لیست <a href="/admin" style="font-size:14px;">🔙 بازگشت</a></h2>

    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <div class="alert alert-{{ category }}">{{ message }}</div>
        {% endfor %}
    {% endwith %}

    <div class="form-box">
        <h3>➕ افزودن آیتم جدید</h3>
        <form method="post">
            <input type="text" name="name" placeholder="نام آیتم (مثلاً روغن ترمز)" required>
            <input type="text" name="status_options" placeholder="گزینه‌های وضعیت (مثلاً سالم,معیوب,نیاز به تعویض)">
            <div class="hint">گزینه‌ها را با کاما (,) از هم جدا کنید. برای آیتم سوخت، نام دقیقاً "میزان سوخت‌گیری (لیتر)" باشد.</div>
            <button type="submit">افزودن</button>
        </form>
    </div>

    <h3>📋 لیست آیتم‌ها</h3>
    {% if items %}
    <table>
        <tr><th>#</th><th>نام</th><th>گزینه‌های وضعیت</th><th>عملیات</th></tr>
        {% for item in items %}
        <tr>
            <td>{{ item[0] }}</td>
            <td>{{ item[1] }}</td>
            <td>{{ item[2] or '-' }}</td>
            <td><a href="/admin/delete_checklist/{{ item[0] }}" class="btn-delete" onclick="return confirm('حذف شود؟')">🗑️</a></td>
        </tr>
        {% endfor %}
    </table>
    {% else %}
        <p style="text-align:center;color:#888;">هیچ آیتمی ثبت نشده</p>
    {% endif %}
</div>
</body>
</html>
'''

LOGIN_SETTINGS_HTML = '''
<!DOCTYPE html>
<html dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>مدیریت متن ورود</title>
    <style>
        *{box-sizing:border-box}
        body{font-family:Tahoma,sans-serif;background:#f0f2f5;margin:15px}
        .container{max-width:600px;margin:0 auto;background:#fff;padding:20px;border-radius:12px;box-shadow:0 4px 20px rgba(0,0,0,0.1)}
        .logo{max-width:100px;display:block;margin:0 auto 10px}
        h2{color:#1a73e8}
        .form-box{background:#f8f9fa;padding:20px;border-radius:8px;margin:15px 0}
        .form-box label{display:block;margin:10px 0 4px 0;font-weight:bold}
        .form-box input,.form-box textarea{width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;margin-bottom:5px}
        .form-box button{background:#28a745;color:#fff;border:none;padding:12px;border-radius:6px;width:100%;font-size:16px;cursor:pointer}
        .alert{padding:10px;border-radius:6px;margin-bottom:15px}
        .alert-success{background:#d4edda;color:#155724;border:1px solid #c3e6cb}
        .alert-danger{background:#f8d7da;color:#721c24;border:1px solid #f5c6cb}
    </style>
</head>
<body>
<div class="container">
    {% if logo %}<img src="/{{ logo }}" class="logo" alt="لوگو">{% endif %}
    <h2>📝 مدیریت متن صفحه ورود <a href="/admin" style="font-size:14px;">🔙 بازگشت</a></h2>

    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <div class="alert alert-{{ category }}">{{ message }}</div>
        {% endfor %}
    {% endwith %}

    <div class="form-box">
        <form method="post">
            <label>عنوان صفحه</label>
            <input type="text" name="login_title" value="{{ login_title }}" placeholder="عنوان اصلی">
            
            <label>زیرنویس (پایین صفحه)</label>
            <input type="text" name="login_subtitle" value="{{ login_subtitle }}" placeholder="متن زیرین">
            
            <label>پیام خوش‌آمدگویی</label>
            <input type="text" name="login_welcome" value="{{ login_welcome }}" placeholder="متن بالای فرم">
            
            <button type="submit">💾 ذخیره تغییرات</button>
        </form>
    </div>
</div>
</body>
</html>
'''

LOGO_HTML = '''
<!DOCTYPE html>
<html dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>آپلود لوگو</title>
    <style>
        *{box-sizing:border-box}
        body{font-family:Tahoma,sans-serif;background:#f0f2f5;margin:15px}
        .container{max-width:500px;margin:0 auto;background:#fff;padding:20px;border-radius:12px;box-shadow:0 4px 20px rgba(0,0,0,0.1)}
        h2{color:#1a73e8}
        .form-box{background:#f8f9fa;padding:20px;border-radius:8px;margin:15px 0}
        .form-box input[type="file"]{display:block;margin-bottom:15px}
        .form-box button{background:#28a745;color:#fff;border:none;padding:12px 20px;border-radius:6px;cursor:pointer;font-size:16px}
        .current-logo{text-align:center;margin:15px 0}
        .current-logo img{max-width:200px;border:1px solid #ddd;border-radius:8px;padding:5px}
        .alert{padding:10px;border-radius:6px;margin-bottom:15px}
        .alert-success{background:#d4edda;color:#155724;border:1px solid #c3e6cb}
        .alert-danger{background:#f8d7da;color:#721c24;border:1px solid #f5c6cb}
    </style>
</head>
<body>
<div class="container">
    <h2>🖼 آپلود لوگو <a href="/admin" style="font-size:14px;">🔙 بازگشت</a></h2>

    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <div class="alert alert-{{ category }}">{{ message }}</div>
        {% endfor %}
    {% endwith %}

    <div class="form-box">
        <form method="post" enctype="multipart/form-data">
            <input type="file" name="logo" accept=".png,.jpg,.jpeg,.gif,.svg" required>
            <button type="submit">آپلود لوگو</button>
        </form>
    </div>

    {% if logo %}
        <div class="current-logo">
            <h4>لوگو فعلی:</h4>
            <img src="/{{ logo }}" alt="لوگو">
        </div>
    {% endif %}
</div>
</body>
</html>
'''

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)