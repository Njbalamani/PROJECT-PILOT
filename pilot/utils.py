from django.utils.http import url_has_allowed_host_and_scheme


def parse_id(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def safe_next_url(request, value, default: str = "dashboard") -> str:
    if value and url_has_allowed_host_and_scheme(
        value,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return value
    return default
