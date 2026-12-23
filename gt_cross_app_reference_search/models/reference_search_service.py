import unicodedata

from odoo import api, fields, models
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError

from .reference_search_registry import MOVE_TYPES, PROVIDERS, document_type

Domain = fields.Domain
RANKS = ("exact", "exact_insensitive", "prefix", "partial")
PROVIDER_LIMIT = 20
GLOBAL_LIMIT = 100


def _valid_id(value):
    return type(value) is int and 0 < value <= 2147483647


def _readable(model, name):
    return bool(name and model.has_field_access(model._fields[name], "read"))


def _rank(value, query, partial):
    if not value or value == "/":
        return None
    if value == query:
        return 0
    text, needle = value.lower(), query.lower()
    if text == needle:
        return 1
    if partial and needle in text:
        return 2 if text.startswith(needle) else 3
    return None


def _related(records, relation, field):
    """Use a second rule-filtered search, never a privileged related display name."""
    if not records or not _readable(records, relation):
        return {}
    targets = records.mapped(relation)
    model = records.env[targets._name]
    if not targets or not model.has_access("read") or not _readable(model, field):
        return {}
    visible = model.search_fetch(Domain("id", "in", targets.ids), [field], order="id",
                                 limit=len(targets))
    return {row.id: row[field] for row in visible}


