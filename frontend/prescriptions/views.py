import httpx
from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import render, redirect

from amora_web.api_client import api_request, ApiError, _headers


def _require_login(request):
    return request.session.get("access_token") is not None


def _require_pharmacist(request):
    return request.session.get("user_role") in ("PHARMACIST", "ADMIN")


def my_prescriptions_view(request):
    if not _require_login(request):
        messages.info(request, "Please log in to view your prescriptions.")
        return redirect("login")
    context = {"prescriptions": [], "error": None}
    try:
        context["prescriptions"] = api_request(request, "GET", "/api/v1/prescriptions/mine")
    except ApiError as exc:
        context["error"] = exc.message
    return render(request, "prescriptions/my_prescriptions.html", context)


def upload_prescription_view(request):
    if not _require_login(request):
        messages.info(request, "Please log in to upload a prescription.")
        return redirect("login")

    if request.method == "POST":
        uploaded = request.FILES.get("file")
        if not uploaded:
            messages.error(request, "Please choose a file to upload.")
            return render(request, "prescriptions/upload.html")
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    f"{settings.API_GATEWAY_URL}/api/v1/prescriptions/upload",
                    files={"file": (uploaded.name, uploaded.read(), uploaded.content_type)},
                    headers=_headers(request),
                )
            if resp.status_code >= 400:
                detail = resp.json().get("error", {}).get("message") or resp.json().get("detail") or "Upload failed"
                messages.error(request, detail)
                return render(request, "prescriptions/upload.html")
        except httpx.RequestError:
            messages.error(request, "The Amora service is temporarily unavailable. Please try again.")
            return render(request, "prescriptions/upload.html")

        messages.success(request, "Prescription uploaded. A pharmacist will review it before checkout.")
        return redirect("my_prescriptions")

    return render(request, "prescriptions/upload.html")


def review_queue_view(request):
    if not _require_pharmacist(request):
        messages.error(request, "Pharmacist access required.")
        return redirect("home")
    context = {"prescriptions": [], "error": None}
    try:
        context["prescriptions"] = api_request(request, "GET", "/api/v1/prescriptions")
    except ApiError as exc:
        context["error"] = exc.message
    return render(request, "prescriptions/review_queue.html", context)


def review_detail_view(request, prescription_id: str):
    if not _require_pharmacist(request):
        messages.error(request, "Pharmacist access required.")
        return redirect("home")
    context = {"prescription": None, "error": None}
    try:
        context["prescription"] = api_request(request, "GET", f"/api/v1/prescriptions/{prescription_id}")
        # Best-effort: move UPLOADED/PENDING_REVIEW into UNDER_REVIEW as soon
        # as a pharmacist opens it, so two reviewers don't collide.
        if context["prescription"]["status"] == "PENDING_REVIEW":
            try:
                context["prescription"] = api_request(request, "POST", f"/api/v1/prescriptions/{prescription_id}/start-review")
            except ApiError:
                pass
    except ApiError as exc:
        context["error"] = exc.message
    return render(request, "prescriptions/review_detail.html", context)


def download_view(request, prescription_id: str):
    if not _require_login(request):
        return redirect("login")
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(
            f"{settings.API_GATEWAY_URL}/api/v1/prescriptions/{prescription_id}/download",
            headers=_headers(request),
        )
    return HttpResponse(resp.content, content_type=resp.headers.get("content-type", "application/octet-stream"))


def approve_view(request, prescription_id: str):
    if not _require_pharmacist(request):
        return redirect("home")
    if request.method == "POST":
        try:
            api_request(request, "POST", f"/api/v1/prescriptions/{prescription_id}/approve", json={"notes": request.POST.get("notes") or None})
            messages.success(request, "Prescription approved.")
        except ApiError as exc:
            messages.error(request, exc.message)
    return redirect("review_queue")


def reject_view(request, prescription_id: str):
    if not _require_pharmacist(request):
        return redirect("home")
    if request.method == "POST":
        try:
            api_request(request, "POST", f"/api/v1/prescriptions/{prescription_id}/reject", json={"notes": request.POST.get("notes") or None})
            messages.success(request, "Prescription rejected.")
        except ApiError as exc:
            messages.error(request, exc.message)
    return redirect("review_queue")


def clarify_view(request, prescription_id: str):
    if not _require_pharmacist(request):
        return redirect("home")
    if request.method == "POST":
        try:
            api_request(request, "POST", f"/api/v1/prescriptions/{prescription_id}/request-clarification", json={"notes": request.POST.get("notes") or None})
            messages.success(request, "Clarification requested from customer.")
        except ApiError as exc:
            messages.error(request, exc.message)
    return redirect("review_queue")
