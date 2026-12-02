from yadunex.platform_core.common.modules import ModuleManifest, NavItem, Perm

MANIFESTS = [
    ModuleManifest(
        code="billing",
        name="Subscription & Billing",
        tier="platform",
        toggleable=False,
        depends_on={"institute": "hard"},
        permissions=(
            Perm(
                "billing.subscription.view",
                "View plan, usage and limits",
                default_roles=("director", "finance_manager"),
            ),
            Perm("billing.invoice.view", "View subscription invoices", default_roles=("finance_manager",)),
            Perm("billing.subscription.update", "Request plan changes", sensitive=True),
        ),
        nav=(
            NavItem(
                "billing",
                "Plan & billing",
                "/billing",
                "billing.subscription.view",
                "credit-card",
                group="Administration",
            ),
        ),
    ),
]
