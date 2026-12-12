import os
import gzip
from travel_tools import current_weather, travel_ai
import json
import math
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import BoundedSemaphore, Lock
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit, parse_qs
from urllib.request import Request, urlopen
from heritage import HERITAGE, HERITAGE_BY_NAME, REGIONAL_DETOURS, heritage_name

PUBLIC = Path(__file__).resolve().parent / "public"
OSRM_PROFILES = {"car": "car", "bicycle": "bike", "walking": "foot"}
TRAVEL_MODES = {*OSRM_PROFILES, "motorcycle"}
SCHEDULED_MODES = {"bus", "coach", "train"}
MAX_MANUAL_STOPS = 8
NOMINATIM_LOCK = Lock()
VOICE_WORKERS = BoundedSemaphore(4)
NAGPUR_CENTER = (79.0820556, 21.1498134)
AKOLA_CENTER = (76.9981, 20.70957)
PUNE_CENTER = (73.8545071, 18.5213738)
SAMRUDDHI = ("Samruddhi Expressway", (78.540513, 20.789352))
AMRAVATI_BYPASS = (77.836421, 21.021218)
NAGPUR_CORRIDORS = [
    (AKOLA_CENTER, 20, 50_000, {"ME-2": SAMRUDDHI, "NH53": ("NH 53 via Amravati", AMRAVATI_BYPASS)}),
    (PUNE_CENTER, 30, 100_000, {"ME-2": SAMRUDDHI, "NH53": ("Via Amravati (NH 53 + Samruddhi)", AMRAVATI_BYPASS)}),
]
CORRIDOR_LABELS = {label for _, _, _, routes in NAGPUR_CORRIDORS for label, _ in routes.values()}
VALHALLA_MODES = {"car": "auto", "motorcycle": "motorcycle", "bicycle": "bicycle", "walking": "pedestrian"}
last_nominatim_request = 0.0
# Longitude, latitude, suggested minutes, editorial popularity score.
PLACES = [
    ("Neemrana Fort Palace", 76.3876, 27.9938, 60, 85),
    ("Amber Fort", 75.8513, 26.9855, 90, 98),
    ("Jal Mahal", 75.8462, 26.9534, 25, 89),
    ("Hawa Mahal", 75.8267, 26.9239, 45, 96),
    ("Taj Mahal", 78.0422, 27.1751, 120, 100),
    ("Agra Fort", 78.0211, 27.1795, 75, 93),
    ("Fatehpur Sikri", 77.6610, 27.0941, 75, 92),
    ("Chand Baori", 76.6060, 27.0073, 40, 91),
    ("Vrindavan Prem Mandir", 77.6730, 27.5725, 45, 87),
    ("Bhangarh Fort", 76.2879, 27.0963, 60, 82),
    ("Karla Caves", 73.4699, 18.7837, 60, 91),
    ("Lohagad Fort", 73.4765, 18.7107, 100, 90),
    ("Bhushi Dam", 73.3953, 18.7147, 35, 81),
    ("Sinhagad Fort", 73.7550, 18.3663, 90, 87),
    ("Srirangapatna", 76.6947, 12.4216, 55, 84),
    ("Ranganathittu Bird Sanctuary", 76.6560, 12.4240, 65, 89),
    ("Mysore Palace", 76.6552, 12.3052, 90, 98),
    ("Channapatna Toy Town", 77.2063, 12.6518, 40, 80),
    ("Rock Garden of Chandigarh", 76.8070, 30.7524, 60, 88),
    ("Pinjore Gardens", 76.9164, 30.7979, 45, 84),
    ("Dagshai Jail Museum", 77.0526, 30.8842, 40, 77),
    ("Sukhna Lake", 76.8174, 30.7421, 40, 85),
    ("Mehrangarh Fort", 73.0188, 26.2978, 90, 97),
    ("Kumbhalgarh Fort", 73.5833, 25.1489, 90, 94),
    ("Ranakpur Jain Temple", 73.4724, 25.1169, 60, 92),
    ("City Palace Udaipur", 73.6835, 24.5764, 90, 96),
    ("Pushkar Lake", 74.5546, 26.4895, 45, 87),
    ("Chittorgarh Fort", 74.6450, 24.8872, 90, 96),
    ("Elephanta Caves", 72.9315, 18.9633, 90, 95),
    ("Mahabalipuram Shore Temple", 80.1993, 12.6165, 60, 93),
    ("Auroville Matrimandir Viewpoint", 79.8107, 12.0074, 60, 86),
    ("DakshinaChitra Museum", 80.2418, 12.8259, 70, 88),
]

# Short visits that can fit into the drive between larger landmarks.
LOCAL_PLACES = [
    ("Garh Ganesh Temple", 75.828145, 26.945012, 20, 78, "Temple"),
    ("Sisodiya Rani Bagh", 75.8586, 26.8993, 25, 77, "Garden"),
    ("Aram Bagh, Agra", 78.03775, 27.20565194, 20, 77, "Heritage garden"),
    ("Mehtab Bagh", 78.04194444, 27.17972222, 25, 82, "Heritage garden"),
    ("Bhaja Caves", 73.48194444, 18.72777778, 25, 79, "Heritage site"),
    ("Pataleshwar Caves", 73.84977778, 18.527, 20, 78, "Cave temple"),
    ("Gumbaz, Srirangapatna", 76.7139, 12.41, 20, 77, "Heritage site"),
    ("Muktidham", 73.836, 19.951, 20, 78, "Temple"),
    ("Khole Ke Hanuman Ji Temple", 75.8548, 26.9401, 30, 77, "Temple"),
    ("Birla Mandir, Jaipur", 75.8155, 26.8921, 30, 80, "Temple"),
    ("Chini Ka Rauza", 78.03416667, 27.20083333, 25, 77, "Heritage site"),
    ("Bedse Caves", 73.53263889, 18.74770833, 45, 80, "Heritage site"),
    ("Ekvira Temple", 73.47055556, 18.78333333, 30, 79, "Temple"),
    ("Pavana Lake", 73.48611111, 18.675, 35, 77, "Scenic stop"),
    ("Kanva Reservoir", 77.19818056, 12.72926667, 25, 76, "Scenic stop"),
    ("Ranganathaswamy Temple, Srirangapatna", 76.6797229, 12.4247524, 35, 81, "Temple"),
]
CITY_PLACES = [
    ("Akola Fort & nearby Raj Rajeshwar Mandir", 76.990019, 20.706225, 35, 95, "Fort & Shiva temple",
     "Explore Akola’s historic fort and visit the nearby Raj Rajeshwar Mandir. The pin marks the fort."),
    ("Balapur Fort", 76.7737, 20.670309, 35, 85, "Mughal fort",
     "A Mughal-era fort in Balapur, a short drive west of Akola."),
    ("Tekdi Ganesh Mandir", 79.0870216, 21.1482027, 20, 90, "Temple",
     "A Ganesh temple near Nagpur railway station."),
    ("Shree Durga Mata Mandir", 79.088179, 21.1453061, 15, 72, "Local temple",
     "A small Hindu temple in central Nagpur."),
    ("Shri Siddha Ram Hanuman Temple", 79.0875927, 21.1457468, 15, 73, "Local temple",
     "A local Hanuman temple in central Nagpur."),
    ("Sitabuldi Fort", 79.0845224, 21.1489387, 30, 88, "Historic fort",
     "A historic hill fort at Sitabuldi. Check access before visiting."),
    ("Futala Lake", 79.042, 21.154, 30, 84, "Scenic stop",
     "A lakeside spot in western Nagpur."),
]

