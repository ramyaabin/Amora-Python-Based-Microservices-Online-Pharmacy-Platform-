from django.contrib import messages
from django.shortcuts import render, redirect

from amora_web.api_client import api_request, ApiError


def _require_login(request):
    return request.session.get("access_token") is not None


def view_cart(request):
    if not _require_login(request):
        messages.info(request, "Please log in to view your cart.")
        return redirect("login")
    context = {"cart": None, "error": None}
    try:
        context["cart"] = api_request(request, "GET", "/api/v1/cart")
    except ApiError as exc:
        context["error"] = exc.message
    return render(request, "cart/cart.html", context)


def add_to_cart(request, medicine_id: str):
    """HTMX endpoint: adds an item and returns the updated cart-badge + item row fragment."""
    if not _require_login(request):
        return render(request, "cart/_login_required.html", status=401)

    quantity = int(request.POST.get("quantity", 1))
    context = {"cart": None, "error": None}
    try:
        context["cart"] = api_request(
            request, "POST", "/api/v1/cart/items", json={"medicine_id": medicine_id, "quantity": quantity}
        )
    except ApiError as exc:
        context["error"] = exc.message
    return render(request, "cart/_cart_summary.html", context)


def update_item(request, item_id: str):
    quantity = int(request.POST.get("quantity", 1))
    context = {"cart": None, "error": None}
    try:
        context["cart"] = api_request(request, "PATCH", f"/api/v1/cart/items/{item_id}", json={"quantity": quantity})
    except ApiError as exc:
        context["error"] = exc.message
    return render(request, "cart/_cart_items.html", context)


def remove_item(request, item_id: str):
    context = {"cart": None, "error": None}
    try:
        context["cart"] = api_request(request, "DELETE", f"/api/v1/cart/items/{item_id}")
    except ApiError as exc:
        context["error"] = exc.message
    return render(request, "cart/_cart_items.html", context)
