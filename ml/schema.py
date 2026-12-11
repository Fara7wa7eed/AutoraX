"""Feature schema v1 (brief section 3.4) and the fields that must never reach a feature, payload, prompt or log."""
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA_ROOT = Path(os.environ.get("AUTORAX_DATA_ROOT", REPO / "data/pack/autorax_data_layer_v1_1"))
DATACO_CLEAN = DATA_ROOT / "data/real_ml/DataCo_clean_ml_dataset.csv"
DATASET_NAME = "DataCo_clean_ml_dataset.csv"
DATASET_VERSION = "v1_1"
FEATURE_SCHEMA_VERSION = "1.0.0"

NUMERIC = [
    "scheduled_shipping_days", "product_price", "item_quantity", "item_discount_rate",
    "order_year", "order_month", "order_day_of_week", "order_hour",
    "product_category_id", "product_card_id",
]
CATEGORICAL = [
    "shipping_mode", "market", "order_region", "order_country", "order_state",
    "customer_segment", "customer_country", "customer_state", "department_name", "category_name",
]
FEATURES = NUMERIC + CATEGORICAL
TARGET = "target_late_delivery"

# Raw DataCo names (section 3.3) plus their snake_case forms, and v1 exclusions pending timing review.
LEAKAGE_RAW = [
    "Days for shipping (real)", "Delivery Status", "shipping date (DateOrders)", "Late_delivery_risk",
    "Order Status", "Benefit per order", "Order Profit Per Order", "Order Item Profit Ratio", "Sales",
    "Sales per customer", "Order Item Total",
]
PII_RAW = [
    "Customer Fname", "Customer Lname", "Customer Email", "Customer Password", "Customer Street",
    "Customer Zipcode", "Order Zipcode", "Customer Id", "Order Customer Id", "Order Id", "Order Item Id",
    "Order Item Cardprod Id", "Product Image", "Product Description",
]
EXCLUDED_SNAKE = [
    "days_for_shipping_real", "actual_shipping_days", "delivery_status", "shipping_date", "late_delivery_risk",
    "order_status", "benefit_per_order", "order_profit_per_order", "order_item_profit_ratio", "sales",
    "sales_per_customer", "order_item_total", "customer_fname", "customer_lname", "customer_email",
    "customer_password", "customer_street", "customer_zipcode", "order_zipcode", "customer_id",
    "order_customer_id", "order_id", "order_item_id", "product_image", "product_description",
    "transaction_type", "customer_city", "order_city",
]
EXCLUDED = set(LEAKAGE_RAW) | set(PII_RAW) | set(EXCLUDED_SNAKE) | {TARGET}

MODES = ["Same Day", "First Class", "Second Class", "Standard Class"]
