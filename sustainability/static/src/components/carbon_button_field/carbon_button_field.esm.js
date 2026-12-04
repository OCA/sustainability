import {Component} from "@odoo/owl";
import {ViewButton} from "@web/views/view_button/view_button";
import {_t} from "@web/core/l10n/translation";
import {registry} from "@web/core/registry";
import {standardFieldProps} from "@web/views/fields/standard_field_props";

/**
 * Object button rendered as a field, so that it can be an optional column
 * in list views (plain <button> nodes cannot be optional).
 */
export class CarbonButtonField extends Component {
    static template = "sustainability.CarbonButtonField";
    static components = {ViewButton};
    static props = {
        ...standardFieldProps,
        method: {type: String},
        icon: {type: String},
        title: {type: String},
        className: {type: String, optional: true},
        activeIcon: {type: String, optional: true},
        activeTitle: {type: String, optional: true},
        activeClassName: {type: String, optional: true},
    };

    get isActive() {
        return Boolean(
            this.props.activeIcon && this.props.record.data[this.props.name]
        );
    }

    get buttonProps() {
        const active = this.isActive;
        return {
            record: this.props.record,
            clickParams: {type: "object", name: this.props.method},
            icon: active ? this.props.activeIcon : this.props.icon,
            title: active ? this.props.activeTitle : this.props.title,
            className:
                (active ? this.props.activeClassName : this.props.className) || "",
            defaultRank: "btn-link",
        };
    }
}

export const carbonLockButtonField = {
    component: CarbonButtonField,
    displayName: _t("CO2 Lock Button"),
    supportedTypes: ["boolean"],
    listViewWidth: 40,
    extractProps: () => ({
        method: "action_switch_locked",
        icon: "fa-unlock",
        title: _t("Lock CO2"),
        className: "opacity-25",
        activeIcon: "fa-lock",
        activeTitle: _t("Unlock CO2"),
    }),
};

export const carbonOriginButtonField = {
    component: CarbonButtonField,
    displayName: _t("CO2 Origin Button"),
    supportedTypes: ["json"],
    listViewWidth: 40,
    extractProps: () => ({
        method: "action_see_carbon_origin",
        icon: "fa-question-circle",
        title: _t("See CO2 value origin"),
    }),
};

registry.category("fields").add("carbon_lock_button", carbonLockButtonField);
registry.category("fields").add("carbon_origin_button", carbonOriginButtonField);
