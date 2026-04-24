{
    "name": "资产管理",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "summary": "资产模型，资产卡片，折旧计划，会计凭证",
    "author": "DavidChen",
    "license": "LGPL-3",
    "depends": [
        "account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/cron.xml",
        "views/menu.xml",
        "views/asset_model_views.xml",
        "views/asset_asset_views.xml",
        "views/product_template_views.xml",
        "views/account_move_views.xml",
    ],
    "application": True,
    "installable": True,
    "auto_install": False,
}

