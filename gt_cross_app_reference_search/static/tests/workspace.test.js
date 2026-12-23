import { expect, test } from "@odoo/hoot";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { animationFrame } from "@odoo/hoot-mock";
import { mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";
import { Workspace, organize, valid } from "@gt_cross_app_reference_search/workspace/workspace";
import { highlight } from "@gt_cross_app_reference_search/workspace/document";

defineMailModels();

test("validate code points before trimming and preserve literal text", () => {
    for (const value of ["", " x ", "X".repeat(129), "AB\n", "AB\u0000"]) {
        expect(valid(value)).toBe(false);
    }
    expect(valid("😀".repeat(128))).toBe(true);
    expect(highlight("<a>Å.[]", "å.[]")).toEqual({ before: "<a>", match: "Å.[]", after: "" });
});

test("shared membership preserves unique totals and direct priority", () => {
    const result = organize({
        results: ["invoice", "sale1", "sale2", "extra"].map(key => ({ key, is_direct_match: key === "invoice" })),
        transaction_groups: ["sale1", "sale2"].map(key => ({ key, result_keys: [key, "invoice"] })),
    });
    expect(result.total).toBe(4);
    expect(result.direct).toBe(1);
    expect(result.counts.invoice).toBe(2);
    expect(result.sections.map(s => s.keys)).toEqual([["invoice", "sale1"], ["invoice", "sale2"], ["extra"]]);
});

test("escaped document, query and evidence with shared membership", async () => {
    const payload = "<img src=x onerror=alert(1)>";
    onRpc("workspace_options", () => [{ id: 1, name: "QA", categories: ["sales"] }]);
    onRpc("trace_references", () => ({
        query: payload,
        results: [{
            key: "a", category: "sales", document_type: "Quotation", reference: payload,
            is_direct_match: true, match_type: "exact",
            match_reasons: [{ label: "Reference", value: payload }],
            relationship_reasons: [{ label: payload }],
        }],
        transaction_groups: ["first", "second"].map(key => ({
            key, title: key, anchor_key: "a", result_keys: ["a"],
        })),
    }));
    const app = await mountWithCleanup(Workspace, { props: { action: {} } });
    app.state.input = payload;
    await app.search();
    await animationFrame();
    expect(".gt_workspace img").toHaveCount(0);
    expect(".gt_doc mark").toHaveCount(2);
    expect(".gt_doc .gt_open").toHaveCount(2);
    expect(app.state.result.total).toBe(1);
});

test("supersession, duplicate prevention, clearing and filter invalidation", async () => {
    const pending = [];
    onRpc("workspace_options", () => [{ id: 1, name: "QA", categories: ["sales"] }]);
    for (const method of ["trace_references", "search_references"]) {
        onRpc(method, ({ args }) => new Promise(resolve => {
            pending.push(() => resolve({ query: args[0], results: [] }));
        }));
    }
    const app = await mountWithCleanup(Workspace, { props: { action: {} } });
    const submit = input => {
        app.state.input = input;
        return app.search();
    };
    await submit("X");
    expect(pending.length).toBe(0);
    const a = submit("first");
    await submit("first");
    const b = submit("second");
    await animationFrame();
    expect(pending.length).toBe(2);
    expect(app.state.loading).toBe(true);
    pending[1]();
    await b;
    pending[0]();
    await a;
    expect(app.state.result.query).toBe("second");
    expect(app.state.loading).toBe(false);
    for (const invalidate of [() => app.clear(), () => app.filter("category", "sales"),
        () => app.filter("related", false), () => app.filter("company", "1")]) {
        const request = submit("again");
        await animationFrame();
        invalidate();
        pending.at(-1)();
        await request;
        expect(app.state.result).toBe(null);
        expect(app.state.loading).toBe(false);
    }
});
