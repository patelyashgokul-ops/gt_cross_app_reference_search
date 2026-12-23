# Cross-App Reference Search

A customer gives you a PO number. Find the matching quotations and sales orders, check linked invoices and transfers, and open the right document without copying references between apps. Search is read-only. Actions in a native form follow your existing Odoo permissions.

## Install and configure

1. Put `gt_cross_app_reference_search` on the Odoo 20 Community addons path, restart the service and update the Apps list in developer mode. Install **Cross-App Reference Search**. Odoo installs Delivery – Stock (`stock_delivery`) and Purchase Stock (`purchase_stock`) with their standard dependencies.
2. Assign **Cross-App Reference Search User** to internal staff. **Cross-App Reference Search Manager** includes User. Neither role grants access to sales, purchasing, stock or accounting records.
3. For each company, open General Settings and find Cross-App Reference Search. Changing settings requires the Manager role, native Settings rights and company write access. Search, partial matching and all five categories start enabled.
4. Open the app from the app switcher. Enter a reference and press Enter or Search. Use Tab and Shift+Tab to reach filters, Space to toggle a group and Enter to open a document. Clear resets the query. Changing a filter clears the results, then press Search again.

## Read the results

Try a customer PO, quotation, sales order, RFQ, purchase order, vendor reference, invoice, bill, credit note, transfer, carrier tracking number, lot or serial. Enter 2–128 printable characters. Exact matches come first. With partial matching enabled, three or more characters can match a prefix or substring. Percent and underscore are literal.

**Direct** cards show the field and matching text. **Related** cards explain the link. Expand More connections to inspect additional evidence. A transaction group provides context. A shared invoice can appear under several orders and counts once. Compare company, partner, reference and date before opening a result. A date on a purchase order is its deadline. Timestamps use the UTC day.

With Include related documents enabled, the category filter selects cards to display. For example, enter a customer PO and choose Inventory to see linked transfers. Turn the checkbox off to search only the chosen document type. Use the company selector to narrow active companies. Company-less documents are excluded.

Tracking text can be copied where the browser permits clipboard access. Check the carrier separately for live status. A lot on an open transfer can be reserved. Verify done moves and quantities before confirming shipment. A linked invoice describes an order and does not prove that a particular serial was billed or paid.

## Troubleshooting

|Symptom|What to check|
|---|---|
|Installation fails|Check the server version, addon path and availability of both dependencies in Apps. Review the first server error.|
|App missing or unavailable|Check the internal user role, active companies, company settings and native read permissions. Reload after role changes.|
|Missing invoice, credit or delivery|Check that you can open it in the original app. Verify invoice lines, order lines, stock moves or explicit reversal links. Similar origin text alone cannot establish a link. Disabled categories and restricted intermediate lines interrupt discovery.|
|No tracking or lot results|Check the transfer tracking field, movement lines, lot company and product. Enable the relevant categories.|
|Several matches|Compare the separate groups and select one company. Different customers can reuse the same PO.|
|Slow or limited results|Use the full reference, one company or direct-only mode. Search examines up to 20 direct hits per category and expands up to 25 anchors over three steps. A limit notice means results may be incomplete.|
|Document unavailable|Search again. It may have been deleted or access may have changed.|
|Blank screen or old controls|Check the server is using one copy of the addon, update it in Apps and reload the browser. For upgrades from development builds explicitly run the module update even if the old development version is higher.|

For support email patelyash.gokul@gmail.com with your version, steps, expected behavior and a redacted example. Exclude passwords, production data and private URLs.

## Technical reference


## ORM contract

Call gt.reference.search.service via the authenticated ORM. No custom route.

