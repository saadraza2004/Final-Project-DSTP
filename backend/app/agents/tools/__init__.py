from app.agents.tools.analytics_tools import (
    analyze_refund_reasons,
    get_inventory_health_report,
    get_sales_and_refund_metrics,
)
from app.agents.tools.order_tools import (
    check_inventory,
    list_customer_orders,
    lookup_order,
    process_refund_request,
    update_shipping_address,
)
from app.agents.tools.policy_tools import list_policy_topics, search_store_policies

ORDER_OPS_TOOLS = [
    lookup_order,
    list_customer_orders,
    check_inventory,
    process_refund_request,
    update_shipping_address,
]

POLICY_RAG_TOOLS = [
    search_store_policies,
    list_policy_topics,
]

ANALYTICS_TOOLS = [
    get_sales_and_refund_metrics,
    analyze_refund_reasons,
    get_inventory_health_report,
]

__all__ = [
    "ORDER_OPS_TOOLS",
    "POLICY_RAG_TOOLS",
    "ANALYTICS_TOOLS",
]
