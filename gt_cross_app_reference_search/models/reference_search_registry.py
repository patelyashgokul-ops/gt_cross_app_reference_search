from typing import NamedTuple

from odoo import _


class Provider(NamedTuple):
    category: str
    model: str
    secondary: str = ""
    date: str = ""
    discriminator: str = ""


PROVIDERS = (
    Provider("sales", "sale.order", "client_order_ref", "date_order", "state"),
    Provider("purchase", "purchase.order", "partner_ref", "date_order", "state"),
    Provider("accounting", "account.move", "ref", "invoice_date", "move_type"),
    Provider("inventory", "stock.picking", "carrier_tracking_ref", "scheduled_date", "picking_type_id"),
    Provider("lots", "stock.lot", discriminator="product_id"),
)
MOVE_TYPES = ("out_invoice", "in_invoice", "out_refund", "in_refund")


def document_type(category, code):
    if category == "sales":
        return _("Quotation") if code in ("draft", "sent") else _("Sales Order")
    if category == "purchase":
        return _("Request for Quotation") if code in ("draft", "sent") else _("Purchase Order")
    if category == "accounting":
        return {
            "out_invoice": _("Customer Invoice"), "in_invoice": _("Vendor Bill"),
            "out_refund": _("Customer Credit Note"), "in_refund": _("Vendor Credit Note"),
        }[code]
    if category == "inventory":
        return {
            "incoming": _("Receipt"), "outgoing": _("Delivery"),
            "internal": _("Internal Transfer"),
        }.get(code, _("Transfer"))
    return {"lot": _("Lot"), "serial": _("Serial Number")}.get(code, _("Lot/Serial Number"))
