import json
import math
from datetime import timedelta

from odoo import fields, models
from odoo.addons.ai_tool_business.common import positive, scoped
from odoo.addons.ai_tool_security.models import SYSTEM_FIELDS, access, scope
from odoo.exceptions import AccessError, ValidationError


class Change(models.Model):
    _name = "ai.change.request"
    _description = "Generic AI change request"
    _order = "id desc"
    _rec_name = "model_name"

    actor_id = fields.Many2one("res.users", required=True, readonly=True)
    company_id = fields.Many2one("res.company", required=True, readonly=True)
    model_name = fields.Char(required=True, readonly=True)
    operation = fields.Selection(
        [("create", "Create"), ("write", "Update")], required=True, readonly=True
    )
    record_id = fields.Integer(readonly=True)
    before = fields.Text(readonly=True)
    proposed = fields.Text(readonly=True)
    revision = fields.Char(readonly=True)
    expires = fields.Datetime(readonly=True)
    reviewer_id = fields.Many2one("res.users", readonly=True)
    state = fields.Selection(
        [
            (n, n.title())
            for n in ("pending", "ready", "approved", "rejected", "applied")
        ],
        required=True,
        readonly=True,
    )
    applied_at = fields.Datetime(readonly=True)

    def _review(self, state):
        self.ensure_one()
        self.check_access_rights("read")
        self.check_access_rule("read")
        if (
            not self.env.user.has_group("base.group_system")
            or self.actor_id == self.env.user
            or self.company_id not in self.env.user.company_ids
            or self.state != "pending"
            or self.expires <= fields.Datetime.now()
        ):
            raise AccessError("A different administrator must review an active request")
        self.sudo().write({"state": state, "reviewer_id": self.env.uid})
        return True

    def action_approve(self):
        return self._review("approved")

    def action_reject(self):
        return self._review("rejected")


def serialize(values):
    return json.dumps(
        values, sort_keys=True, ensure_ascii=False, allow_nan=False, default=str
    )


def check_values(obj, policy, allowed, operation, values):
    if (
        not isinstance(values, dict)
        or not values
        or len(values) > 30
        or len(serialize(values)) > 16000
    ):
        raise ValidationError("Provide 1 to 30 scalar fields, at most 16000 characters")
    permitted = set(policy[operation + "_ids"].mapped("name")) & allowed
    if not set(values) <= permitted or set(values) & SYSTEM_FIELDS:
        raise AccessError("Field not authorised")
    meta = obj.env["ir.model"]
    banned = meta._ai_flagged_fields("ai_no_" + operation)
    needs = meta._ai_flagged_fields("ai_require_confirmation")
    approval = policy.require_confirmation
    for name, value in values.items():
        field = obj._fields[name]
        if (
            field in banned
            or not field.store
            or field.readonly
            or field.compute
            or field.related
            or field.inherited
            or field.company_dependent
            or field.automatic
            or field.type
            not in (
                "char",
                "text",
                "boolean",
                "integer",
                "float",
                "selection",
                "date",
                "datetime",
                "many2one",
            )
        ):
            raise AccessError(
                "Only authorised direct editable scalar fields and existing many2one IDs are supported"
            )
        approval = approval or field in needs
        if value is False and not field.required:
            continue
        if field.type == "many2one":
            related, _, _ = access(obj.env, field.comodel_name, "read")
            if not related.search(
                scope(related) + [("id", "=", positive(value))], limit=1
            ):
                raise AccessError("Related record unavailable")
        elif field.type == "boolean":
            if type(value) != bool:
                raise ValidationError("Expected boolean")
        elif field.type in ("integer", "float"):
            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
                or (field.type == "integer" and type(value) != int)
            ):
                raise ValidationError("Expected finite numeric data")
        elif not isinstance(value, str):
            raise ValidationError("Expected text or ISO date")
        field.convert_to_cache(value, obj)
    obj.check_field_access_rights("write", list(values))
    return approval


def owned(record, env):
    if record.company_id != env.company:
        raise AccessError(
            "Only records belonging to the selected company can be changed"
        )
    if "company_ids" in record._fields and set(record.company_ids.ids) != {
        env.company.id
    }:
        raise AccessError("Shared records are not editable")
    if record._name == "res.partner" and (
        record.user_ids or record == env.company.partner_id
    ):
        raise AccessError("Company and user identities are protected")


def change(
    tool,
    operation,
    company_id,
    model,
    values,
    record_id=None,
    dry_run=True,
    request_id=None,
):
    if type(dry_run) != bool:
        raise ValidationError("dry_run must be boolean")
    env = scoped(tool, company_id)
    obj, policy, allowed = access(env, model, operation)
    requires = check_values(obj, policy, allowed, operation, values)
    record = obj.browse()
    before = {}
    revision = ""
    if operation == "write":
        record = obj.search([("id", "=", positive(record_id))] + scope(obj), limit=1)
        if not record:
            raise AccessError("Record unavailable")
        owned(record, env)
        record.check_access_rule("write")
        before = record.read(list(values), load=None)[0]
        revision = str(record.write_date)
    # Only audit metadata is elevated. Never rebind business records to this environment.
    log = env["ai.change.request"].sudo()
    if dry_run:
        if request_id is not None:
            raise ValidationError("Do not supply request_id for a preview")
        request = log.create(
            {
                "actor_id": env.uid,
                "company_id": company_id,
                "model_name": model,
                "operation": operation,
                "record_id": record.id,
                "before": serialize(before),
                "proposed": serialize(values),
                "revision": revision,
                "expires": fields.Datetime.now() + timedelta(minutes=30),
                "state": "pending" if requires else "ready",
            }
        )
        return {
            "request_id": request.id,
            "state": request.state,
            "expires_utc": str(request.expires),
            "before": json.loads(request.before),
            "proposed": values,
        }
    request = log.search(
        [
            ("id", "=", positive(request_id)),
            ("actor_id", "=", env.uid),
            ("company_id", "=", company_id),
            ("model_name", "=", model),
            ("operation", "=", operation),
        ],
        limit=1,
    )
    if (
        not request
        or request.state not in ("approved", "ready")
        or request.expires <= fields.Datetime.now()
        or (requires and request.state != "approved")
        or request.record_id != (record.id or 0)
        or request.proposed != serialize(values)
        or request.before != serialize(before)
        or (request.revision or "") != revision
    ):
        raise AccessError("Review required, expired, changed or already used request")
    # Serialize concurrent submissions on this request in the same Odoo transaction.
    request.write({"state": "applied", "applied_at": fields.Datetime.now()})
    request.flush_recordset(["state"])
    if operation == "create":
        record = obj.create(dict(values, company_id=company_id))
        request.record_id = record.id
    else:
        record.write(values)
    record.check_access_rule("read")
    owned(record, env)
    return {"id": record.id, "state": "applied", "request_id": request.id}
