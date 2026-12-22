import base64
import csv
import hashlib
import io
import math
import zipfile

import openpyxl
from odoo import fields, models
from odoo.addons.ai_tool_business.common import (
    FLAG,
    ID,
    PAGE,
    TEXT,
    atomic_write,
    choice,
    positive,
    scoped,
    tool,
)
from odoo.addons.ai_tool_stock.tools import (
    internal,
    quantity,
    require_confirmation,
    stock_product,
)
from odoo.exceptions import ValidationError

COLUMNS = [
    "company_id",
    "location_id",
    "product_id",
    "quant_id",
    "reference",
    "product",
    "unit",
    "lot",
    "package",
    "owner",
    "expected",
    "counted",
]
MAX_ROWS = 2000


def safe(text):
    text = str(text or "")
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def read_counts(filename, file_base64):
    if not isinstance(file_base64, str) or len(file_base64) > 7000000:
        raise ValidationError("Maximum file size 5 MB")
    raw = base64.b64decode(file_base64, validate=True)
    if len(raw) > 5000000:
        raise ValidationError("File too large")
    if filename.lower().endswith(".csv"):
        rows = csv.reader(io.StringIO(raw.decode("utf-8-sig")))
    elif filename.lower().endswith(".xlsx"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if (
                len(z.infolist()) > 100
                or sum(m.file_size for m in z.infolist()) > 25000000
            ):
                raise ValidationError("Oversized workbook")
        book = openpyxl.load_workbook(
            io.BytesIO(raw), read_only=True, data_only=False, keep_links=False
        )
        if len(book.worksheets) != 1:
            raise ValidationError("Expected one sheet")
        sheet = book.active
        sheet.reset_dimensions()
        rows = sheet.iter_rows(values_only=True, max_col=len(COLUMNS))
    else:
        raise ValidationError("Expected XLSX or UTF-8 CSV")
    if list(next(rows, [])) != COLUMNS:
        raise ValidationError("Use the exported template")
    result = []
    for number, row in enumerate(rows, 2):
        if number > MAX_ROWS + 1 or len(row) != len(COLUMNS):
            raise ValidationError("Check file size and columns")
        if row[-1] in (None, ""):
            continue
        try:
            cid, lid, pid, qid = [int(str(v or 0)) for v in row[:4]]
            expected, counted = float(row[-2]), float(row[-1])
        except (ValueError, TypeError):
            raise ValidationError("Invalid numbers on row %s" % number)
        result.append((cid, lid, pid, qid, expected, counted))
    if not result:
        raise ValidationError("No counts found")
    return result, hashlib.sha256(raw).hexdigest()


def review(env, location_id, filename, file_base64, apply=False):
    loc = internal(env, location_id)
    rows, digest = read_counts(filename, file_base64)
    quants = env["stock.quant"].with_context(inventory_mode=True)
    seen = set()
    changes = []
    impact = 0
    selected = quants.browse()
    for cid, lid, pid, qid, expected, count in rows:
        if cid != env.company.id or lid != loc.id or not math.isfinite(expected):
            raise ValidationError("Wrong company, location or expected quantity")
        p = stock_product(env, pid)
        quantity(count, p, zero=True)
        key = (pid, qid)
        if key in seen:
            raise ValidationError("Duplicate count")
        seen.add(key)
        domain = [("location_id", "=", loc.id), ("product_id", "=", pid)]
        if qid:
            q = quants.search(domain + [("id", "=", positive(qid))], limit=1)
            if not q or q.inventory_quantity_set or abs(q.quantity - expected) > 1e-8:
                raise ValidationError(
                    "Stale, missing or pending count for quant %s" % qid
                )
            if (
                q.owner_id
                or (p.tracking != "none" and not q.lot_id)
                or (p.tracking == "serial" and count not in (0, 1))
            ):
                raise ValidationError("Review owner or tracking in Odoo")
            if count < q.reserved_quantity:
                raise ValidationError("Count below reserved quantity")
        else:
            if expected or p.tracking != "none" or quants.search_count(domain):
                raise ValidationError(
                    "New row requires untracked product with no quant and expected zero"
                )
            q = quants.browse()
        diff = count - expected
        if abs(diff) < 1e-8:
            continue
        value = env.company.currency_id.round(diff * p.standard_price)
        impact += value
        changes.append(
            dict(
                product_id=pid,
                quant_id=qid,
                expected=expected,
                counted=count,
                difference=diff,
                estimated_value=value,
            )
        )
        if apply:
            if not q:
                q = quants.create(
                    dict(product_id=pid, location_id=loc.id, inventory_quantity=count)
                )
            else:
                q.write({"inventory_quantity": count})
            selected |= q
    if selected:
        action = selected.action_apply_inventory()
        if isinstance(action, dict):
            raise ValidationError("Review the adjustment wizard in Odoo")
    return dict(
        sha256=digest,
        rows=len(rows),
        differences=len(changes),
        estimated_value=impact,
        currency=env.company.currency_id.name,
        applied=apply,
    ), changes


class InventorySheet(models.Model):
    _name = "ai.inventory.sheet"
    _description = "Inventory count sheet"

    name = fields.Char(required=True)
    company_id = fields.Many2one("res.company", required=True, index=True)
    content = fields.Binary(required=True, attachment=False)


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool("location_id", location_id=ID, format=choice("xlsx", "csv"), offset=PAGE)
    @atomic_write
    def _ai_get_inventory_sheet(self, company_id, location_id, format="xlsx", offset=0):
        """Generate a private count sheet for one exact location. Use the authenticated URL. Fill counted only. Blank means skip."""
        env = scoped(self, company_id)
        loc = internal(env, location_id)
        if type(offset) != int or offset < 0 or format not in ("xlsx", "csv"):
            raise ValidationError("Invalid page or format")
        quants = env["stock.quant"].search(
            [
                ("location_id", "=", loc.id),
                ("owner_id", "=", False),
                ("product_id.type", "=", "product"),
            ],
            order="id",
            limit=MAX_ROWS + 1,
            offset=offset,
        )
        rows = [COLUMNS]
        for q in quants[:MAX_ROWS]:
            p = q.product_id
            rows.append(
                [
                    company_id,
                    loc.id,
                    p.id,
                    q.id,
                    safe(p.default_code),
                    safe(p.display_name),
                    safe(p.uom_id.name),
                    safe(q.lot_id.name),
                    safe(q.package_id.name),
                    "",
                    q.quantity,
                    None,
                ]
            )
        if format == "xlsx":
            book = openpyxl.Workbook()
            sheet = book.active
            sheet.freeze_panes = "E2"
            for row in rows:
                sheet.append(row)
            for col in "ABCDEFGHIJKL":
                sheet.column_dimensions[col].width = 35 if col == "F" else 16
            output = io.BytesIO()
            book.save(output)
            raw = output.getvalue()
        else:
            output = io.StringIO()
            csv.writer(output).writerows(rows)
            raw = output.getvalue().encode("utf-8-sig")
        doc = env["ai.inventory.sheet"].create(
            {
                "name": "inventory-%s-%s-%s.%s" % (company_id, loc.id, offset, format),
                "company_id": company_id,
                "content": base64.b64encode(raw),
            }
        )
        return {
            "sheet_id": doc.id,
            "url": "/web/content/ai.inventory.sheet/%s/content/%s?download=true"
            % (doc.id, doc.name),
            "rows": len(rows) - 1,
            "next_offset": offset + MAX_ROWS if len(quants) > MAX_ROWS else None,
        }

    @tool(
        "location_id filename file_base64",
        location_id=ID,
        filename=TEXT,
        file_base64=TEXT,
        offset=PAGE,
    )
    def _ai_compare_inventory(
        self, company_id, location_id, filename, file_base64, offset=0
    ):
        """Import counts for preview only. Estimated impact uses current product cost. Review every page before approval."""
        if type(offset) != int or offset < 0:
            raise ValidationError("Invalid offset")
        result, changes = review(
            scoped(self, company_id), location_id, filename, file_base64
        )
        result.update(
            changes=changes[offset : offset + 50],
            next_offset=offset + 50 if len(changes) > offset + 50 else None,
        )
        return result

    @tool(
        "location_id filename file_base64 reviewed_sha256 confirm",
        location_id=ID,
        filename=TEXT,
        file_base64=TEXT,
        reviewed_sha256=TEXT,
        confirm=FLAG,
    )
    @atomic_write
    def _ai_apply_inventory_adjustment(
        self, company_id, location_id, filename, file_base64, reviewed_sha256, confirm
    ):
        """Post the explicitly approved count sheet. This changes stock and can generate accounting entries."""
        require_confirmation(confirm)
        env = scoped(self, company_id)
        if not env.user.has_group("stock.group_stock_manager"):
            raise ValidationError("Inventory manager required")
        if read_counts(filename, file_base64)[1] != reviewed_sha256:
            raise ValidationError("File changed since review")
        return review(env, location_id, filename, file_base64, apply=True)[0]
