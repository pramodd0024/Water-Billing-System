from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, jsonify
import mysql.connector
from datetime import datetime
from db import get_connection
import io
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.units import inch
from flask import send_file, flash, redirect, url_for


app = Flask(__name__)
app.secret_key = "your_secret_key"

# ---------- DATABASE CONNECTION ----------
db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="root",  # तुझं MySQL password टाक
    database="waterbill"
)
cursor = db.cursor(dictionary=True)

# ---------- HELPER FUNCTION ----------
def get_db_connection():
    """Create a new database connection for thread-safe operations."""
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="root",
        database="waterbill"
    )

# ---------- HOME ----------
@app.route('/')
def home():
    return render_template('login.html')

# ---------- LOGIN ----------
@app.route('/login', methods=['GET', 'POST'])
def login():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
        user = cursor.fetchone()
        cursor.fetchall()  # Prevents "Unread result found"

        if user and user['password'] == password:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']

            if user['role'] == 'admin':
                flash('✅ Admin login successful!', 'success')
                return redirect(url_for('admin_dashboard'))
            else:
                flash('✅ Login successful!', 'success')
                return redirect(url_for('user_dashboard'))
        else:
            flash("❌ चुकीचे Username किंवा Password!", "danger")
            return redirect(url_for('login'))

    conn.close()
    return render_template('login.html')

# ---------- REGISTER ----------
@app.route('/register', methods=['GET', 'POST'])
def register():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        name = request.form['name']
        address = request.form['address']
        email = request.form['email']
        contact = request.form['contact']

        # Check if username already exists
        cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
        existing_user = cursor.fetchone()

        if existing_user:
            flash('⚠️ Username already exists!', 'warning')
            conn.close()
            return redirect(url_for('register'))

        # Insert into users table
        cursor.execute("INSERT INTO users (username, password, role) VALUES (%s, %s, 'user')", (username, password))
        conn.commit()

        # Get the inserted user_id
        user_id = cursor.lastrowid

        # Generate next meter number (auto)
        cursor.execute("SELECT meter_no FROM customers ORDER BY id DESC LIMIT 1")
        last_meter = cursor.fetchone()
        if last_meter and last_meter['meter_no']:
            last_no = int(last_meter['meter_no'].replace('MTR', ''))
            new_meter_no = f"MTR{last_no + 1:03d}"
        else:
            new_meter_no = "MTR001"

        # Insert into customers table
        cursor.execute("""
            INSERT INTO customers (user_id, name, address, meter_no, email, contact, tariff_id)
            VALUES (%s, %s, %s, %s, %s, %s, 1)
        """, (user_id, name, address, new_meter_no, email, contact))
        conn.commit()

        flash(f'🎉 Registration successful! Your meter number is {new_meter_no}', 'success')

        conn.close()
        return redirect(url_for('login'))

    conn.close()
    return render_template('register.html')

# ---------- FORGOT PASSWORD ----------
@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        username = request.form['username']
        new_password = request.form['new_password']

        cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
        user = cursor.fetchone()
        cursor.fetchall()

        if user:
            cursor.execute("UPDATE users SET password=%s WHERE username=%s", (new_password, username))
            conn.commit()
            flash('🔑 Password updated successfully!', 'success')
            conn.close()
            return redirect(url_for('login'))
        else:
            flash('❌ Username not found!', 'danger')
            conn.close()
            return redirect(url_for('forgot_password'))

    conn.close()
    return render_template('forgot_password.html')

# ---------- LOGOUT ----------
@app.route('/logout')
def logout():
    session.clear()
    flash('👋 You have been logged out.', 'info')
    return redirect(url_for('login'))

