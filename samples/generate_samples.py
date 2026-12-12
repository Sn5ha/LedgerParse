"""Creates the 15 sample invoices, their expected JSON and expected validation.

Run:  python samples/generate_samples.py
Expected JSON is written from the data used to DRAW each invoice (what is
printed on the page) - never from the extractor's output.
"""
import json
import os
from datetime import date

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

HERE = os.path.dirname(os.path.abspath(__file__))
INV_DIR, JSON_DIR = os.path.join(HERE, "invoices"), os.path.join(HERE, "expected_json")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
W, H, SCALE = 595, 842, 3  # A4 in points; images are drawn at 3x

SYMBOL = {"INR": "Rs. ", "USD": "$", "GBP": "£", "EUR": "EUR ", None: ""}
DATE_FMT = {"iso": "%Y-%m-%d", "dmy": "%d/%m/%Y", "dMy": "%d %b %Y", "Mdy": "%b %d, %Y",
            "dash": "%d-%m-%Y", "long": "%d %B %Y"}

# ------------------------------------------------------------------ data ----
# tax: ("rate", name, pct, label_style) | ("split", p1, p2) | ("amount", pct)
#      ("none",) | ("hidden", pct)  <- hidden: included in total but not printed
# expect: (overall status, [names of checks that must fail])
SPECS = [
 dict(n=1, vendor="ABC Supplies", no="INV-2041", d=date(2026,11,18), due=date(2026,12,18), fmt="dmy", cur="INR",
      items=[("Widgets",4,10.00),("Cables",2,7.50)], tax=("rate","GST",18,"({pct:g}%)"), layout=1, file="pdf",
      street="12 MG Road", city="Bengaluru", customer="Acme Retail Pvt Ltd", expect=("Valid", [])),
 dict(n=2, vendor="Sunrise Stationers Pvt Ltd", no="SS/2026/0457", d=date(2026,10,5), due=date(2026,11,4), fmt="dMy", cur="INR",
      items=[("A4 Paper Ream",10,285.00),("Ball Pens Box",6,120.50),("Stapler",3,95.00),("File Folders",12,18.75)],
      tax=("split",9,9), layout=1, file="pdf", street="44 Park Street", city="Kolkata",
      customer="Metro Clinics", expect=("Valid", [])),
 dict(n=3, vendor="Greenfield Hardware", no="GH-88213", d=date(2026,11,5), due=date(2026,12,5), fmt="Mdy", cur="USD",
      items=[("Garden Hose 50ft",3,24.99),("Pruning Shears",2,18.50),("Work Gloves",8,6.25)],
      tax=("rate","Sales Tax",8,"({pct:g}%)"), layout=2, file="pdf", street="900 Oak Avenue", city="Austin, TX",
      customer="Riverside Builders", expect=("Valid", [])),
 dict(n=4, vendor="Nimbus Cloud Services", no="NCS-10492", d=date(2026,9,30), due=None, fmt="iso", cur="USD",
      items=[("Cloud hosting (monthly)",1,420.00),("Backup storage 500GB",2,35.00)], tax=("none",),
      layout=4, unit_col=False, file="pdf", street="77 Market Street", city="San Francisco, CA",
      customer="Pixel Studio LLC", expect=("Valid", [])),
 dict(n=5, vendor="Orchid Electronics", no="OE-5530", d=date(2026,10,12), due=date(2026,10,27), fmt="dash", cur="INR",
      items=[("LED Bulb 9W",20,85.00),("Extension Board",5,340.00),("HDMI Cable 2m",4,199.00),
             ("USB Charger",6,450.00),("Power Strip",2,625.00)],
      tax=("rate","GST",18,"({pct:g}%)"), layout=1, file="png", street="8 Brigade Road", city="Bengaluru",
      customer="Kavya Enterprises", expect=("Valid", [])),
 dict(n=6, vendor="Bluebird Cafe Supplies", no="8841", d=date(2026,12,3), due=None, fmt="dmy", cur="USD",
      items=[("Coffee Beans 1kg",3,18.00),("Paper Cups Pack",5,6.40),("Napkins Bulk",2,11.50)],
      tax=("amount",7), layout=3, file="png", street="21 Harbor Lane", city="Seattle, WA",
      customer="Corner Bakery", expect=("Valid", [])),
 dict(n=7, vendor="Maple Leaf Trading", no="MLT-3307", d=date(2026,11,25), due=date(2026,12,25), fmt="long", cur="GBP",
      items=[("Oak Shelf Unit",2,149.00),("Brass Handles Set",10,12.40),("Wood Varnish 1L",4,22.75)],
      tax=("rate","VAT",20,"@ {pct:g}%"), discount_pct=10, layout=2, file="jpg", street="5 King's Road", city="London",
      customer="Westside Interiors", expect=("Valid", [])),
 dict(n=8, vendor="Kestrel Logistics", no="KL-7719", d=date(2026,11,2), due=date(2026,11,30), fmt="dMy", cur="EUR",
      items=[("Pallet transport",3,210.00),("Customs handling",1,85.00)], tax=("rate","VAT",19,"({pct:g}%)"),
      shipping=40.00, layout=1, file="scanned_pdf", street="Hafenstrasse 14", city="Hamburg",
      customer="Nordic Imports GmbH", expect=("Valid", [])),
 dict(n=9, vendor="Pioneer Office Mart", no="POM-1120", d=date(2026,10,20), due=date(2026,11,19), fmt="dmy", cur="INR",
      items=[("Office Chair",2,3450.00),("Desk Lamp",3,799.00)], tax=("rate","GST",18,"({pct:g}%)"),
      total_extra=50.00, layout=1, file="pdf", street="3 Residency Road", city="Pune",
      customer="Zenith Co-working", expect=("Error", ["Total"])),
 dict(n=10, vendor="Lotus Textiles", no="LT-2209", d=date(2026,11,9), due=date(2026,12,9), fmt="dMy", cur="INR",
      items=[("Cotton Fabric (m)",25,140.00),("Silk Scarf",6,520.00),("Thread Spools",10,35.00)],
      tax=("rate","GST",12,"({pct:g}%)"), amount_override={1: 3320.00}, layout=2, file="png",
      street="19 Silk Lane", city="Surat", customer="Rani Boutique", expect=("Error", ["Line 2"])),
 dict(n=11, vendor="Harborline Supplies", no=None, d=date(2026,8,14), due=date(2026,9,13), fmt="Mdy", cur="USD",
      items=[("Rope 30m",4,32.00),("Life Jacket",6,45.50)], tax=("rate","Tax",6,"({pct:g}%)"),
      layout=4, unit_col=True, file="pdf", street="200 Dock Street", city="Portland, ME",
      customer="Bay Charters", expect=("Warning", ["Missing field: invoice_number"])),
 dict(n=12, vendor="Delta Print House", no="DPH-640", d=date(2026,12,1), due=date(2026,12,16), fmt="dmy", cur="INR",
      items=[("Flyers A5 (500)",2,1250.00),("Banner 6x3ft",1,980.00)], tax=("hidden",18),
      layout=3, file="jpg", scan=True, street="56 Press Road", city="Chennai",
      customer="Sri Foods", expect=("Warning", ["Total"])),
 dict(n=13, vendor="Quantum Tech Solutions", no="QTS-3150", d=date(2026,11,28), due=date(2026,12,28), fmt="iso", cur="USD",
      items=[("Consulting hours",2.5,80.00),("Server setup",1,300.00),("Training session",2,150.00)],
      tax=("rate","Sales Tax",5,"({pct:g}%)"), subtotal_extra=25.00, layout=2, file="pdf",
      street="1 Innovation Drive", city="Denver, CO", customer="Peak Analytics", expect=("Error", ["Subtotal"])),
 dict(n=14, vendor="Evergreen Organics", no="EO-0932", d="31/02/2026", due=None, fmt="dmy", cur="INR",
      items=[("Organic Rice 5kg",8,410.00),("Cold-pressed Oil 1L",4,360.00)], tax=("rate","GST",5,"({pct:g}%)"),
      layout=1, file="pdf", street="27 Farm Road", city="Mysuru", customer="Healthy Bites",
      expect=("Error", ["Date: invoice_date"])),
 dict(n=15, vendor="Summit Auto Parts", no="SAP-7788", d=date(2026,10,17), due=None, fmt="dmy", cur=None,
      items=[("Brake Pads Set",2,64.00),("Oil Filter",4,9.75),("Spark Plug",8,4.20)], tax=("amount",10),
      omit_subtotal=True, layout=1, file="png", street="450 Ridge Road", city="Denver, CO",
      customer="Mile High Garage", expect=("Warning", ["Missing field: currency", "Missing field: subtotal"])),
]


