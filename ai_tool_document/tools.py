from odoo import models
from odoo.addons.ai_tool_business.common import (
    ID,
    PAGE,
    PERIOD,
    atomic_write,
    check_draft,
    page,
    period,
    positive,
    scoped,
    tool,
)
from odoo.addons.ai_tool_business.tools import lookup
from odoo.exceptions import ValidationError


def source_document(env, key):
    doc = env["ir.attachment"].browse(positive(key)).exists()
    if not doc:
        raise ValidationError("Document unavailable")
    doc.check("read")
    if (
        doc.company_id != env.company
        or doc.type != "binary"
        or doc.file_size > 10000000
        or not (
            doc.mimetype in ("application/pdf", "application/xml", "text/xml")
            or (
                doc.mimetype == "text/plain"
                and doc.name.lower().endswith(".xml")
                and doc.raw.lstrip().startswith(b"<")
            )
        )
    ):
        raise ValidationError("Expected PDF or XML of this company up to 10 MB")
    return doc


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool("start end", **PERIOD, offset=PAGE)
    def _ai_get_missing_invoice_documents(self, company_id, start, end, offset=0):
        """Vendor bills without a visible PDF, JPEG or PNG directly attached. Offset pages through all bills."""
        env = scoped(self, company_id)
        result = page(
            env,
            "account.move",
            "name ref invoice_date partner_id",
            period(start, end, "invoice_date")
            + [("move_type", "=", "in_invoice"), ("state", "!=", "cancel")],
            offset,
        )
        ids = [r["id"] for r in result["records"]]
        found = (
            env["ir.attachment"]
            .search(
                [
                    ("res_model", "=", "account.move"),
                    ("res_id", "in", ids),
                    ("mimetype", "in", ["application/pdf", "image/jpeg", "image/png"]),
                ]
            )
            .mapped("res_id")
        )
        result["records"] = [r for r in result["records"] if r["id"] not in found]
        return result

    @tool("invoice_id", invoice_id=ID)
    def _ai_get_invoice_documents(self, company_id, invoice_id):
        """List invoice attachments and authenticated download paths. No public tokens."""
        env = scoped(self, company_id)
        inv = lookup(env, "account.move", invoice_id)
        if not inv.is_invoice():
            raise ValidationError("Expected invoice")
        docs = env["ir.attachment"].search(
            [
                ("res_model", "=", "account.move"),
                ("res_id", "=", inv.id),
                ("type", "=", "binary"),
            ],
            limit=50,
        )
        return {
            "documents": [
                {
                    "id": d.id,
                    "name": d.name,
                    "mime": d.mimetype,
                    "url": "/web/content/%s?download=true" % d.id,
                }
                for d in docs
            ]
        }

    @tool("invoice_id attachment_id", invoice_id=ID, attachment_id=ID)
    @atomic_write
    def _ai_attach_invoice_document(self, company_id, invoice_id, attachment_id):
        """Copy an accessible PDF or XML from this company to a draft. Reject duplicate files."""
        env = scoped(self, company_id)
        inv = check_draft(env, invoice_id)
        doc = source_document(env, attachment_id)
        if env["ir.attachment"].search_count(
            [
                ("res_model", "=", "account.move"),
                ("res_id", "=", inv.id),
                ("checksum", "=", doc.checksum),
            ]
        ):
            raise ValidationError("Already attached")
        new = env["ir.attachment"].create(
            {
                "name": doc.name,
                "raw": doc.raw,
                "res_model": "account.move",
                "res_id": inv.id,
                "company_id": company_id,
                "public": False,
            }
        )
        return {"id": new.id}
