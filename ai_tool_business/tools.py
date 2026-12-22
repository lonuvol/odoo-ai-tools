from odoo import models
from odoo.addons.ai_tool.tools import aitool
from odoo.exceptions import ValidationError

ID = {"type": "integer", "minimum": 1}
TEXT = {"type": "string"}


def positive(value):
    if type(value) is not int or value < 1:
        raise ValidationError("Expected a positive ID")
    return value


def scoped(model, company_id):
    if positive(company_id) not in model.env.user.company_ids.ids:
        raise ValidationError("Company not allowed")
    return model.with_context(
        allowed_company_ids=[company_id],
        tracking_disable=True,
        mail_create_nosubscribe=True,
    ).env


def lookup(env, model, key):
    record = env[model].search([("id", "=", positive(key))], limit=1)
    if not record:
        raise ValidationError("Record unavailable in this company")
    if "company_ids" in record._fields and model in ("res.partner", "product.product"):
        if record.company_ids and env.company not in record.company_ids:
            raise ValidationError("Record unavailable in this company")
    elif record.company_id and record.company_id != env.company:
        raise ValidationError("Record unavailable in this company")
    return record


class AiTool(models.Model):
    _inherit = "ai.tool"

    @aitool(input_schema={}, output_schema={})
    def _ai_list_companies(self):
        return {"companies": self.env.user.company_ids.read(["name"])}
