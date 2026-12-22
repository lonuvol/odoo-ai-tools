from odoo.addons.ai_tool_business.common import duplicates
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestBusinessTools(TransactionCase):
    def test_company_scope(self):
        tool = self.env.ref("ai_tool_business.companies")
        companies = tool._execute_tool()["companies"]
        self.assertIn(self.env.company.id, [row["id"] for row in companies])

    def test_reject_invalid_reference(self):
        with self.assertRaises(ValidationError):
            duplicates(self.env, self.env.company.partner_id.id, "in_invoice", "  ")

    def test_draft_guard(self):
        with self.assertRaises(ValidationError):
            self.env.ref("ai_tool_account.update_draft_invoice")._execute_tool(
                company_id=self.env.company.id, invoice_id=0, ref="Invalid"
            )
