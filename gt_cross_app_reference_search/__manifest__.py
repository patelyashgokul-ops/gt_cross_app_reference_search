{
    "name": "Cross-App Reference Search",
    "version": "20.0.3.0.0",
    "category": "Productivity",
    "summary": "Find authorized business documents by exact or partial reference",
    "author": "Golok Technology",
    "support": "patelyash.gokul@gmail.com",
    "license": "OPL-1",
    "price": 59,
    "currency": "USD",
    "depends": ["stock_delivery", "purchase_stock"],
    "data": [
        "security/reference_search_security.xml",
        "views/res_config_settings_views.xml",
        "views/workspace.xml",
    ],
    "assets": {
        "web.assets_backend": ["gt_cross_app_reference_search/static/src/workspace/*"],
        "web.assets_unit_tests": ["gt_cross_app_reference_search/static/tests/*.test.js"],
        "web.assets_tests": ["gt_cross_app_reference_search/static/tests/tours/*.js"],
    },
    "installable": True,
    "application": True,
}