@lru_cache(maxsize=512)
def get_json(url, timeout=9, attempts=2):
    request = Request(url, headers={"User-Agent": "RaahRoadTripPlanner/1.0 (educational prototype)"})
    for attempt in range(attempts):
        try:
            with urlopen(request, timeout=timeout) as response:
                try:
                    return json.load(response)
                except (json.JSONDecodeError, UnicodeDecodeError) as error:
                    raise OSError("The provider returned an unreadable response.") from error
        except OSError:
            if attempt + 1 == attempts:
                raise

@lru_cache(maxsize=512)
def nominatim_geocode(query):
    global last_nominatim_request
    params = urlencode({"q": query, "format": "jsonv2", "limit": 1, "accept-language": "en"})
    with NOMINATIM_LOCK:
        time.sleep(max(0, 1.1 - (time.monotonic() - last_nominatim_request)))
        last_nominatim_request = time.monotonic()
        matches = get_json("https://nominatim.openstreetmap.org/search?" + params, timeout=6, attempts=1)
    if not matches:
        raise OSError("The fallback provider could not verify the location.")
    match = matches[0]
    return match.get("name") or query, (float(match["lon"]), float(match["lat"]))


def geocode(query):
    point = re.fullmatch(r"(-?\d{1,2}(?:\.\d+)?),\s*(-?\d{1,3}(?:\.\d+)?)",query.strip())
    if point:
        lat,lon=map(float, point.groups())
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Check latitude and longitude.")
        return "Map location", (lon, lat)
    centers={"nagpur": ("Nagpur",NAGPUR_CENTER), "pune":("Pune",PUNE_CENTER)}
    if query.strip().casefold() in centers:
        return centers[query.strip().casefold()]
    heritage = heritage_name(query)
    if heritage:
        return heritage[0], (heritage[1], heritage[2])
    if query.strip().casefold() in {"akola", "akola, maharashtra", "akola city"}:
        return "Akola", AKOLA_CENTER
    try:
        data = get_json("https://photon.komoot.io/api/?" + urlencode({"q": query, "limit": 1, "lang": "en"}),
                        timeout=5, attempts=1)
    except OSError:
        try:
            return nominatim_geocode(query)
        except OSError:
            params = urlencode({"name": query, "count": 1, "language": "en"})
            matches = get_json("https://geocoding-api.open-meteo.com/v1/search?" + params,
                               timeout=6, attempts=1).get("results", [])
            if not matches:
                raise
            match = matches[0]
            if match["name"].casefold() != query.casefold() or not match.get("feature_code", "").startswith("PPL"):
                raise
            return match["name"], (match["longitude"], match["latitude"])
    if not data["features"]:
        raise ValueError(f'“{query}” could not be found. Try adding the state or country.')
    feature = data["features"][0]
    props = feature["properties"]
    name = props.get("name") or query
    return name, tuple(feature["geometry"]["coordinates"])

def road(points, mode, geometry=False):
    return road_choices(points, mode, geometry)[0]


def road_choices(points, mode, geometry=False, alternatives=0, alternate_engine=False):
    use_valhalla = mode == "motorcycle" or alternate_engine
    if use_valhalla:
        costing = VALHALLA_MODES[mode]
        request = {
            "locations": [{"lat": y, "lon": x, "radius": 1500} for x, y in points],
            "costing": costing, "format": "osrm", "shape_format": "geojson",
        }
        if alternatives:
            request["alternates"] = alternatives
        if alternate_engine and mode in {"car", "motorcycle"}:
            request["costing_options"] = {costing: {"use_highways": .3, "use_tolls": .25}}
        url = "https://valhalla1.openstreetmap.de/route?json=" + quote(json.dumps(request, separators=(",", ":")))
    else:
        coords = ";".join(f"{x:.6f},{y:.6f}" for x, y in points)
        profile = OSRM_PROFILES[mode]
        options = {
            "overview": "full" if geometry else "false", "geometries": "geojson",
            "radiuses": ";".join("1500" for _ in points),
        }
        if geometry:
            options["steps"] = "true"
        if alternatives:
            options["alternatives"] = alternatives
        url = f"https://routing.openstreetmap.de/routed-{profile}/route/v1/driving/" + coords + "?" + urlencode(options)
    try:
        try:
            data = get_json(url)
        except OSError as error:
            if use_valhalla or not geometry or (isinstance(error, HTTPError) and error.code < 500):
                raise
            # Route comparison can still work when the provider cannot return steps.
            del options["steps"]
            data = get_json(url.split("?")[0] + "?" + urlencode(options))
    except HTTPError as error:
        if error.code == 400:
            try:
                details = json.load(error)
            except (ValueError, OSError):
                raise OSError("The routing provider returned an unreadable response.") from error
            if details.get("code") in {"NoRoute", "NoSegment"} or details.get("error_code") in {170, 171, 442}:
                raise ValueError("No route could be found for this travel mode.") from error
        raise
    if not data.get("routes"):
        raise ValueError("No route could be found for this travel mode.")
    return data["routes"]

def distance(a, b):
    x, y = (math.radians(b[i] - a[i]) for i in range(2))
    h = math.sin(y / 2)**2 + math.cos(math.radians(a[1])) * math.cos(math.radians(b[1])) * math.sin(x / 2)**2
    return 12742 * math.asin(math.sqrt(min(1, h)))