# --------------------------------------------------- compute printed values ----
def build(s):
    """Work out everything that is PRINTED on the invoice (including deliberate errors)."""
    items = [dict(description=d, quantity=q, unit_price=u, amount=round(q * u, 2)) for d, q, u in s["items"]]
    for idx, amt in s.get("amount_override", {}).items():
        items[idx]["amount"] = amt
    true_sub = round(sum(i["amount"] for i in items), 2)
    sub = round(true_sub + s.get("subtotal_extra", 0), 2)
    discount = round(sub * s["discount_pct"] / 100, 2) if s.get("discount_pct") else None
    shipping = s.get("shipping")
    base = sub - (discount or 0)
    kind, tax_rows, rate = s["tax"][0], [], None
    if kind == "rate":
        tax = round(base * s["tax"][2] / 100, 2); rate = s["tax"][2]
        tax_rows = [(f"{s['tax'][1]} " + s["tax"][3].format(pct=rate), tax)]
    elif kind == "split":
        a, b = round(base * s["tax"][1] / 100, 2), round(base * s["tax"][2] / 100, 2)
        tax = round(a + b, 2); rate = s["tax"][1] + s["tax"][2]
        tax_rows = [(f"CGST ({s['tax'][1]}%)", a), (f"SGST ({s['tax'][2]}%)", b)]
    elif kind == "amount":
        tax = round(base * s["tax"][1] / 100, 2); tax_rows = [("Tax", tax)]
    elif kind == "hidden":
        tax = round(base * s["tax"][1] / 100, 2)
    else:
        tax = 0.0
    total = round(base + tax + (shipping or 0) + s.get("total_extra", 0), 2)
    cur = s["cur"]
    d = s["d"]
    d_text = d if isinstance(d, str) else d.strftime(DATE_FMT[s["fmt"]])
    d_iso = d if isinstance(d, str) else d.isoformat()  # invalid date stays as raw text
    expected = {
        "vendor": s["vendor"], "invoice_number": s["no"], "invoice_date": d_iso,
        "due_date": s["due"].isoformat() if s["due"] else None, "currency": cur,
        "line_items": [dict(i, unit_price=i["unit_price"] if (s["layout"] != 4 or s.get("unit_col")) else None) for i in items],
        "subtotal": None if s.get("omit_subtotal") else sub,
        "tax": tax if tax_rows else None, "total": total,
        "tax_rate": rate, "discount": discount, "shipping": shipping,
    }
    return dict(items=items, sub=sub, tax_rows=tax_rows, total=total, discount=discount, shipping=shipping,
                d_text=d_text, due_text=s["due"].strftime(DATE_FMT[s["fmt"]]) if s["due"] else None,
                expected=expected, pct=s.get("discount_pct"))


