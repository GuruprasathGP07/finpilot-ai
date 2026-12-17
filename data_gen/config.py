"""Configuration settings for synthetic data generation."""

from datetime import date
from pathlib import Path

# Shop settings (home state is configurable here, not hard-coded elsewhere)
SHOP_NAME = "Shree Ganesh Kirana & General Stores"
SHOP_STATE_CODE = "33"  # Tamil Nadu
SHOP_STATE_NAME = "Tamil Nadu"
SHOP_GSTIN = "33AABCS1429B1Z1"
SHOP_ADDRESS = "42 Market Yard Road, Chennai, Tamil Nadu 600001"

# Reproducibility and date window
SEED = 42
START_DATE = date(2026, 4, 1)
END_DATE = date(2026, 7, 31)
AS_OF_DATE = date(2026, 8, 15)  # Fixed reference date for overdue checks

# Dataset sizes
NUM_SUPPLIERS = 20
NUM_BILLS = 150
ERRORS_PER_TYPE = 8
SCAN_NOISE_RATIO = 0.30
NUM_RAG_QUESTIONS = 50
NUM_UNANSWERABLE_QUESTIONS = 10

# Output paths
BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
BILLS_DIR = OUTPUT_DIR / "bills"