def nearby_wiki(point, timeout=9, attempts=2):
    query = urlencode({
        "action": "query", "generator": "geosearch", "ggscoord": f"{point[1]}|{point[0]}",
        "ggsradius": 10000, "ggslimit": 35, "prop": "coordinates|categories",
        "cllimit": 30, "clshow": "!hidden", "format": "json",
    })
    try:
        pages = get_json("https://en.wikipedia.org/w/api.php?" + query, timeout, attempts).get("query", {}).get("pages", {})
    except (OSError, ValueError):
        return []
    places = []
    for page in pages.values():
        categories = " ".join(item["title"].lower() for item in page.get("categories", []))
        tourism = ("tourist attractions", "world heritage sites", "national parks", "museums in", "monuments of national importance", "forts in", "historic sites")
        title = page["title"].casefold()
        if "fort" in title.split() or "forts in" in categories:
            local_type = "Fort"
        elif "temples in" in categories or any(word in title.split() for word in ("temple", "mandir", "devasthanam", "jyotirlinga")):
            local_type = "Temple"
        elif any(word in categories for word in ("stepwells", "caves of", "historic sites")) or "stepwell" in title:
            local_type = "Heritage site"
        elif any(word in categories for word in ("waterfalls", "botanical gardens", "viewpoints", "gardens in", "city parks")) or any(word in title.split() for word in ("waterfall", "garden", "viewpoint")):
            local_type = "Scenic stop"
        else:
            local_type = None
        if not page.get("coordinates") or not (local_type or any(word in categories for word in tourism)):
            continue
        point = page["coordinates"][0]
        score = 94 if "world heritage sites" in categories else 76 if "monuments of national importance" in categories else 65
        places.append((page["title"], point["lon"], point["lat"], 20 if local_type else 50, score, local_type))
    return places

def trip_minutes(route):
    return sum(round(leg["duration"] / 60) for leg in route["legs"])


