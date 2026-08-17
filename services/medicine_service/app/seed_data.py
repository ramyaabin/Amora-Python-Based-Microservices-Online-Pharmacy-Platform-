"""
Seeds the medicine catalogue with demo/sample data ONLY.

Run inside the container:
    python -m app.seed_data

All records are clearly flagged is_demo_data=True and names use a
"Demo" naming convention combined with real, harmless generic-drug-name
patterns (e.g. "-paracetamol", "-cetirizine") purely for realism.
This is NOT real medical/prescribing information.
"""
import asyncio
import random

from app.database import SessionLocal, init_models
from app.models import Medicine

CATEGORIES = ["Pain Relief", "Vitamins", "Cold & Flu", "Allergy", "Digestive", "Skin Care"]
MANUFACTURERS = ["Amora Labs Demo", "Northline Demo Pharma", "Bluecrest Demo Health", "Verdant Demo Bio"]

# (name, generic_name, category, prescription_required)
CATALOGUE: list[tuple[str, str, str, bool]] = [
    ("Demo Paracetamol 500mg", "paracetamol", "Pain Relief", False),
    ("Demo Ibuprofen 200mg", "ibuprofen", "Pain Relief", False),
    ("Demo Aspirin 300mg", "aspirin", "Pain Relief", False),
    ("Demo Naproxen 250mg", "naproxen", "Pain Relief", True),
    ("Demo Diclofenac Gel", "diclofenac", "Pain Relief", True),
    ("Demo Codeine Compound", "codeine", "Pain Relief", True),
    ("Demo Tramadol 50mg", "tramadol", "Pain Relief", True),
    ("Demo Muscle Relief Rub", "menthol/camphor", "Pain Relief", False),
    ("Demo Vitamin C 1000mg", "ascorbic acid", "Vitamins", False),
    ("Demo Vitamin D3 2000IU", "cholecalciferol", "Vitamins", False),
    ("Demo Vitamin B12 Complex", "cyanocobalamin", "Vitamins", False),
    ("Demo Multivitamin Daily", "multivitamin", "Vitamins", False),
    ("Demo Iron Supplement", "ferrous sulfate", "Vitamins", False),
    ("Demo Calcium + D3", "calcium carbonate", "Vitamins", False),
    ("Demo Omega-3 Fish Oil", "omega-3", "Vitamins", False),
    ("Demo Zinc Tablets", "zinc gluconate", "Vitamins", False),
    ("Demo Folic Acid 400mcg", "folic acid", "Vitamins", False),
    ("Demo Cold & Flu Relief", "paracetamol/phenylephrine", "Cold & Flu", False),
    ("Demo Cough Syrup", "dextromethorphan", "Cold & Flu", False),
    ("Demo Decongestant Tablets", "pseudoephedrine", "Cold & Flu", False),
    ("Demo Throat Lozenges", "benzocaine", "Cold & Flu", False),
    ("Demo Nasal Spray", "oxymetazoline", "Cold & Flu", False),
    ("Demo Flu Relief Max", "paracetamol/dextromethorphan", "Cold & Flu", False),
    ("Demo Vapor Rub", "camphor/eucalyptus", "Cold & Flu", False),
    ("Demo Antihistamine 10mg", "cetirizine", "Allergy", False),
    ("Demo Loratadine 10mg", "loratadine", "Allergy", False),
    ("Demo Fexofenadine 120mg", "fexofenadine", "Allergy", False),
    ("Demo Allergy Eye Drops", "ketotifen", "Allergy", False),
    ("Demo Steroid Nasal Spray", "fluticasone", "Allergy", True),
    ("Demo EpiPen Style Auto-Injector (Demo)", "epinephrine (demo)", "Allergy", True),
    ("Demo Antacid Chewables", "calcium carbonate", "Digestive", False),
    ("Demo Omeprazole 20mg", "omeprazole", "Digestive", True),
    ("Demo Loperamide 2mg", "loperamide", "Digestive", False),
    ("Demo Laxative Tablets", "senna", "Digestive", False),
    ("Demo Probiotic Capsules", "lactobacillus", "Digestive", False),
    ("Demo Rehydration Salts", "oral rehydration salts", "Digestive", False),
    ("Demo Simethicone Gas Relief", "simethicone", "Digestive", False),
    ("Demo Ranitidine Alternative 150mg", "famotidine", "Digestive", True),
    ("Demo Moisturizing Cream", "ceramide complex", "Skin Care", False),
    ("Demo Hydrocortisone Cream 1%", "hydrocortisone", "Skin Care", False),
    ("Demo Antifungal Cream", "clotrimazole", "Skin Care", False),
    ("Demo Acne Gel", "benzoyl peroxide", "Skin Care", False),
    ("Demo Sunscreen SPF50", "zinc oxide", "Skin Care", False),
    ("Demo Antiseptic Solution", "chlorhexidine", "Skin Care", False),
    ("Demo Eczema Relief Cream", "colloidal oatmeal", "Skin Care", True),
    ("Demo Wound Healing Ointment", "bacitracin", "Skin Care", False),
    ("Demo Insect Bite Relief", "hydrocortisone/lidocaine", "Skin Care", False),
    ("Demo Sleep Aid 25mg", "diphenhydramine", "Pain Relief", False),
    ("Demo Migraine Relief", "sumatriptan", "Pain Relief", True),
    ("Demo Electrolyte Sports Tablets", "electrolyte blend", "Vitamins", False),
]


def _price_for(index: int) -> float:
    random.seed(index)  # deterministic-ish demo pricing
    return round(random.uniform(3.99, 49.99), 2)


def _stock_for(index: int) -> int:
    random.seed(index + 1000)
    return random.choice([0, 5, 8, 15, 25, 40, 60, 100, 150])


async def seed() -> None:
    from sqlalchemy import select

    await init_models()
    async with SessionLocal() as db:
        for i, (name, generic, category, rx_required) in enumerate(CATALOGUE):
            sku = f"AMORA-DEMO-{i + 1:04d}"
            existing = (await db.execute(select(Medicine).where(Medicine.sku == sku))).scalar_one_or_none()
            if existing:
                continue
            medicine = Medicine(
                sku=sku,
                name=name,
                generic_name=generic,
                category=category,
                manufacturer=MANUFACTURERS[i % len(MANUFACTURERS)],
                description=(
                    f"{name} is DEMO/SAMPLE data for the Amora portfolio project. "
                    "It does not represent a real, approved medical product and must "
                    "not be used for any real health decision."
                ),
                price=_price_for(i),
                stock_quantity=_stock_for(i),
                prescription_required=rx_required,
                active=True,
                image_filename=f"medicine_{i + 1:02d}.png",
                is_demo_data=True,
            )
            db.add(medicine)
        await db.commit()
        print(f"Seeded {len(CATALOGUE)} demo medicines.")


if __name__ == "__main__":
    asyncio.run(seed())
