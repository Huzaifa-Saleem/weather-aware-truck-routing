import logging

from rest_framework import status
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from .serializers import PlanRequestSerializer
from .services import planner, providers

log = logging.getLogger(__name__)


class PlanThrottle(AnonRateThrottle):
    rate = "30/min"


@api_view(["GET"])
def geocode(request):
    q = (request.query_params.get("q") or "").strip()
    if len(q) < 2:
        return Response({"results": []})
    try:
        return Response({"results": providers.geocode(q)})
    except providers.ProviderError as exc:
        log.warning("geocode failed: %s", exc)
        return Response({"detail": "Place search is unavailable right now."}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(["POST"])
@throttle_classes([PlanThrottle])
def plan(request):
    ser = PlanRequestSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    v = ser.validated_data
    trip = planner.TripInput(
        origin=(v["origin"]["lng"], v["origin"]["lat"]),
        destination=(v["destination"]["lng"], v["destination"]["lat"]),
        departure=v["departure"],
        load_lb=v["load_lb"],
        interval_mi=int(v["interval_mi"]),
        origin_label=v["origin"]["label"],
        destination_label=v["destination"]["label"],
    )
    try:
        return Response(planner.plan(trip))
    except planner.PlanError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    except providers.WeatherRateLimited as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_429_TOO_MANY_REQUESTS)
    except providers.ProviderError as exc:
        log.warning("provider error: %s", exc)
        return Response({"detail": f"Upstream service problem: {exc}"}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(["GET"])
def health(request):
    return Response({"ok": True})
