import re
from typing import Optional


def clean(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None

    value = re.sub(r"\s+", " ", value).strip()

    return value or None


def normalize_date(value: Optional[str]) -> Optional[str]:
    if not value:
        return None

    value = value.strip()

    match = re.search(
        r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})",
        value,
    )

    if not match:
        return value

    day, month, year = match.groups()

    return f"{int(day):02d}/{int(month):02d}/{year}"


def get_section(
    text: str,
    start_marker: str,
    end_marker: str,
) -> str:

    pattern = (
        re.escape(start_marker)
        + r"(.*?)"
        + re.escape(end_marker)
    )

    match = re.search(
        pattern,
        text,
        flags=re.I | re.S,
    )

    if not match:
        return ""

    return match.group(1).strip()


def first_line(block: str) -> Optional[str]:

    for line in block.splitlines():

        line = line.strip()

        if line:
            return line

    return None


def extract_email(block: str) -> Optional[str]:

    match = re.search(
        r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}",
        block,
        flags=re.I,
    )

    return match.group(0) if match else None


def extract_phone(block: str) -> Optional[str]:

    match = re.search(
        r"\+\d[\d\s-]{6,}\d",
        block,
    )

    if not match:
        return None

    return re.sub(
        r"\s+",
        " ",
        match.group(0),
    ).strip()


def extract_contact(block: str) -> Optional[str]:

    match = re.search(
        r"Contact\s+person\s*:?\s*(.+)",
        block,
        flags=re.I,
    )

    if not match:
        return None

    contact = match.group(1).strip()

    lines = block.splitlines()

    for index, line in enumerate(lines):

        if re.search(
            r"Contact\s+person",
            line,
            flags=re.I,
        ):

            current = re.sub(
                r"^.*?Contact\s+person\s*:?\s*",
                "",
                line,
                flags=re.I,
            ).strip()

            parts = []

            if current:
                parts.append(current)

            next_index = index + 1

            while next_index < len(lines):

                next_line = lines[next_index].strip()

                if not next_line:
                    break

                if "@" in next_line:
                    break

                if re.match(
                    r"^(tel\s*:|\+?\d)",
                    next_line,
                    flags=re.I,
                ):
                    break

                if re.match(
                    r"^(Pickup address|Address)",
                    next_line,
                    flags=re.I,
                ):
                    break

                parts.append(next_line)

                next_index += 1

            if parts:
                return clean(
                    " ".join(parts)
                )

    return clean(contact)


def extract_address(block: str) -> Optional[str]:

    lines = [
        line.strip()
        for line in block.splitlines()
        if line.strip()
    ]

    address_lines = []

    collecting = False

    for line in lines:

        if re.match(
            r"^Address\s*:?",
            line,
            flags=re.I,
        ):

            collecting = True

            first_address_line = re.sub(
                r"^Address\s*:?\s*",
                "",
                line,
                flags=re.I,
            )

            if first_address_line:
                address_lines.append(
                    first_address_line
                )

            continue

        if collecting:

            if re.match(
                r"^(Contact\s+person|Contact\s+Person|"
                r"Pickup\s+address|tel\s*:)",
                line,
                flags=re.I,
            ):
                break

            if "@" in line:
                break

            if re.match(
                r"^\+\d",
                line,
            ):
                break

            address_lines.append(line)

    return clean(
        ", ".join(address_lines)
    )


def extract_country(
    address: Optional[str],
) -> Optional[str]:

    if not address:
        return None

    known_countries = [
        "United States",
        "Singapore",
        "India",
        "Germany",
        "United Kingdom",
        "France",
        "Italy",
        "Canada",
        "Mexico",
        "Australia",
        "China",
        "Japan",
    ]

    lowered = address.lower()

    for country in known_countries:

        if country.lower() in lowered:
            return country

    return None


def parse_party(
    block: str,
) -> dict:

    name = first_line(block)

    address = extract_address(block)

    return {
        "name": name,
        "contact": extract_contact(block),
        "address": address,
        "raw_section": block.strip() or None,
        "email": extract_email(block),
        "phone": extract_phone(block),
        "country": extract_country(address),
    }


