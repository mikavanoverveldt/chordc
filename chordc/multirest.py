"""Multi-bar rest (``R8``): one cell holding a thick H-bar and the bar count.

Geometry is in points at chord size 34, scaled by the layout's ``k``; all of it
stays between the top and the foot of the bar lines.
"""


def margin(lay, bar, width: float, first: bool) -> float:
    """Space between each bar line and the H-bar (the same on both sides)."""
    k = lay.k
    need = min(10.0 * k, 0.12 * width)
    if bar.repeat_open:
        need = max(need, 9.0 * k)              # the dots of ``|:``
    if bar.repeat_close:
        need = max(need, 14.0 * k)             # the dots of ``:|``
    if bar.timesig and not lay._ts_outside(bar, first):
        need = max(need, lay._timesig_left(bar)
                   + lay._timesig_width(bar.timesig) + 2.0 * k)
    return min(need, 0.3 * width)


def shapes(x0: float, x1: float, y: float, k: float) -> list:
    """``(x, y, width, height)`` of the beam and its two end strokes."""
    mid, end = y - 5.0 * k, 1.6 * k
    return [(x0, mid - 3.0 * k, x1 - x0, 6.0 * k),
            (x0, mid - 8.0 * k, end, 16.0 * k),
            (x1 - end, mid - 8.0 * k, end, 16.0 * k)]
