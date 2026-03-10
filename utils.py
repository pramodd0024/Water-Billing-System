from werkzeug.security import generate_password_hash, check_password_hash
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
import os

def hash_password(pw: str) -> str:
    return generate_password_hash(pw)

def verify_password(pw: str, hashed: str) -> bool:
    return check_password_hash(hashed, pw)

def generate_bill_pdf(bill: dict) -> str:
    # bill: dict with keys id, customer_name, billing_month, units_used, amount, due_date, address
    filename = f"bill_{bill['id']}.pdf"
    c = canvas.Canvas(filename, pagesize=A4)
    c.setFont('Helvetica-Bold', 14)
    c.drawString(40, 800, "Water Billing Receipt")
    c.setFont('Helvetica', 11)
    c.drawString(40, 780, f"Bill ID: {bill['id']}")
    c.drawString(40, 765, f"Customer: {bill.get('customer_name','')}")
    c.drawString(40, 750, f"Address: {bill.get('address','')}")
    c.drawString(40, 735, f"Billing Month: {bill.get('billing_month')}")
    c.drawString(40, 720, f"Units Used: {bill.get('units_used')}")
    c.drawString(40, 705, f"Amount (₹): {bill.get('amount')}")
    c.drawString(40, 690, f"Due Date: {bill.get('due_date')}")
    c.drawString(40, 660, "Please pay by due date to avoid disconnection.")
    c.showPage()
    c.save()
    return os.path.abspath(filename)