def deduplicate_description(
    description: str,
) -> Optional[str]:

    if not description:
        return None

    parts = [
        part.strip()
        for part in description.split(",")
        if part.strip()
    ]

    result = []
    seen = set()

    for part in parts:

        key = part.lower()

        if key in seen:
            continue

        seen.add(key)

        result.append(part)

    return ", ".join(result) or None


def normalize_material(
    material: Optional[str],
) -> Optional[str]:

    if not material:
        return None

    material = re.sub(
        r"\s+",
        " ",
        material,
    ).strip()

    # Repairs PDF line wrapping such as:
    #
    # 3.3
    # 211
    #
    # becoming:
    #
    # 3.3211
    material = re.sub(
        r"(\d\.\d)\s+(\d{3})\b",
        r"\1\2",
        material,
    )

    return material


def parse_products(
    text: str,
) -> list[dict]:

    match = re.search(
        r"Pos\.\s*Goods\s+description(.*?)Totals:",
        text,
        flags=re.I | re.S,
    )

    if not match:
        return []

    product_text = match.group(1)

    product_text = re.sub(
        r"\s+",
        " ",
        product_text,
    )

    # Repair wrapped material grade numbers.
    product_text = re.sub(
        r"(\d\.\d)\s+(\d{3})\b",
        r"\1\2",
        product_text,
    )

    pattern = re.compile(
        r"Part\s*#\s*"
        r"(?P<part_number>[^,\s]+)"
        r"\s*,\s*"
        r"(?P<description>.*?)"
        r"\s+Material:\s*"
        r"(?P<material>.*?)"
        r"\s+"
        r"(?P<net_weight>\d+(?:\.\d+)?)"
        r"\s+"
        r"(?P<hs_code>\d{6,12})"
        r"\s+"
        r"(?P<country>[A-Za-z][A-Za-z ]*?)"
        r"\s+"
        r"(?P<quantity>\d+)"
        r"\s+(?:US|USD)?\s*\$"
        r"(?P<unit_price>\d[\d,]*(?:\.\d+)?)"
        r"\s+(?:US|USD)?\s*\$"
        r"(?P<position_price>\d[\d,]*(?:\.\d+)?)",
        flags=re.I,
    )

    products = []

    for product_match in pattern.finditer(
        product_text
    ):

        description = (
            product_match
            .group("description")
            .strip()
        )

        material = (
            product_match
            .group("material")
            .strip()
        )

        products.append(
            {
                "part_number":
                    product_match.group(
                        "part_number"
                    ),

                "description":
                    deduplicate_description(
                        description
                    ),

                "material":
                    normalize_material(
                        material
                    ),

                "net_weight_kg":
                    float(
                        product_match.group(
                            "net_weight"
                        )
                    ),

                "hs_code":
                    product_match.group(
                        "hs_code"
                    ),

                "india_hsn": None,

                "india_hsn_code": None,

                "country_of_origin":
                    clean(
                        product_match.group(
                            "country"
                        )
                    ),

                "quantity":
                    int(
                        product_match.group(
                            "quantity"
                        )
                    ),

                "currency_symbol": "$",

                "unit_price":
                    float(
                        product_match.group(
                            "unit_price"
                        ).replace(
                            ",",
                            "",
                        )
                    ),

                "position_price":
                    float(
                        product_match.group(
                            "position_price"
                        ).replace(
                            ",",
                            "",
                        )
                    ),
            }
        )

    return products


def parse_shipment(
    text: str,
) -> dict:

    dimensions = None
    package_weight = None
    total_quantity = None
    total_amount = None

    totals_match = re.search(
        r"Totals:\s*"
        r"\d+\s+positions?"
        r"\s+Packaging:\s*"
        r"([^,]+)"
        r",\s*"
        r"(\d+(?:\.\d+)?)\s*kg"
        r"\s+Q-ty:\s*"
        r"(\d+)"
        r"\s+(?:US|USD)?\s*\$"
        r"(\d[\d,]*(?:\.\d+)?)",
        text,
        flags=re.I | re.S,
    )

    if totals_match:

        dimensions = clean(
            totals_match.group(1)
        )

        package_weight = float(
            totals_match.group(2)
        )

        total_quantity = int(
            totals_match.group(3)
        )

        total_amount = float(
            totals_match.group(4).replace(
                ",",
                "",
            )
        )

    return {
        "package_dimensions":
            dimensions,

        "package_weight_kg":
            package_weight,

        "net_weight_kg":
            None,

        "total_quantity":
            total_quantity,

        "total_amount":
            total_amount,

        # Dollar symbol is present, but the source
        # does not explicitly print USD here.
        "currency":
            None,

        "exchange_rate":
            None,

        "awb_number":
            None,

        "shipping_bill_number":
            None,

        "shipping_bill_date":
            None,

        "rodtep_yes_no":
            None,

        "rodtep_total_line_items":
            None,

        "rodtep_claimed_line_items":
            None,

        "freight":
            None,

        "insurance":
            None,

        "commission":
            None,

        "discount":
            None,

        "packing_charges":
            None,

        "package_count":
            None,

        "state_origin":
            None,

        "district_origin":
            None,
    }


