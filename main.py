from io import BytesIO
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import json
import math
from fastapi import FastAPI, File, Form, Query, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
import geopandas as gpd
from pyproj import CRS
from shapely.geometry import Polygon, MultiPolygon, LineString, MultiLineString, Point, MultiPoint

BASE_DIR = Path(__file__).resolve().parent
INDEX_PATH = BASE_DIR / "index.html"

app = FastAPI(
    title="GISPoly 3D GIS Backend",
    description="Uniwersalna analiza geometrii GeoJSON (Bryły, Obszary, Linie, Punkty), wspólny punkt odniesienia QGIS, pełne zbieranie kolumn properties oraz atrybuty do etykiet i wyniesienia 3D"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def is_valid_property_value(val: Any) -> bool:
    """
    Zwraca True, jeśli wartość nie jest None, NaN ani pustym ciągiem znaków po .trim().
    Wartości liczbowe 0 i 0.0 oraz tekst "0" są traktowane jako poprawne (True).
    """
    if val is None:
        return False
    if isinstance(val, bool):
        return True
    if isinstance(val, (int, float)):
        try:
            if math.isnan(float(val)) or math.isinf(float(val)):
                return False
        except (ValueError, TypeError):
            return False
        return True
    val_str = str(val).strip()
    if val_str == "" or val_str.lower() in ("nan", "none", "null"):
        return False
    return True


def sanitize_row_properties(row, columns, raw_feature_props: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Ekstrahuje czysty słownik atrybutów (properties) dla pojedynczego obiektu GeoJSON,
    zachowując wartości 0 / "0" i pomijając wyłącznie None / NaN / pusty string.
    """
    clean: Dict[str, Any] = {}

    if raw_feature_props and isinstance(raw_feature_props, dict):
        for k, val in raw_feature_props.items():
            if k == "geometry":
                continue
            if not is_valid_property_value(val):
                continue
            if isinstance(val, (int, float, bool, str)):
                clean[str(k)] = val
            else:
                clean[str(k)] = str(val).strip()

    for col in columns:
        if col == "geometry":
            continue
        col_str = str(col)
        if col_str in clean:
            continue
        val = row.get(col)
        if not is_valid_property_value(val):
            continue
        if isinstance(val, (int, float, bool, str)):
            clean[col_str] = val
        else:
            clean[col_str] = str(val).strip()

    return clean


def extract_explicit_height(row, geom) -> Tuple[bool, float]:
    """
    Sprawdza, czy obiekt posiada zdefiniowaną wysokość > 0 w atrybutach
    (height, wysokosc, h, ele, elevation, z, building:height, kondygnacje, levels)
    lub współrzędną wierzchołka Z > 0.
    Zwraca krotkę: (has_height: bool, height: float).
    """
    row_keys_lower = {str(k).lower(): k for k in row.index}

    height_candidates = [
        "height", "wysokosc", "h", "ele", "elevation", "z", "building:height", "min_height"
    ]
    for cand in height_candidates:
        if cand in row_keys_lower:
            col = row_keys_lower[cand]
            raw_val = row[col]
            if raw_val is not None:
                try:
                    val = float(str(raw_val).replace("m", "").replace(",", ".").strip())
                    if not math.isnan(val) and val > 0:
                        return True, round(val, 2)
                except (ValueError, TypeError):
                    pass

    level_candidates = ["building:levels", "levels", "kondygnacje"]
    for cand in level_candidates:
        if cand in row_keys_lower:
            col = row_keys_lower[cand]
            raw_val = row[col]
            if raw_val is not None:
                try:
                    levels = float(str(raw_val).replace("m", "").replace(",", ".").strip())
                    if not math.isnan(levels) and levels > 0:
                        return True, round(levels * 3.0, 2)
                except (ValueError, TypeError):
                    pass

    if geom is not None and getattr(geom, "has_z", False):
        max_z = 0.0
        try:
            if isinstance(geom, Polygon):
                zs = [c[2] for c in geom.exterior.coords if len(c) >= 3]
                if zs:
                    max_z = max(zs)
            elif isinstance(geom, MultiPolygon):
                zs = [c[2] for p in geom.geoms for c in p.exterior.coords if len(c) >= 3]
                if zs:
                    max_z = max(zs)
            elif isinstance(geom, LineString):
                zs = [c[2] for c in geom.coords if len(c) >= 3]
                if zs:
                    max_z = max(zs)
            elif isinstance(geom, MultiLineString):
                zs = [c[2] for l in geom.geoms for c in l.coords if len(c) >= 3]
                if zs:
                    max_z = max(zs)
            elif isinstance(geom, Point):
                if geom.z and geom.z > 0:
                    max_z = float(geom.z)
            elif isinstance(geom, MultiPoint):
                zs = [p.z for p in geom.geoms if getattr(p, "has_z", False) and p.z > 0]
                if zs:
                    max_z = max(zs)
        except Exception:
            max_z = 0.0

        if max_z > 0:
            return True, round(float(max_z), 2)

    return False, 0.0


def extract_width(row, default_width: float = 1.5) -> float:
    """Pobiera szerokość obiektu liniowego (np. drogi, muru, alei) w metrach."""
    for col in ["width", "szerokosc", "Width", "road_width", "lanes"]:
        if col in row and row[col] is not None:
            try:
                val = float(str(row[col]).replace("m", "").replace(",", ".").strip())
                if not math.isnan(val) and val > 0:
                    return round(val * 3.0, 2) if col == "lanes" else val
            except (ValueError, TypeError):
                pass
    return default_width


@app.get("/")
@app.get("/index.html")
async def serve_index():
    """Serwuje plik index.html pod adresem http://127.0.0.1:8000/."""
    if INDEX_PATH.exists():
        return FileResponse(INDEX_PATH, media_type="text/html")
    return HTMLResponse(
        content=(
            "<h2>GISPoly Backend działa poprawnie!</h2>"
            "<p>Upewnij się, że plik <code>index.html</code> znajduje się w tym samym katalogu co <code>main.py</code>: "
            f"<code>{BASE_DIR}</code></p>"
        ),
        status_code=200,
    )


@app.get("/process-geojson")
async def process_geojson_get_info():
    """Przekierowuje do aplikacji głównej przy wejściu metodą GET na /process-geojson."""
    if INDEX_PATH.exists():
        return RedirectResponse(url="/")
    return {
        "status": "ok",
        "info": "Endpoint /process-geojson oczekuje żądania POST z plikiem .geojson (pole 'file')."
    }


@app.post("/process-geojson")
@app.post("/api/process-geojson")
async def process_geojson(
    file: UploadFile = File(...),
    ref_lon: Optional[float] = Form(None),
    ref_lat: Optional[float] = Form(None),
    q_ref_lon: Optional[float] = Query(None, alias="ref_lon"),
    q_ref_lat: Optional[float] = Query(None, alias="ref_lat"),
):
    if not file.filename.lower().endswith((".geojson", ".json")):
        raise HTTPException(status_code=400, detail="Wymagany plik .geojson lub .json")

    try:
        raw_bytes = await file.read()
        gdf = gpd.read_file(BytesIO(raw_bytes))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Błąd odczytu GeoJSON: {exc}")

    if gdf.empty:
        raise HTTPException(status_code=400, detail="Wgrany plik GeoJSON nie zawiera obiektów.")

    raw_json_features: List[Dict[str, Any]] = []
    property_keys_list: List[str] = []
    property_keys_seen = set()

    try:
        parsed_json = json.loads(raw_bytes.decode("utf-8", errors="replace"))
        if isinstance(parsed_json, dict):
            if parsed_json.get("type") == "FeatureCollection" and isinstance(parsed_json.get("features"), list):
                raw_json_features = parsed_json["features"]
            elif parsed_json.get("type") == "Feature":
                raw_json_features = [parsed_json]
        for rf in raw_json_features:
            if isinstance(rf, dict) and isinstance(rf.get("properties"), dict):
                for pk in rf["properties"].keys():
                    pk_str = str(pk)
                    if pk_str != "geometry" and pk_str not in property_keys_seen:
                        property_keys_seen.add(pk_str)
                        property_keys_list.append(pk_str)
    except Exception:
        raw_json_features = []

    for col in gdf.columns:
        col_str = str(col)
        if col_str != "geometry" and col_str not in property_keys_seen:
            property_keys_seen.add(col_str)
            property_keys_list.append(col_str)

    raw_minx, raw_miny, raw_maxx, raw_maxy = gdf.total_bounds
    coords_look_geographic = (
        abs(raw_minx) <= 180.0
        and abs(raw_maxx) <= 180.0
        and abs(raw_miny) <= 90.0
        and abs(raw_maxy) <= 90.0
    )

    target_ref_lon = ref_lon if ref_lon is not None else q_ref_lon
    target_ref_lat = ref_lat if ref_lat is not None else q_ref_lat

    use_shared_origin = False
    is_projected_crs = (gdf.crs is not None and gdf.crs.is_projected) or (not coords_look_geographic)

    if is_projected_crs:
        layer_origin_x = float((raw_minx + raw_maxx) / 2.0)
        layer_origin_y = float((raw_miny + raw_maxy) / 2.0)
        origin_x, origin_y = layer_origin_x, layer_origin_y

        if target_ref_lon is not None and target_ref_lat is not None:
            ref_looks_geographic = abs(target_ref_lon) <= 180.0 and abs(target_ref_lat) <= 90.0
            if not ref_looks_geographic:
                origin_x = float(target_ref_lon)
                origin_y = float(target_ref_lat)
                use_shared_origin = True

        gdf_local = gdf
        center_x, center_y = origin_x, origin_y
        lon0, lat0 = origin_x, origin_y
    else:
        if gdf.crs is None:
            gdf.set_crs(epsg=4326, inplace=True)
        gdf_wgs84 = gdf.to_crs(epsg=4326)
        w_minx, w_miny, w_maxx, w_maxy = gdf_wgs84.total_bounds
        layer_lon = float((w_minx + w_maxx) / 2.0)
        layer_lat = float((w_miny + w_maxy) / 2.0)

        lon0, lat0 = layer_lon, layer_lat
        if target_ref_lon is not None and target_ref_lat is not None:
            ref_looks_geographic = abs(target_ref_lon) <= 180.0 and abs(target_ref_lat) <= 90.0
            if ref_looks_geographic:
                lon0, lat0 = float(target_ref_lon), float(target_ref_lat)
                use_shared_origin = True

        local_aeqd_crs = CRS.from_proj4(
            f"+proj=aeqd +lat_0={lat0} +lon_0={lon0} +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"
        )
        gdf_local = gdf_wgs84.to_crs(local_aeqd_crs)
        center_x, center_y = 0.0, 0.0

    features_out = []
    feature_idx = 1

    for row_pos, (_, row) in enumerate(gdf_local.iterrows()):
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue

        raw_feat_props = None
        if row_pos < len(raw_json_features) and isinstance(raw_json_features[row_pos], dict):
            raw_feat_props = raw_json_features[row_pos].get("properties")

        clean_props = sanitize_row_properties(row, gdf_local.columns, raw_feat_props)
        for k in clean_props.keys():
            if k not in property_keys_seen:
                property_keys_seen.add(k)
                property_keys_list.append(k)

        has_height, extracted_h = extract_explicit_height(row, geom)
        raw_name = None
        for name_key in ("name", "nazwa", "nr_dzialki", "ulica", "id"):
            cand_val = clean_props.get(name_key) if name_key in clean_props else row.get(name_key)
            if is_valid_property_value(cand_val):
                raw_name = cand_val
                break

        if isinstance(geom, (Polygon, MultiPolygon)):
            category = "solid" if has_height else "area"
            default_label = f"Bryła #{feature_idx}" if has_height else f"Obszar #{feature_idx}"
            feat_name = str(raw_name if raw_name is not None else default_label)
            polygons = [geom] if isinstance(geom, Polygon) else list(geom.geoms)

            valid_polys = []
            for poly in polygons:
                exterior_coords = [
                    [round(float(x - center_x), 3), round(float(y - center_y), 3)]
                    for x, y, *_ in poly.exterior.coords
                ]
                if len(exterior_coords) >= 3:
                    valid_polys.append((exterior_coords, float(poly.area)))

            if valid_polys:
                largest_idx = max(range(len(valid_polys)), key=lambda idx: valid_polys[idx][1])
                for p_idx, (exterior_coords, _) in enumerate(valid_polys):
                    features_out.append({
                        "id": f"poly_{feature_idx}",
                        "name": feat_name,
                        "geom_type": "Polygon",
                        "category": category,
                        "has_height": has_height,
                        "height": extracted_h if has_height else 0.0,
                        "width": 0,
                        "coordinates": exterior_coords,
                        "properties": clean_props,
                        "is_primary_part": p_idx == largest_idx,
                    })
                    feature_idx += 1

        elif isinstance(geom, (LineString, MultiLineString)):
            feat_name = str(raw_name if raw_name is not None else f"Linia #{feature_idx}")
            width = extract_width(row)
            lines = [geom] if isinstance(geom, LineString) else list(geom.geoms)

            valid_lines = []
            for line in lines:
                line_coords = [
                    [round(float(x - center_x), 3), round(float(y - center_y), 3)]
                    for x, y, *_ in line.coords
                ]
                if len(line_coords) >= 2:
                    valid_lines.append((line_coords, float(line.length)))

            if valid_lines:
                longest_idx = max(range(len(valid_lines)), key=lambda idx: valid_lines[idx][1])
                for l_idx, (line_coords, _) in enumerate(valid_lines):
                    features_out.append({
                        "id": f"line_{feature_idx}",
                        "name": feat_name,
                        "geom_type": "LineString",
                        "category": "line",
                        "has_height": has_height,
                        "height": extracted_h if has_height else 0.0,
                        "width": width,
                        "coordinates": line_coords,
                        "properties": clean_props,
                        "is_primary_part": l_idx == longest_idx,
                    })
                    feature_idx += 1

        elif isinstance(geom, (Point, MultiPoint)):
            feat_name = str(raw_name if raw_name is not None else f"Punkt #{feature_idx}")
            points = [geom] if isinstance(geom, Point) else list(geom.geoms)
            for pt_idx, pt in enumerate(points):
                pt_coord = [[round(float(pt.x - center_x), 3), round(float(pt.y - center_y), 3)]]
                features_out.append({
                    "id": f"pt_{feature_idx}",
                    "name": feat_name,
                    "geom_type": "Point",
                    "category": "point",
                    "has_height": has_height,
                    "height": extracted_h if has_height else 0.0,
                    "width": 0,
                    "coordinates": pt_coord,
                    "properties": clean_props,
                    "is_primary_part": pt_idx == 0,
                })
                feature_idx += 1

    counts = {
        "solids": sum(1 for f in features_out if f["category"] == "solid"),
        "areas": sum(1 for f in features_out if f["category"] == "area"),
        "lines": sum(1 for f in features_out if f["category"] == "line"),
        "points": sum(1 for f in features_out if f["category"] == "point"),
    }

    return {
        "app": "GISPoly",
        "layer_name": file.filename.rsplit(".", 1)[0],
        "used_shared_origin": use_shared_origin,
        "origin_wgs84": {"lon": round(lon0, 6), "lat": round(lat0, 6)},
        "centroid": {"lon": round(lon0, 6), "lat": round(lat0, 6)},
        "property_keys": property_keys_list,
        "count": len(features_out),
        "counts": counts,
        "buildings": features_out
    }
