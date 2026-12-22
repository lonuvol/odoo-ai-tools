from odoo import models
from odoo.addons.ai_tool.tools import aitool
from odoo.addons.ai_tool_business.common import atomic_write
from odoo.addons.ai_tool_business.tools import ID, TEXT, positive, scoped
from odoo.exceptions import ValidationError


class AiTool(models.Model):
    _inherit = "ai.tool"

    @aitool(
        input_schema={
            "company_id": ID,
            "name": TEXT,
            "is_company": {"type": "boolean"},
            "country_id": ID,
            **dict.fromkeys("email phone vat street zip city".split(), TEXT),
        },
        required_inputs=["company_id", "name", "is_company"],
        output_schema={"id": ID},
    )
    @atomic_write
    def _ai_create_partner(
        self, company_id, name, is_company, country_id=None, **values
    ):
        env = scoped(self, company_id)
        if (
            not isinstance(name, str)
            or not name.strip()
            or type(is_company) is not bool
            or set(values) - set("email phone vat street zip city".split())
            or any(not isinstance(v, str) for v in values.values())
        ):
            raise ValidationError("Invalid contact")
        if country_id is not None:
            values["country_id"] = positive(country_id)
        if values.get("vat") and env["res.partner"].search_count(
            [("vat", "=ilike", values["vat"].strip())]
        ):
            raise ValidationError("Partner VAT already exists")
        partner = env["res.partner"].create(
            dict(
                values, name=name.strip(), company_id=company_id, is_company=is_company
            )
        )
        return {"id": partner.id}

    @aitool(
        input_schema={"company_id": ID, "vat": TEXT},
        required_inputs=["company_id", "vat"],
        output_schema={},
    )
    def _ai_match_invoice_partner(self, company_id, vat):
        """Find visible partners by VAT number in the selected company."""
        env = scoped(self, company_id)
        if not vat.strip() or "%" in vat or "_" in vat:
            raise ValidationError("Expected a VAT number")
        return {
            "partners": env["res.partner"].search_read(
                [
                    ("vat", "=ilike", vat.strip()),
                    ("company_id", "in", [False, company_id]),
                ],
                ["name", "vat"],
                limit=10,
            )
        }
