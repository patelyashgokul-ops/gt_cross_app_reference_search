from .reference_relationship_registry import ROUTES

GROUPS = 30
KINDS = {"sales": "sales_transaction", "purchase": "purchase_transaction",
         "inventory": "stock_transfer", "accounting": "accounting_document",
         "lots": "lot_traceability"}


def response(env, query, selected, paths, limited):
    members = {}
    for key, row in selected.items():
        row["relationship_reasons"] = []
        if row["category"] in ("sales", "purchase"):
            members[key] = {key}
    covered = set(members)
    standalone = {}
    for path, code in paths:
        source, target = path[-2:]
        if target in selected:
            reasons = selected[target]["relationship_reasons"]
            if source in selected:
                reason = dict(type=code, source_key=source, label=env._(ROUTES[code].label))
            else:
                reason = dict(type="association", label=env._("Related to a matching transaction"))
            if reason not in reasons:
                reasons.append(reason)
        keys = [k for k in path if k in selected]
        order = next((k for k in keys if k in members), None)
        if order:
            members[order].update(keys)
            covered.update(keys)
        elif keys and path[0] in selected:
            standalone.setdefault(path[0], set()).update(keys)
    # A direct invoice can have an order and a reversal on sibling paths.
    for anchor, related in standalone.items():
        if selected[anchor]["category"] == "lots":
            continue
        owners = [keys for keys in members.values() if anchor in keys]
        if selected[anchor]["category"] == "inventory" and len(owners) > 1:
            # A shared transfer proves no attribution of its lots to a particular order.
            if related - covered:
                members[anchor] = related
                covered.update(related)
            continue
        for keys in owners:
            keys.update(related)
            covered.update(related)
    for key, row in selected.items():
        if key not in covered and row["is_direct_match"]:
            members[key] = standalone.get(key, {key})
            covered.update(members[key])
    for key in selected:
        if key not in covered:
            members[key] = {key}
    groups = []
    for key, keys in members.items():
        if len(groups) == GROUPS:
            limited = True
            break
        anchor = selected[key]
        kind = KINDS[anchor["category"]]
        groups.append(dict(key=f"{kind}:{key}", type=kind, anchor_key=key,
                           title=env._("%(kind)s — %(ref)s", kind=anchor["document_type"],
                                       ref=anchor["reference"]),
                           result_keys=[key] + [k for k in selected if k != key and k in keys]))
    count = sum(r["is_direct_match"] for r in selected.values())
    return dict(schema_version=2, query=query, results=list(selected.values()),
                returned_count=len(selected), transaction_groups=groups,
                summary=dict(direct_matches=count, related_matches=len(selected) - count,
                             visible_results=len(selected), visible_groups=len(groups)),
                has_more=limited, limits_reached=limited)
