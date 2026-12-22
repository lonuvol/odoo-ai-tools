import base64
import binascii
import hashlib
import io
import math
from pathlib import PurePath

from odoo import models
from odoo.addons.ai_tool.tools import aitool
from odoo.addons.ai_tool_account.tools import LINE
from odoo.addons.ai_tool_business.common import (
    FLAG,
    ID,
    NUM,
    TEXT,
    atomic_write,
    scoped,
    tool,
)
from odoo.addons.ai_tool_business.tools import lookup
from odoo.exceptions import ValidationError
from odoo.tools.pdf import PdfFileReader
from PIL import Image

MAX_BYTES = 10_000_000


def decode_document(filename, file_base64):
    if (
        not isinstance(filename, str)
        or not filename
        or len(filename) > 200
        or "/" in filename
        or "\\" in filename
        or not filename.isprintable()
        or not isinstance(file_base64, str)
        or len(file_base64) > 4 * ((MAX_BYTES + 2) // 3)
    ):
        raise ValidationError("Invalid name or oversized file")
    try:
        raw = base64.b64decode(file_base64, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValidationError("Expected standard base64") from exc
    if not raw or len(raw) > MAX_BYTES:
        raise ValidationError("File must be between 1 byte and 10 MB")
    ext = PurePath(filename).suffix.lower()
    try:
        if ext == ".pdf" and raw.startswith(b"%PDF-"):
            reader = PdfFileReader(io.BytesIO(raw), strict=False)
            if not reader.isEncrypted and reader.getNumPages() > 0:
                return raw, "application/pdf"
        elif ext in (".png", ".jpg", ".jpeg"):
            with Image.open(io.BytesIO(raw)) as image:
                expected = "PNG" if ext == ".png" else "JPEG"
                if (
                    image.format == expected
                    and image.width * image.height <= 40_000_000
                ):
                    image.verify()
                    return raw, "image/" + expected.lower()
    except Exception as exc:
        raise ValidationError("Unreadable PDF or image") from exc
    raise ValidationError(
        "Expected an unencrypted PDF, PNG or JPEG matching the filename"
    )


def normalize(value):
    return "".join(c for c in (value or "").upper() if c.isalnum())


def verify_vat(partner, supplied):
    if not supplied:
        return
    vat = normalize(partner.vat)
    if not isinstance(supplied, str) or not vat or normalize(supplied) != vat:
        raise ValidationError("VAT number differs from selected record")


class Preview(Exception):
    """Stop the savepoint before persisting a preview."""


class AiTool(models.Model):
    _inherit = "ai.tool"

    @aitool(input_schema={"vat": TEXT}, required_inputs=["vat"], output_schema={})
    def _ai_identify_invoice_company(self, vat):
        """Find allowed buyer companies by VAT. Select explicitly when multiple companies match."""
        if not isinstance(vat, str) or not normalize(vat):
            raise ValidationError("Expected VAT number")
        return {
            "companies": [
                {"id": co.id, "name": co.name}
                for co in self.env.user.company_ids
                if normalize(co.vat) == normalize(vat)
            ]
        }

    @tool(
        "filename file_base64 partner_id journal_id ref invoice_date currency lines expected_untaxed expected_tax expected_total",
        filename=TEXT,
        file_base64=TEXT,
        partner_id=ID,
        journal_id=ID,
        ref=TEXT,
        invoice_date=TEXT,
        currency=TEXT,
        lines={"type": "array", "items": LINE, "minItems": 1, "maxItems": 100},
        expected_untaxed=NUM,
        expected_tax=NUM,
        expected_total=NUM,
        buyer_vat=TEXT,
        supplier_vat=TEXT,
        due_date=TEXT,
        payment_term_id=ID,
        payment_mode_id=ID,
        confirm=FLAG,
    )
    @atomic_write
    def _ai_create_vendor_bill_from_document(
        self,
        company_id,
        filename,
        file_base64,
        partner_id,
        journal_id,
        ref,
        invoice_date,
        currency,
        lines,
        expected_untaxed,
        expected_tax,
        expected_total,
        buyer_vat=None,
        supplier_vat=None,
        due_date=None,
        payment_term_id=None,
        payment_mode_id=None,
        confirm=False,
    ):
        """Pass original PDF/JPEG/PNG and extracted values. Include VAT numbers when printed. Preview by default. Set confirm=true only after review to save a draft with the original file."""
        env = scoped(self, company_id)
        supplier = lookup(env, "res.partner", partner_id)
        verify_vat(env.company.partner_id, buyer_vat)
        verify_vat(supplier.commercial_partner_id, supplier_vat)
        if (
            not isinstance(ref, str)
            or not ref.strip()
            or type(confirm) is not bool
            or any(
                type(n) not in (float, int) or not math.isfinite(n)
                for n in (expected_untaxed, expected_tax, expected_total)
            )
        ):
            raise ValidationError("Check reference, totals and confirmation")
        raw, mime = decode_document(filename, file_base64)
        digest = hashlib.sha256(raw).hexdigest()
        existing = env["account.move"].search(
            [
                ("company_id", "=", company_id),
                ("move_type", "=", "in_invoice"),
                ("state", "!=", "cancel"),
                ("commercial_partner_id", "=", supplier.commercial_partner_id.id),
                ("ref", "=ilike", ref.strip()),
            ],
            limit=1,
        )
        if existing:
            raise ValidationError("Supplier reference already exists")
        Attachment = env["ir.attachment"].with_context(image_no_postprocess=True)
        if Attachment.search_count(
            [
                ("company_id", "=", company_id),
                ("res_model", "=", "account.move"),
                ("checksum", "=", Attachment._compute_checksum(raw)),
            ]
        ):
            raise ValidationError("Document already attached to an accounting entry")
        try:
            with env.cr.savepoint():
                created = self._ai_create_invoice(
                    company_id,
                    partner_id,
                    journal_id,
                    invoice_date,
                    "in_invoice",
                    lines,
                    ref=ref.strip(),
                    due_date=due_date,
                    payment_term_id=payment_term_id,
                    payment_mode_id=payment_mode_id,
                )
                bill = env["account.move"].browse(created["id"])
                cur = bill.currency_id
                if cur.name != currency or bill.amount_total <= 0:
                    raise ValidationError("Check invoice currency and positive total")
                for label, actual, expected in [
                    ("untaxed", bill.amount_untaxed, expected_untaxed),
                    ("tax", bill.amount_tax, expected_tax),
                    ("total", bill.amount_total, expected_total),
                ]:
                    if cur.compare_amounts(actual, expected):
                        raise ValidationError(
                            "Mismatch in %s: Odoo calculated %s, expected %s"
                            % (label, actual, expected)
                        )
                result = {
                    "company_id": company_id,
                    "partner_id": partner_id,
                    "ref": bill.ref,
                    "currency": cur.name,
                    "untaxed": bill.amount_untaxed,
                    "tax": bill.amount_tax,
                    "total": bill.amount_total,
                    "sha256": digest,
                    "filename": filename,
                    "state": "preview",
                }
                if not confirm:
                    raise Preview()
                doc = Attachment.create(
                    {
                        "name": filename,
                        "raw": raw,
                        "mimetype": mime,
                        "company_id": company_id,
                        "res_model": "account.move",
                        "res_id": bill.id,
                        "public": False,
                    }
                )
                if doc.raw != raw:
                    raise ValidationError("Attachment changed during storage")
                bill.message_main_attachment_id = doc
                result.update(id=bill.id, attachment_id=doc.id, state="draft")
        except Preview:
            pass
        return result