# ------------------------------------------------------------ page layouts ----
def T(x, y, s, size=10, bold=False, a="l"):
    return ("t", x, y, s, size, bold, a)

def L(x1, y1, x2, y2):
    return ("l", x1, y1, x2, y2)

def money(v, s):
    return f"{SYMBOL[s['cur']]}{v:,.2f}"

def num(v):
    return f"{v:,.2f}"

def qty_text(q):
    return f"{q:g}"

def totals_block(ops, s, b, y, labels):
    """Right-hand totals: label left of x=370, value right-aligned at x=545."""
    sub_label, total_label = labels
    rows = []
    if not s.get("omit_subtotal"):
        rows.append((sub_label, money(b["sub"], s), False))
    if b["discount"]:
        rows.append((f"Discount ({b['pct']}%)", "-" + money(b["discount"], s), False))
    if b["shipping"]:
        rows.append(("Shipping", money(b["shipping"], s), False))
    rows += [(lab, money(v, s), False) for lab, v in b["tax_rows"]]
    rows.append((total_label, money(b["total"], s), True))
    ops.append(L(360, y - 14, 545, y - 14))
    for lab, val, bold in rows:
        ops += [T(370, y, lab, 10, bold), T(545, y, val, 10, bold, "r")]
        y += 20
    return y

