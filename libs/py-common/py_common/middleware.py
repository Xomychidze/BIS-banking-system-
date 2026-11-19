"""Общие middleware для всех сервисов."""


class NoStoreMiddleware:
    """Ответы API (токены, персональные данные, балансы) нельзя кэшировать ни браузеру, ни прокси."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/api/") and "Cache-Control" not in response:
            response["Cache-Control"] = "no-store"
            response["Pragma"] = "no-cache"
        return response
