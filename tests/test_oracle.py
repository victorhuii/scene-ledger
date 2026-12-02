import unittest

from benchmark.oracle import intersects_rectangle, segment_intersects


class RectangleOracleTests(unittest.TestCase):
    def test_hole_and_boundary_have_independent_expected_results(self):
        geometry = {"type": "Polygon", "coordinates": [
            [(0, 0), (0, 5), (5, 5), (5, 0), (0, 0)],
            [(1, 1), (4, 1), (4, 4), (1, 4), (1, 1)],
        ]}
        cases = {
            (2, 2, 3, 3): False,
            (1, 2, 3, 3): True,
            (5, 2, 6, 3): True,
            (0.1, 0.1, 0.2, 0.2): True,
            (6, 7, 8, 9): False,
            (-1, -1, 6, 6): True,
        }
        for bounds, expected in cases.items():
            with self.subTest(bounds=bounds):
                self.assertEqual(intersects_rectangle(geometry, bounds), expected)

    def test_segments_cross_touch_or_stay_disjoint(self):
        self.assertTrue(segment_intersects((0, 0), (4, 4), (0, 4), (4, 0)))
        self.assertTrue(segment_intersects((0, 0), (4, 0), (4, 0), (5, 0)))
        self.assertFalse(segment_intersects((0, 0), (4, 0), (5, 0), (6, 0)))

    def test_checks_all_multipolygon_parts(self):
        geometry = {"type": "MultiPolygon", "coordinates": [
            [[(0, 0), (0, 1), (1, 1), (1, 0), (0, 0)]],
            [[(5, 5), (5, 6), (6, 6), (6, 5), (5, 5)]],
        ]}
        self.assertTrue(intersects_rectangle(geometry, (5.1, 5.1, 5.2, 5.2)))
        self.assertFalse(intersects_rectangle(geometry, (2, 2, 3, 3)))
