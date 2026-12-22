# Cross-App Reference Search

Odoo 20 Community backend, phase 1. Install gt_cross_app_reference_search and assign Cross-App Reference Search User to internal users. Manager implies User. General Settings also requires native Settings and company write rights. Search, partial matching and all five categories default on per company. Neither group grants source permissions.

## ORM contract

Call gt.reference.search.service via the authenticated ORM. No custom route.

- search_references(query, category=None, company_id=None, limit=100) takes 2–128 characters including a raw length cap before trimming. Control characters are invalid. Partial matching starts at three trimmed characters. Category is one of sales, purchase, accounting, inventory, lots. Omit optional filters or pass null. Integer limit 1–100. With no allowed_company_ids context the service uses the user's main company. Filter only among active authorized companies. Shared documents are excluded.
- Response keys are query (trimmed), results, returned_count and has_more. The last flag signals that an authorized candidate or result bound was reached. It is not a total or a pagination cursor.
- Every row has key (model:id), model, res_id, category, reference, document_type, match_type, match_reasons (label/value objects), is_direct_match (true). An unnumbered move uses its matched external reference. Optional keys are partner_name, company_name, document_date (ISO date, UTC day for timestamps), state, state_label and tracking_reference. Purchase date_order denotes the order deadline. No product quantities or financial details. Keep keys stable and tolerate additional optional attributes in future versions. Relationships and transaction groups are reserved for future extensions.
- Each provider considers exact, exact_insensitive, prefix, partial in that order and keeps up to 20 distinct records. Within a stage the database orders candidates by name and id. Final order uses rank, category order above, reference and id. Wildcards are literal. Database collation and unaccent can broaden the bounded candidate set. Literal verification may therefore underfill a page. No exhaustive count is computed.
- open_document(model, res_id) accepts only sale.order, purchase.order, account.move, stock.picking or stock.lot and a positive integer ID. It checks scope again before returning an ir.actions.act_window form. The standard form retains native permissions. The utility performs no business writes.
- ValidationError covers query, category and limit. AccessError covers caller and company scope. Disabled categories or companies, inaccessible providers and no hits all produce no rows for that scope. A missing, unsupported or forbidden identity raises the same UserError. Unknown arguments are rejected by method signatures. Other exceptions follow normal Odoo error handling.

For automated coverage run Odoo with --test-tags=/gt_cross_app_reference_search during installation or upgrade on an isolated test database.