- search_references(query, category=None, company_id=None, limit=100) takes 2–128 characters including a raw length cap before trimming. Control characters are invalid. Partial matching starts at three trimmed characters. Category is one of sales, purchase, accounting, inventory, lots. Omit optional filters or pass null. Integer limit 1–100. With no allowed_company_ids context the service uses the user's main company. Filter only among active authorized companies. Shared documents are excluded.
- Response keys are query (trimmed), results, returned_count and has_more. The last flag signals that an authorized candidate or result bound was reached. It is not a total or a pagination cursor.
- Every row has key (model:id), model, res_id, category, reference, document_type, match_type, match_reasons (label/value objects), is_direct_match (true). An unnumbered move uses its matched external reference. Optional keys are partner_name, company_name, document_date (ISO date, UTC day for timestamps), state, state_label and tracking_reference. Purchase date_order denotes the order deadline. No product quantities or financial details. Keep keys stable and tolerate additional optional attributes in future versions. Authorized lot rows can also include product_name (template name).
- Each provider considers exact, exact_insensitive, prefix, partial in that order and keeps up to 20 distinct records. Within a stage the database orders candidates by name and id. Final order uses rank, category order above, reference and id. Wildcards are literal. Database collation and unaccent can broaden the bounded candidate set. Literal verification may therefore underfill a page. No exhaustive count is computed.
- open_document(model, res_id) accepts only sale.order, purchase.order, account.move, stock.picking or stock.lot and a positive integer ID. It checks scope again before returning an ir.actions.act_window form. The standard form retains native permissions. The utility performs no business writes.
- ValidationError covers query, category and limit. AccessError covers caller and company scope. Disabled categories or companies, inaccessible providers and no hits all produce no rows for that scope. A missing, unsupported or forbidden identity raises the same UserError. Unknown arguments are rejected by method signatures. Other exceptions follow normal Odoo error handling.

For automated coverage run Odoo with --test-tags=/gt_cross_app_reference_search during installation or upgrade on an isolated test database.

## Relationship API

Call gt.reference.search.service.trace_references(query, category=None, company_id=None, limit=100) via the authenticated ORM. Inputs, validation errors and open_document are as above. Use search_references for direct-only searches. Trace searches all enabled categories for authorized anchors. Category filters the output cards, including direct hits. Company filters apply before discovery and every step stays within the anchor company. Disabled categories cannot supply intermediate documents. The limit reserves up to that many direct cards. Additional related cards can exceed it.

The JSON object contains schema_version 2, query, results, returned_count, transaction_groups, summary, has_more and limits_reached. Index results once by key. Render direct matches first, then related rows in bounded breadth-first discovery order. Rows retain direct fields. For related rows is_direct_match is false, match_type is related and match_reasons is empty. Unnumbered related documents use a translated fallback. Each row also has relationship_reasons, a list of objects with type, translated label and optional source_key. Types are the route keys in models/reference_relationship_registry.py. A source_key always references a visible immediate neighbor. When the neighbor is omitted, association has generic text and no source_key. A group indicates transaction context only. Never infer line-level attribution, shipment or payment from membership. Use current state and state_label, and render tracking_reference as text. Treat returned strings as plain text.

Groups contain key, type, title, anchor_key and result_keys. Type is sales_transaction, purchase_transaction, accounting_document, stock_transfer or lot_traceability. The key combines type and visible anchor key. An invoice or lot may occur in several groups. Render ungrouped canonical rows too when group limits apply. summary contains integer direct_matches, related_matches, visible_results and visible_groups for this response only. has_more and limits_reached are identical generic processing-limit flags. Neither promises another page. Show a short message when set and invite a narrower query.

Orders lead to their own billing and transfers. Billing leads to matching explicit reversals. Direct billing anchors also lead to orders and their transfers. Direct transfers lead to orders, their billing, recorded lots, backorders, returns and originals. A direct lot can lead to transfers, orders on the actual moves and transaction billing. Indirect lots are terminal. See NEXT for the exact finite paths. Multiple movement lines on a picking collapse into one picking occurrence. Only header-linked returns are classified. A missing path, omitted result or empty response does not establish absence.

Hard bounds per request are 20 direct candidates per category, 100 direct rows, 25 expanded anchors, 50 neighbors per root, 150 related records, three business hops, 150 route calls, 200 rows per intermediate lookup, 300 evidence paths and 30 groups. Searches may probe one extra row to detect overflow. Fixed path depth defines supported scope. Limits include filtered work. Every request recomputes results. On click call open_document(model, res_id) and handle revoked access.
