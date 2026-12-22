from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestAccess(TransactionCase):
    def test_access(self):
        actor = new_test_user(
            self.env,
            login="ai_create_trial",
            groups="base.group_user,base.group_partner_manager",
        )
        tool = self.env.ref("ai_tool_create.create_record").with_user(actor)
        company = actor.company_id
        model = self.env["ir.model"]._get("res.partner")
        email = model.field_id.filtered(lambda f: f.name == "email")
        params = {"company_id": company.id, "model": model.model}
        params.update(values={"email": "probe@example.invalid"})
        name = "lastname" if self.env["res.partner"]._fields["name"].compute else "name"
        params["values"][name] = "Trial"
        email |= model.field_id.filtered(lambda f: f.name == name)
        run = tool._ai_create_record
        with self.assertRaises(AccessError):
            run(**params)
        self.env["ai.model.permission"].create(
            {
                "user_id": actor.id,
                "company_id": company.id,
                "model_id": model.id,
                "allow_read": True,
                "read_ids": [(6, 0, email.ids)],
                "allow_create": True,
                "create_ids": [(6, 0, email.ids)],
            }
        )
        preview = run(**params)
        self.assertEqual(preview["state"], "pending")
        params.update(dry_run=False, request_id=preview["request_id"])
        with self.assertRaises(AccessError):
            run(**params)
        request = self.env["ai.change.request"].browse(preview["request_id"])
        request.with_user(self.env.ref("base.user_admin")).action_approve()
        with self.assertRaises(AccessError):
            run(**dict(params, values={"email": "other@example.invalid"}))
        result = run(**params)
        self.assertEqual(
            self.env["res.partner"].browse(result["id"]).email, "probe@example.invalid"
        )
        with self.assertRaises(AccessError):
            run(**params)