def _parse_invoice_legacy(
    text: str,
) -> dict:

    exporter_block = get_section(
        text,
        "Shipper / Exporter of record:",
        "Importer of record:",
    )

    importer_block = get_section(
        text,
        "Importer of record:",
        "Ship to / Consignee:",
    )

    consignee_block = get_section(
        text,
        "Ship to / Consignee:",
        "Sold to:",
    )

    sold_to_block = get_section(
        text,
        "Sold to:",
        "Invoice details:",
    )

    invoice_number = None
    invoice_date = None
    po_number = None

    match = re.search(
        r"Invoice\s+Number\s*:\s*(.+)",
        text,
        flags=re.I,
    )

    if match:
        invoice_number = clean(
            match.group(1)
        )

    match = re.search(
        r"Invoice\s+Issue\s+Date\s*:\s*(.+)",
        text,
        flags=re.I,
    )

    if match:
        invoice_date = normalize_date(
            match.group(1)
        )

    match = re.search(
        r"Purchase\s+Order\s*:\s*(.+)",
        text,
        flags=re.I,
    )

    if match:
        po_number = clean(
            match.group(1)
        )

    products = parse_products(text)

    shipment = parse_shipment(text)

    return {
        "invoice": {
            "number":
                invoice_number,

            "date":
                invoice_date,

            "order_date":
                None,

            "po_number":
                po_number,
        },

        "exporter":
            parse_party(
                exporter_block
            ),

        "importer":
            parse_party(
                importer_block
            ),

        "consignee":
            parse_party(
                consignee_block
            ),

        "sold_to":
            parse_party(
                sold_to_block
            ),

        "product": {
            "line_items":
                products
        },

        "shipment":
            shipment,

        "company": {
            "iec": None,
            "gstin": None,
        },

        "bank": {
            "code": None,
            "account_number": None,
            "ifsc": None,
            "swift_code": None,
        },
    }


def local_result_is_complete(
    data: dict,
) -> bool:

    invoice = data.get(
        "invoice",
        {}
    )

    product = data.get(
        "product",
        {}
    )

    shipment = data.get(
        "shipment",
        {}
    )

    line_items = product.get(
        "line_items",
        []
    )

    if not invoice.get("number"):
        return False

    if not invoice.get("date"):
        return False

    if not invoice.get("po_number"):
        return False

    if not line_items:
        return False

    if not shipment.get(
        "package_dimensions"
    ):
        return False

    if shipment.get(
        "total_amount"
    ) is None:
        return False

    return True