def header_block(ops, s, b, style):
    v, d = s["vendor"], b["d_text"]
    addr = f"{s['street']}, {s['city']}"
    if style == 1:
        ops += [T(50, 60, v, 20, True), T(50, 78, addr, 9), T(50, 90, "Phone: +1 555 0100", 9),
                T(545, 60, "INVOICE", 22, True, "r"), T(545, 84, f"Invoice No: {s['no']}", 10, False, "r")] if s["no"] else \
              [T(50, 60, v, 20, True), T(50, 78, addr, 9), T(545, 60, "INVOICE", 22, True, "r")]
        y = 100
        ops.append(T(545, y, f"Date: {d}", 10, False, "r"))
        if b["due_text"]:
            ops.append(T(545, y + 16, f"Due Date: {b['due_text']}", 10, False, "r"))
        ops += [T(50, 150, "Bill To:", 10, True), T(50, 165, s["customer"], 10)]
        return 215
    if style == 2:
        ops += [T(50, 60, "TAX INVOICE", 20, True), T(50, 90, f"From: {v}", 11, True), T(50, 105, addr, 9)]
        if s["no"]:
            ops.append(T(545, 90, f"Invoice #: {s['no']}", 10, False, "r"))
        ops.append(T(545, 106, f"Invoice Date: {d}", 10, False, "r"))
        if b["due_text"]:
            ops.append(T(545, 122, f"Payment Due: {b['due_text']}", 10, False, "r"))
        ops += [T(50, 160, "Bill To:", 10, True), T(50, 175, s["customer"], 10)]
        return 225
    if style == 3:
        ops += [T(297, 60, v, 16, True, "c"), T(297, 76, addr, 9, False, "c"), T(297, 88, "Thank you for shopping with us", 8, False, "c"),
                T(50, 125, f"Bill No: {s['no']}", 10), T(50, 141, f"Date: {d}", 10)]
        if b["due_text"]:
            ops.append(T(50, 157, f"Due Date: {b['due_text']}", 10))
        return 195
    ops += [T(50, 60, v, 18, True), T(50, 76, addr, 9)]  # style 4
    if s["no"]:
        ops.append(T(50, 110, f"Invoice: {s['no']}", 11, True))
    ops.append(T(50, 126, f"Date of Issue: {d}", 10))
    if b["due_text"]:
        ops.append(T(50, 142, f"Due Date: {b['due_text']}", 10))
    ops += [T(50, 175, f"Customer: {s['customer']}", 10)]
    return 215


def layout(s, b):
    ops, st = [], s["layout"]
    y = header_block(ops, s, b, st)
    ops.append(("r", 45, y - 15, 550, y + 7))  # shaded header band
    if st == 1:
        ops += [T(50, y, "Description", 10, True), T(330, y, "Qty", 10, True, "r"),
                T(430, y, "Unit Price", 10, True, "r"), T(545, y, "Amount", 10, True, "r")]
    elif st == 2:
        ops += [T(50, y, "#", 10, True), T(75, y, "Item", 10, True), T(350, y, "Qty", 10, True, "r"),
                T(440, y, "Rate", 10, True, "r"), T(545, y, "Amount", 10, True, "r")]
    elif st == 3:
        ops += [T(50, y, "Qty", 10, True), T(90, y, "Item", 10, True), T(450, y, "Price", 10, True, "r"),
                T(545, y, "Total", 10, True, "r")]
    else:
        ops += [T(50, y, "Description", 10, True), T(350 if s.get("unit_col") else 430, y, "Qty", 10, True, "r")]
        if s.get("unit_col"):
            ops.append(T(450, y, "Unit Price", 10, True, "r"))
        ops.append(T(545, y, "Amount", 10, True, "r"))
    y += 24
    for i, it in enumerate(b["items"], 1):
        q, u, a = qty_text(it["quantity"]), num(it["unit_price"]), num(it["amount"])
        if st == 1:
            ops += [T(50, y, it["description"]), T(330, y, q, 10, False, "r"), T(430, y, u, 10, False, "r"), T(545, y, a, 10, False, "r")]
        elif st == 2:
            ops += [T(50, y, f"{i}."), T(75, y, it["description"]), T(350, y, q, 10, False, "r"), T(440, y, u, 10, False, "r"), T(545, y, a, 10, False, "r")]
        elif st == 3:
            ops += [T(50, y, q), T(90, y, it["description"]), T(450, y, u, 10, False, "r"), T(545, y, a, 10, False, "r")]
        else:
            ops += [T(50, y, it["description"])]
            if s.get("unit_col"):
                ops += [T(350, y, q, 10, False, "r"), T(450, y, u, 10, False, "r")]
            else:
                ops.append(T(430, y, q, 10, False, "r"))
            ops.append(T(545, y, a, 10, False, "r"))
        y += 22
    ops.append(L(45, y - 14, 550, y - 14))
    labels = {1: ("Subtotal", "Total"), 2: ("Sub Total", "Amount Due"), 3: ("Subtotal", "TOTAL"), 4: ("Subtotal", "Balance Due")}[st]
    totals_block(ops, s, b, y + 12, labels)
    ops += [T(50, 790, "Payment terms: Net 30 days. Thank you for your business.", 9)]
    return ops