class ReferenceSearch(models.AbstractModel):
    _name = "gt.reference.search.service"
    _description = "Cross-App Reference Search"

    def _authorized(self):
        user = self.env.user
        if not user._is_internal() or not user.has_group("gt_cross_app_reference_search.group_search_user"):
            raise AccessError(self.env._("Reference search access required."))
        # Keep only context needed for company rules and translated labels.
        active = self.env.context.get("allowed_company_ids")
        if active is None:
            active = [user.company_id.id]
        if (not isinstance(active, list) or not active or not all(map(_valid_id, active))
                or len(set(active)) != len(active) or not set(active) <= set(user.company_ids.ids)):
            raise AccessError(self.env._("Invalid company selection."))
        return self.with_context({}, allowed_company_ids=active, lang=self.env.lang,
                                 prefetch_fields=False)

    def _companies(self, company_id):
        active = self.env.companies
        if company_id is not None:
            if not _valid_id(company_id) or company_id not in active.ids:
                raise AccessError(self.env._("Invalid company selection."))
            active = active.browse(company_id)
        return active.filtered("gt_search_enabled")

    def _scope(self, provider, companies):
        """Apply the same required fields and document policy on every call."""
        model = self.env[provider.model]
        enabled = companies.filtered("gt_search_" + provider.category)
        required = ("name", "company_id", provider.discriminator)
        if not enabled or not model.has_access("read") or not all(_readable(model, f) for f in required):
            return model, Domain.FALSE, enabled
        domain = Domain("company_id", "in", enabled.ids)
        if provider.category == "accounting":
            domain &= Domain("move_type", "in", MOVE_TYPES)
        return model, domain, enabled

    @api.model
    def workspace_options(self):
        service = self._authorized()
        companies = service._companies(None)
        options = []
        for company in companies:
            categories = [p.category for p in PROVIDERS
                          if service._scope(p, company)[1] is not Domain.FALSE]
            if categories:
                label = company.name if _readable(company, "name") else self.env._("Company %s", company.id)
                options.append(dict(id=company.id, name=label, categories=categories))
        return options

    @api.model
    def search_references(self, query, category=None, company_id=None, limit=GLOBAL_LIMIT):
        return self._authorized()._run_reference_search(query, category, company_id, limit)

    @api.model
    def trace_references(self, query, category=None, company_id=None, limit=GLOBAL_LIMIT):
        return self._authorized()._run_reference_search(query, category, company_id, limit, trace=True)

    def _run_reference_search(self, query, category, company_id, limit, trace=False):
        if (not isinstance(query, str) or len(query) > 128 or len(query.strip()) < 2
                or any(unicodedata.category(char) in ("Cc", "Cs") for char in query)):
            raise ValidationError(self.env._("Enter a reference of 2 to 128 printable characters."))
        if category is not None and category not in tuple(p.category for p in PROVIDERS):
            raise ValidationError(self.env._("Invalid document category."))
        if type(limit) is not int or not 1 <= limit <= GLOBAL_LIMIT:
            raise ValidationError(self.env._("Choose a result limit between 1 and 100."))
        query = query.strip()
        companies = self._companies(company_id)
        ranked = []
        more = False
        for priority, provider in enumerate(PROVIDERS):
            if not trace and category is not None and provider.category != category:
                continue
            try:
                rows, truncated = self._find(provider, companies, query)
            except (AccessError, MissingError):
                continue
            more |= truncated
            for rank, row in rows:
                ranked.append((rank, priority, row["reference"], row["res_id"], row))
        if trace:
            from .reference_relationship_service import Trace
            return Trace(self, category).resolve(query, [r[-1] for r in sorted(ranked)], limit, more)
        results = [item[-1] for item in sorted(ranked)[:limit]]
        return {"query": query, "results": results, "returned_count": len(results),
                "has_more": more or len(ranked) > limit}

    def _find(self, provider, companies, query):
        model, domain, enabled = self._scope(provider, companies)
        if domain is Domain.FALSE:
            return [], False
        refs, columns = self._columns(provider, model)
        partial = enabled.filtered("gt_search_partial").ids if len(query) >= 3 else []
        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        patterns = [("=", query), ("=ilike", escaped)]
        if partial:
            patterns.extend([("=ilike", escaped + "%"), ("=ilike", "%" + escaped + "%")])
        found = {}
        truncated = False
        labels = model.fields_get(refs, attributes=["string"])
        for stage, (operator, pattern) in enumerate(patterns):
            criteria = domain & Domain.OR(Domain(f, operator, pattern) for f in refs)
            if stage >= 2:
                criteria &= Domain("company_id", "in", partial)
            if found:
                criteria &= Domain("id", "not in", list(found))
            remaining = PROVIDER_LIMIT + 1 - len(found)
            rows = model.search_fetch(criteria, sorted(columns), limit=remaining, order="name, id")
            for row in rows:
                matches = []
                for field in refs:
                    value = row[field]
                    rank = _rank(value, query, row.company_id.id in partial)
                    if rank is not None:
                        matches.append((rank, {"label": labels[field]["string"], "value": value}))
                if matches:
                    found[row.id] = (min(r for r, _ in matches), [reason for _, reason in matches])
            if len(rows) == remaining:
                # Unaccent-enabled databases can return extra candidates.
                truncated = True
            if len(found) > PROVIDER_LIMIT:
                break
        records = model.browse(list(found)[:PROVIDER_LIMIT])
        return self._serialize(provider, records, found, columns), truncated

    def _columns(self, provider, model):
        refs = ["name"]
        if _readable(model, provider.secondary):
            refs.append(provider.secondary)
        columns = set(refs) | {"company_id", provider.discriminator}
        for name in ("state", "partner_id", provider.date):
            if name in model._fields and _readable(model, name):
                columns.add(name)
        return refs, columns

    def _serialize(self, provider, records, matches, columns):
        if not records:
            return []
        companies = _related(records, "company_id", "name")
        partners = _related(records, "partner_id", "name") if "partner_id" in columns else {}
        codes = {}
        names = {}
        if provider.category == "inventory":
            codes = _related(records, "picking_type_id", "code")
        elif provider.category == "lots":
            templates = _related(records, "product_id", "product_tmpl_id")
            products = self.env["product.product"]
            if templates:
                labels = _related(products.browse(list(templates)), "product_tmpl_id", "name")
                names = {pid: labels.get(t.id) for pid, t in templates.items()}
            if templates and _readable(products, "tracking"):
                tracking = _related(products.browse(list(templates)), "product_tmpl_id", "tracking")
                codes = {pid: tracking.get(t.id) for pid, t in templates.items()}
        states = {}
        if "state" in columns:
            states = dict(records.fields_get(["state"], attributes=["selection"])["state"]["selection"])
        output = []
        for row in records:
            rank, reasons = matches.get(row.id, (0, []))
            code = row[provider.discriminator]
            if codes or provider.category in ("lots", "inventory"):
                code = codes.get(code.id)
            item = {
                "key": f"{provider.model}:{row.id}", "model": provider.model, "res_id": row.id,
                "category": provider.category, "document_type": document_type(self.env, provider.category, code),
                "reference": row.name if row.name and row.name != "/" else (reasons[0]["value"] if reasons else self.env._("Unnumbered")),
                "is_direct_match": True, "match_type": RANKS[rank], "match_reasons": reasons,
            }
            if names and names.get(row.product_id.id):
                item["product_name"] = names[row.product_id.id]
            if companies.get(row.company_id.id):
                item["company_name"] = companies[row.company_id.id]
            if partners and partners.get(row.partner_id.id):
                item["partner_name"] = partners[row.partner_id.id]
            if states and row.state:
                item.update(state=row.state, state_label=states.get(row.state, row.state))
            if provider.date in columns and row[provider.date]:
                item["document_date"] = fields.Date.to_string(row[provider.date])
            if "carrier_tracking_ref" in columns and row.carrier_tracking_ref:
                item["tracking_reference"] = row.carrier_tracking_ref
            output.append((rank, item))
        return output

    @api.model
    def open_document(self, model, res_id):
        service = self._authorized()
        unavailable = UserError(self.env._("Document unavailable."))
        provider = next((p for p in PROVIDERS if p.model == model), None)
        if not provider or not _valid_id(res_id):
            raise unavailable
        try:
            source, domain, _enabled = service._scope(provider, service._companies(None))
            if domain is Domain.FALSE or not source.search(domain & Domain("id", "=", res_id), limit=1):
                raise unavailable
        except (AccessError, MissingError):
            raise unavailable from None
        return {"type": "ir.actions.act_window", "res_model": provider.model, "res_id": res_id,
                "views": [(False, "form")], "target": "current"}

