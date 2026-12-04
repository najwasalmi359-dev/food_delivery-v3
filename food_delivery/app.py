from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
app.secret_key = 'kunci_rahasia_aplikasi_makanan'  # Ganti dengan string acak saat produksi
DB_NAME = 'food_delivery.db'


def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


@app.template_filter('rupiah')
def format_rupiah(value):
    try:
        return f"Rp {int(value):,}".replace(",", ".")
    except (ValueError, TypeError):
        return value


def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Tabel Users
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            alamat TEXT NOT NULL
        )
    ''')

    # Tabel Menu Makanan
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS menus (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nama TEXT NOT NULL,
            harga INTEGER NOT NULL,
            deskripsi TEXT
        )
    ''')

    # Tabel Pesanan
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            menu_id INTEGER NOT NULL,
            jumlah INTEGER NOT NULL,
            total_harga INTEGER NOT NULL,
            alamat_pengiriman TEXT NOT NULL,
            status TEXT DEFAULT 'Diproses',
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (menu_id) REFERENCES menus (id)
        )
    ''')

    # Isi data menu awal jika tabel menus masih kosong
    cursor.execute('SELECT COUNT(*) FROM menus')
    if cursor.fetchone()[0] == 0:
        sample_menus = [
            ('Nasi Goreng Spesial', 25000, 'Nasi goreng bumbu rempah dengan telur mata sapi, ayam suwir, acar, dan kerupuk udang.'),
            ('Mie Ayam Bakso', 20000, 'Mie kenyal racikan khas dengan topping ayam kecap gurih dan 3 butir bakso sapi.'),
            ('Ayam Geprek Sambal Matah', 22000, 'Ayam goreng crispy yang digeprek hangat dengan siraman sambal matah segar khas Bali.'),
            ('Sate Ayam Madura', 28000, '10 tusuk sate ayam empuk dengan bumbu kacang kental, kecap manis, dan lontong.'),
            ('Es Teh Manis', 5000, 'Teh melati pilihan diseduh segar dengan gula asli dan es batu kristal.'),
            ('Es Jeruk Peras', 8000, 'Perasan jeruk manis segar kaya vitamin C, dingin dan menyegarkan.')
        ]
        cursor.executemany('INSERT INTO menus (nama, harga, deskripsi) VALUES (?, ?, ?)', sample_menus)

    conn.commit()
    conn.close()


# Decorator untuk membatasi halaman hanya bagi user yang sudah login
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Silakan login terlebih dahulu untuk melanjutkan.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


@app.route('/')
@login_required
def index():
    conn = get_db_connection()
    menus = conn.execute('SELECT * FROM menus').fetchall()
    conn.close()
    return render_template('index.html', menus=menus)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        alamat = request.form['alamat'].strip()

        hashed_password = generate_password_hash(password)

        conn = get_db_connection()
        try:
            conn.execute(
                'INSERT INTO users (username, password, alamat) VALUES (?, ?, ?)',
                (username, hashed_password, alamat)
            )
            conn.commit()
            flash('Registrasi berhasil! Silakan login dengan akun baru Anda.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username sudah digunakan, silakan pilih username lain.', 'danger')
        finally:
            conn.close()

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']

        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['alamat'] = user['alamat']
            flash(f'Selamat datang kembali, {user["username"]}!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Username atau password yang Anda masukkan salah.', 'danger')

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Anda telah keluar dari akun.', 'info')
    return redirect(url_for('login'))


@app.route('/order/<int:menu_id>', methods=['POST'])
@login_required
def order(menu_id):
    jumlah = int(request.form['jumlah'])
    alamat = request.form['alamat'].strip()

    conn = get_db_connection()
    menu = conn.execute('SELECT * FROM menus WHERE id = ?', (menu_id,)).fetchone()

    if menu and jumlah > 0:
        total_harga = menu['harga'] * jumlah
        conn.execute(
            'INSERT INTO orders (user_id, menu_id, jumlah, total_harga, alamat_pengiriman) VALUES (?, ?, ?, ?, ?)',
            (session['user_id'], menu_id, jumlah, total_harga, alamat)
        )
        conn.commit()
        flash(f'Pesanan {jumlah}x {menu["nama"]} berhasil dibuat dan sedang diproses!', 'success')

    conn.close()
    return redirect(url_for('orders'))


@app.route('/cancel_order/<int:order_id>', methods=['POST'])
@login_required
def cancel_order(order_id):
    conn = get_db_connection()
    order_item = conn.execute(
        'SELECT * FROM orders WHERE id = ? AND user_id = ?',
        (order_id, session['user_id'])
    ).fetchone()

    if not order_item:
        flash('Pesanan tidak ditemukan.', 'danger')
    elif order_item['status'] != 'Diproses':
        flash('Pesanan ini sudah tidak dapat dibatalkan.', 'warning')
    else:
        conn.execute(
            "UPDATE orders SET status = 'Dibatalkan' WHERE id = ? AND user_id = ?",
            (order_id, session['user_id'])
        )
        conn.commit()
        flash(f'Pesanan #{order_id} berhasil dibatalkan.', 'info')

    conn.close()
    return redirect(url_for('orders'))


@app.route('/orders')
@login_required
def orders():
    conn = get_db_connection()
    user_orders = conn.execute('''
        SELECT orders.id, menus.nama, orders.jumlah, orders.total_harga, orders.alamat_pengiriman, orders.status
        FROM orders
        JOIN menus ON orders.menu_id = menus.id
        WHERE orders.user_id = ?
        ORDER BY orders.id DESC
    ''', (session['user_id'],)).fetchall()
    conn.close()
    return render_template('orders.html', orders=user_orders)


if __name__ == '__main__':
    init_db()
    app.run(debug=True)
