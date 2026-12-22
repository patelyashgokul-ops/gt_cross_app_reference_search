import { Component, onWillDestroy, onWillStart, proxy, signal, useListener, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { ConnectionLostError } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useSetupAction } from "@web/search/action_hook";
import { useAutofocus, useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { DocumentResult, icons } from "./document";

const MODEL = "gt.reference.search.service";
const resume = Symbol("referenceSearch");
const scope = () => user.activeCompanies.map(c => c.id).join(",");
const invalid = () => _t("Enter a reference of 2 to 128 printable characters.");

export function valid(value) {
    return Array.from(value).length <= 128 && Array.from(value.trim()).length >= 2 &&
        !/[\p{Cc}\p{Cs}]/u.test(value);
}

// Group anchors need not be direct hits. Keep the service's canonical ranking
// within each section and order sections by their earliest ranked member.
export function organize(data) {
    const index = {};
    const counts = {};
    const rank = {};
    let direct = 0;
    data.results.forEach((row, i) => {
        index[row.key] = row;
        rank[row.key] = i;
        direct += Number(row.is_direct_match);
    });
    const groups = data.transaction_groups || [];
    const sections = groups.map(group => {
        const keys = [...group.result_keys].sort((a, b) => rank[a] - rank[b]);
        for (const key of keys) {
            counts[key] = (counts[key] || 0) + 1;
        }
        return { ...group, keys };
    });
    for (const { key } of data.results) {
        if (!counts[key]) {
            sections.push({ key, keys: [key] });
        }
    }
    sections.sort((a, b) => rank[a.keys[0]] - rank[b.keys[0]]);
    return { index, counts, sections, direct, groups: groups.length,
        total: data.results.length, limited: data.has_more, query: data.query };
}

export class Workspace extends Component {
    static template = "gt_cross_app_reference_search.Workspace";
    static components = { DocumentResult };
    props = useProps(standardActionServiceProps);
    input = signal.ref();
    icons = icons;
    generation = 0;
    state = proxy({
        companies: [], company: "", category: "", related: true, input: "", submitted: "",
        loading: false, error: "", retry: false, result: null, collapsed: {}, opening: false,
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        useAutofocus({ ref: this.input });
        useListener(window, "focus", () => this.current(this.generation));
        useSetupAction({
            getLocalState: () => {
                const { company, category, related, submitted } = this.state;
                return { [resume]: { scope: this.scope, company, category, related, submitted } };
            },
        });
        onWillStart(async () => {
            await this.load();
            const saved = this.props.state?.[resume];
            if (!this.dead && saved?.submitted && saved.scope === scope() && this.state.companies.length) {
                const { company, category, related, submitted } = saved;
                if (company && !this.state.companies.some(c => c.id === Number(company))) {
                    return;
                }
                this.state.company = company;
                if (!category || this.filters.some(([name]) => name === category)) {
                    Object.assign(this.state, { category, related, input: submitted });
                    await this.search();
                }
            }
        });
        onWillDestroy(() => {
            this.dead = true;
            this.generation++;
        });
    }

    async load() {
        const id = ++this.generation;
        this.scope = scope();
        this.state.error = "";
        this.state.retry = false;
        try {
            const companies = await this.orm.call(MODEL, "workspace_options");
            if (this.current(id)) {
                this.state.companies = companies;
            }
        } catch (error) {
            if (this.current(id)) {
                this.fail(error);
            }
        }
    }

    current(id) {
        if (this.dead || id !== this.generation) {
            return false;
        }
        if (this.scope !== scope()) {
            this.reset();
            Object.assign(this.state, { input: "", companies: [], category: "", company: "" });
            this.load();
            return false;
        }
        return true;
    }

    get filters() {
        const labels = { sales: _t("Sales"), purchase: _t("Purchase"), accounting: _t("Accounting"),
            inventory: _t("Inventory"), lots: _t("Lots / Serials") };
        const available = this.state.companies.filter(c => !this.state.company ||
            c.id === Number(this.state.company)).flatMap(c => c.categories);
        return Object.entries(labels).filter(([key]) => available.includes(key));
    }

    reset() {
        this.generation++;
        Object.assign(this.state, { loading: false, opening: false, result: null, submitted: "",
            error: "", retry: false, collapsed: {} });
    }

    clear() {
        this.reset();
        this.state.input = "";
        this.input()?.focus();
    }

    filter(key, value) {
        if (!this.current(this.generation) || this.state[key] === value) {
            return;
        }
        this.reset();
        this.state[key] = value;
        if (!this.filters.some(([name]) => name === this.state.category)) {
            this.state.category = "";
        }
    }

    fail(error) {
        const name = error.data?.name;
        if (name === "odoo.exceptions.AccessError") {
            this.state.error = this.state.company ? _t("This company selection is no longer available.")
                : _t("Reference search access is unavailable.");
            Object.assign(this.state, { companies: [], company: "", category: "", input: "", submitted: "" });
        } else if (name === "odoo.exceptions.ValidationError") {
            this.state.error = invalid();
        } else {
            this.state.error = error instanceof ConnectionLostError
                ? _t("Connection lost. Check your network and retry.")
                : _t("The search service could not complete your request.");
            this.state.retry = true;
        }
    }

    async search() {
        const s = this.state;
        const query = s.input.trim();
        if (!this.current(this.generation)) {
            return;
        }
        if (!valid(s.input)) {
            this.reset();
            s.error = invalid();
            this.input()?.focus();
            return;
        }
        if (s.loading && s.submitted === query) {
            return;
        }
        this.reset();
        const id = this.generation;
        s.loading = true;
        s.submitted = query;
        try {
            const data = await this.orm.call(MODEL, s.related ? "trace_references" : "search_references",
                [query], { category: s.category || null, company_id: Number(s.company) || null });
            if (this.current(id)) {
                s.result = organize(data);
            }
        } catch (error) {
            if (this.current(id)) {
                this.fail(error);
            }
        } finally {
            if (this.current(id)) {
                s.loading = false;
            }
        }
    }

    async open(row) {
        const id = this.generation;
        if (!this.current(id) || this.state.opening) {
            return;
        }
        this.state.opening = true;
        let action;
        try {
            action = await this.orm.call(MODEL, "open_document", [row.model, row.res_id]);
            if (this.current(id)) {
                await this.action.doAction(action);
            }
        } catch {
            if (this.current(id)) {
                this.reset();
                this.state.error = action ? _t("Could not open the document.")
                    : _t("This document is no longer available.");
            }
        } finally {
            if (this.current(id)) {
                this.state.opening = false;
            }
        }
    }
}

registry.category("actions").add("gt_cross_app_reference_search.workspace", Workspace);
