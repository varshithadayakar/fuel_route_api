from rest_framework import serializers


class RouteQuerySerializer(serializers.Serializer):
    start = serializers.CharField(max_length=200, help_text="e.g. 'Chicago, IL', an address, or 'lat,lon'")
    finish = serializers.CharField(max_length=200)
    corridor_miles = serializers.FloatField(required=False, min_value=1, max_value=100)