# ---------- ADMIN DASHBOARD ----------
@app.route('/admin_dashboard')
def admin_dashboard():
    if 'role' not in session or session['role'] != 'admin':
        return redirect('/')

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Total Customers
    cursor.execute("SELECT COUNT(*) AS total_customers FROM customers")
    total_customers = cursor.fetchone()['total_customers']

    # Total Bills
    cursor.execute("SELECT COUNT(*) AS total_bills FROM bills")
    total_bills = cursor.fetchone()['total_bills']

    # Total Payments
    cursor.execute("SELECT SUM(amount) AS total_payments FROM payments")
    total_payments = cursor.fetchone()['total_payments'] or 0

    # Pending Bills
    cursor.execute("SELECT COUNT(*) AS pending_bills FROM bills WHERE status='unpaid'")
    pending_bills = cursor.fetchone()['pending_bills']

    # ✅ Latest 5 Meter Readings (HTML expects `recent_readings`)
    cursor.execute("""
    SELECT 
        mr.id,
        c.name AS customer,
        m.meter_number,
        mr.billing_month,
        mr.units_consumed,
        mr.current_reading,
        mr.previous_reading
    FROM meter_readings mr
    JOIN meters m ON mr.meter_id = m.id
    JOIN customers c ON m.customer_id = c.id
    ORDER BY mr.id DESC
    LIMIT 5
    """)
    recent_readings = cursor.fetchall()   # <-- IMPORTANT!

    # Latest 5 Bills
    cursor.execute("""
        SELECT 
            b.id,
            c.name AS customer_name,
            b.billing_month,
            b.amount,
            b.status
        FROM bills b
        JOIN customers c ON b.customer_id = c.id
        ORDER BY b.id DESC
        LIMIT 5
    """)
    latest_bills = cursor.fetchall()

    conn.close()

    return render_template(
        'admin_dashboard.html',
        total_customers=total_customers,
        total_bills=total_bills,
        total_payments=total_payments,
        pending_bills=pending_bills,

        # 🔥 HTML VARIABLE MATCH
        recent_readings=recent_readings,
        latest_bills=latest_bills
    )


# ---------- MANAGE CUSTOMERS ----------

# SHOW CUSTOMERS LIST
@app.route('/customers')
def customers():
    mydb = get_connection()
    cursor = mydb.cursor(dictionary=True)
    cursor.execute("SELECT * FROM customers ORDER BY id ASC")
    data = cursor.fetchall()
    cursor.close()
    mydb.close()
    return render_template('customers.html', customers=data)

# ADD CUSTOMER
import random

@app.route('/add_customer', methods=['POST'])
def add_customer():
    name = request.form['name']
    address = request.form['address']
    contact = request.form['contact']
    email = request.form['email']

    mydb = get_connection()
    cursor = mydb.cursor()

    # 1️⃣ Auto-generate meter number
    cursor.execute("SELECT COUNT(*) FROM customers")
    count = cursor.fetchone()[0] + 1
    meter_no = f"MTR{str(count).zfill(3)}"  # e.g., MTR001

    # 2️⃣ Insert into customers → user_id काढून टाकले
    cursor.execute("""
        INSERT INTO customers (name, address, meter_no, contact, email)
        VALUES (%s, %s, %s, %s, %s)
    """, (name, address, meter_no, contact, email))
    mydb.commit()

    customer_id = cursor.lastrowid

    # 3️⃣ Insert into meters
    cursor.execute("""
        INSERT INTO meters (customer_id, meter_number, installation_date, status)
        VALUES (%s, %s, CURDATE(), 'active')
    """, (customer_id, meter_no))
    mydb.commit()

    cursor.close()
    mydb.close()

    flash(f"✅ Customer added successfully with Meter No: {meter_no}", "success")
    return redirect(url_for('customers'))


# EDIT CUSTOMER
@app.route('/edit_customer/<int:id>', methods=['GET', 'POST'])
def edit_customer(id):
    mydb = get_connection()
    cursor = mydb.cursor(dictionary=True)

    if request.method == 'POST':
        name = request.form['name']
        address = request.form['address']
        meter_no = request.form['meter_no']
        contact = request.form['contact']
        email = request.form['email']

        cursor.execute("""
            UPDATE customers 
            SET name=%s, address=%s, meter_no=%s, contact=%s, email=%s
            WHERE id=%s
        """, (name, address, meter_no, contact, email, id))
        mydb.commit()
        cursor.close()
        mydb.close()

        flash("✅ Customer updated successfully!", "success")
        return redirect(url_for('customers'))

    # GET request: fetch customer data
    cursor.execute("SELECT * FROM customers WHERE id=%s", (id,))
    customer = cursor.fetchone()
    cursor.close()
    mydb.close()

    return render_template('edit_customer.html', customer=customer)

