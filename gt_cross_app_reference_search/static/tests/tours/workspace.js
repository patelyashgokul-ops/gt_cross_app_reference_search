import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("gt_reference_workspace", {
    steps: () => [
        { trigger: ".gt_field input", run: "edit S00458" },
        { trigger: ".gt_submit", run: "click" },
        { trigger: ".gt_doc[data-match='exact'] .gt_open", run: "click" },
        { trigger: ".o_form_view .o_field_widget[name='name']:contains(S00458)" },
    ],
});
