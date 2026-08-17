"""
Small context processor that pre-computes session-derived booleans for
templates. Kept deliberately separate from raw `request.session` lookups in
templates so that conditions like "is this user a pharmacist or admin"
never need to appear as a multi-clause `{% if %}` expression in HTML - a
single short boolean is effectively immune to line-wrapping by editors/
formatters, which is what kept breaking base.html's `{% if %}` tag
(Django's template parser doesn't tolerate a line break inside the
condition of an `{% if %}` tag).
"""


def user_flags(request):
    role = request.session.get("user_role")
    return {
        "is_staff_reviewer": role in ("PHARMACIST", "ADMIN"),
    }
