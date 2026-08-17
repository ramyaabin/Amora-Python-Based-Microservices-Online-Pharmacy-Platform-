from django.contrib import messages
from django.shortcuts import render, redirect

from amora_web.api_client import api_request, ApiError


def register_view(request):
    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")
        confirm = request.POST.get("confirm_password", "")
        if password != confirm:
            messages.error(request, "Passwords do not match.")
            return render(request, "accounts/register.html")
        try:
            api_request(request, "POST", "/api/v1/auth/register", json={"email": email, "password": password})
        except ApiError as exc:
            messages.error(request, exc.message)
            return render(request, "accounts/register.html")

        messages.success(request, "Account created. Please log in.")
        return redirect("login")

    return render(request, "accounts/register.html")


def login_view(request):
    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")
        try:
            tokens = api_request(request, "POST", "/api/v1/auth/login", json={"email": email, "password": password})
        except ApiError as exc:
            messages.error(request, exc.message)
            return render(request, "accounts/login.html")

        request.session["access_token"] = tokens["access_token"]
        request.session["refresh_token"] = tokens["refresh_token"]
        request.session["user_email"] = email
        try:
            me = api_request(request, "GET", "/api/v1/auth/me")
            request.session["user_role"] = me.get("role", "CUSTOMER")
        except ApiError:
            request.session["user_role"] = "CUSTOMER"
        messages.success(request, "Welcome back!")
        return redirect("home")

    return render(request, "accounts/login.html")


def logout_view(request):
    refresh_token = request.session.get("refresh_token")
    if refresh_token:
        try:
            api_request(request, "POST", "/api/v1/auth/logout", json={"refresh_token": refresh_token})
        except ApiError:
            pass
    request.session.flush()
    messages.success(request, "You have been logged out.")
    return redirect("home")
