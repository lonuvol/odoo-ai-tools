import json

from odoo import models
from odoo.addons.ai_tool_business.common import ID, PAGE, TEXT, scoped, tool
from odoo.addons.ai_tool_security.models import access, check_model, scope
from odoo.exceptions import AccessError, ValidationError

STRINGS = {"type": "array", "items": TEXT}
FILTERS = {"type": "array", "items": {"type": "array"}}


def bounds(limit, offset):
    if type(limit) != int or not 1 <= limit <= 100 or type(offset) != int or offset < 0:
        raise ValidationError("Limit must be 1..100 and offset nonnegative")


def checked_filters(obj, allowed, filters):
    domain = []
    if filters is None:
        return domain
    if not isinstance(filters, list) or len(filters) > 20:
        raise ValidationError("Expected up to 20 filters per group")
    for item in filters:
        if not isinstance(item, list) or len(item) != 3:
            raise ValidationError("Use [field, operator, value]")
        name, op, val = item
        if (
            not isinstance(name, str)
            or name not in allowed
            or not (
                obj._fields[name].store
                or (
                    obj._fields[name].related
                    and obj._fields[name].related_field.store
                    and obj._fields[name].search
                )
            )
        ):
            raise AccessError("Filter field not available")
        if op not in (
            "=",
            "!=",
            "<",
            ">",
            "<=",
            ">=",
            "in",
            "not in",
            "ilike",
            "=ilike",
        ):
            raise ValidationError("Unsupported operator")
        values = val if op in ("in", "not in") else [val]
        if (
            not isinstance(values, list)
            or len(values) > 200
            or any(type(v) not in (str, int, float, bool) for v in values)
        ):
            raise ValidationError("Expected scalar values")
        if obj._fields[name].type == "many2one" and (
            op not in ("=", "!=", "in", "not in")
            or any(type(v) != int and v is not False for v in values)
        ):
            raise ValidationError("Filter relations using numeric IDs only")
        domain.append((name, op, val))
    return domain


def domain_for(obj, policy, allowed, filters, any_of=None):
    domain = scope(obj) + checked_filters(obj, allowed, filters)
    if policy.read_filters:
        domain += checked_filters(obj, allowed, json.loads(policy.read_filters))
    alternatives = checked_filters(obj, allowed, any_of)
    if alternatives:
        domain += ["|"] * (len(alternatives) - 1) + alternatives
    return domain


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool()
    def _ai_list_allowed_models(self, company_id):
        """List configured models with read access for this user and company."""
        env = scoped(self, company_id)
        policies = (
            env["ai.model.permission"]
            .sudo()
            .search(
                [
                    ("user_id", "=", env.uid),
                    ("company_id", "=", company_id),
                    ("allow_read", "=", True),
                ]
            )
        )
        result = []
        for policy in policies:
            model = policy.model_id.model
            try:
                # Policies are already scoped. Resolve fields only on demand.
                check_model(model)
                env["ir.model"]._ai_target(model)
            except AccessError:
                continue
            result.append(
                {
                    "model": model,
                    "label": policy.model_id.name,
                    "aggregate": policy.allow_group,
                }
            )
        return {"models": result}

    @tool("model", model=TEXT)
    def _ai_get_allowed_fields(self, company_id, model):
        """List fields permitted by both OCA and the current company policy."""
        env = scoped(self, company_id)
        _obj, _policy, allowed = access(env, model, "read")
        info = env["ir.model"]._ai_get_fields(model)["fields"]
        return {"fields": {n: info[n] for n in sorted(allowed) if n in info}}

    @tool(
        "model fields",
        model=TEXT,
        fields=STRINGS,
        domain=FILTERS,
        any_of=FILTERS,
        limit=ID,
        offset=PAGE,
        order=TEXT,
    )
    def _ai_company_search_read(
        self,
        company_id,
        model,
        fields,
        domain=None,
        limit=50,
        offset=0,
        order="id",
        any_of=None,
    ):
        """Read selected fields via OCA. All domain filters and at least one any_of filter when provided. Order by one stored field. Relations return IDs."""
        env = scoped(self, company_id)
        obj, policy, allowed = access(env, model, "read")
        bounds(limit, offset)
        if (
            not isinstance(fields, list)
            or not 1 <= len(fields) <= 50
            or any(not isinstance(n, str) or n not in allowed for n in fields)
            or len(set(fields)) != len(fields)
        ):
            raise AccessError("Use get_allowed_fields to select columns")
        bits = order.split()
        if (
            len(bits) not in (1, 2)
            or bits[0] not in allowed
            or not (obj._fields[bits[0]].store or obj._fields[bits[0]].inherited)
            or obj._fields[bits[0]].type == "many2one"
            or (len(bits) == 2 and bits[1].lower() not in ("asc", "desc"))
        ):
            raise AccessError("Order by a permitted stored scalar field")
        result = env["ir.model"]._ai_search_read(
            model,
            domain_for(obj, policy, allowed, domain, any_of),
            fields,
            limit,
            offset,
            " ".join(bits)
            + (
                (", id desc" if bits[-1].lower() == "desc" else ", id")
                if bits[0] != "id"
                else ""
            ),
        )
        result["next_offset"] = offset + limit if result["has_more"] else None
        return result
