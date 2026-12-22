import numpy as np
from django.test import SimpleTestCase

from routing import gazetteer
from routing.geo import decode_polyline, densify, encode_polyline, haversine_miles, match_to_route, to_xyz


class GeoTests(SimpleTestCase):
    def test_polyline_roundtrip(self):
        pts = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
        np.testing.assert_allclose(decode_polyline(encode_polyline(pts)), pts, atol=1e-5)

    def test_known_polyline(self):  # example from Google's documentation
        np.testing.assert_allclose(decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@"),
                                   [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)], atol=1e-5)

    def test_haversine_chicago_la(self):
        d = haversine_miles(41.8781, -87.6298, 34.0522, -118.2437)
        self.assertAlmostEqual(float(d), 1745, delta=10)

    def test_match_distance_and_position(self):
        route = densify(np.array([[40.0, -100.0], [40.0, -90.0]]))
        near = to_xyz([40.05], [-95.0])   # ~3.5 mi north of the line, halfway along
        far = to_xyz([41.5], [-95.0])     # ~100 mi away
        idx, along, off = match_to_route(route, np.vstack([near, far]), corridor_miles=10)
        self.assertEqual(list(idx), [0])
        self.assertAlmostEqual(float(off[0]), 3.45, delta=0.3)
        self.assertAlmostEqual(float(along[0]), route.length / 2, delta=1.0)


class GazetteerTests(SimpleTestCase):
    def test_formats(self):
        for text in ("Chicago, IL", "chicago il", "Chicago, Illinois", "Chicago, IL, USA"):
            lat, lon, label = gazetteer.lookup_text(text)
            self.assertAlmostEqual(lat, 41.85, delta=0.3)
            self.assertEqual(label, "Chicago, IL")

    def test_name_variants_and_unknown(self):
        self.assertIsNotNone(gazetteer.lookup("De Forest", "WI"))
        self.assertIsNotNone(gazetteer.lookup("Saint Louis", "MO"))
        self.assertIsNone(gazetteer.lookup_text("1600 Pennsylvania Ave"))
