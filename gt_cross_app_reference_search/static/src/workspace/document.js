import { Component, useProps, t } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export const icons = {
    sales: "fa-shopping-cart", purchase: "fa-shopping-bag", accounting: "fa-file-text-o",
    inventory: "fa-truck", lots: "fa-barcode",
};

export function highlight(value, query) {
    const literal = query.replace(/[.*+?^$()|[\]\\]/g, "\\$&");
    const hit = new RegExp(literal, "iu").exec(value);
    if (!hit) {
        return { before: value };
    }
    return {
        before: value.slice(0, hit.index),
        match: hit[0],
        after: value.slice(hit.index + hit[0].length),
    };
}

export class DocumentResult extends Component {
    static template = "gt_cross_app_reference_search.Document";
    props = useProps({
        row: t.object(), query: t.string(), shared: t.boolean(), open: t.function(),
        index: t.object(), busy: t.boolean(),
    });
    notification = useService("notification");
    icons = icons;
    highlight = highlight;

    get classification() {
        return {
            exact: _t("Exact match"), exact_insensitive: _t("Exact match (case insensitive)"),
            prefix: _t("Prefix match"), partial: _t("Partial match"),
            related: _t("Related document"),
        }[this.props.row.match_type];
    }

    get openLabel() {
        return _t("Open %s %s", this.props.row.document_type, this.props.row.reference);
    }

    async copy() {
        try {
            await browser.navigator.clipboard.writeText(this.props.row.tracking_reference);
        } catch {
            this.notification.add(_t("Could not copy the tracking reference."), { type: "warning" });
            return;
        }
        this.notification.add(_t("Tracking reference copied."), { type: "success" });
    }
}
