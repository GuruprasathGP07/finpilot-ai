"""Render synthetic supplier bills to PDF with 4 distinct layouts and optional scan noise."""

import io
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import FigureCanvasPdf
from matplotlib.patches import Rectangle
from PIL import Image, ImageEnhance, ImageFilter

from data_gen.config import SHOP_ADDRESS, SHOP_GSTIN, SHOP_NAME
from data_gen.models import Bill


def _build_bill_figure(bill: Bill) -> plt.Figure:
    """Create a matplotlib figure for the bill using one of 4 distinct layouts."""
    layout = bill.layout_id
    fig = plt.figure(figsize=(8.27, 11.69), dpi=150)  # A4
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 140)
    ax.axis("off")

    font_map = {
        1: "DejaVu Serif",
        2: "DejaVu Sans",
        3: "DejaVu Sans Mono",
        4: "DejaVu Sans",
    }
    font = font_map[layout]

    if layout == 1:
        # Classic bordered tax invoice with Buyer GSTIN
        ax.add_patch(Rectangle((5, 8), 90, 126, fill=False, edgecolor="#222222", linewidth=1.2))
        ax.text(50, 130, "TAX INVOICE", ha="center", va="top", fontsize=15, fontweight="bold", fontfamily=font)
        ax.text(8, 123, bill.supplier_name, fontsize=12, fontweight="bold", fontfamily=font)
        ax.text(8, 119, bill.supplier_address, fontsize=8.5, fontfamily=font)
        ax.text(8, 115, f"Supplier GSTIN: {bill.supplier_gstin}", fontsize=9, fontweight="bold", fontfamily=font)

        ax.text(92, 123, f"Invoice No: {bill.invoice_number}", ha="right", fontsize=9.5, fontweight="bold", fontfamily=font)
        ax.text(92, 119, f"Date: {bill.bill_date.isoformat()}", ha="right", fontsize=9, fontfamily=font)
        ax.text(92, 115, f"Due Date: {bill.due_date.isoformat()}", ha="right", fontsize=9, fontfamily=font)

        ax.plot([5, 95], [111, 111], color="#444444", linewidth=0.8)
        ax.text(8, 107, f"Bill To: {SHOP_NAME}", fontsize=9.5, fontweight="bold", fontfamily=font)
        ax.text(8, 103, SHOP_ADDRESS, fontsize=8.5, fontfamily=font)
        ax.text(8, 99, f"Buyer GSTIN: {SHOP_GSTIN}", fontsize=9, fontfamily=font)
        table_top = 93

    elif layout == 2:
        # Modern colored header bar with Buyer GSTIN
        ax.add_patch(Rectangle((0, 124), 100, 16, facecolor="#1E3A5F", edgecolor="none"))
        ax.text(6, 133, "GST INVOICE", color="white", fontsize=16, fontweight="bold", fontfamily=font)
        ax.text(6, 127, bill.supplier_name, color="#E2E8F0", fontsize=11, fontfamily=font)
        ax.text(94, 133, f"GSTIN: {bill.supplier_gstin}", color="white", ha="right", fontsize=9.5, fontweight="bold", fontfamily=font)
        ax.text(94, 127, f"Inv #{bill.invoice_number}", color="#E2E8F0", ha="right", fontsize=9.5, fontfamily=font)

        ax.text(6, 118, f"From: {bill.supplier_address}", fontsize=8.5, fontfamily=font)
        ax.text(6, 113, f"Bill Date: {bill.bill_date.isoformat()}   |   Due Date: {bill.due_date.isoformat()}", fontsize=8.5, fontfamily=font)

        ax.add_patch(Rectangle((6, 97), 88, 13, facecolor="#F8FAFC", edgecolor="#CBD5E1", linewidth=0.8))
        ax.text(8, 106, f"Billed To: {SHOP_NAME}", fontsize=9.5, fontweight="bold", fontfamily=font)
        ax.text(8, 102, SHOP_ADDRESS, fontsize=8.5, fontfamily=font)
        ax.text(8, 98.5, f"Recipient GSTIN: {SHOP_GSTIN}", fontsize=8.5, fontfamily=font)
        table_top = 92

    elif layout == 3:
        # Wholesale monospace layout WITHOUT Buyer GSTIN
        ax.text(50, 132, bill.supplier_name.upper(), ha="center", fontsize=13, fontweight="bold", fontfamily=font)
        ax.text(50, 127.5, bill.supplier_address, ha="center", fontsize=8, fontfamily=font)
        ax.text(50, 123.5, f"GST No.: {bill.supplier_gstin}", ha="center", fontsize=9, fontweight="bold", fontfamily=font)
        ax.plot([6, 94], [120, 120], color="#111111", linestyle="--", linewidth=1.0)
        ax.text(50, 116, "INVOICE", ha="center", fontsize=11, fontweight="bold", fontfamily=font)

        ax.text(6, 110, f"Bill No : {bill.invoice_number}", fontsize=8.5, fontfamily=font)
        ax.text(6, 106, f"Date    : {bill.bill_date.isoformat()}", fontsize=8.5, fontfamily=font)
        ax.text(6, 102, f"Due     : {bill.due_date.isoformat()}", fontsize=8.5, fontfamily=font)
        ax.text(55, 110, f"Party: {SHOP_NAME[:30]}", fontsize=8.5, fontfamily=font)
        ax.text(55, 106, SHOP_ADDRESS[:36], fontsize=8, fontfamily=font)
        table_top = 96

    else:
        # Layout 4: Two-column split header WITHOUT Buyer GSTIN
        ax.text(6, 132, "CREDIT BILL / TAX INVOICE", fontsize=13, fontweight="bold", color="#2D3748", fontfamily=font)
        ax.plot([6, 94], [129, 129], color="#2D3748", linewidth=1.5)

        ax.text(6, 124, bill.supplier_name, fontsize=11, fontweight="bold", fontfamily=font)
        ax.text(6, 120, bill.supplier_address, fontsize=8.5, fontfamily=font)
        ax.text(6, 115, f"Customer: {SHOP_NAME}", fontsize=9, fontfamily=font)
        ax.text(6, 111, SHOP_ADDRESS, fontsize=8, fontfamily=font)

        ax.text(94, 124, f"Invoice: {bill.invoice_number}", ha="right", fontsize=9.5, fontweight="bold", fontfamily=font)
        ax.text(94, 120, f"Bill Date: {bill.bill_date.isoformat()}", ha="right", fontsize=8.5, fontfamily=font)
        ax.text(94, 116, f"Credit Due: {bill.due_date.isoformat()}", ha="right", fontsize=8.5, fontfamily=font)
        ax.text(94, 112, f"Tax ID (GSTIN): {bill.supplier_gstin}", ha="right", fontsize=8.5, fontweight="bold", fontfamily=font)
        table_top = 104

    # Line items table header
    y = table_top
    ax.add_patch(Rectangle((6, y - 4), 88, 5.5, facecolor="#E2E8F0", edgecolor="#333333", linewidth=0.6))
    headers = [
        (7, "Item Description", "left"),
        (37, "HSN", "left"),
        (47, "Qty", "right"),
        (58, "Rate", "right"),
        (70, "Taxable", "right"),
        (79, "GST%", "right"),
        (93, "Total", "right"),
    ]
    for x, label, align in headers:
        ax.text(x, y - 2.2, label, ha=align, va="center", fontsize=8, fontweight="bold", fontfamily=font)

    y -= 8
    for item in bill.items:
        ax.text(7, y, item.description[:28], ha="left", fontsize=8, fontfamily=font)
        ax.text(37, y, item.hsn_code, ha="left", fontsize=8, fontfamily=font)
        ax.text(47, y, str(item.quantity), ha="right", fontsize=8, fontfamily=font)
        ax.text(58, y, f"{item.unit_price:,.2f}", ha="right", fontsize=8, fontfamily=font)
        ax.text(70, y, f"{item.taxable_value:,.2f}", ha="right", fontsize=8, fontfamily=font)
        ax.text(79, y, f"{item.gst_rate:.0f}%", ha="right", fontsize=8, fontfamily=font)
        ax.text(93, y, f"{item.line_total:,.2f}", ha="right", fontsize=8, fontfamily=font)
        y -= 5.2

    ax.plot([6, 94], [y + 1.5, y + 1.5], color="#555555", linewidth=0.7)

    # Tax & Totals summary
    summary_y = y - 4
    ax.text(64, summary_y, "Taxable Subtotal:", ha="left", fontsize=8.5, fontfamily=font)
    ax.text(93, summary_y, f"INR {bill.subtotal:,.2f}", ha="right", fontsize=8.5, fontfamily=font)
    summary_y -= 4.5

    if bill.cgst_total > 0 or bill.sgst_total > 0:
        ax.text(64, summary_y, "CGST:", ha="left", fontsize=8.5, fontfamily=font)
        ax.text(93, summary_y, f"INR {bill.cgst_total:,.2f}", ha="right", fontsize=8.5, fontfamily=font)
        summary_y -= 4.5
        ax.text(64, summary_y, "SGST:", ha="left", fontsize=8.5, fontfamily=font)
        ax.text(93, summary_y, f"INR {bill.sgst_total:,.2f}", ha="right", fontsize=8.5, fontfamily=font)
        summary_y -= 4.5

    if bill.igst_total > 0:
        ax.text(64, summary_y, "IGST:", ha="left", fontsize=8.5, fontfamily=font)
        ax.text(93, summary_y, f"INR {bill.igst_total:,.2f}", ha="right", fontsize=8.5, fontfamily=font)
        summary_y -= 4.5

    ax.plot([63, 94], [summary_y + 2, summary_y + 2], color="#222222", linewidth=0.9)
    ax.text(64, summary_y - 1.5, "Grand Total:", ha="left", fontsize=10, fontweight="bold", fontfamily=font)
    ax.text(93, summary_y - 1.5, f"INR {bill.grand_total:,.2f}", ha="right", fontsize=10, fontweight="bold", fontfamily=font)

    # Optional note / terms box
    note_text = bill.extra_note or "Terms: Goods once sold will not be taken back. Subject to local jurisdiction."
    ax.text(6, 22, "Notes / Terms:", fontsize=8, fontweight="bold", fontfamily=font)
    ax.text(6, 18, note_text, fontsize=7.5, fontfamily=font, va="top", wrap=True)

    return fig