# DELETE CUSTOMER
@app.route('/delete_customer/<int:id>')
def delete_customer(id):
    mydb = get_connection()
    cursor = mydb.cursor()
    cursor.execute("DELETE FROM customers WHERE id = %s", (id,))
    mydb.commit()
    cursor.close()
    mydb.close()

    flash("❌ Customer deleted successfully!", "danger")
    return redirect(url_for('customers'))

# ---------- METER READINGS ----------
@app.route('/meter_readings', methods=['GET', 'POST'])
def meter_readings():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    RATE_PER_UNIT = 10  # ₹ per unit (हवं असल्यास बदल)

    # Fetch all readings with bill amount calculation
    cursor.execute("""
        SELECT
            mr.id,
            customers.name AS customer_name,
            meters.meter_number,
            mr.billing_month,
            mr.previous_reading,
            mr.current_reading,

            (mr.current_reading - mr.previous_reading) AS units_consumed,
            (mr.current_reading - mr.previous_reading) * %s AS bill_amount

        FROM meter_readings mr
        JOIN meters ON mr.meter_id = meters.id
        LEFT JOIN customers ON meters.customer_id = customers.id
        ORDER BY mr.billing_month DESC
    """, (RATE_PER_UNIT,))

    readings = cursor.fetchall()

    # Fetch active meters for dropdown
    cursor.execute("""
        SELECT 
            m.id AS meter_id, 
            m.meter_number, 
            c.name AS customer_name
        FROM meters m
        JOIN customers c ON m.customer_id = c.id
        ORDER BY m.meter_number ASC
    """)
    meters = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        'meter_readings.html',
        readings=readings,
        meters=meters
    )

# ---------- ADD METER READING ----------
@app.route('/add_meter_reading', methods=['GET', 'POST'])
def add_meter_reading():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Fetch meters for dropdown
    cursor.execute("SELECT id, meter_number FROM meters")
    meters = cursor.fetchall()

    if request.method == 'POST':
        meter_id = request.form.get('meter_id')
        billing_month = request.form.get('billing_month')
        current_reading = request.form.get('current_reading')

        if not meter_id or not billing_month or not current_reading:
            flash("❌ Please fill all fields!", "danger")
            return redirect(url_for('meter_readings'))

        current_reading = float(current_reading)
        billing_month_db = billing_month + "-01"
        reading_date = datetime.now().date()

        # 🔹 Get customer_id using meter_id
        cursor.execute("""
            SELECT customer_id
            FROM meters
            WHERE id = %s
        """, (meter_id,))
        meter = cursor.fetchone()

        if not meter:
            flash("❌ Invalid meter selected!", "danger")
            return redirect(url_for('meter_readings'))

        customer_id = meter['customer_id']

        # 🔹 Fetch previous reading
        cursor.execute("""
            SELECT current_reading
            FROM meter_readings
            WHERE meter_id = %s
            ORDER BY billing_month DESC
            LIMIT 1
        """, (meter_id,))
        last = cursor.fetchone()

        previous_reading = float(last['current_reading']) if last else 0.0
        units_consumed = round(max(current_reading - previous_reading, 0.0), 2)

        # 🔹 Insert reading
        cursor.execute("""
            INSERT INTO meter_readings
            (customer_id, meter_id, reading_date, previous_reading, current_reading, billing_month, units_consumed)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            customer_id,
            meter_id,
            reading_date,
            previous_reading,
            current_reading,
            billing_month_db,
            units_consumed
        ))

        conn.commit()

        flash("✅ Meter reading saved successfully!", "success")
        return redirect(url_for('meter_readings'))

    cursor.close()
    conn.close()
    return render_template('meter_readings.html', meters=meters)


# ---------- GET PREVIOUS READING (AJAX) ----------
@app.route('/get_previous/<int:meter_id>')
def get_previous(meter_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT current_reading
        FROM meter_readings
        WHERE meter_id = %s
        ORDER BY billing_month DESC
        LIMIT 1
    """, (meter_id,))
    last = cursor.fetchone()
    cursor.close()
    conn.close()

    from flask import jsonify
    return jsonify({"previous": float(last['current_reading']) if last else 0})

