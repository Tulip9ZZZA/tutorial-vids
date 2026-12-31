"""US-001: layout tables are zero-overlap by construction."""
from tutorial_vids import domain as D


def test_layout_zones_non_overlapping():
    for aspect in ("16:9", "9:16"):
        for no_presenter in (False, True):
            z = D.layout_for(aspect, no_presenter)
            names = ["top_bar", "viewport", "caption"] + (
                [] if no_presenter else ["presenter"])
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    assert D.intersection_area(z[names[i]], z[names[j]]) == 0.0, \
                        (aspect, no_presenter, names[i], names[j])


def test_viewport_widens_without_presenter():
    with_p = D.layout_for("16:9", False)["viewport"]
    no_p = D.layout_for("16:9", True)["viewport"]
    assert no_p[2] > with_p[2]


def test_viewport_169_is_sixteen_nine():
    _, _, w, h = D.ASPECT_LAYOUTS["16:9"]["viewport"]
    assert abs(w / h - 16 / 9) < 0.01


def test_zones_inside_canvas():
    for aspect, (w, h) in D.ASPECT_SIZES.items():
        for name, (x, y, zw, zh) in D.ASPECT_LAYOUTS[aspect].items():
            assert x >= 0 and y >= 0 and x + zw <= w and y + zh <= h, name


def test_contains_and_intersection():
    outer = (0, 0, 100, 100)
    assert D.contains(outer, (10, 10, 20, 20))
    assert not D.contains(outer, (90, 90, 20, 20))
    assert D.contains(outer, (95, 95, 10, 10), slack=6)
    assert D.intersection_area((0, 0, 10, 10), (5, 5, 10, 10)) == 25.0
