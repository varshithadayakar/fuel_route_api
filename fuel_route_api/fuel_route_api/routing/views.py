from urllib.parse import urlencode

from django.shortcuts import render
from django.urls import reverse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .clients import LocationError, RoutingError
from .planner import InfeasibleRoute
from .serializers import RouteQuerySerializer
from .services import NoStationData, plan_trip


def _run(params):
    """Validate, plan, and translate domain errors to HTTP responses."""
    ser = RouteQuerySerializer(data=params)
    if not ser.is_valid():
        return None, Response({"error": "invalid_input", "details": ser.errors}, status=400)
    data = ser.validated_data
    try:
        result = plan_trip(data["start"], data["finish"], data.get("corridor_miles"))
    except LocationError as exc:
        return None, Response({"error": "location_not_found", "message": str(exc)}, status=400)
    except InfeasibleRoute as exc:
        return None, Response({"error": "route_not_drivable_on_one_tank", "message": str(exc)}, status=422)
    except RoutingError as exc:
        return None, Response({"error": "routing_unavailable", "message": str(exc)}, status=502)
    except NoStationData as exc:
        return None, Response({"error": "no_station_data", "message": str(exc)}, status=503)
    return (data, result), None


class RouteView(APIView):
    """GET/POST /api/route/  ->  route, optimal fuel stops, total fuel cost, map link."""

    def get(self, request):
        return self._handle(request, request.query_params)

    def post(self, request):
        return self._handle(request, request.data)

    def _handle(self, request, params):
        out, err = _run(params)
        if err:
            return err
        data, result = out
        query = {"start": data["start"], "finish": data["finish"]}
        if "corridor_miles" in data:
            query["corridor_miles"] = data["corridor_miles"]
        map_url = request.build_absolute_uri(reverse("route-map")) + "?" + urlencode(query)
        return Response({**result, "map_url": map_url}, status=status.HTTP_200_OK)


def route_map(request):
    """Browser-friendly Leaflet map of the same plan (served from cache)."""
    out, err = _run(request.GET)
    if err:
        return render(request, "routing/error.html", {"error": err.data}, status=err.status_code)
    _, result = out
    return render(request, "routing/map.html", {"result": result})
