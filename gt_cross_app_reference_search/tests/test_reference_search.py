import logging
from time import perf_counter
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import MANAGER, SearchCommon


@tagged("post_install", "-at_install")
class TestReferenceSearch(SearchCommon):
    def test_01_order(self):
        self.check_hit(self.order, state="sale", document_type="Sales Order")

    def test_02_quote(self):
        self.check_hit(self.quote, state="draft", document_type="Quotation")

    def test_03_customer(self):
        self.check_hit(self.quote, "PO-165")

    def test_04_purchase(self):
        self.check_hit(self.purchase, document_type="Request for Quotation")

    def test_05_vendor(self):
        self.check_hit(self.purchase, "VENDOR165")

    def test_06_invoice(self):
        self.check_hit(self.moves["out_invoice"], document_type="Customer Invoice")

    def test_07_bill(self):
        self.check_hit(self.moves["in_invoice"], document_type="Vendor Bill")
        self.check_hit(self.moves["in_invoice"], "EXT-in_invoice")

    def test_08_credits(self):
        for kind in ("in_refund", "out_refund"):
            self.check_hit(self.moves[kind], state="posted")

    def test_09_delivery(self):
        self.check_hit(self.delivery, document_type="Delivery")

    def test_10_receipt(self):
        self.check_hit(self.receipt, document_type="Receipt")

    def test_11_tracking(self):
        self.check_hit(self.delivery, "TRACK165", tracking_reference="TRACK165")

    def test_12_lot(self):
        self.check_hit(self.lot, document_type="Lot")

    def test_13_serial(self):
        self.check_hit(self.serial, document_type="Serial Number")
        self.make_lot("SER165", "serial", self.a)
        self.assertEqual(len(self.rows("SER165")), 2)

    def test_14_types(self):
        self.check_hit(self.moves["in_refund"], document_type="Vendor Credit Note")
        self.assertFalse(self.rows("GTQ165", category="inventory"))
        entry = self.env["account.move"].create({"ref": "JOURNAL165"})
        self.assertFalse(self.rows("JOURNAL165"))
        with self.assertRaises(UserError):
            self.service.open_document(entry._name, entry.id)

    def test_15_cancel(self):
        self.quote._action_cancel()
        self.check_hit(self.quote, state="cancel")

    def test_16_priority(self):
        self.sale("GTP165-more")
        self.sale("gtp165")
        rows = self.rows("GTP165", limit=1)
        self.assertEqual(rows[0]["model"], "purchase.order")

    def test_17_case(self):
        self.check_hit(self.quote, "gtq165", match_type="exact_insensitive")

    def test_18_prefix(self):
        self.check_hit(self.quote, "GTQ", match_type="prefix")

    def test_19_partial(self):
        self.check_hit(self.quote, "TQ16", match_type="partial")
        self.assertFalse(self.rows("TQ"))

    def test_20_disabled(self):
        self.a.sudo().gt_search_partial = False
        self.assertFalse(self.rows("GTQ"))
        self.check_hit(self.quote, "gtq165")

    def test_21_wildcards(self):
        self.sale("Qax165")
        self.assertFalse(self.rows("Q%_"))
        self.assertFalse(self.rows("Q__"))
        self.check_hit(self.sale(r"Q%_\165"), "Q%_", match_type="prefix")
        self.assertFalse(self.rows("%%"))

    def test_22_punctuation(self):
        self.check_hit(self.sale("A-1 / 2.3_X"))

    def test_23_unicode(self):
        self.check_hit(self.sale("東京-Über"), "東京-Über", match_type="exact")

    def test_24_trim(self):
        self.check_hit(self.quote, "  GTQ165  ", match_type="exact")

    def test_25_duplicate(self):
        self.sale("DOUBLE165", "DOUBLE165-extra")
        self.assertEqual(len(self.rows("DOUBLE165")), 1)

    def test_26_reasons(self):
        row = self.check_hit(self.sale("DUAL165", "DUAL165"), match_type="exact")
        self.assertEqual(len({r["label"] for r in row["match_reasons"]}), 2)

    def test_27_distinct(self):
        self.sale("SECOND165", "PO-165")
        self.assertEqual(len(self.rows("PO-165")), 2)

    def test_28_order(self):
        self.sale("ZZ165", "SORT165")
        self.sale("AA165", "SORT165")
        self.assertEqual([r["reference"] for r in self.rows("SORT165")], ["AA165", "ZZ165"])

    def test_29_empty(self):
        for query in ("", "   ", "a\x00b"):
            with self.assertRaises(ValidationError):
                self.rows(query)

    def test_30_short(self):
        with self.assertRaises(ValidationError):
            self.rows(" a ")

    def test_31_long(self):
        with self.assertRaises(ValidationError):
            self.rows("a" * 129)

    def test_32_types(self):
        for value in (False, [], {}, 4, None):
            with self.assertRaises(ValidationError):
                self.rows(value)
        with self.assertRaises(ValidationError):
            self.rows("test", limit=True)

    def test_33_category(self):
        with self.assertRaises(ValidationError):
            self.rows("test", category=["sales"])

    def test_34_model(self):
        with self.assertRaises(ValidationError):
            self.rows("test", category="res.users")

    def test_35_field(self):
        with self.assertRaises(TypeError):
            self.rows("test", field="password")

    def test_36_domain(self):
        with self.assertRaises(TypeError):
            self.rows("test", domain=[])

    def test_37_excess(self):
        with self.assertRaises(ValidationError):
            self.rows("test", limit=101)

    def test_38_global(self):
        self.sale("GTQ165-second")
        self.purchase.partner_ref = "GTQ165"
        result = self.service.search_references("GTQ165", limit=2)
        self.assertTrue(result["has_more"])
        self.assertEqual([r["match_type"] for r in result["results"]], ["exact", "exact"])
        self.batch(21)
        names = [f"BOUND165-{i:04}" for i in range(21)]
        self.env["purchase.order"].create([
            {"partner_id": self.partner_b.id, "name": name} for name in names
        ])
        self.env["account.move"].create([
            {"move_type": "out_invoice", "partner_id": self.partner_a.id, "ref": name}
            for name in names
        ])
        self.env["stock.lot"].create([
            {"product_id": self.lot.product_id.id, "company_id": self.a.id, "name": name}
            for name in names
        ])
        for name in names:
            self.picking(self.delivery.picking_type_id, name)
        full = self.service.search_references("BOUND165")
        self.assertTrue(full["has_more"])
        self.assertEqual(full["returned_count"], 100)
        self.assertEqual(len({r["key"] for r in full["results"]}), 100)

    def test_39_user(self):
        self.assertEqual(self.as_user(self.rep).search_references("GTQ165")["returned_count"], 1)

    def test_40_internal(self):
        with self.assertRaises(AccessError):
            self.as_user(self.admin).search_references("GTQ165")

    def test_41_manager(self):
        self.assertFalse(self.as_user(self.manager).search_references("EXT-in_invoice")["results"])

    def test_42_acl(self):
        self.assertFalse(self.as_user(self.rep).search_references("GTP165")["results"])

    def test_43_rule(self):
        self.assertFalse(self.as_user(self.rep).search_references("HIDDEN165")["results"])

    def restrict(self, model, field):
        # Exercise real ORM field group checks with a temporarily restricted descriptor.
        return patch.object(self.env[model]._fields[field], "groups", "base.group_system")

    def test_44_hidden_reference(self):
        with self.restrict("sale.order", "client_order_ref"):
            self.assertFalse(self.rows("PO-165"))
            self.check_hit(self.quote)

    def test_45_hidden_date(self):
        with self.restrict("sale.order", "date_order"):
            self.assertNotIn("document_date", self.check_hit(self.quote))

    def test_46_hidden_partner(self):
        with self.restrict("res.partner", "name"):
            self.assertNotIn("partner_name", self.check_hit(self.quote))

    def test_47_counts(self):
        result = self.as_user(self.rep).search_references("GTS165")
        self.assertEqual(result, dict(query="GTS165", returned_count=0, results=[], has_more=False))

    def test_48_portal(self):
        with self.assertRaises(AccessError):
            self.as_user(self.portal).search_references("GTQ165")

    def test_49_direct(self):
        with self.assertRaises(AccessError):
            self.as_user(self.admin).open_document("sale.order", self.quote.id)

    def test_50_config(self):
        with self.assertRaises(AccessError):
            self.a.with_user(self.admin).write({"gt_search_enabled": False})
        with self.assertRaises(AccessError):
            self.env["res.config.settings"].with_user(self.admin).create({"gt_search_sales": False})
        self.admin.sudo().group_ids = [Command.link(self.env.ref(MANAGER).id)]
        self.env["res.config.settings"].with_user(self.admin).with_context(
            allowed_company_ids=[self.a.id]).create({"company_id": self.a.id, "gt_search_sales": False})
        self.assertFalse(self.a.gt_search_sales)
        self.assertFalse(self.rows("GTQ165"))

    def test_51_single(self):
        self.assertEqual(len(self.rows("PO-165")), 1)

    def test_52_active(self):
        service = self.as_user(self.broad, self.both)
        self.assertEqual(service.search_references("GTB165", company_id=self.b.id)["returned_count"], 1)
        self.b.sudo().gt_search_partial = False
        self.assertEqual(service.search_references("PO-16")["returned_count"], 1)
        self.assertEqual(service.search_references("PO-165")["returned_count"], 2)

    def test_53_unauthorized(self):
        with self.assertRaises(AccessError):
            self.as_user(self.rep).search_references("GTB165", company_id=self.b.id)

    def test_54_inactive(self):
        with self.assertRaises(AccessError):
            self.rows("PO-165", company_id=self.b.id)

    def test_55_duplicate(self):
        rows = self.as_user(self.broad, self.both).search_references("PO-165")["results"]
        self.assertEqual({r["res_id"] for r in rows}, {self.quote.id, self.other.id})

    def test_56_disabled(self):
        self.b.sudo().gt_search_enabled = False
        service = self.as_user(self.broad, self.both)
        self.assertEqual(service.search_references("PO-165")["returned_count"], 1)
        with self.assertRaises(UserError):
            service.open_document("sale.order", self.other.id)

    def test_57_shared(self):
        shared = self.make_lot("SHARED165", "lot", False)
        self.assertFalse(shared.company_id)
        self.assertFalse(self.rows("SHARED165"))

    def test_58_tampering(self):
        with self.assertRaises(AccessError):
            self.as_user(self.rep, self.both).search_references("GTB165")

    def test_59_open(self):
        action = self.service.open_document("sale.order", self.quote.id)
        self.assertEqual(action, {"type": "ir.actions.act_window", "res_model": "sale.order",
                                  "res_id": self.quote.id, "views": [(False, "form")], "target": "current"})

    def test_60_bad_identity(self):
        for model, key in (("res.users", 1), ("sale.order", True), ("sale.order", -1)):
            with self.assertRaises(UserError):
                self.service.open_document(model, key)

    def test_61_hidden(self):
        with self.assertRaises(UserError):
            self.as_user(self.rep).open_document("sale.order", self.order.id)

    def test_62_revoked(self):
        service = self.as_user(self.rep)
        self.assertTrue(service.search_references("GTQ165")["results"])
        self.quote.user_id = self.broad
        with self.assertRaises(UserError):
            service.open_document("sale.order", self.quote.id)

    def test_63_deleted(self):
        row = self.check_hit(self.quote)
        self.quote.unlink()
        with self.assertRaises(UserError):
            self.service.open_document(row["model"], row["res_id"])

    def test_64_company(self):
        with self.assertRaises(UserError):
            self.service.open_document("sale.order", self.other.id)

    def test_65_install(self):
        self.assertEqual(self.env.ref("base.module_gt_cross_app_reference_search").state, "installed")
        self.assertTrue(self.env.ref("gt_cross_app_reference_search.reference_search_settings").active)

    def test_66_repeat(self):
        self.assertEqual(self.rows("GT"), self.rows("GT"))

    def test_67_schema(self):
        row = self.check_hit(self.quote)
        self.assertEqual(set(row), set("key model res_id category document_type reference partner_name "
                                      "company_name document_date state state_label match_type match_reasons "
                                      "is_direct_match".split()))

    def test_68_provider(self):
        self.batch(22)
        result = self.service.search_references("BOUND165")
        self.assertEqual(result["returned_count"], 20)
        self.assertTrue(result["has_more"])

    def test_69_read_only(self):
        sources = [self.quote, self.purchase, self.delivery, self.moves["in_invoice"], self.lot]
        self.env.flush_all()
        before = [r.write_date for r in sources]
        for record in sources:
            self.check_hit(record)
            self.service.open_document(record._name, record.id)
        self.env.invalidate_all()
        self.assertEqual(before, [r.write_date for r in sources])

    def test_70_measure(self):
        self.batch(50)
        self.env.flush_all()
        for query in ("BOUND165-0031", "OUND165", "NOHIT165"):
            start = perf_counter()
            count = self.env.cr.sql_log_count
            rows = self.rows(query)
            logging.getLogger(__name__).info(
                "BENCH extra_orders=50 query=%s results=%d sql=%d elapsed_ms=%.2f",
                query, len(rows), self.env.cr.sql_log_count - count, (perf_counter() - start) * 1000,
            )
            self.assertEqual(len(rows), {"BOUND165-0031": 1, "OUND165": 20, "NOHIT165": 0}[query])
