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
