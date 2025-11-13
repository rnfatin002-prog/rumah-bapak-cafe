import os
import sys
from flask import Flask, request, jsonify, render_template, url_for
import mysql.connector
from mysql.connector import errorcode
from datetime import datetime

# ✅ FIX 1: Hindari error Unicode di Windows
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

print("[INFO] Direktori kerja saat ini:", os.getcwd())
print("[INFO] Lokasi file app.py:", os.path.dirname(os.path.abspath(__file__)))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static")
)

# ====== KONFIGURASI DATABASE ======
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '',
    'database': 'caffe_well'
}

# ====== INISIALISASI DATABASE (DIPERBAIKI: tambah kolom `notes`) ======
def init_db():
    try:
        conn = mysql.connector.connect(
            host=DB_CONFIG['host'],
            user=DB_CONFIG['user'],
            password=DB_CONFIG['password']
        )
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_CONFIG['database']}`")
        cursor.execute(f"USE `{DB_CONFIG['database']}`")

        # 🔁 Modifikasi: tambahkan kolom `notes`
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INT AUTO_INCREMENT PRIMARY KEY,
            kode_pesanan VARCHAR(20) UNIQUE NOT NULL,
            order_type VARCHAR(20) NOT NULL,
            table_number INT NULL,
            takeaway_number INT NULL,
            metode_bayar VARCHAR(50) NOT NULL,
            notes TEXT NULL,  -- ✅ CATATAN PELANGGAN
            total INT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            id INT AUTO_INCREMENT PRIMARY KEY,
            order_id INT NOT NULL,
            menu_id INT NOT NULL,
            name VARCHAR(100) NOT NULL,
            price INT NOT NULL,
            qty INT NOT NULL,
            total INT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """)

        conn.commit()
        cursor.close()
        conn.close()
        print("[✅] Database & tabel berhasil diinisialisasi!")

    except mysql.connector.Error as err:
        if err.errno == errorcode.ER_ACCESS_DENIED_ERROR:
            print("[❌] Username/password MySQL salah!")
        elif err.errno == errorcode.ER_BAD_DB_ERROR:
            print("[❌] Database tidak bisa dibuat/dibuka.")
        else:
            print("[❌] Error DB:", err)

# ====== ROUTE HALAMAN UTAMA ======
@app.route('/')
def index():
    return render_template('index.html')

# ====== ROUTE CHECKOUT (DIPERBAIKI: terima & simpan `notes`) ======
@app.route('/checkout', methods=['POST'])
def checkout():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "Data tidak ditemukan"}), 400

        order_items = data.get('order')
        order_type = data.get('orderType')
        table_number = data.get('tableNumber')
        takeaway_number = data.get('takeawayNumber')
        metode_bayar = data.get('metodeBayar')
        notes = data.get('notes', '').strip()  # ✅ AMBIL CATATAN

        if not order_items or not isinstance(order_items, list) or len(order_items) == 0:
            return jsonify({"error": "Pesanan kosong"}), 400

        total = sum(item.get('total', 0) for item in order_items)

        # Generate kode pesanan
        kode_pesanan = "ORD-ERROR"
        try:
            conn = mysql.connector.connect(**DB_CONFIG)
            cursor = conn.cursor()
            cursor.execute("SELECT COALESCE(MAX(id), 0) FROM orders")
            last_id = cursor.fetchone()[0]
            kode_pesanan = f"ORD-{last_id + 1:04d}"
            cursor.close()
            conn.close()
        except Exception as e:
            print("[⚠️] Gagal generate kode pesanan:", e)

        # Simpan pesanan + catatan
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO orders (kode_pesanan, order_type, table_number, takeaway_number, metode_bayar, notes, total)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (kode_pesanan, order_type, table_number, takeaway_number, metode_bayar, notes, total))

        order_id = cursor.lastrowid

        for item in order_items:
            cursor.execute("""
                INSERT INTO order_items (order_id, menu_id, name, price, qty, total)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                order_id,
                item.get('id', 0),
                item.get('name', 'Item Tidak Dikenal'),
                item.get('price', 0),
                item.get('qty', 1),
                item.get('total', 0)
            ))

        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            "kode_pesanan": kode_pesanan,
            "total": total,
            "notes": notes  # opsional: kembalikan ke frontend kalau perlu
        })

    except Exception as e:
        print("[🔥] Error saat checkout:", e)
        return jsonify({"error": "Terjadi kesalahan internal"}), 500

# ====== ROUTE HALAMAN PEMBAYARAN (DIPERBAIKI: ambil & tampilkan `notes`) ======
@app.route('/bayar/<kode_pesanan>/<int:total>')
def bayar(kode_pesanan, total):
    notes = ""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        cursor.execute("SELECT notes FROM orders WHERE kode_pesanan = %s", (kode_pesanan,))
        result = cursor.fetchone()
        notes = result[0] if result and result[0] else ""
        cursor.close()
        conn.close()
    except Exception as e:
        print("[⚠️] Gagal mengambil catatan:", e)
        notes = ""

    qris_url = url_for('static', filename='qris.jpeg')
    return render_template('checkout.html',
                           kode_pesanan=kode_pesanan,
                           total=total,
                           notes=notes,
                           qris_url=qris_url)

# ====== JALANKAN APLIKASI ======
if __name__ == '__main__':
    print("[🚀] Menjalankan server Flask untuk Rumah Bapak...")
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)