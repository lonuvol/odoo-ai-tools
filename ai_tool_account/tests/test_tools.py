from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestBusinessTools(TransactionCase):
    def test_company_scope(self):
        tool = self.env.ref("ai_tool_business.companies")
        companies = tool._execute_tool()["companies"]
        self.assertIn(self.env.company.id, [row["id"] for row in companies])
        query = self.env.ref("ai_tool_account.query")
        with self.assertRaises(ValidationError):
            query._execute_tool(company_id=0, model="res.partner")
        with self.assertRaises(ValidationError):
            query._execute_tool(company_id=self.env.company.id, model="res.users")
        result = query._execute_tool(
            company_id=self.env.company.id,
            model="res.partner",
            record_id=self.env.company.partner_id.id,
        )
        self.assertEqual(result["records"][0]["id"], self.env.company.partner_id.id)

    def test_open_items_json(self):
        import json

        result = self.env.ref("ai_tool_account.get_open_items")._execute_tool(
            company_id=self.env.company.id, overdue_only=True
        )
        self.assertIn("balances", json.loads(json.dumps(result)))
        with self.assertRaises(ValidationError):
            self.env.ref("ai_tool_account.get_open_items")._execute_tool(
                company_id=self.env.company.id, offset=-1
            )

    def test_reject_invalid_reference(self):
        with self.assertRaises(ValidationError):
            self.env.ref("ai_tool_account.check_duplicate_invoice")._execute_tool(
                company_id=self.env.company.id,
                partner_id=self.env.company.partner_id.id,
                ref="  ",
            )

    def test_draft_guard(self):
        with self.assertRaises(ValidationError):
            self.env.ref("ai_tool_account.update_draft_invoice")._execute_tool(
                company_id=self.env.company.id, invoice_id=0, ref="Invalid"
            )
