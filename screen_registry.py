"""Factories for persistent locations and dialogs.

Factories import their implementation only when used, avoiding import cycles
between screens, dialogs, and save handling.
"""

from importlib import import_module
from typing import Callable


def _factory(module: str, name: str) -> Callable:
    def build(ctx):
        return getattr(import_module(module), name)(ctx)
    return build


# The key must match the screen's tag. Only these screens are saved as
# locations; temporary screens are restored by returning to the map beneath.
LOCATION_FACTORIES = {
    "tavern": _factory("tavern", "TavernScreen"),
    "outside": _factory("guluvia", "OutsideScreen"),
    "plaza": _factory("guluvia", "PlazaScreen"),
    "county": _factory("guluvia", "CountyScreen"),
    "mere": _factory("guluvia", "MereScreen"),
    "silver_palace": _factory("guluvia", "PalaceArgenta"),
}

DIALOG_FACTORIES = {
    "theron": _factory("tavern", "build_theron_dialog"),
    "aveline": _factory("tavern", "build_aveline_dialog"),
    "castle": _factory("castle", "build_castle_dialog"),
    "pelor": _factory("pelor", "build_pelor_dialog"),
    "edrick": _factory("edrick", "build_edrick_dialog"),
    "marten": _factory("marten", "build_marten_dialog"),
    "grick": _factory("grick", "build_grick_dialog"),
    "mere_haunted": _factory("MereHaunted", "build_mere_haunted_dialog"),
    "meretemple": _factory("meretemple", "build_meretemple_dialog"),
}
