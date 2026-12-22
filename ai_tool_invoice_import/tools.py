from odoo import models
from odoo.addons.ai_tool_business.common import (
    ID,
    NUM,
    atomic_write,
    duplicates,
    scoped,
    tool,
)
from odoo.addons.ai_tool_business.tools import lookup
from odoo.addons.ai_tool_document.tools import source_document
from odoo.exceptions import ValidationError


def parse_document(env, key):
    doc = source_document(env, key)
    wizard = env["account.invoice.import"]
    config = {
        "company": env.company,
        "origin": doc.name,
        "debug_disable_company_check": False,
    }
    wizard._update_import_config(config)
    config["create_bank_account"] = False
    parsed = wizard.parse_invoice(doc.raw, doc.name, config)
    return wizard, parsed, config


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool("attachment_id", attachment_id=ID)
    def _ai_analyze_invoice_document(self, company_id, attachment_id):
        """Parse an existing Odoo document with installed OCA parsers. No OCR."""
        env = scoped(self, company_id)
        wizard, parsed, config = parse_document(env, attachment_id)
        return {
            k: str(parsed[k])
            for k in ("BT-1", "BT-2", "BT-3", "BT-5", "BT-109", "BT-110", "BT-112")
            if k in parsed
        }

    @tool(
        "attachment_id partner_id expected_total",
        attachment_id=ID,
        partner_id=ID,
        expected_total=NUM,
    )
    @atomic_write
    def _ai_import_vendor_bill(
        self, company_id, attachment_id, partner_id, expected_total
    ):
        """Import a checked document as a draft. Requires an existing matched supplier and matching total."""
        env = scoped(self, company_id)
        partner = lookup(env, "res.partner", partner_id)
        wizard, parsed, config = parse_document(env, attachment_id)
        buyer = wizard._get_company_dict(parsed, config).get("vat_identifier")
        if (
            buyer
            and "".join(buyer.split()).upper()
            != "".join((env.company.vat or "").split()).upper()
        ):
            raise ValidationError("Buyer VAT does not match company")
        if "BT-112" not in parsed:
            raise ValidationError("Missing document total")
        match = config.get("partner") or wizard._match_partner(parsed, config)
        if not match or match.id != partner.id:
            raise ValidationError("Supplier mismatch")
        if duplicates(env, partner.id, "in_invoice", parsed.get("BT-1")):
            raise ValidationError("Duplicate bill")
        config.update(
            partner=partner, create_bank_account=False, if_already_exists="raise"
        )
        inv = wizard.create_invoice(parsed, config)
        if (
            not inv
            or inv.company_id != env.company
            or inv.state != "draft"
            or inv.move_type != "in_invoice"
            or inv.partner_id != partner
            or inv.currency_id.compare_amounts(inv.amount_total, expected_total)
            or inv.currency_id.compare_amounts(
                inv.amount_total, float(parsed["BT-112"])
            )
        ):
            raise ValidationError("Unexpected import result")
        return {
            "id": inv.id,
            "state": inv.state,
            "amount_total": inv.amount_total,
            "currency": inv.currency_id.name,
        }