# Flexible text-only fallback; successful legacy results remain untouched.
def _normalize_invoice_labels(text):
    aliases = [
        (r"(?:Invoice\s+(?:No\.?|#|ID))", "Invoice Number"),
        (r"(?:Invoice\s+Date|Date\s+of\s+Invoice|Invoice\s+Issued\s+Date)", "Invoice Issue Date"),
        (r"(?:Purchase\s+Order\s+(?:No\.?|Number|#)|PO\s*(?:No\.?|Number|#))", "Purchase Order"),
        (r"(?:Exporter|Shipper)(?:\s+of\s+record)?", "Shipper / Exporter of record"),
        (r"Importer", "Importer of record"),
        (r"(?:Consignee|Ship\s+to)", "Ship to / Consignee"),
        (r"(?:Buyer|Bill\s+to)", "Sold to"),
        (r"Invoice\s+Information", "Invoice details"),
        (r"(?:Total|Grand\s+Total)", "Totals"),
        (r"(?:Qty\.?|Quantity)", "Q-ty"),
        (r"(?:Packing|Package\s+details)", "Packaging"),
        (r"(?:Material\s+(?:Type|Grade|Specification))", "Material"),
    ]
    for pattern, label in aliases:
        text = re.sub(r"(?im)(^|(?<=\s))" + pattern + r"[ \t]*:", lambda m: m.group(1) + label + ":", text)
    text = re.sub(r"(?i)\b(?:Pos\.?|Position|Item\s+No\.?)\s+(?:Goods\s+description|Product\s+description|Item\s+description|Description\s+of\s+goods|Description)", "Pos. Goods description", text)
    text = re.sub(r"(?i)\bPart\s*(?:No\.?|Number)\s*[:#]?\s*", "Part #", text)
    return text


def _flexible_products(text):
    # Preserve line boundaries to distinguish position numbers from descriptions.
    header = re.search(r"Pos\.\s*Goods\s+description", text, re.I)
    if not header:
        return []
    body = text[header.end():]
    body = re.split(r"(?im)^\s*Totals\s*:", body, maxsplit=1)[0]
    body = re.sub(r"(?im)^\s*(?:--- PAGE \d+ ---|Commercial InvoiceFOR CUSTOMS USE ONLY)\s*$", "", body)
    row = re.compile(
        r"(?m)^\s*(?P<position>\d+)\s*\n"
        r"(?P<description>(?:(?!\n\s*\d+\s*\n|Material\s*:).)+?)"
        r"\s+Material\s*:\s*(?P<material>.*?)"
        r"\s+(?P<weight>\d+(?:\.\d+)?)\s+(?P<hs>\d{6,12})"
        r"\s+(?P<country>[A-Za-z][A-Za-z ]*?)\s+(?P<qty>\d+)"
        r"\s+(?:US\s*\$|USD\s*\$?|\$)\s*(?P<unit>\d[\d,]*(?:\.\d+)?)"
        r"\s+(?:US\s*\$|USD\s*\$?|\$)\s*(?P<total>\d[\d,]*(?:\.\d+)?)",
        re.I | re.S,
    )
    items = []
    for m in row.finditer(body):
        desc = clean(m['description'])
        part = re.match(r"Part\s*#\s*([^,\s]+)\s*,?\s*", desc or '', re.I)
        if part:
            desc = desc[part.end():]
        material = clean(m['material'])
        # Customs notes are not material grades; retain them in description.
        split = re.split(r"(?i)\s+(?=Prototype for testing|Primary HTS:)", material or '', maxsplit=1)
        material = normalize_material(split[0])
        if len(split) > 1:
            desc = (desc or '').rstrip(', ') + ', ' + split[1]
        items.append(dict(part_number=part.group(1) if part else None,
            description=deduplicate_description(desc), material=material,
            net_weight_kg=float(m['weight']), hs_code=m['hs'], india_hsn=None,
            india_hsn_code=None, country_of_origin=clean(m['country']),
            quantity=int(m['qty']), currency_symbol='$',
            unit_price=float(m['unit'].replace(',', '')),
            position_price=float(m['total'].replace(',', ''))))
    return items


def parse_invoice_locally(text):
    original = _parse_invoice_legacy(text)
    normalized = _normalize_invoice_labels(text)
    candidate = _parse_invoice_legacy(normalized)
    expected = re.search(r"(?i)Totals:\s*(\d+)\s+(?:positions?|items?|lines?)", normalized)
    count = int(expected.group(1)) if expected else None
    existing = original['product']['line_items']
    if local_result_is_complete(original) and (count is None or len(existing) == count):
        return original
    alternate = _flexible_products(normalized)
    options = [candidate['product']['line_items'], alternate]
    for items in options:
        if len(items) > len(existing) and (count is None or len(items) == count):
            existing = items
    original['product']['line_items'] = existing
    for section in ('invoice', 'exporter', 'importer', 'consignee', 'sold_to', 'shipment'):
        for key, value in candidate[section].items():
            if original[section].get(key) in (None, '') and value not in (None, ''):
                original[section][key] = value
    return original
