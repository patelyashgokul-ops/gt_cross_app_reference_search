import { expect, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-mock";
import { mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";
import { Workspace, organize, valid } from "@gt_cross_app_reference_search/workspace/workspace";
import { highlight } from "@gt_cross_app_reference_search/workspace/document";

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

test("supersession, duplicate prevention, clearing and filter invalidation", async () => {
    const pending = [];
    onRpc("workspace_options", () => [{ id: 1, name: "QA", categories: ["sales"] }]);
    onRpc("trace_references", ({ args }) => new Promise(resolve => {
        pending.push(() => resolve({ query: args[0], results: [] }));
    }));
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
    for (const invalidate of [() => app.clear(), () => app.filter("category", "sales")]) {
        const request = submit("again");
        await animationFrame();
        invalidate();
        pending.at(-1)();
        await request;
        expect(app.state.result).toBe(null);
        expect(app.state.loading).toBe(false);
    }
});
