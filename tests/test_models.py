from prescription_explained.models import FieldConfidence, MedicineRecord, Product, Salt


def record(**conf):
    c = {"name": 0.95, "dose": 0.9, "timing": 0.9, "duration": 0.9} | conf
    return MedicineRecord(name_as_written="Dolo 650", confidence=FieldConfidence(**c))


def test_uncertain_fields_are_below_threshold():
    assert record().uncertain_fields(0.8) == []
    assert record(name=0.4, duration=0.7).uncertain_fields(0.8) == ["name", "duration"]


def test_price_per_unit():
    p = Product(id="1", name="Dolo 650 Tablet", price=30.0, units=15, salts=[Salt(name="X")])
    assert p.price_per_unit == 2.0
    assert Product(id="2", name="Y", salts=[]).price_per_unit is None
