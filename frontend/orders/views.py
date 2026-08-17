from django.contrib import messages
from django.shortcuts import render, redirect

from amora_web.api_client import api_request, ApiError


def _require_login(request):
    return request.session.get("access_token") is not None


def checkout_view(request):
    """POST-only action from the cart page's 'Place order' button. Runs the
    full order saga server-side via Order Service, then sends the customer
    to the resulting order's detail page (whatever status it landed in -
    PAID, PRESCRIPTION_REVIEW, or CANCELLED all render meaningfully there)."""
    if not _require_login(request):
        messages.info(request, "Please log in to check out.")
        return redirect("login")
    if request.method != "POST":
        return redirect("view_cart")

    try:
        order = api_request(request, "POST", "/api/v1/orders")
    except ApiError as exc:
        messages.error(request, f"Checkout failed: {exc.message}")
        return redirect("view_cart")

    if order["status"] == "PAID":
        messages.success(request, "Order placed and paid! Thank you.")
    elif order["status"] == "PRESCRIPTION_REVIEW":
        messages.info(request, "Order created — a pharmacist needs to review your prescription before it can be paid and shipped.")
    elif order["status"] == "CANCELLED":
        messages.error(request, f"Order could not be completed: {order.get('cancellation_reason')}")
    return redirect("order_detail", order_id=order["id"])


def order_list_view(request):
    if not _require_login(request):
        messages.info(request, "Please log in to view your orders.")
        return redirect("login")
    context = {"orders": [], "error": None}
    try:
        context["orders"] = api_request(request, "GET", "/api/v1/orders")
    except ApiError as exc:
        context["error"] = exc.message
    return render(request, "orders/order_list.html", context)


def order_detail_view(request, order_id: str):
    if not _require_login(request):
        messages.info(request, "Please log in to view this order.")
        return redirect("login")
    context = {"order": None, "delivery": None, "payment": None, "error": None}
    try:
        context["order"] = api_request(request, "GET", f"/api/v1/orders/{order_id}")
    except ApiError as exc:
        context["error"] = exc.message
        return render(request, "orders/order_detail.html", context)

    # Best-effort enrichment - a missing delivery/payment record (e.g. the
    # order never got that far) isn't an error worth showing the customer.
    try:
        context["delivery"] = api_request(request, "GET", f"/api/v1/deliveries/order/{order_id}")
    except ApiError:
        pass
    try:
        context["payment"] = api_request(request, "GET", f"/api/v1/payments/{order_id}")
    except ApiError:
        pass

    return render(request, "orders/order_detail.html", context)


def cancel_order_view(request, order_id: str):
    if not _require_login(request):
        return redirect("login")
    if request.method == "POST":
        try:
            api_request(request, "POST", f"/api/v1/orders/{order_id}/cancel")
            messages.success(request, "Order cancelled.")
        except ApiError as exc:
            messages.error(request, exc.message)
    return redirect("order_detail", order_id=order_id)