# ------------------------------------------------------------- renderers ----
def render_pdf(ops, path):
    pdfmetrics.registerFont(TTFont("DJ", FONT)); pdfmetrics.registerFont(TTFont("DJB", FONT_B))
    c = canvas.Canvas(path, pagesize=(W, H))
    for op in ops:
        if op[0] == "r":
            c.setFillGray(0.92); c.rect(op[1], H - op[4], op[3] - op[1], op[4] - op[2], stroke=0, fill=1); c.setFillGray(0)
        elif op[0] == "l":
            c.line(op[1], H - op[2], op[3], H - op[4])
        else:
            _, x, y, text, size, bold, a = op
            c.setFont("DJB" if bold else "DJ", size)
            {"l": c.drawString, "r": c.drawRightString, "c": c.drawCentredString}[a](x, H - y, text)
    c.save()


def render_image(ops, scan=False):
    img = Image.new("RGB", (W * SCALE, H * SCALE), "white")
    d = ImageDraw.Draw(img)
    for op in ops:
        if op[0] == "r":
            d.rectangle([op[1] * SCALE, op[2] * SCALE, op[3] * SCALE, op[4] * SCALE], fill=(235, 235, 235))
        elif op[0] == "l":
            d.line([op[1] * SCALE, op[2] * SCALE, op[3] * SCALE, op[4] * SCALE], fill="black", width=SCALE)
        else:
            _, x, y, text, size, bold, a = op
            font = ImageFont.truetype(FONT_B if bold else FONT, int(size * SCALE))
            d.text((x * SCALE, y * SCALE), text, font=font, fill="black", anchor={"l": "ls", "r": "rs", "c": "ms"}[a])
    if scan:  # mimic a slightly crooked, soft scan
        img = img.rotate(0.5, resample=Image.BICUBIC, fillcolor="white").filter(ImageFilter.GaussianBlur(0.8))
    return img


def main():
    os.makedirs(INV_DIR, exist_ok=True); os.makedirs(JSON_DIR, exist_ok=True)
    validation = {}
    for s in SPECS:
        b = build(s); ops = layout(s, b)
        name = f"invoice_{s['n']:02d}"
        kind = s["file"]
        if kind == "pdf":
            render_pdf(ops, os.path.join(INV_DIR, name + ".pdf"))
        elif kind == "scanned_pdf":
            img = render_image(ops, scan=True); tmp = os.path.join(INV_DIR, "_tmp.png"); img.save(tmp)
            c = canvas.Canvas(os.path.join(INV_DIR, name + ".pdf"), pagesize=(W, H))
            c.drawImage(ImageReader(tmp), 0, 0, W, H); c.save(); os.remove(tmp)  # image only: no text layer
        elif kind == "png":
            render_image(ops).save(os.path.join(INV_DIR, name + ".png"))
        else:
            render_image(ops, scan=s.get("scan", False)).save(os.path.join(INV_DIR, name + ".jpg"), quality=88)
        with open(os.path.join(JSON_DIR, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(b["expected"], f, indent=2, ensure_ascii=False)
        validation[name] = {"overall": s["expect"][0], "failing_checks": s["expect"][1], "file_type": kind}
    with open(os.path.join(HERE, "expected_validation.json"), "w") as f:
        json.dump(validation, f, indent=2)
    print(f"Created {len(SPECS)} sample invoices in {INV_DIR}")


if __name__ == "__main__":
    main()
