import json
import re
from dataclasses import dataclass
from pathlib import Path
from datetime import datetime

REFERENCE_DIR = Path(__file__).resolve().parent.parent / "reference"


@dataclass
class Issue:
    field: str
    rule: str
    message: str
    severity: str = "error"


def load_reference() -> tuple[dict, list[dict]]:
    company = json.loads((REFERENCE_DIR / "company.json").read_text(encoding="utf-8"))
    suppliers = json.loads((REFERENCE_DIR / "suppliers.json").read_text(encoding="utf-8"))
    return company, suppliers


def check_iban(iban: str) -> bool:
    if not iban:
        return False
    iban = iban.replace(" ", "").upper()
    if not re.match(r"^[A-Z]{2}\d{2}[A-Z0-9]+$", iban):
        return False
    if len(iban) < 15 or len(iban) > 34:
        return False
    rearranged = iban[4:] + iban[:4]
    numeric = ""
    for char in rearranged:
        if char.isdigit():
            numeric += char
        else:
            numeric += str(ord(char) - ord('A') + 10)
    try:
        return int(numeric) % 97 == 1
    except ValueError:
        return False


def check_edrpou(code: str) -> bool:
    if not code or not code.isdigit() or len(code) != 8:
        return False
    digits = [int(d) for d in code]
    weights = [1, 2, 3, 4, 5, 6, 7]
    s = sum(d * w for d, w in zip(digits[:7], weights))
    check_digit = s % 11
    if check_digit == 10:
        check_digit = 0
    return check_digit == digits[7]


def check_rnokpp(code: str) -> bool:
    if not code or not code.isdigit() or len(code) != 10:
        return False
    digits = [int(d) for d in code]
    weights = [-1, 5, 7, 9, 4, 6, 10, 5, 7]
    s = sum(d * w for d, w in zip(digits[:9], weights))
    check_digit = (s % 11) % 10
    return check_digit == digits[9]


def check_code(code: str) -> bool:
    if not code:
        return False
    if len(code) == 8:
        return check_edrpou(code)
    if len(code) == 10:
        return check_rnokpp(code)
    return False


def check(document: dict) -> list[Issue]:
    issues = []

    def add(field, rule, message, severity="error"):
        issues.append(Issue(field=field, rule=rule, message=message, severity=severity))

    if not document.get("document_type") or document["document_type"].lower() not in ("рахунок", "рахунок на оплату"):
        add("document_type", "type", "Це не рахунок на оплату", "error")

    if not document.get("invoice_number"):
        add("invoice_number", "required", "Відсутній номер рахунку")

    iban = document.get("supplier_iban")
    if iban and not check_iban(iban):
        add("supplier_iban", "iban", "IBAN не пройшов перевірку mod 97")

    sup_code = document.get("supplier_code")
    if sup_code and not check_code(sup_code):
        add("supplier_code", "code", "Код постачальника невалідний")

    buyer_code = document.get("buyer_code")
    if buyer_code and not check_code(buyer_code):
        add("buyer_code", "code", "Код покупця невалідний")

    try:
        company, suppliers = load_reference()
        buyer_name = (document.get("buyer_name") or "").strip().lower()
        expected_buyer = company.get("name", "").strip().lower()
        if buyer_name and expected_buyer and buyer_name != expected_buyer:
            add("buyer_name", "buyer", f"Покупець не '{company.get('name')}'", "warning")
        if buyer_code and company.get("code") and buyer_code != company.get("code"):
            add("buyer_code", "buyer", "Код покупця не збігається з нашим", "warning")

        supplier_name = (document.get("supplier_name") or "").strip().lower()
        known_supplier = None
        for s in suppliers:
            if s.get("name", "").strip().lower() == supplier_name:
                known_supplier = s
                break
        if known_supplier:
            if iban and known_supplier.get("iban") and iban.replace(" ", "").upper() != known_supplier["iban"].replace(" ", "").upper():
                add("supplier_iban", "supplier_iban", "IBAN не збігається з довідником для цього постачальника", "error")
        elif supplier_name:
            add("supplier_name", "supplier", "Постачальник не знайдений у довіднику", "warning")
    except Exception:
        pass

    items = document.get("items") or []
    total_calc = 0.0
    for i, item in enumerate(items):
        qty = item.get("quantity")
        price = item.get("price")
        amount = item.get("amount")
        if qty is not None and price is not None and amount is not None:
            expected = round(qty * price, 2)
            if abs(expected - amount) > 0.02:
                add(f"items.{i}.amount", "arithmetic", f"Кількість×Ціна = {expected}, але сума {amount}")
        if amount is not None:
            total_calc += amount

    total_without_vat = document.get("total_without_vat")
    if total_without_vat is not None and items:
        if abs(total_calc - total_without_vat) > 0.05:
            add("total_without_vat", "arithmetic", f"Сума рядків = {total_calc:.2f}, але разом без ПДВ = {total_without_vat}")

    vat = document.get("vat_amount")
    total_vat = document.get("total_with_vat")
    if total_without_vat is not None and vat is not None and total_vat is not None:
        if abs((total_without_vat + vat) - total_vat) > 0.05:
            add("total_with_vat", "arithmetic", f"Разом без ПДВ + ПДВ = {total_without_vat + vat:.2f}, але до сплати {total_vat}")

    inv_date = document.get("invoice_date")
    if inv_date:
        try:
            d = datetime.strptime(inv_date, "%Y-%m-%d")
            if d > datetime.now():
                add("invoice_date", "date", "Дата рахунку в майбутньому")
        except ValueError:
            add("invoice_date", "date", f"Неможливо розпізнати дату: {inv_date}", "warning")

    return issues