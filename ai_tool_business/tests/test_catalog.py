from odoo.tests.common import TransactionCase

from ..catalog import DAILY_READ, DAILY_WRITE, OPTIONAL_READ, select_tools


class TestCatalog(TransactionCase):
    def test_explicit_selection(self):
        catalog = self.env.ref("ai_tool_business.companies")
        self.assertEqual(select_tools(catalog, ["list_companies"], []), catalog)
        with self.assertRaises(ValueError):
            select_tools(catalog, ["list_companies"], ["list_companies"])
        with self.assertRaises(ValueError):
            select_tools(catalog, ["missing"], [])

    def test_daily_boundaries(self):
        names = DAILY_READ + DAILY_WRITE + sum(OPTIONAL_READ.values(), ())
        self.assertEqual(len(names), len(set(names)))
        self.assertFalse(
            {"create_record", "write_record", "query_business_records"} & set(names)
        )
        self.assertEqual(
            set(DAILY_WRITE),
            {
                "create_invoice",
                "create_partner",
                "create_vendor_bill_from_document",
                "get_inventory_sheet",
            },
        )

    def test_metadata_access(self):
        from odoo.exceptions import AccessError
        from odoo.tests.common import new_test_user

        actor = new_test_user(
            self.env, login="business_discovery_trial", groups="base.group_user"
        )
        tool = self.env.ref("ai_tool_business.describe_model").with_user(actor)
        cid = actor.company_id.id
        with self.assertRaises(AccessError):
            tool._ai_describe_model(cid, "res.partner")
        actor.write(
            {"groups_id": [(4, self.env.ref("ai_tool_business.group_discovery").id)]}
        )
        self.assertTrue(tool._ai_describe_model(cid, "res.partner")["fields"])
        for name in (
            "ir.model.fields",
            "res.users",
            "ir.config_parameter",
            "res.partner.bank",
            "ai.model.permission",
        ):
            with self.assertRaises(AccessError):
                tool._ai_describe_model(cid, name)
        self.assertTrue(tool._ai_list_installed_modules(cid, "base")["modules"])
        self.assertNotIn(
            "res.users",
            [r["model"] for r in tool._ai_get_module_models(cid, "base")["models"]],
        )
