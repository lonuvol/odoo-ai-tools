import math

from odoo import Command, fields, models
from odoo.addons.ai_tool.tools import aitool
from odoo.addons.ai_tool_business.common import atomic_write, duplicates
from odoo.addons.ai_tool_business.tools import ID, TEXT, lookup, positive, scoped
from odoo.exceptions import ValidationError

NUMBER = {"type": "number"}
READ = {
    "res.partner": "name vat email phone street zip city country_id company_id",
    "account.move": "name ref move_type partner_id invoice_date invoice_date_due invoice_payment_term_id state amount_total amount_residual currency_id journal_id invoice_line_ids",
    "account.move.line": "move_id name product_id quantity price_unit tax_ids price_subtotal",
    "account.journal": "name type code currency_id",
    "account.tax": "name type_tax_use amount amount_type price_include",
    "product.product": "name default_code list_price taxes_id supplier_taxes_id",
    "account.account": "code name account_type",
    "account.payment.term": "name",
    "res.country": "name code",
}
LINE = {
    "type": "object",
    "properties": {
        "product_id": ID,
        "account_id": ID,
        "discount": NUMBER,
        "quantity": NUMBER,
        "price_unit": NUMBER,
        "name": TEXT,
        "tax_ids": {"type": "array", "items": ID},
    },
    "required": ["quantity", "price_unit"],
    "additionalProperties": False,
}


class AiTool(models.Model):
    _inherit = "ai.tool"

    @aitool(
        input_schema={
            "company_id": ID,
            "model": {"enum": list(READ), **TEXT},
            "record_id": ID,
            "text": TEXT,
            "offset": {"type": "integer"},
        },
        required_inputs=["company_id", "model"],
        output_schema={},
    )
    def _ai_query_business_records(
        self, company_id, model, record_id=None, text="", offset=0
    ):
        if model not in READ or type(offset) is not int or offset < 0:
            raise ValidationError("Invalid query")
        obj = scoped(self, company_id)[model]
        domain = []
        if "company_id" in obj._fields:
            domain.append(("company_id", "in", [False, company_id]))
        if record_id is not None:
            domain.append(("id", "=", positive(record_id)))
        if text:
            domain.append(("display_name", "ilike", text))
        rows = obj.search_read(
            domain, READ[model].split(), offset=offset, limit=50, order="id"
        )
        for row in rows:
            if row.get("invoice_date_due"):
                row["invoice_date_due"] = str(row["invoice_date_due"])
            if row.get("invoice_date"):
                row["invoice_date"] = str(row["invoice_date"])
        return {"records": rows}

    @aitool(
        input_schema={
            "company_id": ID,
            "partner_id": ID,
            "journal_id": ID,
            "invoice_date": TEXT,
            "ref": TEXT,
            "due_date": TEXT,
            "payment_term_id": ID,
            "payment_mode_id": ID,
            "move_type": {"type": "string", "enum": ["out_invoice", "in_invoice"]},
            "lines": {"type": "array", "items": LINE, "minItems": 1, "maxItems": 100},
        },
        required_inputs=[
            "company_id",
            "partner_id",
            "journal_id",
            "invoice_date",
            "move_type",
            "lines",
        ],
        output_schema={"id": ID, "state": TEXT},
    )
    @atomic_write
    def _ai_create_invoice(
        self,
        company_id,
        partner_id,
        journal_id,
        invoice_date,
        move_type,
        lines,
        ref="",
        due_date=None,
        payment_term_id=None,
        payment_mode_id=None,
    ):
        env = scoped(self, company_id)
        lookup(env, "res.partner", partner_id)
        journal = lookup(env, "account.journal", journal_id)
        kind = {"out_invoice": "sale", "in_invoice": "purchase"}.get(move_type)
        if (
            not kind
            or journal.type != kind
            or not isinstance(lines, list)
            or not 1 <= len(lines) <= 100
            or not isinstance(ref, str)
            or not isinstance(invoice_date, str)
            or not fields.Date.to_date(invoice_date)
        ):
            raise ValidationError("Invalid invoice")
        extra = {}
        if ref.strip() and duplicates(env, partner_id, move_type, ref):
            raise ValidationError("Duplicate invoice reference")
        if due_date and payment_term_id:
            raise ValidationError("Choose due date or payment terms")
        if due_date:
            extra["invoice_date_due"] = fields.Date.to_date(due_date)
        if payment_term_id:
            extra["invoice_payment_term_id"] = lookup(
                env, "account.payment.term", payment_term_id
            ).id
        if payment_mode_id:
            if "payment_mode_id" not in env["account.move"]._fields:
                raise ValidationError("Payment modes not installed")
            mode = lookup(env, "account.payment.mode", payment_mode_id)
            if mode.payment_type != ("inbound" if kind == "sale" else "outbound"):
                raise ValidationError("Incorrect payment direction")
            extra["payment_mode_id"] = mode.id
        commands = []
        for line in lines:
            if (
                not isinstance(line, dict)
                or set(line) - LINE["properties"].keys()
                or any(
                    type(line.get(k)) not in (int, float) or not math.isfinite(line[k])
                    for k in ("price_unit", "quantity")
                )
                or line["quantity"] <= 0
            ):
                raise ValidationError("Invalid line")
            discount = line.get("discount", 0)
            if type(discount) not in (int, float) or not 0 <= discount <= 100:
                raise ValidationError("Expected discount between 0 and 100")
            vals = dict(
                quantity=line["quantity"],
                price_unit=line["price_unit"],
                discount=discount,
            )
            if line.get("product_id"):
                vals["product_id"] = lookup(
                    env, "product.product", line["product_id"]
                ).id
            elif not line.get("account_id") or not line.get("name"):
                raise ValidationError("Provide product or account and description")
            if line.get("account_id"):
                account = lookup(env, "account.account", line["account_id"])
                if account.deprecated or account.internal_group != (
                    "income" if kind == "sale" else "expense"
                ):
                    raise ValidationError(
                        "Expected an active income or expense account"
                    )
                vals["account_id"] = account.id
            if "name" in line:
                if not isinstance(line["name"], str):
                    raise ValidationError("Invalid description")
                vals["name"] = line["name"]
            if "tax_ids" in line:
                taxes = line["tax_ids"]
                if not isinstance(taxes, list) or any(
                    lookup(env, "account.tax", t).type_tax_use != kind for t in taxes
                ):
                    raise ValidationError("Invalid taxes")
                vals["tax_ids"] = [Command.set(taxes)]
            commands.append(Command.create(vals))
        move = env["account.move"].create(
            dict(
                company_id=company_id,
                partner_id=partner_id,
                journal_id=journal_id,
                invoice_date=invoice_date,
                move_type=move_type,
                invoice_line_ids=commands,
                ref=ref.strip(),
                **extra,
            )
        )
        if move.state != "draft":
            raise ValidationError("Expected a draft")
        return {"id": move.id, "state": move.state}
