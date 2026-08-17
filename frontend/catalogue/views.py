from django.shortcuts import render

from amora_web.api_client import api_request, ApiError

FEATURED_LIMIT = 8


def home_view(request):
    context = {"medicines": [], "categories": [], "error": None}
    try:
        featured = api_request(request, "GET", "/api/v1/medicines", params={"page_size": FEATURED_LIMIT, "sort": "newest"})
        categories = api_request(request, "GET", "/api/v1/medicines/categories")
        context["medicines"] = featured["items"]
        context["categories"] = categories
    except ApiError as exc:
        context["error"] = exc.message
    return render(request, "catalogue/home.html", context)


def search_page_view(request):
    context = {"medicines": [], "categories": [], "error": None, "q": request.GET.get("q", "")}
    try:
        context["categories"] = api_request(request, "GET", "/api/v1/medicines/categories")
        if context["q"]:
            results = api_request(request, "GET", "/api/v1/medicines", params={"q": context["q"], "page_size": 24})
            context["medicines"] = results["items"]
    except ApiError as exc:
        context["error"] = exc.message
    return render(request, "catalogue/search.html", context)


def search_view(request):
    """
    HTMX endpoint: returns just the results partial, driven by query params
    from the search box / filter controls (hx-get + hx-trigger on keyup/change).
    """
    q = request.GET.get("q", "").strip()
    category = request.GET.get("category") or None
    sort = request.GET.get("sort", "name")
    prescription_required = request.GET.get("prescription_required") or None

    params = {"page_size": 24, "sort": sort}
    if q:
        params["q"] = q
    if category:
        params["category"] = category
    if prescription_required in ("true", "false"):
        params["prescription_required"] = prescription_required

    context = {"medicines": [], "error": None, "q": q}
    try:
        results = api_request(request, "GET", "/api/v1/medicines", params=params)
        context["medicines"] = results["items"]
    except ApiError as exc:
        context["error"] = exc.message

    return render(request, "catalogue/_results.html", context)


def medicine_detail_view(request, medicine_id: str):
    context = {"medicine": None, "error": None}
    try:
        context["medicine"] = api_request(request, "GET", f"/api/v1/medicines/{medicine_id}")
    except ApiError as exc:
        context["error"] = exc.message
    return render(request, "catalogue/detail.html", context)
