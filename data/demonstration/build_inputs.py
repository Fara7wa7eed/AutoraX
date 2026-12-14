"""Rebuild the sanitized AutoraX synthetic acceptance inputs from the shipped model."""
import csv
import random
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile
import uuid

import pandas as pd

from app.predictor import Predictor

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path(__file__).resolve().parent
DATASET = "autorax_synthetic_demonstration_v1"
TARGET = {"HIGH": 25, "MEDIUM": 15, "LOW": 10}
CAIRO = timezone(timedelta(hours=2))


def save_table(name, fields, rows):
    with (OUTPUT / f"{name}.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    workbook(name, fields, rows)


def workbook(name, fields, rows):
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006/relationships"
    worksheet = "".join("<row>" + "".join(f'<c t="inlineStr"><is><t>{escape(str(v))}</t></is></c>'
                                       for v in row) + "</row>"
                        for row in [fields, *([r.get(k, "") for k in fields] for r in rows)])
    with ZipFile(OUTPUT / f"{name}.xlsx", "w") as z:
        z.writestr("[Content_Types].xml", """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>""")
        z.writestr("_rels/.rels", f'<Relationships xmlns="{pkg}"><Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{pkg}"><Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{namespace}" xmlns:r="{rel}"><sheets><sheet name="AutoraX" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{namespace}"><sheetData>{worksheet}</sheetData></worksheet>')


def main():
    predictor = Predictor(ROOT / "artifacts/late_delivery_v1", ROOT / "config/thresholds.yaml")
    rng = random.Random(88301)
    candidates = []
    locations = ["Cairo", "Giza", "Alexandria", "Obour", "6th of October", "Mansoura", "Tanta", "Suez", "Port Said"]
    items = [("Cleats","Fan Shop",17,627), ("Golf Balls","Apparel",14,29), ("Sporting Goods","Fitness",73,1360)]
    service = [("Same Day",0), ("First Class",1), ("Second Class",2), ("Standard Class",4)]
    for _ in range(1200):
        date = datetime(2026, 12, 5, tzinfo=CAIRO) + timedelta(days=rng.randrange(5), hours=rng.randrange(8,20))
        category, department, category_id, product_id = rng.choice(items)
        mode, days = rng.choice(service)
        city = rng.choice(locations)
        price, quantity = round(rng.uniform(24,380),2), rng.randint(1,5)
        features = dict(scheduled_shipping_days=days, category_name=category, customer_country="Egipto",
                        customer_segment=rng.choice(("Consumer","Corporate","Home Office")), customer_state="CA",
                        department_name=department, market="Africa", order_country="Egipto", order_region="North Africa",
                        order_state=city, order_year=date.year, order_month=date.month,
                        order_day_of_week=date.weekday(), order_hour=date.hour, product_category_id=category_id,
                        product_card_id=product_id, product_price=price, item_quantity=quantity,
                        item_discount_rate=rng.choice([0.0,0.03,0.06,0.12]), shipping_mode=mode)
        candidates.append((date,city,features))
    scores = predictor.model.predict_proba(pd.DataFrame([f for _,_,f in candidates], columns=predictor.features))[:,1]
    counts = Counter()
    orders, scans = [], []
    conditions = ("supplier delay", "warehouse congestion", "inventory shortfall", "carrier capacity review",
                  "delivery commitment watch", "shared disruption exercise", "normal shipment")
    for (date,city,f), score in zip(candidates,scores):
        tier = predictor.tier(float(score), f["shipping_mode"])
        if counts[tier]>=TARGET[tier]:
            continue
        counts[tier]+=1
        number = len(orders)+1
        ref=f"AX-SYNTH-{number:03}"
        condition=conditions[(number-1)%len(conditions)]
        orders.append(dict(shipment_reference=ref, order_datetime=date.isoformat(), **f,
                           order_name=f"Synthetic demonstration shipment {number:02}",
                           order_description=f"Synthetic exercise involving {condition} in {city}.",
                           supplier_id=f"SIM-SUP-{number%4+1:02}", supplier_name=f"Demonstration supplier {number%4+1}",
                           product_name=f"Demo {f['category_name']}",order_value=round(f["product_price"]*f["item_quantity"],2)))
        event_id=str(uuid.uuid5(uuid.NAMESPACE_URL,f"autorax:{DATASET}:{ref}"))
        due=date+timedelta(days=f["scheduled_shipping_days"]+2)
        scans.append(dict(source="warehouse",external_id=f"{ref}-WH",event_id=event_id,
                          occurred_at=(date+timedelta(hours=2)).isoformat(),stage="Storage in",
                          location=f"Synthetic {city} warehouse",estimated_delivery=due.isoformat(),
                          inventory_units=10+number,capacity_units=100,incident_reference=""))
        if number%3==0:
            scans.append(dict(source="carrier",external_id=f"{ref}-CARRIER",event_id=event_id,
                              occurred_at=(date+timedelta(days=1)).isoformat(),stage="Shipping",
                              location=f"Synthetic {city} carrier depot",estimated_delivery=due.isoformat(),
                              inventory_units="",capacity_units="",incident_reference=""))
    assert len(orders)==50 and counts==TARGET, counts
    save_table("Synthetic_Orders_50", list(orders[0]), orders)
    save_table("Synthetic_Checkpoints", list(scans[0]), scans)
    workbook("Blank_Checkpoint_Template", list(scans[0]), [])
    print(f"Shipped model {predictor.meta['model_version']}: {dict(counts)}, {len(scans)} checkpoint inputs")


if __name__=="__main__":
    main()
