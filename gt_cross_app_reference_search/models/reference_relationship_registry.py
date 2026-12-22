"""Closed business routes. Each step is a search, never an x2many read."""
from typing import NamedTuple

from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

SALE, BUY, ACCOUNT, PICK, LOT = "sale.order", "purchase.order", "account.move", "stock.picking", "stock.lot"
SOL, POL, AML, MOVE, LINE = "sale.order.line", "purchase.order.line", "account.move.line", "stock.move", "stock.move.line"


class Route(NamedTuple):
    source: str
    target: str
    label: object
    # (model to search, domain column, column supplying next IDs)
    steps: tuple
    family: str = ""


ROUTES = {
    "sale_to_invoice": Route(SALE, ACCOUNT, _lt("Customer document linked by sales lines"),
                             ((SOL, "order_id", "id"), (AML, "sale_line_ids", "move_id")), "out"),
    "invoice_to_sale": Route(ACCOUNT, SALE, _lt("Sales order linked by invoice lines"),
                             ((AML, "move_id", "id"), (SOL, "invoice_lines", "order_id")), "out"),
    "purchase_to_bill": Route(BUY, ACCOUNT, _lt("Vendor document linked by purchase lines"),
                              ((POL, "order_id", "id"), (AML, "purchase_line_id", "move_id")), "in"),
    "bill_to_purchase": Route(ACCOUNT, BUY, _lt("Purchase order linked by bill lines"),
                              ((AML, "move_id", "purchase_line_id"), (POL, "id", "order_id")), "in"),
    "sale_to_picking": Route(SALE, PICK, _lt("Transfer linked by sales lines"),
                             ((SOL, "order_id", "id"), (MOVE, "sale_line_id", "picking_id"))),
    "purchase_to_receipt": Route(BUY, PICK, _lt("Transfer linked by purchase lines"),
                                 ((POL, "order_id", "id"), (MOVE, "purchase_line_id", "picking_id"))),
    "picking_to_sale": Route(PICK, SALE, _lt("Sales order linked by stock moves"),
                             ((MOVE, "picking_id", "sale_line_id"), (SOL, "id", "order_id"))),
    "receipt_to_purchase": Route(PICK, BUY, _lt("Purchase order linked by stock moves"),
                                 ((MOVE, "picking_id", "purchase_line_id"), (POL, "id", "order_id"))),
    "picking_to_lot": Route(PICK, LOT, _lt("Lot or serial recorded on transfer"),
                            ((MOVE, "picking_id", "id"), (LINE, "move_id", "lot_id"))),
    "lot_to_picking": Route(LOT, PICK, _lt("Transfer recording this lot or serial"),
                            ((LINE, "lot_id", "move_id"), (MOVE, "id", "picking_id"))),
}
for forward, reverse, model, field, child, parent in (
    ("invoice_to_reversal", "reversal_to_invoice", ACCOUNT, "reversed_entry_id",
     _lt("Credit note reversing this document"), _lt("Original document reversed by this credit note")),
    ("picking_to_backorder", "backorder_to_picking", PICK, "backorder_id",
     _lt("Backorder of this transfer"), _lt("Original transfer for this backorder")),
    ("picking_to_return", "return_to_picking", PICK, "return_id",
     _lt("Return of this transfer"), _lt("Original transfer for this return")),
):
    ROUTES[forward] = Route(model, model, child, ((model, field, "id"),))
    ROUTES[reverse] = Route(model, model, parent, ((model, "id", field),))

# Only direct roots get every outgoing route. Subsequent transitions are explicit.
NEXT = {
    "sale_to_invoice": ("invoice_to_reversal", "reversal_to_invoice"),
    "purchase_to_bill": ("invoice_to_reversal", "reversal_to_invoice"),
    "invoice_to_sale": ("sale_to_picking",),
    "bill_to_purchase": ("purchase_to_receipt",),
    "sale_to_picking": ("picking_to_lot", "picking_to_backorder", "picking_to_return"),
    "purchase_to_receipt": ("picking_to_lot", "picking_to_backorder", "picking_to_return"),
    "picking_to_sale": ("sale_to_invoice",),
    "receipt_to_purchase": ("purchase_to_bill",),
    "lot_to_picking": ("picking_to_sale", "receipt_to_purchase"),
    "reversal_to_invoice": ("invoice_to_sale", "bill_to_purchase"),
    "picking_to_backorder": ("picking_to_lot",),
    "picking_to_return": ("picking_to_lot",),
    "return_to_picking": ("picking_to_sale", "receipt_to_purchase"),
    "backorder_to_picking": ("picking_to_sale", "receipt_to_purchase"),
}

