import json
from datetime import date
from functools import wraps

from odoo.addons.ai_tool.tools import aitool
from odoo.exceptions import AccessError, ValidationError

from .tools import ID, TEXT, positive, scoped  # noqa: F401

NUM = {"type": "number"}
FLAG = {"type": "boolean"}
PAGE = {"type": "integer", "minimum": 0}
PERIOD = {"start": TEXT, "end": TEXT}


def choice(*values):
    return dict(TEXT, enum=list(values))


def tool(required="", **props):
    return aitool(
        input_schema={"company_id": ID, **props},
        required_inputs=["company_id", *required.split()],
        output_schema={},
    )


def period(start, end, field="date"):
    if date.fromisoformat(start) > date.fromisoformat(end):
        raise ValidationError("Invalid date range")
    return [(field, ">=", start), (field, "<=", end)]


def company(env):
    return [("company_id", "=", env.company.id)]


def check_report_fields(env, model, names, domain):
    """Apply OCA exclusions to fixed report columns and search paths."""
    blocked = env["ir.model"]._ai_forbidden_fields()
    paths = {name.split(":")[0] for name in names}
    paths.update(term[0] for term in domain if isinstance(term, (tuple, list)))
    for path in paths:
        obj = env[model]
        for name in path.split("."):
            field = obj._fields[name]
            if field in blocked:
                raise AccessError("A report field is unavailable to AI")
            if field.relational:
                obj = env[field.comodel_name]


def page(env, model, columns, domain=(), offset=0, order="id"):
    if type(offset) is not int or offset < 0:
        raise ValidationError("Invalid offset")
    fields = columns.split()
    sort_fields = [part.split()[0] for part in order.split(",")]
    check_report_fields(env, model, fields + sort_fields, domain)
    rows = env[model].search_read(
        company(env) + list(domain),
        fields,
        offset=offset,
        limit=51,
        order=order,
    )
    return {
        "records": json.loads(json.dumps(rows[:50], default=str)),
        "next_offset": offset + 50 if len(rows) > 50 else None,
    }


def sums(env, model, domain, measures, groups):
    check_report_fields(env, model, measures + groups, domain)
    rows = env[model].read_group(
        company(env) + domain,
        [key.split(":")[0] for key in groups] + [name + ":sum" for name in measures],
        groups,
        lazy=False,
    )
    result = []
    for row in rows:
        item = {}
        for key in groups + measures:
            value = row.get(key)
            if isinstance(value, tuple):
                value = [value[0], str(value[1])]
            item[key] = value
        result.append(item)
    return json.loads(json.dumps(result, default=str))


def check_draft(env, invoice_id):
    inv = env["account.move"].search(
        company(env)
        + [
            ("id", "=", positive(invoice_id)),
            (
                "move_type",
                "in",
                ["in_invoice", "out_invoice", "in_refund", "out_refund"],
            ),
            ("state", "=", "draft"),
        ],
        limit=1,
    )
    if not inv:
        raise ValidationError("Select an accessible draft invoice")
    return inv


def duplicates(env, partner_id, move_type, ref, exclude=0):
    if not isinstance(ref, str) or not ref.strip():
        raise ValidationError("A reference is required")
    return env["account.move"].search(
        company(env)
        + [
            ("partner_id", "=", positive(partner_id)),
            ("move_type", "=", move_type),
            ("state", "!=", "cancel"),
            ("id", "!=", exclude),
            ("ref", "=ilike", ref.strip()),
        ],
        limit=10,
    )


def atomic_write(func):
    """Restore ORM caches too when an MCP caller catches a validation error."""

    @wraps(func)
    def run(self, *args, **kwargs):
        with self.env.cr.savepoint():
            return func(self, *args, **kwargs)

    return run
