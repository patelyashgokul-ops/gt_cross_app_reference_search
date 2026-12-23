"""Request-local bounded traversal. Only the direct service exposes RPC methods."""
from collections import deque

from odoo.exceptions import AccessError, MissingError
from odoo.fields import Domain

from .reference_relationship_registry import (
    ACCOUNT, AML, BUY, LINE, LOT, MOVE, NEXT, PICK, ROUTES, SALE, SOL,
)
from .reference_search_registry import PROVIDERS
from .reference_search_service import _readable
from .reference_transaction_grouping import response

BY_MODEL = {p.model: p for p in PROVIDERS}
ANCHORS, RELATED, PER_ROOT, DEPTH, CALLS, ITEMS, BATCH = 25, 150, 50, 3, 150, 300, 200


class Trace:
    def __init__(self, service, category):
        self.service = service
        self.env = service.env
        self.category = category
        self.limited = False
        self.calls = 0
        self.paths = []
        self.cache = {}

    def _search(self, name, domain, fields, company, required=(), limit=BATCH):
        model = self.env[name]
        if not model.has_access("read") or not all(
            _readable(model, col) for col in {"company_id", *fields, *required}
        ):
            return model
        rows = model.search_fetch(domain & Domain("company_id", "=", company.id),
                                  sorted(fields), order="id", limit=limit + 1)
        if len(rows) > limit:
            self.limited = True
        return rows[:limit]

    def _follow(self, source, route, root, parent):
        record = self.env[route.source].browse(source["res_id"])
        company = record.company_id
        provider = BY_MODEL[route.target]
        model, domain, _ = self.service._scope(provider, company)
        if domain is Domain.FALSE:
            return []
        if route.source == ACCOUNT:
            family, kind = record.move_type.split("_")
            if route.family and route.family != family:
                return []
            if route.target == ACCOUNT:
                forward = route.steps[0][1] != "id"
                if forward != (kind == "invoice"):
                    return []
                domain &= Domain("move_type", "=", family + ("_refund" if forward else "_invoice"))
        elif route.family:
            domain &= Domain("move_type", "in", [route.family + "_invoice", route.family + "_refund"])

        ids = [record.id]
        occurrences = {}
        for name, column, output in route.steps:
            criteria = Domain(column, "in", ids)
            fields = set() if output == "id" else {output}
            required = {column}
            if column in ("sale_line_ids", "invoice_lines"):
                # Both sides of the M2M are required. Never materialize the relation.
                inverse = (SOL, "invoice_lines") if name == AML else (AML, "sale_line_ids")
                if not _readable(self.env[inverse[0]], inverse[1]):
                    return []
            if name == LINE:
                fields.update(("move_id", "picking_id"))
                if route.source == PICK:
                    criteria &= Domain("picking_id", "=", record.id)
            if name == MOVE and route.source == PICK and root["model"] == LOT:
                criteria &= Domain("id", "in", self.movements.get((root["key"], source["key"]), ()))
            if name == MOVE and route.target == LOT and parent and parent["model"] in (SALE, BUY):
                criteria &= Domain("id", "in", self.movements.get((parent["key"], source["key"]), ()))
            rows = self._search(name, criteria, fields, company, required)
            if name == MOVE and route.target == PICK and route.source in (SALE, BUY):
                for row in rows:
                    key = (source["key"], f"{PICK}:{row.picking_id.id}")
                    self.movements.setdefault(key, set()).add(row.id)
            if name == LINE and route.source == LOT:
                occurrences = {(r.move_id.id, r.picking_id.id) for r in rows}
            if name == MOVE and occurrences:
                rows = rows.filtered(lambda r: (r.id, r.picking_id.id) in occurrences)
                for row in rows:
                    key = (root["key"], f"{PICK}:{row.picking_id.id}")
                    self.movements.setdefault(key, set()).add(row.id)
            ids = rows.ids if output == "id" else rows.mapped(output).ids
            if not ids:
                return []
        _, columns = self.service._columns(provider, model)
        targets = self._search(route.target, domain & Domain("id", "in", ids),
                               columns, company, limit=PER_ROOT)
        return [item for _, item in self.service._serialize(provider, targets, {}, columns)]

    def resolve(self, query, direct, limit, more):
        self.movements = {}
        visible = [r for r in direct if not self.category or r["category"] == self.category]
        self.limited = more or len(visible) > limit or len(direct) > ANCHORS
        docs = {r["key"]: r for r in direct}
        selected = {r["key"]: r for r in visible[:limit]}
        related = set()
        queue = deque()
        for root in direct[:ANCHORS]:
            for code, route in ROUTES.items():
                if route.source == root["model"]:
                    queue.append(((root["key"],), code))
        visited = set()
        reached = {}
        while queue:
            path, code = queue.popleft()
            root, source = docs[path[0]], docs[path[-1]]
            seen = reached.setdefault(path[0], set())
            if (path, code) in visited:
                continue
            visited.add((path, code))
            if len(seen) >= PER_ROOT or len(related) >= RELATED or len(self.paths) >= ITEMS:
                self.limited = True
                continue
            scope = path[0] if root["model"] == LOT else None
            parent = docs[path[-2]] if len(path) > 1 else None
            if code == "picking_to_lot" and parent:
                scope = parent["key"]
            token = (scope, path[-1], code)
            if token not in self.cache:
                if self.calls >= CALLS:
                    self.limited = True
                    break
                self.calls += 1
                try:
                    self.cache[token] = self._follow(source, ROUTES[code], root, parent)
                except (AccessError, MissingError):
                    self.cache[token] = []
            for item in self.cache[token]:
                key = item["key"]
                if key in path:
                    continue
                if len(seen) >= PER_ROOT or len(related) >= RELATED or len(self.paths) >= ITEMS:
                    self.limited = True
                    break
                seen.add(key)
                if key not in docs:
                    related.add(key)
                    item.update(is_direct_match=False, match_type="related")
                    docs[key] = item
                    if not self.category or item["category"] == self.category:
                        selected[key] = item
                extended = (*path, key)
                self.paths.append((extended, code))
                if len(path) < DEPTH:
                    for next_code in NEXT.get(code, ()):
                        # Child transfers can combine multiple orders. Lots for an
                        # order must come through its own move lines.
                        if next_code == "picking_to_lot" and code in (
                            "picking_to_return", "picking_to_backorder"
                        ) and root["model"] != PICK:
                            continue
                        # A shared bill is never a bridge out of an order.
                        if next_code in ("invoice_to_sale", "bill_to_purchase") and root["model"] != ACCOUNT:
                            continue
                        queue.append((extended, next_code))
        return response(self.env, query, selected, self.paths, self.limited)