def _apply_scan_noise(img: Image.Image, rng: random.Random) -> Image.Image:
    """Apply realistic scanner artifacts (skew, blur, speckle noise, contrast jitter)."""
    angle = rng.uniform(-2.0, 2.0)
    rotated = img.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False, fillcolor=(247, 245, 240))

    blurred = rotated.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.4, 0.8)))

    arr = np.array(blurred, dtype=np.int16)
    np_rng = np.random.default_rng(rng.randint(0, 2**31 - 1))
    noise = np_rng.normal(0, 7.5, size=arr.shape)
    arr = np.clip(arr + noise, 0, 255).astype(np.uint8)

    # Occasional speckle dots
    speckle_mask = np_rng.random(size=arr.shape[:2]) < 0.0025
    arr[speckle_mask] = np_rng.integers(40, 120, size=(speckle_mask.sum(), 3), dtype=np.uint8)

    noisy_img = Image.fromarray(arr)
    noisy_img = ImageEnhance.Contrast(noisy_img).enhance(rng.uniform(0.88, 1.08))
    noisy_img = ImageEnhance.Brightness(noisy_img).enhance(rng.uniform(0.93, 1.03))
    return noisy_img


def render_bill_pdf(bill: Bill, output_path: Path, rng: random.Random) -> None:
    """Render a Bill to PDF, adding scan noise if bill.is_noisy_scan is True."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig = _build_bill_figure(bill)

    try:
        if not bill.is_noisy_scan:
            canvas = FigureCanvasPdf(fig)
            canvas.print_pdf(str(output_path))
        else:
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=150)
            buf.seek(0)
            with Image.open(buf) as img:
                rgb = img.convert("RGB")
                noisy = _apply_scan_noise(rgb, rng)
                noisy.save(str(output_path), "PDF", resolution=150.0)
    finally:
        plt.close(fig)