# ---------- DELETE METER READING ----------
@app.route('/delete_reading/<int:id>')
def delete_reading(id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM meter_readings WHERE id = %s", (id,))
    conn.commit()
    cursor.close()
    conn.close()
    flash("❌ Reading deleted successfully!", "danger")
    return redirect(url_for('meter_readings'))

# ---------- GENERATE BILLS ----------
from datetime import datetime, timedelta
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

@app.route('/generate_bills', methods=['GET', 'POST'])
def generate_bills():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        month_input = request.form['month']  # e.g., "2025-12"
        year, month = map(int, month_input.split('-'))

        # Get meter readings for selected month
        cursor.execute("""
            SELECT id, customer_id, current_reading, previous_reading, billing_month
            FROM meter_readings
            WHERE MONTH(billing_month) = %s AND YEAR(billing_month) = %s
        """, (month, year))
        readings = cursor.fetchall()

        for r in readings:
            units = r['current_reading'] - r['previous_reading']
            amount = units * 10  # example rate
            due_date = datetime(year, month, 1) + timedelta(days=20)

            # Prevent duplicate bills
            cursor.execute("""
                SELECT * FROM bills WHERE customer_id=%s AND billing_month=%s
            """, (r['customer_id'], r['billing_month']))
            
            if cursor.fetchone() is None:
                cursor.execute("""
                    INSERT INTO bills (customer_id, billing_month, units_consumed, amount, due_date, status)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (r['customer_id'], r['billing_month'], units, amount, due_date.strftime('%Y-%m-%d'), 'Unpaid'))

        conn.commit()
        flash(f"Bills generated for {month}/{year} successfully!")

    # ✅ Always fetch bills to display in table
    cursor.execute("""
        SELECT b.id, c.name AS customer_name, b.billing_month, b.units_consumed,
               b.amount, b.status
        FROM bills b
        JOIN customers c ON b.customer_id = c.id
        ORDER BY b.billing_month DESC
    """)
    bills = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('generate_bills.html', bills=bills)

# ---------------- PDF Download ----------------
import io
from flask import send_file

@app.route('/download_bill/<int:bill_id>')
def download_bill(bill_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Fetch bill info
    cursor.execute("""
        SELECT b.id, b.billing_month, b.amount, b.due_date, b.status,
               b.units_consumed, b.previous_reading, b.current_reading,
               c.name AS customer_name, c.address, c.contact,
               m.meter_number
        FROM bills b
        JOIN customers c ON b.customer_id = c.id
        JOIN meters m ON b.meter_id = m.id
        WHERE b.id = %s
    """, (bill_id,))
    bill = cursor.fetchone()

    if not bill:
        cursor.close()
        conn.close()
        return "Bill not found", 404

    # Mark bill as Paid
    if bill['status'] != 'paid':
        return "Payment pending – receipt not available", 403
    cursor.execute("UPDATE bills SET status = 'Paid' WHERE id = %s", (bill_id,))
    conn.commit()

    cursor.close()
    conn.close()

    # Generate PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            rightMargin=40, leftMargin=40,
                            topMargin=40, bottomMargin=30)
    styles = getSampleStyleSheet()
    story = []

    # HEADER
    header_style = ParagraphStyle(name="Header", fontSize=18, alignment=1, spaceAfter=10, fontName="Helvetica-Bold")
    story.append(Paragraph("Municipal Water Supply Department", header_style))
    info_style = ParagraphStyle(name="Info", fontSize=10, alignment=1)
    story.append(Paragraph("123 Main Street, City, State - 123456<br/>Phone: +91 9876543210 | Email: info@waterdept.com", info_style))
    story.append(Spacer(1, 15))

    # Invoice info
    invoice_data = [
        ["Invoice No:", f"#{bill['id']}"],
        ["Invoice Date:", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["Billing Month:", str(bill['billing_month'])],
        ["Due Date:", str(bill['due_date'])]
    ]
    invoice_table = Table(invoice_data, colWidths=[120, 250])
    invoice_table.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.6, colors.black),
        ('BACKGROUND', (0,0), (0,-1), colors.whitesmoke)
    ]))
    story.append(invoice_table)
    story.append(Spacer(1, 15))

    # Customer info
    bill_to_data = [
        ["Name:", bill['customer_name']],
        ["Address:", bill['address']],
        ["Contact:", bill['contact']],
        ["Meter No:", bill['meter_number']]
    ]
    bill_to_table = Table(bill_to_data, colWidths=[120, 250])
    bill_to_table.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.6, colors.black),
        ('BACKGROUND', (0,0), (0,-1), colors.whitesmoke)
    ]))
    story.append(bill_to_table)
    story.append(Spacer(1, 20))

    # Usage details
    units = bill.get('units_consumed', 0)
    prev_reading = bill.get('previous_reading', '—')
    curr_reading = bill.get('current_reading', '—')
    amount = float(bill['amount'])
    rate_per_unit = round(amount / units, 2) if units else 0

    usage_data = [
        ["DESCRIPTION", "PREVIOUS", "CURRENT", "UNITS", "RATE/UNIT (₹)", "AMOUNT (₹)"],
        ["Water Consumption", str(prev_reading), str(curr_reading), f"{units:.2f}", f"{rate_per_unit:.2f}", f"{amount:.2f}"]
    ]
    usage_table = Table(usage_data, colWidths=[140, 60, 60, 60, 80, 80])
    usage_table.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.8, colors.black),
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('ALIGN', (0,0), (-1,-1), 'CENTER')
    ]))
    story.append(Paragraph("<b>USAGE DETAILS</b>", styles['Heading4']))
    story.append(usage_table)
    story.append(Spacer(1, 20))

    # Totals
    gst = round(amount * 0.05, 2)
    total_due = amount + gst
    totals_data = [
        ["Subtotal", f"{amount:.2f}"],
        ["GST (5%)", f"{gst:.2f}"],
        ["Total Due", f"{total_due:.2f}"]
    ]
    totals_table = Table(totals_data, colWidths=[400, 100])
    totals_table.setStyle(TableStyle([
        ('ALIGN', (0,0), (-1,-1), 'RIGHT'),
        ('FONTNAME', (0,-1), (-1,-1), 'Helvetica-Bold')
    ]))
    story.append(totals_table)
    story.append(Spacer(1, 20))

    # Footer
    story.append(Paragraph("<b>Terms & Instructions:</b><br/>Payment due within 15 days of issue date.<br/>Please ignore if already paid.", styles['Normal']))

    doc.build(story)
    buffer.seek(0)

    return send_file(buffer, as_attachment=True,
                     download_name=f"Water_Bill_{bill['id']}.pdf",
                     mimetype='application/pdf')

# ---------- DELETE BILL ----------
@app.route('/delete_bill/<int:bill_id>')
def delete_bill(bill_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM bills WHERE id = %s", (bill_id,))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(url_for('generate_bills'))

# ---------- PAYMENTS ----------
@app.route('/payments')
def payments():
    cursor.execute("""
    SELECT
        p.id AS payment_id,
        b.id AS bill_id,
        c.name AS customer_name,
        c.contact,
        b.amount,
        p.payment_mode,    
        p.payment_date
    FROM payments p
    JOIN bills b ON p.bill_id = b.id
    JOIN customers c ON b.customer_id = c.id
    ORDER BY p.payment_date DESC
""")
    data = cursor.fetchall()
    return render_template('payments.html', payments=data)


# ---------- COMPLAINTS ----------
@app.route('/complaints')
def complaints():
    cursor.execute("""
    SELECT
        co.id,
        c.name AS customer_name,
        co.complaint_text,
        co.status,
        co.created_at
    FROM complaints co
    JOIN customers c ON co.customer_id = c.id
""")

    data = cursor.fetchall()
    return render_template('complaints.html', complaints=data)

# ---------- REPORTS ----------
@app.route('/reports')
def reports():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # ✅ Aggregate by Year and Month for proper grouping
    cursor.execute("""
        SELECT 
            DATE_FORMAT(b.billing_month, '%M %Y') AS month,
            SUM(b.amount) AS total_amount
        FROM bills b
        JOIN customers c ON b.customer_id = c.id
        GROUP BY YEAR(b.billing_month), MONTH(b.billing_month)
        ORDER BY YEAR(b.billing_month), MONTH(b.billing_month)
    """)

    report_data = cursor.fetchall()

    # Prepare chart data
    months = [r['month'] for r in report_data]
    amounts = [float(r['total_amount']) for r in report_data]

    return render_template(
        'reports.html',
        months=months,
        amounts=amounts,
        total_customers=len(report_data)
    )

# ---------- USER DASHBOARD ----------
@app.route('/user_dashboard')
def user_dashboard():

    if 'user_id' not in session:
        flash("❌ Please login first", "danger")
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM customers WHERE user_id = %s", (user_id,))
    customer = cursor.fetchone()

    if not customer:
        cursor.close()
        conn.close()
        flash("Your account is not linked with customer profile. Contact admin.", "danger")
        return redirect(url_for('login'))

    customer_id = customer['id']
    # ✅ Current month bill
    cursor.execute("""
        SELECT amount 
        FROM bills 
        WHERE customer_id = %s 
        ORDER BY billing_month DESC 
        LIMIT 1
    """, (customer_id,))
    current_bill = cursor.fetchone()
    current_bill_amount = current_bill['amount'] if current_bill else 0

    # ✅ Last payment
    cursor.execute("""
        SELECT amount_paid, payment_date 
        FROM payments 
        WHERE customer_id = %s 
        ORDER BY payment_date DESC 
        LIMIT 1
    """, (customer_id,))
    last_payment = cursor.fetchone()
    last_payment_amount = last_payment['amount_paid'] if last_payment else 0
    last_payment_date = last_payment['payment_date'] if last_payment else None
    if last_payment_date and isinstance(last_payment_date, str):
        last_payment_date = datetime.strptime(last_payment_date, '%Y-%m-%d')

    # ✅ Pending bills
    cursor.execute("""
        SELECT COUNT(*) AS pending 
        FROM bills 
        WHERE customer_id = %s AND status = 'unpaid'
    """, (customer_id,))
    pending_bills = cursor.fetchone()['pending']

    # ✅ Notifications
    cursor.execute("""
        SELECT message, created_at AS date 
        FROM notifications 
        WHERE customer_id = %s 
        ORDER BY created_at DESC 
        LIMIT 5
    """, (customer_id,))
    notifications = cursor.fetchall() or []
    for n in notifications:
        if n['date'] and isinstance(n['date'], str):
            n['date'] = datetime.strptime(n['date'], '%Y-%m-%d %H:%M:%S')

    # ✅ Bill history
    cursor.execute("""
        SELECT id, billing_month, amount, status, due_date 
        FROM bills 
        WHERE customer_id = %s 
        ORDER BY billing_month DESC
    """, (customer_id,))
    bill_history = cursor.fetchall() or []
    for bill in bill_history:
        if bill['billing_month'] and isinstance(bill['billing_month'], str):
            bill['billing_month'] = datetime.strptime(bill['billing_month'], '%Y-%m-%d')
        if bill['due_date'] and isinstance(bill['due_date'], str):
            bill['due_date'] = datetime.strptime(bill['due_date'], '%Y-%m-%d')

    # ✅ Payment history
    cursor.execute("""
        SELECT p.id, p.amount_paid, p.payment_date, p.payment_mode, b.billing_month 
        FROM payments p 
        JOIN bills b ON p.bill_id = b.id 
        WHERE p.customer_id = %s 
        ORDER BY p.payment_date DESC
    """, (customer_id,))
    payment_history = cursor.fetchall() or []
    for pay in payment_history:
        if pay['payment_date'] and isinstance(pay['payment_date'], str):
            pay['payment_date'] = datetime.strptime(pay['payment_date'], '%Y-%m-%d')
        if pay['billing_month'] and isinstance(pay['billing_month'], str):
            pay['billing_month'] = datetime.strptime(pay['billing_month'], '%Y-%m-%d')

    cursor.close()
    conn.close()

    # ✅ Render dashboard
    return render_template(
        'user_dashboard.html',
        user_name=customer['name'],
        current_bill=current_bill_amount,
        last_payment_amount=last_payment_amount,
        last_payment_date=last_payment_date,
        pending_bills=pending_bills,
        notifications=notifications,
        bill_history=bill_history,
        payment_history=payment_history
    )

# ---------- VIEW BILL ----------
@app.route('/view_bill')
def view_bill():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # first find customer for this user
    cursor.execute("SELECT id FROM customers WHERE user_id = %s", (user_id,))
    customer = cursor.fetchone()
    if not customer:
        cursor.close()
        conn.close()
        return "No customer linked to this user", 404

    customer_id = customer['id']
    cursor.execute("SELECT * FROM bills WHERE customer_id=%s ORDER BY billing_month DESC LIMIT 1", (customer_id,))
    bill = cursor.fetchone()

    cursor.close()
    conn.close()
    return render_template('view_bill.html', bill=bill)


# ---------- MAKE PAYMENT ----------
from datetime import date

@app.route('/make_payment', methods=['POST'])
def make_payment():

    if 'user_id' not in session:
        flash("Please login first", "danger")
        return redirect(url_for('login'))

    bill_id = request.form.get('bill_id')
    payment_mode = request.form.get('payment_mode', 'Cash')

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # 🔹 find bill
    cursor.execute("""
        SELECT b.id, b.amount, b.customer_id, c.name
        FROM bills b
        JOIN customers c ON b.customer_id = c.id
        WHERE b.id=%s AND b.status='unpaid'
    """, (bill_id,))
    bill = cursor.fetchone()

    if not bill:
        cursor.close()
        conn.close()
        flash("Invalid or already paid bill", "warning")
        return redirect(url_for('user_dashboard'))

    amount = bill['amount']
    customer_id = bill['customer_id']

    # 🔹 insert payment
    cursor.execute("""
        INSERT INTO payments
        (customer_id, bill_id, amount_paid, amount, payment_mode, payment_date)
        VALUES (%s,%s,%s,%s,%s,%s)
    """, (
        customer_id,
        bill_id,
        amount,
        amount,
        payment_mode,
        date.today()
    ))

    # 🔹 update bill
    cursor.execute("""
        UPDATE bills SET status='paid'
        WHERE id=%s
    """, (bill_id,))

    # 🔔 notification
    cursor.execute("""
        INSERT INTO notifications (customer_id, message, created_at)
        VALUES (%s,%s,NOW())
    """, (
        customer_id,
        f"Payment of ₹{amount} received successfully."
    ))

    conn.commit()
    cursor.close()
    conn.close()

    flash("✅ Payment successful!", "success")
    return redirect(url_for('user_dashboard'))

# ---------- USER PAYMENTS ----------
@app.route('/payment_history')
def payment_history():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # get customer id
    cursor.execute("SELECT id FROM customers WHERE user_id = %s", (user_id,))
    cust = cursor.fetchone()
    if not cust:
        cursor.close()
        conn.close()
        return "No customer record", 404

    customer_id = cust['id']

    cursor.execute("""
        SELECT b.billing_month, p.amount_paid AS amount, p.payment_date, p.status
        FROM payments p
        JOIN bills b ON p.bill_id = b.id
        WHERE p.customer_id = %s
        ORDER BY p.payment_date DESC
    """, (customer_id,))
    data = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template('payment_history.html', payments=data)


# ---------- COMPLAINTS (USER) ----------
@app.route('/register_complaint')
def register_complaint():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT id FROM customers WHERE user_id = %s", (user_id,))
    cust = cursor.fetchone()
    if not cust:
        cursor.close(); conn.close()
        return "No customer", 404
    customer_id = cust['id']

    # adjust column name e.g., created_at or date
    cursor.execute("SELECT * FROM complaints WHERE customer_id=%s ORDER BY created_at DESC", (customer_id,))
    complaints = cursor.fetchall()

    cursor.close(); conn.close()
    return render_template('register_complaint.html', complaints=complaints)



@app.route('/submit_complaint', methods=['POST'])
def submit_complaint():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT id FROM customers WHERE user_id = %s", (user_id,))
    cust = cursor.fetchone()
    if not cust:
        cursor.close(); conn.close()
        flash("No customer linked to your account", "danger")
        return redirect(url_for('register_complaint'))

    customer_id = cust['id']
    subject = request.form['subject']
    description = request.form['description']
    date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    cursor.execute("""
        INSERT INTO complaints (customer_id, subject, description, status, created_at)
        VALUES (%s, %s, %s, 'Pending', %s)
    """, (customer_id, subject, description, date))
    conn.commit()
    cursor.close(); conn.close()
    flash("Complaint submitted successfully!", "success")
    return redirect(url_for('register_complaint'))



# ---------- NOTIFICATIONS ----------
@app.route('/notifications')
def notifications():
    cursor.execute("SELECT * FROM notifications ORDER BY created_at DESC")
    data = cursor.fetchall()
    return render_template('notifications.html', notifications=data)


# ---------- MAIN ----------
if __name__ == '__main__':
    app.run(debug=True)
