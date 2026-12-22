from typing import NamedTuple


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


def document_type(env, category, code):
    if category == "sales":
        return env._("Quotation") if code in ("draft", "sent") else env._("Sales Order")
    if category == "purchase":
        return env._("Request for Quotation") if code in ("draft", "sent") else env._("Purchase Order")
    if category == "accounting":
        return {
            "out_invoice": env._("Customer Invoice"), "in_invoice": env._("Vendor Bill"),
            "out_refund": env._("Customer Credit Note"), "in_refund": env._("Vendor Credit Note"),
        }[code]
    if category == "inventory":
        return {
            "incoming": env._("Receipt"), "outgoing": env._("Delivery"),
            "internal": env._("Internal Transfer"),
        }.get(code, env._("Transfer"))
    return {"lot": env._("Lot"), "serial": env._("Serial Number")}.get(code, env._("Lot/Serial Number"))

