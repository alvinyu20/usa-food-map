"""Countries of the world for the globe on the Map tab: data/map/world.json.

Source: Natural Earth 1:50m, as packaged in world-atlas (npm). That file joins shapes across the date line (180 degrees),
which a map library draws as a band right around the world: seas filled in, checkerboards. So every shape is cut there first.
Then the outlines are thinned with mapshaper so the file stays small.

    python3 scripts/build_world.py countries-50m.json states-10m.json path/to/mapshaper
"""
import json, subprocess, sys, tempfile
from pathlib import Path
import shapely
from shapely.affinity import translate
from shapely.geometry import box, mapping

ROOT = Path(__file__).resolve().parent.parent


def shapes(path, name):
    topo = json.loads(Path(path).read_text())
    t, arcs = topo["transform"], []
    for arc in topo["arcs"]:
        x = y = 0
        line = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            line.append((x * t["scale"][0] + t["translate"][0], y * t["scale"][1] + t["translate"][1]))
        arcs.append(line)

    def ring(parts):
        points = []
        for i in parts:
            points += (arcs[i] if i >= 0 else arcs[~i][::-1])[1 if points else 0:]
        out = [points[0]]
        for lon, lat in points[1:]:  # follow the line past 180 instead of jumping to the other side of the map
            while lon - out[-1][0] > 180: lon -= 360
            while lon - out[-1][0] < -180: lon += 360
            out.append((lon, lat))
        if abs(out[-1][0] - out[0][0]) > 180:  # Antarctica goes all the way around, so close it along the pole
            out += [(out[-1][0], -90), (out[0][0], -90), out[0]]
        return out

    for g in topo["objects"][name]["geometries"]:
        if not g.get("type"):
            continue
        parts = []
        for rings in [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]:
            outer, *holes = [ring(r) for r in rings]
            mid = lambda r: sum(p[0] for p in r) / len(r)
            holes = [[(x + 360 * round((mid(outer) - mid(h)) / 360), y) for x, y in h] for h in holes]
            p = shapely.make_valid(shapely.Polygon(outer, holes))
            parts += [translate(p.intersection(box(-180 + 360 * k, -90, 180 + 360 * k, 90)), -360 * k) for k in (-1, 0, 1)]
        yield g, shapely.union_all([p for p in parts if not p.is_empty])


def main(world, states, mapshaper):
    all_ = [(str(g.get("id")), s) for g, s in shapes(world, "countries")]
    usa = next(s for i, s in all_ if i == "840")
    features = []
    for i, s in all_:
        if i == "840":
            continue
        if i in ("124", "484"):  # Canada and Mexico reach a little under the US, whose outline comes from another file, so no gap shows
            s = shapely.union_all([s, s.boundary.intersection(usa.buffer(0.02)).buffer(0.15)])
        polygons = [p for p in getattr(s, "geoms", [s]) if p.geom_type == "Polygon"]
        features.append({"type": "Feature", "properties": {"id": i}, "geometry": mapping(shapely.MultiPolygon(polygons))})
    with tempfile.TemporaryDirectory() as d:
        raw = Path(d) / "world.geojson"
        raw.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
        subprocess.run([mapshaper, str(raw), "-simplify", "weighted", "38%", "keep-shapes", "-clean", "-rename-layers", "countries", "-o",
                        str(ROOT / "data/map/world.json"), "format=topojson", "quantization=60000", "id-field=id"], check=True)


main(*sys.argv[1:])
