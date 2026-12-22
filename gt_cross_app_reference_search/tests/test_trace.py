import json
import logging
from time import perf_counter
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import SearchCommon
from ..models import reference_relationship_service as engine

_logger = logging.getLogger(__name__)


def key(record):
    return f"{record._name}:{record.id}"


@tagged("post_install", "-at_install")
class TestTrace(SearchCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.so = cls.sale("TRACE-S1", "CUSTOMER-778")
        cls.po = cls.purchase
        cls.product = cls.lot.product_id
        cls.sol = cls.order_line(cls.so)
        cls.pol = cls.order_line(cls.po)
        cls.inv = cls.invoice(cls.sol, "SALE-DOC")
        cls.bill = cls.invoice(cls.pol, "BUY-DOC")
        cls.credit = cls._create_invoice_one_line(price_unit=10, partner_id=cls.partner_a,
            move_type="out_refund", reversed_entry_id=cls.inv.id, ref="CREDIT-778")
        cls.movement(cls.delivery, cls.lot, sale_line_id=cls.sol.id)
        cls.movement(cls.receipt, cls.lot, purchase_line_id=cls.pol.id)
        cls.env.flush_all()

    @classmethod
    def order_line(cls, order):
        sale = order._name == "sale.order"
        return cls.env[order._name + ".line"].sudo().create({
            "order_id": order.id, "product_id": cls.product.id,
            "product_uom_qty" if sale else "product_qty": 5, "price_unit": 10,
        })

    @classmethod
    def invoice(cls, line, ref):
        sale = line._name == "sale.order.line"
        doc = cls._create_invoice_one_line(price_unit=10, partner_id=cls.partner_a,
            move_type="out_invoice" if sale else "in_invoice", ref=ref)
        if sale:
            doc.invoice_line_ids.sale_line_ids = [Command.link(line.id)]
        else:
            doc.invoice_line_ids.purchase_line_id = line
        return doc

    @classmethod
    def movement(cls, picking, lot, **links):
        vals = dict(product_id=lot.product_id.id, picking_id=picking.id,
                    location_id=picking.location_id.id, location_dest_id=picking.location_dest_id.id)
        move = cls.env["stock.move"].sudo().create(dict(vals, product_uom_qty=1, **links))
        return cls.env["stock.move.line"].sudo().create(dict(vals, move_id=move.id, lot_id=lot.id, quantity=1))

    def trace(self, query, service=None, **kw):
        self.env.flush_all()
        before = self.env.cr.sql_log_count
        start = perf_counter()
        data = (service if service is not None else self.service).trace_references(query, **kw)
        _logger.info("TRACE165 %s %s SQL=%s ms=%.2f limited=%s", query, data["summary"],
                     self.env.cr.sql_log_count - before, 1000 * (perf_counter()-start), data["limits_reached"])
        json.dumps(data)
        self.rows_by_key = {r["key"]: r for r in data["results"]}
        keys = set(self.rows_by_key)
        self.assertEqual(len(keys), data["returned_count"])
        self.assertEqual(data["schema_version"], 2)
        self.assertEqual(len(keys), data["summary"]["visible_results"])
        self.assertEqual(data["summary"]["related_matches"], sum(not r["is_direct_match"] for r in data["results"]))
        for group in data["transaction_groups"]:
            self.assertIn(group["anchor_key"], keys)
            self.assertTrue(set(group["result_keys"]) <= keys)
        for row in data["results"]:
            if not row["is_direct_match"]:
                self.assertTrue(row["relationship_reasons"])
            for reason in row["relationship_reasons"]:
                if "source_key" in reason:
                    self.assertIn(reason["source_key"], keys)
        self.data = data
        return keys

    def test_sales(self):
        second = self.invoice(self.sol, "SECOND-DOC")
        self.inv.action_post()
        extra = self.picking(self.delivery.picking_type_id, "PARTIAL-D")
        extra.backorder_id = self.delivery
        self.movement(extra, self.lot, sale_line_id=self.sol.id)
        expected = {key(r) for r in (self.so, self.delivery, self.lot, self.inv, self.credit, second, extra)}
        self.assertEqual(self.trace("CUSTOMER-778"), expected)
        self.assertEqual(self.rows_by_key[key(self.inv)]["state"], "posted")
        self.assertEqual(self.rows_by_key[key(self.delivery)]["tracking_reference"], "TRACK165")
        self.assertGreaterEqual(len(self.rows_by_key[key(extra)]["relationship_reasons"]), 2)
        self.assertEqual(self.trace("STOMER-77"), expected)
        self.assertEqual(self.trace("GTQ165"), {key(self.quote)})
        self.order.sudo()._action_cancel()
        self.trace("GTS165")
        self.assertEqual(self.rows_by_key[key(self.order)]["state"], "cancel")

    def test_purchase(self):
        second = self.invoice(self.pol, "SECOND-BILL")
        extra = self.picking(self.receipt.picking_type_id, "PARTIAL-R")
        extra.backorder_id = self.receipt
        self.movement(extra, self.lot, purchase_line_id=self.pol.id)
        ret = self.picking(self.delivery.picking_type_id, "VENDOR-RETURN")
        ret.return_id = self.receipt
        self.assertEqual(self.trace("VENDOR165"), {key(r) for r in
                         (self.po, self.bill, second, self.receipt, extra, ret, self.lot)})
        self.assertIn(key(self.po), self.trace("BUY-DOC"))
        self.assertIn(key(self.po), self.trace("GTR165"))

    def test_reverse(self):
        self.assertIn(key(self.credit), self.trace("SALE-DOC"))
        self.assertIn(key(self.so), self.trace("CREDIT-778"))
        self.assertIn(key(self.inv), self.trace("TRACK165"))
        self.assertNotIn(key(self.receipt), self.rows_by_key)
        self.assertEqual(self.trace("EXT-out_refund"), {key(self.moves["out_refund"])})
        self.assertEqual(len(self.data["transaction_groups"]), 1)
        self.assertIn(key(self.bill), self.trace("LOT165"))
        self.assertIn(key(self.inv), self.rows_by_key)

    def test_shared(self):
        other = self.sale("TRACE-S2", "CUSTOMER-778")
        self.inv.invoice_line_ids.sudo().write({"sale_line_ids": [Command.link(self.order_line(other).id)]})
        self.assertNotIn(key(other), self.trace(self.so.name))
        for query in ("SALE-DOC", "CUSTOMER-778"):
            self.assertIn(key(other), self.trace(query))
            groups = self.data["transaction_groups"]
            self.assertEqual({g["anchor_key"] for g in groups}, {key(other), key(self.so)})
            self.assertTrue(all(key(self.inv) in g["result_keys"] for g in groups))
        self.assertEqual(len(self.rows_by_key[key(self.inv)]["relationship_reasons"]), 2)
        self.deny(other)
        self.assertNotIn(key(other), self.trace("SALE-DOC"))
        self.assertEqual(len(self.data["transaction_groups"]), 1)
        self.assertNotIn(other.name, json.dumps(self.data))

    def test_shared_bill(self):
        other = self.po.sudo().copy({"partner_ref": "VENDOR165"})
        line = self.order_line(other)
        self.bill.invoice_line_ids.sudo().copy({"move_id": self.bill.id, "purchase_line_id": line.id})
        self.assertNotIn(key(other), self.trace(self.po.name))
        for query in ("BUY-DOC", "VENDOR165"):
            self.assertIn(key(other), self.trace(query))
            self.assertEqual(len(self.data["transaction_groups"]), 2)

    def test_serial(self):
        ret = self.picking(self.receipt.picking_type_id, "RETURN-C")
        ret.return_id = self.delivery
        again = self.picking(self.delivery.picking_type_id, "AGAIN-C", "TRACK165")
        for picking in (self.delivery, ret, again):
            self.movement(picking, self.serial)
        self.assertEqual(self.trace("SER165"), {key(r) for r in (self.serial, self.delivery, ret, again)})
        self.assertNotEqual(self.rows_by_key[key(again)]["state"], "done")
        self.assertNotIn("tracking_reference", self.rows_by_key[key(ret)])
        self.trace("TRACK165")
        self.assertEqual(self.data["summary"]["direct_matches"], 2)
        self.assertIn("picking_to_return", [r["type"] for r in self.rows_by_key[key(ret)]["relationship_reasons"]])
        again.origin = self.so.name
        self.assertEqual(self.trace(again.name), {key(again), key(self.serial)})

    def deny(self, record):
        self.env["ir.rule"].sudo().create(dict(name="Trace restriction",
            model_id=self.env["ir.model"]._get_id(record._name),
            domain_force=str([("id", "not in", record.ids)])))

    def test_restricted(self):
        self.assertIn(key(self.inv), self.trace(self.so.name))
        self.deny(self.inv)
        self.assertNotIn(key(self.inv), self.trace(self.so.name))
        self.assertNotIn(key(self.credit), self.rows_by_key)
        self.assertFalse(self.data["has_more"])
        with self.assertRaises(UserError):
            self.service.open_document("account.move", self.inv.id)
        self.deny(self.delivery)
        self.assertEqual(self.trace(self.so.name), {key(self.so)})
        self.deny(self.so)
        self.deny(self.po)
        self.assertFalse(self.trace("CUSTOMER-778"))
        self.assertEqual(self.trace("BUY-DOC"), {key(self.bill)})

    def test_intermediate(self):
        self.deny(self.sol)
        self.assertEqual(self.trace(self.so.name), {key(self.so)})
        self.assertNotIn(key(self.so), self.trace("SALE-DOC"))
        self.deny(self.receipt.move_ids)
        self.assertNotIn(key(self.receipt), self.trace("LOT165"))

    def test_field_permissions(self):
        for model, field in (("account.move.line", "sale_line_ids"), ("sale.order.line", "invoice_lines"),
                             ("account.move", "name")):
            with patch.object(self.env[model]._fields[field], "groups", "base.group_system"):
                self.assertNotIn(key(self.inv), self.trace(self.so.name))
        with patch.object(self.env["product.template"]._fields["name"], "groups", "base.group_system"):
            self.trace(self.so.name)
            self.assertNotIn("product_name", self.rows_by_key[key(self.lot)])
