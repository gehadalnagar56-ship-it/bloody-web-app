"""Where the organizations are on the map. Owner: the data part.

The rows in ``Banks`` and ``Hospitals`` carry a city and a street address, but
no coordinates, so this module holds one approximate point per city and turns a
city name into a latitude and longitude.

These are city centres, **not** geocoded street addresses. They are good enough
to put a pin in the right city and nothing more. An admin can correct any pin
from the admin console, and a real deployment would replace this table with a
geocoding step at registration time.
"""

CITY_COORDINATES = {
    "cairo": (30.0444, 31.2357),
    "giza": (30.0131, 31.2089),
    "alexandria": (31.2001, 29.9187),
    "mansoura": (31.0409, 31.3785),
    "tanta": (30.7865, 31.0004),
    "banha": (30.4660, 31.1848),
    "zagazig": (30.5877, 31.5020),
    "damietta": (31.4165, 31.8133),
    "damnhour": (31.0341, 30.4682),
    "damanhour": (31.0341, 30.4682),
    "fayoum": (29.3084, 30.8428),
    "beni suef": (29.0661, 31.0994),
    "minia": (28.0871, 30.7618),
    "minya": (28.0871, 30.7618),
    "assiut": (27.1783, 31.1859),
    "asyut": (27.1783, 31.1859),
    "sohag": (26.5591, 31.6957),
    "qena": (26.1551, 32.7160),
    "luxor": (25.6872, 32.6396),
    "aswan": (24.0889, 32.8998),
    "hurghada": (27.2579, 33.8116),
    "sharm el-sheikh": (27.9158, 34.3300),
    "sharm el sheikh": (27.9158, 34.3300),
    "arish": (31.1316, 33.7984),
    "el arish": (31.1316, 33.7984),
    "port said": (31.2653, 32.3019),
    "ismailia": (30.5965, 32.2715),
    "suez": (29.9668, 32.5498),
    "matrouh": (31.3543, 27.2373),
    "marsa matrouh": (31.3543, 27.2373),
    "new valley": (25.4515, 30.5464),
    "kharga": (25.4515, 30.5464),
    "kafr el-sheikh": (31.1107, 30.9388),
    "kafr el sheikh": (31.1107, 30.9388),
    "shbin el-kom": (30.5543, 31.0090),
    "shebin el-kom": (30.5543, 31.0090),
    "shebin el kom": (30.5543, 31.0090),
    "shibin el kom": (30.5543, 31.0090),
}

# Two organizations in the same city would otherwise sit on one pixel. Each row
# gets a small offset that depends on its own id, so the pins spread out and
# stay in the same place on every load.
_SPREAD = 0.009
_SPREAD_STEPS = 9


def normalize_city(city):
    """'  Shebin El-Kom ' and 'shebin el kom' both come back as one key."""
    if city is None:
        return ""
    cleaned = " ".join(str(city).strip().lower().replace("_", " ").split())
    return cleaned.replace("-", "-")


def coordinates_for_city(city, seed=0):
    """(latitude, longitude) for a city, or None when the city is unknown.

    ``seed`` is normally the organization's own id; it only decides the small
    offset that keeps pins in the same city apart.
    """
    point = CITY_COORDINATES.get(normalize_city(city))
    if point is None:
        return None
    try:
        step = int(seed) % _SPREAD_STEPS
    except (TypeError, ValueError):
        step = 0
    offset = (step - _SPREAD_STEPS // 2) * _SPREAD
    return (round(point[0] + offset, 5), round(point[1] + offset, 5))