def plan(pickup, destination, explore, time_budget=None, travel_mode="car"):
    with ThreadPoolExecutor(max_workers=8) as pool:
        start_job = pool.submit(geocode, pickup)
        end_job = pool.submit(geocode, destination)
        start, a = start_job.result()
        end, b = end_job.result()
        if distance(a, b) < 0.3:
            raise ValueError("Choose two different locations.")
        direct = road([a, b], travel_mode, geometry=True)
        line = direct["geometry"]["coordinates"]
        samples = line[::max(1, len(line) // 700)] + [line[-1]]
        places = [entry[:6] for entry in HERITAGE] + [(*place, None) for place in PLACES] + LOCAL_PLACES
        def candidates(data):
            found = []
            names = set()
            for name, x, y, visit, score, local_type in data:
                if name.casefold() in names:
                    continue
                names.add(name.casefold())
                point = (x, y)
                if distance(a, point) < .8 or distance(b, point) < .8:
                    continue
                gap, order = min((distance(point, coord), i) for i, coord in enumerate(samples))
                if gap <= (19 if explore else 10):
                    found.append((score - gap * 2, order, name, point, visit, score, local_type))
            return sorted(found, reverse=True)
        ranked = candidates(places)
        if len(ranked) < (4 if explore else 3) or not any(place[-1] for place in ranked):
            probes = [samples[round((len(samples) - 1) * fraction)] for fraction in (.16, .32, .50, .68, .84, .97)]
            for entries in pool.map(nearby_wiki, probes):
                places.extend(entries)
            ranked = candidates(places)

        def check(place):
            priority, order, name, point, visit, prominence, local_type = place
            try:
                extra = road([a, point, b], travel_mode)["duration"] - direct["duration"]
            except (OSError, ValueError):
                return None
            extra = max(0, round(extra / 60))
            budget = 65 if explore else 28
            if extra > budget:
                return None
            score = priority - extra * (.32 if explore else .75) - visit * (.04 if explore else .14)
            return score, order, name, point, visit, extra, prominence, local_type

        short = [place for place in ranked if place[-1] and place[4] <= 25]
        shortlist = short[:2]
        shortlist += [place for place in ranked if place[-1] and place not in shortlist][:3 - len(shortlist)]
        shortlist += [place for place in ranked if place not in shortlist][:8 - len(shortlist)]
        verified = sorted(filter(None, pool.map(check, shortlist)), reverse=True)
    chosen = []
    route = direct
    short = [place for place in verified if place[-1] and place[4] <= 25]
    # Give quick local visits a chance to fit before filling the itinerary.
    featured = (short or [place for place in verified if place[-1]])[:(2 if explore and short else 1)]
    selection_order = [*featured, *[place for place in verified if place not in featured]]
    for candidate in selection_order:
        if any(distance(candidate[3], other[3]) < 1.4 for other in chosen):
            continue
        proposed = sorted([*chosen, candidate], key=lambda item: item[1])
        if time_budget is not None:
            try:
                proposed_route = road([a, *[item[3] for item in proposed], b], travel_mode, geometry=True)
            except (OSError, ValueError):
                continue
            if trip_minutes(proposed_route) + sum(item[4] for item in proposed) > time_budget:
                continue
            route = proposed_route
        chosen = proposed
        if len(chosen) == (4 if explore else 3):
            break
    if chosen and time_budget is None:
        try:
            route = road([a, *[item[3] for item in chosen], b], travel_mode, geometry=True)
        except (OSError, ValueError):
            chosen = []
    stops = [{"name": start, "point": a, "visit": 0}]
    stops.extend(
        {"name": item[2], "point": item[3], "visit": item[4], "extra": item[5],
         "reason": item[7] or ("Prominent landmark" if item[6] >= 85 else "Nearby attraction")}
        for item in chosen
    )
    stops.append({"name": end, "point": b, "visit": 0})
    return format_route(stops, route, direct, travel_mode)


def format_route(stops, route, direct, travel_mode):
    for index, leg in enumerate(route["legs"], 1):
        stops[index].update(km=round(leg["distance"] / 1000, 1), minutes=round(leg["duration"] / 60))
    return {"stops": stops, "km": round(route["distance"] / 1000, 1), "travelMode": travel_mode,
            "geometry": route["geometry"],
            "directions": route_directions(route["legs"]),
            "corridor": corridor_name(stops[0]["point"], stops[-1]["point"], route, travel_mode),
            "drive": sum(stop.get("minutes", 0) for stop in stops),
            "directKm": round(direct["distance"] / 1000, 1),
            "directDrive": trip_minutes(direct)}


def nagpur_corridors(a, b, mode):
    if mode != "car":
        return None
    if distance(b, NAGPUR_CENTER) <= 25:
        a, b = b, a
    if distance(a, NAGPUR_CENTER) <= 25:
        for destination, radius, threshold, routes in NAGPUR_CORRIDORS:
            if distance(b, destination) <= radius:
                return threshold, routes
    return None


def dominant_corridor(route, nh53_threshold):
    lengths = {"ME-2": 0, "NH53": 0}
    for leg in route["legs"]:
        for step in leg.get("steps", []):
            for ref in (step.get("ref") or "").replace(" ", "").split(";"):
                if ref in lengths:
                    lengths[ref] += step["distance"]
    if lengths["NH53"] >= nh53_threshold:
        return "NH53"
    return "ME-2" if lengths["ME-2"] >= 50_000 else None


def corridor_name(a, b, route, mode):
    corridors = nagpur_corridors(a,b,mode)
    if corridors:
        threshold, routes = corridors
        ref = dominant_corridor(route,threshold)
        if ref:
            return routes[ref][0]
    return None


def route_directions(legs):
    if not all(leg.get("steps") for leg in legs):
        return []
    directions = []
    traveled = 0
    for leg_index, leg in enumerate(legs):
        for step in leg.get("steps", []):
            maneuver = step["maneuver"]
            kind = maneuver["type"]
            turn = maneuver.get("modifier", "")
            street = step.get("name") or step.get("ref")
            onto = f" onto {street}" if street else ""
            if kind == "arrive":
                text = "Arrive at your stop"
            elif kind == "depart":
                text = maneuver.get("instruction") or (f"Start on {street}" if street else "Start along the route")
            elif maneuver.get("instruction"):
                text = maneuver["instruction"]
            elif kind in {"roundabout", "rotary", "roundabout turn"}:
                exit_number = maneuver.get("exit")
                text = f"At the roundabout, take exit {exit_number}{onto}" if exit_number else "Enter the roundabout" + onto
            elif kind.startswith("exit "):
                text = "Exit the roundabout" + onto
            elif kind == "fork":
                text = "Keep " + (turn or "straight") + onto
            elif kind in {"on ramp", "off ramp"}:
                text = "Take the ramp" + (f" on the {turn}" if turn in {"left", "right"} else "") + onto
            elif kind == "merge":
                text = "Merge" + onto
            elif turn == "uturn":
                text = "Make a U-turn" + onto
            elif turn and turn != "straight" and kind != "new name":
                text = "Turn " + turn + onto
            else:
                text = None
            if text:
                directions.append({"text": text, "meters": round(traveled), "kind": kind, "leg": leg_index})
            traveled += step["distance"]
    return directions


def custom_plan(pickup, destination, stops, travel_mode):
    places_by_name = {item[0].casefold(): (item[0], (item[1], item[2]))
                      for item in [*PLACES, *LOCAL_PLACES, *HERITAGE]}

    def resolve(name):
        return places_by_name.get(name.casefold()) or geocode(name)

    def resolve_stop(name):
        if name.startswith("pin:"):
            coordinates, _, label = name[4:].partition("|")
            try:
                lat, lon = map(float, coordinates.split(","))
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError
            except ValueError:
                raise ValueError("Choose a valid point on the map.") from None
            return label.strip() or "Map pin", (lon, lat)
        return resolve(name)

    with ThreadPoolExecutor(max_workers=8) as pool:
        start = pool.submit(resolve, pickup)
        end = pool.submit(resolve, destination)
        via = list(pool.map(resolve_stop, [name for name, _ in stops]))
        locations = [start.result(), *via, end.result()]
    points = [point for _, point in locations]
    if any(distance(a, b) < .05 for a, b in zip(points, points[1:])):
        raise ValueError("Two consecutive stops are at the same location. Remove one and try again.")
    visits = [0, *[minutes for _, minutes in stops], 0]
    itinerary = [{"name": name, "point": point, "visit": visit}
                 for (name, point), visit in zip(locations, visits)]
    for stop, (original, _) in zip(itinerary[1:-1], stops):
        if original.startswith("pin:"):
            stop["input"] = original
            if not stop["visit"] and ("|" not in original or stop["name"] in CORRIDOR_LABELS):
                stop["routingOnly"] = True
    if travel_mode in SCHEDULED_MODES:
        return {"stops": itinerary, "travelMode": travel_mode, "scheduled": True}
    direct = road([points[0], points[-1]], travel_mode, geometry=not stops)
    route = road(points, travel_mode, geometry=True) if stops else direct
    return {**format_route(itinerary, route, direct, travel_mode), "custom": bool(stops)}


def distinct_path(original, candidate):
    if candidate["distance"] > original["distance"] * 1.65 or candidate["duration"] > original["duration"] * 1.9:
        return False
    baseline = original["geometry"]["coordinates"]
    alternative = candidate["geometry"]["coordinates"]
    if len(baseline) < 2 or len(alternative) < 3:
        return False
    x_scale = 111_195 * math.cos(math.radians(baseline[0][1]))
    y_scale = 111_195
    segments = []
    for (lon, lat), (next_lon, next_lat) in zip(baseline, baseline[1:]):
        x, y = lon * x_scale, lat * y_scale
        dx, dy = (next_lon - lon) * x_scale, (next_lat - lat) * y_scale
        length_sq = dx * dx + dy * dy
        if length_sq:
            segments.append((x,y,dx,dy,length_sq))
    if not segments:
        return False
    tolerance_sq = min(180,max(35,original["distance"] * .012)) ** 2

    def near_primary(lon, lat):
        x, y = lon * x_scale, lat * y_scale
        for sx, sy, dx, dy, length_sq in segments:
            fraction = max(0,min(1,((x - sx) * dx + (y - sy) * dy) / length_sq))
            if (x - sx - fraction * dx) ** 2 + (y - sy - fraction * dy) ** 2 <= tolerance_sq:
                return True
        return False

    samples = alternative[1:-1:max(1,(len(alternative) - 2) // 48)]
    if len(samples) < 2:
        return any(not near_primary(*point) for point in samples)
    different = 0
    for point in samples:
        if not near_primary(*point):
            different += 1
            if different >= 2:
                return True
    return False


def path_options(raw_points, mode, include_direct_corridor=False):
    if mode not in TRAVEL_MODES:
        raise ValueError("Choose a road travel mode to compare paths.")
    data = json.loads(raw_points)
    if not isinstance(data, list) or not 2 <= len(data) <= MAX_MANUAL_STOPS + 2:
        raise ValueError("Choose two or more locations to compare paths.")
    for point in data:
        if (not isinstance(point, list) or len(point) != 2 or
                any(type(value) not in (float, int) for value in point) or
                not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90):
            raise ValueError("Each stop must have valid map coordinates.")
    corridors = nagpur_corridors(data[0], data[-1], mode)
    if (len(data) == 2 or include_direct_corridor) and corridors:
        a, b = data[0], data[-1]
        threshold, routes = corridors
        direct = road([a, b], mode, geometry=True)
        current = dominant_corridor(direct,threshold)
        if current:
            other = next(ref for ref in routes if ref != current)
            label, via = routes[other]
            try:
                alternate = road([a, via, b], mode, geometry=True)
            except (OSError, ValueError):
                alternate = None
            if alternate and dominant_corridor(alternate,threshold) == other:
                legs = [{"km": round(leg["distance"] / 1000, 1), "minutes": round(leg["duration"] / 60)}
                        for leg in alternate["legs"]]
                return [{"label": label, "directCorridor": True, "via": via, "km": round(alternate["distance"] / 1000, 1),
                         "legs": legs, "geometry": alternate["geometry"], "directions": route_directions(alternate["legs"])}]
    pairs = list(zip(data, data[1:]))
    longest = sorted(range(len(pairs)), key=lambda index: distance(*pairs[index]), reverse=True)[:2]
    baseline = {}
    for index in longest:
        try:
            choices = road_choices(pairs[index], mode, geometry=True, alternatives=2)
        except (OSError, ValueError):
            try:
                choices = [road(pairs[index], mode, geometry=True)]
            except (OSError, ValueError):
                continue
        baseline[index] = choices[0]
        alternate = next((candidate for candidate in choices[1:] if distinct_path(choices[0],candidate)),None)
        if alternate:
            return build_path_option(pairs,mode,index,alternate)
    for index, original in baseline.items():
        try:
            choices = road_choices(pairs[index], mode, geometry=True, alternatives=1, alternate_engine=True)
        except (OSError, ValueError):
            continue
        alternate = next((candidate for candidate in choices if distinct_path(original,candidate)),None)
        if alternate:
            return build_path_option(pairs,mode,index,alternate)
    if baseline:
        return []
    raise OSError("Route options temporarily unavailable.")


def build_path_option(pairs, mode, changed, alternate):
    with ThreadPoolExecutor(max_workers=8) as pool:
        legs = list(pool.map(lambda pair: road(pair,mode,geometry=True),
                             [pair for index,pair in enumerate(pairs) if index != changed]))
    legs.insert(changed,alternate)
    return [{
        "km": round(sum(leg["distance"] for leg in legs) / 1000, 1),
        "legs": [{"km": round(leg["distance"] / 1000, 1), "minutes": round(leg["duration"] / 60)} for leg in legs],
        "geometry": {"type": "MultiLineString", "coordinates": [leg["geometry"]["coordinates"] for leg in legs]},
        "directions": route_directions([leg["legs"][0] for leg in legs]),
        "changedLeg": changed,
    }]


def parse_manual_stops(values):
    if not values:
        return []
    try:
        stops = json.loads(values[0])
    except ValueError as error:
        raise ValueError("Enter valid stops.") from error
    if not isinstance(stops, list) or len(stops) > MAX_MANUAL_STOPS:
        raise ValueError(f"Add up to {MAX_MANUAL_STOPS} stops.")
    for stop in stops:
        if (not isinstance(stop, list) or len(stop) != 2 or
                not isinstance(stop[0], str) or not 1 <= len(stop[0].strip()) <= 140 or
                type(stop[1]) is not int or not 0 <= stop[1] <= 720):
            raise ValueError("Each stop needs a place name and a visit time from 0 to 720 minutes.")
    return [(name.strip(), minutes) for name, minutes in stops]


def local_osm_map(point):
    lon, lat = point
    bounds = ",".join(f"{value:.5f}" for value in (lon - .008, lat - .008, lon + .008, lat + .008))
    try:
        return get_json("https://api.openstreetmap.org/api/0.6/map.json?bbox=" + bounds,
                        timeout=7, attempts=1)["elements"]
    except (OSError, KeyError):
        return None


def osm_node_coordinates(elements):
    return {item["id"]: (item["lon"], item["lat"]) for item in elements
            if item["type"] == "node" and "lon" in item}


def osm_feature_point(item, nodes):
    center = item.get("center", item)
    if "lon" in center and "lat" in center:
        return center["lon"], center["lat"]
    coordinates = [nodes[node] for node in item.get("nodes", []) if node in nodes]
    if coordinates:
        return tuple(sum(coord[axis] for coord in coordinates) / len(coordinates) for axis in (0, 1))


def mapped_city_sights(point):
    elements = local_osm_map(point) or []
    nodes = osm_node_coordinates(elements)
    for item in elements:
        tags = item.get("tags", {})
        name = (tags.get("name:en") or tags.get("name") or "").strip()
        if not name:
            continue
        if tags.get("amenity") == "place_of_worship" and tags.get("religion") in {"hindu", "buddhist", "jain"}:
            category, visit = ("Historic temple" if tags.get("historic") else "Local temple"), 20
        elif tags.get("historic") in {"castle", "fort"}:
            category, visit = "Fort", 35
        elif tags.get("tourism") in {"museum", "attraction", "viewpoint"} or tags.get("leisure") == "garden":
            category, visit = "Local attraction", 25
        else:
            continue
        coordinates = osm_feature_point(item,nodes)
        if coordinates:
            yield name, *coordinates, visit, 68, category, None


def city_sights(raw_point):
    point = json.loads(raw_point)
    if (not isinstance(point, list) or len(point) != 2 or
            any(type(value) not in (int, float) for value in point) or
            not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90):
        raise ValueError("Choose a valid destination.")
    choices = [*[entry[:7] for entry in HERITAGE], *CITY_PLACES, *[(*entry, None) for entry in LOCAL_PLACES],
               *[(*entry, "Landmark", None) for entry in PLACES]]
    close_count = sum(distance(point, (lon, lat)) < 12 for _, lon, lat, *_ in choices)
    if close_count < 4:
        with ThreadPoolExecutor(max_workers=2) as pool:
            wiki = pool.submit(nearby_wiki,point,5,1)
            mapped = pool.submit(lambda: list(mapped_city_sights(point)))
            choices.extend((*entry[:5], entry[5] or "Landmark", None) for entry in wiki.result())
            choices.extend(mapped.result())
    sites = []
    seen = set()
    for name, lon, lat, visit, score, category, description in choices:
        gap = distance(point,(lon,lat))
        radius = REGIONAL_DETOURS.get(name.casefold(),(28,16))[0]
        if gap > radius or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        place = {
            "name": name, "point": [lon,lat], "visit": visit, "type": category,
            "description": description, "km": round(gap,1),
        }
        if name.casefold() in HERITAGE_BY_NAME:
            entry = HERITAGE_BY_NAME[name.casefold()]
            seen.add(entry[7].casefold())
            place = {**heritage_result(entry),"km":round(gap,1)}
        place["detour"] = gap > 28
        sites.append((score - gap * .8,place))
    sites.sort(key=lambda option: option[0], reverse=True)
    return [place for _, place in sites if not place["detour"]][:16] + [
        place for _, place in sites if place["detour"]]


def heritage_result(entry):
    name, lon, lat, visit, _, category, description, title = entry
    return {"name": name, "point": [lon,lat], "visit": visit, "type": category,
            "description": description, "url": "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_")) if title else None}


def search_heritage(query):
    exact = heritage_name(query)
    if exact:
        return [heritage_result(exact)]
    words = query.casefold().split()
    choices = [*HERITAGE, *[(*entry, None) for entry in CITY_PLACES],
               *[(*entry, None, None) for entry in LOCAL_PLACES],
               *[(*entry, "Landmark", None, None) for entry in PLACES]]
    return [heritage_result(entry) for entry in choices
            if all(word in (entry[0] + " " + (entry[7] or "")).casefold() for word in words)][:20]


def intelligence_points(raw, minimum, maximum):
    points = json.loads(raw)
    if not isinstance(points, list) or not minimum <= len(points) <= maximum:
        raise ValueError("Choose a valid map location.")
    for point in points:
        if (not isinstance(point, list) or len(point) != 2 or
                any(type(value) not in (int, float) for value in point) or
                not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90):
            raise ValueError("Choose a valid map location.")
    return points


def recommend_stops(samples, existing, interest, limit):
    keywords = {
        "nature": r"lake|garden|dam|scenic|sanctuary|reservoir|waterfall|nature",
        "heritage": r"fort|palace|museum|heritage|caves|historic|mahal|baori",
        "spiritual": r"temple|mandir|jyotirlinga|pilgrimage|shrine|masjid",
    }
    if interest not in {*keywords, "all"} or limit not in (30, 60, 120):
        raise ValueError("Choose a travel interest and visit length.")
    catalogue = [*HERITAGE, *[(*entry, None) for entry in CITY_PLACES],
                 *[(*entry, None, None) for entry in LOCAL_PLACES],
                 *[(*entry, "Landmark", None, None) for entry in PLACES]]
    seen, rated = set(), []
    for entry in catalogue:
        place = heritage_result(entry)
        name, point = place["name"], place["point"]
        if name in seen or place["visit"] > limit:
            continue
        seen.add(name)
        if interest != "all" and not re.search(keywords[interest], f'{name} {place["type"]}', re.I):
            continue
        if any(distance(point, other) < .35 for other in existing):
            continue
        gap = min(distance(point, sample) for sample in samples)
        if gap <= 18:
            rated.append((entry[4] - gap * 3, {**place, "km": round(gap, 1)}))
    rated.sort(key=lambda pair: pair[0], reverse=True)
    return [place for _, place in rated[:6]]


def optimize_stops(points, mode):
    if mode not in TRAVEL_MODES:
        raise ValueError("Choose a road mode.")
    end = len(points) - 1
    current = tuple(range(len(points)))
    remaining = list(range(1, end))
    greedy = [0]
    while remaining:
        next_stop = min(remaining, key=lambda index: distance(points[greedy[-1]], points[index]))
        remaining.remove(next_stop)
        greedy.append(next_stop)
    greedy.append(end)
    reverse = (0, *reversed(current[1:-1]), end)
    candidates = list(dict.fromkeys((current, tuple(greedy), reverse)))

    def measure(order):
        try:
            return trip_minutes(road([points[index] for index in order], mode))
        except (OSError, ValueError, KeyError):
            if order == current:
                raise
            return math.inf

    with ThreadPoolExecutor(max_workers=len(candidates)) as pool:
        times = list(pool.map(measure, candidates))
    best = min(range(len(times)), key=times.__getitem__)
    return {"order": candidates[best][1:-1], "savedMinutes": times[0] - times[best]}


def route_heritage(raw_points):
    points = json.loads(raw_points)
    if not isinstance(points, list) or not 2 <= len(points) <= 100:
        raise ValueError("Choose a mapped route to see temples and forts.")
    for point in points:
        if (not isinstance(point, list) or len(point) != 2 or
                any(type(value) not in (int, float) for value in point) or
                not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90):
            raise ValueError("Choose a route with valid map coordinates.")
    choices = [*HERITAGE]
    for name, lon, lat, visit, prominence in PLACES:
        if "fort" in name.casefold():
            choices.append((name,lon,lat,visit,prominence,"Fort",None,None))
    for name, lon, lat, visit, prominence, category in LOCAL_PLACES:
        if "temple" in category.casefold() or "fort" in name.casefold():
            choices.append((name,lon,lat,visit,prominence,category,None,None))
    for name, lon, lat, visit, prominence, category, description in CITY_PLACES:
        if "temple" in category.casefold() or "fort" in category.casefold():
            title = "Akola Fort" if name.startswith("Akola Fort &") else name if "fort" in category.casefold() else None
            choices.append((name,lon,lat,visit,prominence,category,description,title))
    probes = [points[round((len(points) - 1) * fraction)] for fraction in (.18,.5,.82)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        wikipedia = list(pool.map(lambda point: nearby_wiki(point,5,1),probes))
    for entries in wikipedia:
        choices.extend((*entry,None,entry[0]) for entry in entries if entry[5] in {"Temple","Fort"})
    nearby = []
    seen = set()
    for entry in choices:
        name, lon, lat, *_ = entry
        gap, order = min((distance((lon,lat),point),index) for index,point in enumerate(points))
        radius = REGIONAL_DETOURS.get(name.casefold(),(28,16))[1]
        if gap > radius or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        if entry[7]:
            seen.add(entry[7].casefold())
        nearby.append((order,gap,{**heritage_result(entry),"km":round(gap,1),"detour":gap > 16}))
    nearby.sort(key=lambda row: (row[0],row[1]))
    return [place for _, _, place in nearby if not place["detour"]][:24] + [
        place for _, _, place in nearby if place["detour"]]


def route_amenities(raw_points):
    points = json.loads(raw_points)
    if not isinstance(points, list) or not 1 <= len(points) <= 8:
        raise ValueError("Choose a route to find nearby stops.")
    for point in points:
        if (not isinstance(point, list) or len(point) != 2 or
                any(type(value) not in (float, int) for value in point) or
                not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90):
            raise ValueError("Choose a route with valid map coordinates.")

    terms = ('["amenity"~"^(restaurant|cafe|fast_food)$"]["name"]',
             '["tourism"~"^(hotel|guest_house|hostel|motel|resort)$"]["name"]')
    statements = []
    for term in terms:
        boxes = "".join(f"nwr(around:2200,{lat:.4f},{lon:.4f}){term};" for lon, lat in points)
        statements.append(f"({boxes});out center 180;")
    query = "[out:json][timeout:10];" + "".join(statements)
    try:
        data = get_json("https://overpass-api.de/api/interpreter?data=" + quote(query, safe=""),
                        timeout=12, attempts=1)
        if data.get("remark"):
            raise OSError("Overpass returned incomplete data.")
        elements = data["elements"]
    except (OSError, KeyError):
        elements = []

    if not elements:
        with ThreadPoolExecutor(max_workers=4) as pool:
            batches = list(pool.map(local_osm_map, points))
        if all(batch is None for batch in batches):
            raise OSError("Place providers are temporarily unavailable.")
        elements = [element for batch in batches if batch for element in batch]

    nodes = osm_node_coordinates(elements)
    buckets = {}
    known = set()
    restaurants = {"restaurant", "cafe", "fast_food"}
    stays = {"hotel", "guest_house", "hostel", "motel", "resort"}
    for item in elements:
        tags = item.get("tags", {})
        name = tags.get("name", "").strip()
        amenity = tags.get("amenity")
        tourism = tags.get("tourism")
        kind = amenity if amenity in restaurants else tourism if tourism in stays else None
        key = (item["type"], item["id"])
        if not name or not kind or key in known:
            continue
        known.add(key)
        point = osm_feature_point(item,nodes)
        if not point:
            continue
        gap, nearby = min((distance(point, probe), index) for index, probe in enumerate(points))
        if gap > 2.4:
            continue
        group = "food" if kind in restaurants else "stay"
        buckets.setdefault((group, nearby), []).append((gap, {
            "name": name, "point": point, "type": kind.replace("_", " "), "group": group,
            "cuisine": tags.get("cuisine", "").replace(";", ", "),
            "address": ", ".join(str(tags[k]) for k in ("addr:street","addr:suburb","addr:city") if tags.get(k)),
            "hours": tags.get("opening_hours",""),
            "phone": tags.get("contact:phone") or tags.get("phone",""),
        }))
    for bucket in buckets.values():
        bucket.sort(key=lambda row: row[0])
    results = []
    seen = set()
    for rank in range(3):
        for bucket in buckets.values():
            if len(bucket) <= rank:
                continue
            place = bucket[rank][1]
            key = (place["name"].casefold(), *(round(value, 3) for value in place["point"]))
            if key not in seen:
                seen.add(key)
                results.append(place)
    return results


def place_details(name):
    entry = heritage_name(name)
    if entry:
        result = heritage_result(entry)
        return {"description": result["description"], "url": result["url"]}
    aliases = {
        "Vrindavan Prem Mandir": "Prem Mandir, Vrindavan",
        "City Palace Udaipur": "City Palace, Udaipur",
        "Mahabalipuram Shore Temple": "Shore Temple",
        "DakshinaChitra Museum": "DakshinaChitra",
        "Lohagad Fort": "Lohagad",
        "Channapatna Toy Town": "Channapatna toys",
        "Auroville Matrimandir Viewpoint": "Matrimandir",
        "Ekvira Temple": "Ekvira",
    }
    query = urlencode({
        "action": "query", "titles": aliases.get(name, name), "redirects": 1,
        "prop": "extracts|info|pageprops", "inprop": "url", "exintro": 1,
        "explaintext": 1, "exsentences": 2, "formatversion": 2, "format": "json",
    })
    data = get_json("https://en.wikipedia.org/w/api.php?" + query)
    for page in data.get("query", {}).get("pages", []):
        if page.get("extract", "").strip() and "disambiguation" not in page.get("pageprops", {}):
            return {"description": page["extract"].strip(), "url": page["fullurl"]}
    return {"description": None}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def end_headers(self):
        resource = urlsplit(self.path).path
        if resource.startswith("/api/"):
            self.send_header("Cache-Control", "no-store")
        elif resource.endswith((".woff2",".webp",".jpg",".png")):
            self.send_header("Cache-Control","public, max-age=86400")
        else:
            self.send_header("Cache-Control","no-cache")
        super().end_headers()

    def log_request(self, code="-", size="-"):
        self.log_message("%s %s %s",self.command,urlsplit(self.path).path,code)

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == "/api/travel-ai":
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 1 <= size <= 24000 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Send a valid travel request.")
                status, data = travel_ai(json.loads(self.rfile.read(size)))
            except json.JSONDecodeError:
                status, data = 400, {"error": "Send a valid travel request."}
            except ValueError as error:
                status, data = 400, {"error": str(error)}
            except (OSError, KeyError):
                status, data = 502, {"error": "The AI service is temporarily unavailable. Please retry."}
            return self.send_json(status, data)
        if path != "/api/voice":
            return self.send_json(404, {"error": "Not found."})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 1 <= length <= 4096:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            speech = data.get("text", "").strip() if isinstance(data, dict) and isinstance(data.get("text"), str) else ""
            if not speech or len(speech) > 650:
                raise ValueError
        except ValueError:
            return self.send_json(400, {"error": "Enter a short message to read aloud."})
        if not VOICE_WORKERS.acquire(blocking=False):
            return self.send_json(503, {"error": "Voice playback is busy. Try again."})
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", prefix="raah-voice-") as file:
                file.write(speech)
                file.flush()
                audio = subprocess.run(
                    ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                     f"flite=textfile={file.name}:voice=slt", "-b:a", "32k", "-f", "mp3", "pipe:1"],
                    check=True, capture_output=True, timeout=8,
                ).stdout
        except (OSError, subprocess.SubprocessError):
            return self.send_json(503, {"error": "Voice audio is temporarily unavailable."})
        finally:
            VOICE_WORKERS.release()
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(len(audio)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(audio)

    def do_GET(self):
        parsed = urlsplit(self.path)
        if parsed.path == "/api/features":
            return self.send_json(200, {"assistant":bool(os.getenv("OPENAI_API_KEY"))})
        if parsed.path == "/api/weather":
            point = parse_qs(parsed.query).get("point", [""])[0]
            try:
                if not point or len(point) > 100:
                    raise ValueError("Choose a mapped destination.")
                try:
                    result = current_weather(point)
                except (OSError,KeyError):
                    lon,lat=intelligence_points("["+point+"]",1,1)[0]
                    w=get_json(f"https://wttr.in/{lat:.2f},{lon:.2f}?format=j1",6,1)
                    obs=w["current_condition"][0]
                    days=w["weather"][:3]
                    result={"provider":"wttr.in","current":{"temperature_2m":float(obs["temp_C"]),"description":obs["weatherDesc"][0]["value"]},"daily":{"time":[d["date"] for d in days],"temperature_2m_max":[float(d["maxtempC"]) for d in days],"temperature_2m_min":[float(d["mintempC"]) for d in days]}}
                return self.send_json(200, result)
            except ValueError:
                return self.send_json(400, {"error": "Choose a destination with valid coordinates."})
            except (OSError, KeyError):
                return self.send_json(502, {"error": "Weather is temporarily unavailable. Please retry."})
        if parsed.path == "/api/heritage":
            params = parse_qs(parsed.query)
            if "q" in params:
                query = params["q"][0].strip()
                if not query or len(query) > 100:
                    return self.send_json(400, {"error": "Enter a place name."})
                return self.send_json(200, {"places": search_heritage(query)})
            if params.get("catalog") == ["1"]:
                return self.send_json(200, {"places": [heritage_result(entry) for entry in HERITAGE
                                                       if entry[5] in {"Jyotirlinga","Regional Jyotirlinga tradition"}]})
            try:
                points = params.get("points", [""])[0]
                if not points or len(points) > 3500:
                    raise ValueError("Choose a mapped route to see temples and forts.")
                return self.send_json(200, {"places": route_heritage(points)})
            except ValueError as error:
                return self.send_json(400, {"error": str(error)})
            except (OSError, KeyError):
                return self.send_json(502, {"error": "Temples and forts are temporarily unavailable."})
        if parsed.path == "/api/city-sights":
            try:
                point = parse_qs(parsed.query).get("point", [""])[0]
                return self.send_json(200, {"places": city_sights(point)})
            except ValueError as error:
                return self.send_json(400, {"error": str(error)})
            except (OSError, KeyError):
                return self.send_json(502, {"error": "Destination sights are temporarily unavailable."})
        if parsed.path == "/api/amenities":
            try:
                points = parse_qs(parsed.query).get("points", [""])[0]
                if not points or len(points) > 500:
                    raise ValueError("Choose a route to find nearby stops.")
                return self.send_json(200, {"places": route_amenities(points)})
            except ValueError as error:
                return self.send_json(400, {"error": str(error)})
            except (OSError, KeyError):
                return self.send_json(502, {"error": "Nearby listings are temporarily unavailable."})
        if parsed.path in {"/api/recommendations", "/api/optimize-stops"}:
            params = parse_qs(parsed.query)
            try:
                raw = params.get("points", [""])[0]
                if len(parsed.query) > 8500:
                    raise ValueError("Request is too long.")
                if parsed.path == "/api/recommendations":
                    samples = intelligence_points(raw, 1, 100)
                    stops = intelligence_points(params.get("stops", [""])[0], 2, 10)
                    interest = params.get("interest", [""])[0]
                    limit = int(params.get("minutes", ["0"])[0])
                    result = {"places": recommend_stops(samples, stops, interest, limit)}
                else:
                    result = optimize_stops(intelligence_points(raw, 4, 10), params.get("travelMode", [""])[0])
                return self.send_json(200, result)
            except (ValueError, RecursionError):
                return self.send_json(400, {"error": "Check the map points and travel preferences."})
            except (OSError, KeyError):
                return self.send_json(502, {"error": "Raah could not reach the routing provider. Try again."})
        if parsed.path == "/api/paths":
            params = parse_qs(parsed.query)
            try:
                points = params.get("points", [""])[0]
                if len(points) > 1000:
                    raise ValueError("Too many map points.")
                return self.send_json(200, {"paths": path_options(points, params.get("travelMode", ["car"])[0],
                                                                 params.get("corridors") == ["1"])})
            except ValueError as error:
                return self.send_json(400, {"error": str(error)})
            except (OSError, KeyError):
                return self.send_json(502, {"error": "Could not load alternate paths. Please try again."})
        if parsed.path == "/api/place":
            name = parse_qs(parsed.query).get("name", [""])[0].strip()
            if not name or len(name) > 250 or "|" in name:
                return self.send_json(400, {"error": "Enter a valid place name."})
            try:
                return self.send_json(200, place_details(name))
            except (OSError, ValueError, KeyError):
                return self.send_json(502, {"error": "Place details are temporarily unavailable."})
        if parsed.path != "/api/plan":
            return super().do_GET()
        params = parse_qs(parsed.query)
        pickup = params.get("pickup", [""])[0].strip()
        destination = params.get("destination", [""])[0].strip()
        try:
            if not pickup or not destination or len(pickup) > 140 or len(destination) > 140:
                raise ValueError("Enter a starting spot and a destination of up to 140 characters each.")
            raw_budget = params.get("budget", [""])[0]
            if raw_budget and (not raw_budget.isascii() or not raw_budget.isdecimal() or len(raw_budget) > 9):
                raise ValueError("Enter a valid arrival deadline.")
            travel_mode = params.get("travelMode", ["car"])[0]
            if travel_mode not in TRAVEL_MODES | SCHEDULED_MODES:
                raise ValueError("Choose a supported travel mode.")
            if travel_mode in SCHEDULED_MODES or "stops" in params:
                data = custom_plan(pickup, destination, parse_manual_stops(params.get("stops")), travel_mode)
            else:
                data = plan(pickup, destination, params.get("mode") == ["explore"],
                            int(raw_budget) if raw_budget else None, travel_mode)
            status = 200
        except ValueError as error:
            status, data = 400, {"error": str(error)}
        except (OSError, KeyError):
            status, data = 502, {"error": "The routing service is temporarily unavailable. Please try again."}
        self.send_json(status, data)

    def send_json(self, status, data):
        body = json.dumps(data,separators=(",",":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if len(body)>2048 and "gzip" in self.headers.get("Accept-Encoding",""):
            body=gzip.compress(body,compresslevel=4)
            self.send_header("Content-Encoding","gzip")
        self.send_header("Vary","Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT","3000"))), Handler).serve_forever()
