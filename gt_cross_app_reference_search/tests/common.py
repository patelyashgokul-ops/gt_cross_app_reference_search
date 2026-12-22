from odoo import Command
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests.common import new_test_user

USER = "gt_cross_app_reference_search.group_search_user"
MANAGER = "gt_cross_app_reference_search.group_search_manager"


class SearchCommon(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.a = cls.env.company
        cls.b = cls.env["res.company"].sudo().create({"name": "GT165 Other"})
        cls.both = [cls.a.id, cls.b.id]
        cls.broad = cls.make_user("broad", USER + ",sales_team.group_sale_manager,"
                                  "account.group_account_invoice,purchase.group_purchase_user,"
                                  "stock.group_stock_user", cls.both)
        cls.rep = cls.make_user("rep", USER + ",sales_team.group_sale_salesman")
        cls.manager = cls.make_user("manager", MANAGER)
        cls.admin = cls.make_user("config", "base.group_system")
        cls.portal = cls.make_user("portal", "base.group_portal," + USER)
        cls.service = cls.as_user(cls.broad)
        cls.quote = cls.sale("GTQ165", "PO-165", user_id=cls.rep.id)
        cls.order = cls.sale("GTS165", "HIDDEN165", user_id=cls.broad.id)
        cls.order.action_confirm()
        cls.other = cls.sale("GTB165", "PO-165", cls.b)
        cls.purchase = cls.env["purchase.order"].create({
            "partner_id": cls.partner_b.id, "name": "GTP165", "partner_ref": "VENDOR165",
        })
        cls.moves = {
            kind: cls._create_invoice_one_line(
                price_unit=25, partner_id=cls.partner_a, move_type=kind, post=True, ref="EXT-" + kind,
            ) for kind in ("out_invoice", "in_invoice", "out_refund", "in_refund")
        }
        warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.a.id)], limit=1)
        cls.delivery = cls.picking(warehouse.out_type_id, "GTD165", "TRACK165")
        cls.receipt = cls.picking(warehouse.in_type_id, "GTR165")
        cls.lot = cls.make_lot("LOT165", "lot", cls.a)
        cls.serial = cls.make_lot("SER165", "serial", cls.a)

    @classmethod
    def make_user(cls, login, groups, companies=None):
        if "base.group_portal" not in groups:
            groups = "base.group_user," + groups
        return new_test_user(cls.env, login="gt165_" + login, groups=groups, company_id=cls.a.id,
                             company_ids=[Command.set(companies or [cls.a.id])])

    @classmethod
    def as_user(cls, user, companies=None):
        return cls.env["gt.reference.search.service"].with_user(user).with_context(
            allowed_company_ids=companies or [cls.a.id], lang="en_US",
        )

    @classmethod
    def sale(cls, name, ref="", company=None, **extra):
        return cls.env["sale.order"].sudo().with_company(company or cls.a).create({
            "name": name, "partner_id": cls.partner_a.id, "client_order_ref": ref, **extra,
        })

    @classmethod
    def picking(cls, operation, name, tracking=False):
        return cls.env["stock.picking"].create({
            "name": name, "picking_type_id": operation.id, "carrier_tracking_ref": tracking,
            "location_id": operation.default_location_src_id.id,
            "location_dest_id": operation.default_location_dest_id.id,
        })

    @classmethod
    def make_lot(cls, name, tracking, company):
        product = cls.env["product.product"].create({
            "name": name, "is_storable": True, "tracking": tracking,
            "company_id": company.id if company else False,
        })
        return cls.env["stock.lot"].create({"name": name, "product_id": product.id,
                                            "company_id": product.company_id.id})

    def rows(self, query, **kwargs):
        return self.service.search_references(query, **kwargs)["results"]

    def check_hit(self, record, query=None, **expected):
        row = self.rows(query or record.name)[0]
        self.assertEqual(row["key"], f"{record._name}:{record.id}")
        for key, value in expected.items():
            self.assertEqual(row[key], value)
        return row

    def batch(self, count):
        return self.env["sale.order"].with_user(self.broad).with_context(allowed_company_ids=[self.a.id]).create([
            {"partner_id": self.partner_a.id, "name": f"BOUND165-{index:04}"}
            for index in range(count)
        ])
