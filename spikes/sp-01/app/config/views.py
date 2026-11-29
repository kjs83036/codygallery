from datetime import datetime, timezone
from time import perf_counter
from django.db import connection, DatabaseError
from django.http import JsonResponse, HttpResponse

def no_cache(response):
    response["Cache-Control"] = "no-store"
    response["X-Spike"] = "codygallery-sp01"
    response["X-Spike-Server-UTC"] = datetime.now(timezone.utc).isoformat()
    return response

def health(request):
    return no_cache(JsonResponse({"status": "ok"}))

def ready(request):
    start = perf_counter()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            assert cursor.fetchone() == (1,)
        response = JsonResponse({"status": "ready"})
    except DatabaseError:
        response = JsonResponse({"status": "unavailable"}, status=503)
    response["Server-Timing"] = f"db;dur={(perf_counter()-start)*1000:.2f}"
    return no_cache(response)

def probe(request):
    return no_cache(HttpResponse('<main id="probe">Django probe</main>'))
