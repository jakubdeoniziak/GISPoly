# 🌍 GISPoly — Interaktywna Przeglądarka 3D GIS (FastAPI + Three.js)

**GISPoly** to lekka aplikacja webowa Full-Stack 3D GIS, która zamienia płaskie dane wektorowe (`.geojson`) w wielowarstwowe środowisko 3D eksplorowane z perspektywy pierwszej osoby (**First-Person**). 

Projekt łączy backend oparty na **Pythonie (FastAPI, GeoPandas, PyProj, Shapely)** z silnikiem **Three.js** oraz wbudowanym trybem hybrydowym, dzięki czemu działa zarówno lokalnie z serwerem Pythona, jak i bezserwerowo na **GitHub Pages** czy **Netlify**.

---

## Główne możliwości

### 1. Obsługa danych GIS i zgodność 1:1 z QGIS
* **Pełne spektrum geometrii GeoJSON:**
  * `Polygon` / `MultiPolygon` — renderowane jako **Bryły 3D** (`THREE.ExtrudeGeometry`) lub **Płaskie Obszary** (`THREE.ShapeGeometry`).
  * `LineString` / `MultiLineString` — renderowane jako **Linie płaskie** lub **Wstęgi 3D**.
  * `Point` / `MultiPoint` — renderowane jako trójwymiarowe **Walce 3D** (`THREE.CylinderGeometry`).
* **Wspólny układ odniesienia (`refCentroid`):** Pierwsza wczytana warstwa definiuje lokalny punkt `(0, 0)` w metrach, a kolejne warstwy są przeliczane względem tego samego środka — zachowując wzajemne położenie 1:1 dokładnie tak, jak w programie QGIS.
* **Automatyczna normalizacja CRS:** Obsługa układów geograficznych (`EPSG:4326` / WGS84) oraz metrycznych (np. `EPSG:2180`, `EPSG:3857`).
* **Pełne skanowanie tabeli atrybutów (`properties`):** Zbieranie wszystkich unikalnych kolumn po całym zbiorze obiektów (`features`).

### 2. Wizualizacja 3D i Fizyka (Three.js)
* **Wynoszenie 3D na podstawie atrybutu i matematyki:** Dynamiczne wyliczanie wysokości ekstruzji z wybranej kolumny `feature.properties` oraz operacji matematycznej (`*`, `/`, `+`, `-`, potęgowanie `^`) połączonej z mnożnikiem i dodatkowym offsetem wysokości.
* **Etykiety 3D (`CSS2DRenderer`):** Wyświetlanie etykiet nad obiektami z dowolnej kolumny GeoJSON (z obsługą wartości `0`, pomijaniem pustych rekordów i suwakiem zasięgu widoczności).
* **Autorski system kolizji 2.5D:** Budynki oraz walce punktowe są obiektami fizycznymi — postać nie przenika przez ściany (ślizga się wzdłuż krawędzi), a nadlatując z góry może lądować i spacerować po dachach oraz szczytach walców.
* **Dynamiczne Cienie 3D (`PCFSoftShadowMap`):** Kamera cieni słonecznych podąża za pozycją gracza na planszy `10 × 10 km`, a logarytmiczny bufor głębi i separacja `polygonOffset` eliminują zjawisko *Z-fightingu* (migotania płaskich warstw podczas ruchu).

### 3. Narzędzia pomiarowe i Właściwości GISPoly
* **Dalmierz 3D (LPM):** Pomiar odległości 3D, poziomej 2D oraz różnicy wysokości $\Delta Y$ w czasie rzeczywistym z przyciąganiem do wierzchołków (**Vertex Snap**).
* **Pomiar powierzchni 2D/3D (LPM + PPM):** Rysowanie poligonu pomiarowego z wyliczaniem powierzchni w rzucie poziomym 2D, rzeczywistej powierzchni 3D po nachyleniu (w $\text{m}^2$ oraz arach) i obwodu.
* **Kompas:** Podgląd azymutu (`0°–360°`), lokalnych współrzędnych metrycznych `XYZ` oraz przeliczonych współrzędnych geograficznych `WGS84`.

---

## Sterowanie

| Klawisz / Mysz | Działanie |
| :--- | :--- |
| **W, A, S, D** lub **Strzałki** | Poruszanie się postacią po scenie |
| **Spacja / E** | Lot w górę (wznoszenie) |
| **Shift / Q** | Lot w dół (opadanie) |
| **Ruch myszą** | Rozglądanie się (tryb *Pointer Lock*) |
| **I** | Otwórz / Zamknij panel **Właściwości GISPoly** |
| **M** | Przełącz tryb pomiaru: **Odległość 3D** ↔ **Powierzchnia 2D/3D** |
| **LPM** (Lewy przycisk myszy) | Postaw punkt pomiarowy (z funkcją *Vertex Snap*) |
| **PPM** (Prawy przycisk myszy) | Zamknij i oblicz poligon powierzchni / anuluj bieżący pomiar |
| **C** | Wyczyść wszystkie pomiary ze sceny |
| **ESC** | Zwolnij kursor myszy |

---

## Struktura projektu

```text
.
├── main.py        # Backend FastAPI (GeoPandas, PyProj, Shapely) - endpoint POST /process-geojson
├── index.html     # Kompletny frontend 3D (Three.js + CSS2DRenderer + silnik hybrydowy GeoJSON)
└── README.md      # Dokumentacja projektu
```

---

## Uruchomienie lokalne (Python FastAPI + Three.js)

### 1. Utwórz i aktywuj środowisko wirtualne Python
```bash
python -m venv venv
# Linux / macOS:
source venv/bin/activate
# Windows:
venv\Scripts\activate
```

### 2. Zainstaluj wymagane biblioteki
```bash
pip install fastapi uvicorn python-multipart geopandas pyproj shapely
```

### 3. Uruchom serwer FastAPI
```bash
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

### 4. Otwórz aplikację
Otwórz w przeglądarce adres [http://127.0.0.1:8000](http://127.0.0.1:8000) (lub uruchom `index.html` przez rozszerzenie *Live Server* w VS Code) i wgraj dowolny plik `.geojson`.

---

## Wersja demo:

Wersja demo: https://jakubdeoniziak.github.io/GISPoly/

---

## Technologie

* **Backend:** Python 3, FastAPI, Uvicorn, GeoPandas, PyProj, Shapely
* **Frontend 3D:** Three.js (WebGL, `ExtrudeGeometry`, `CylinderGeometry`, `PointerLockControls`, `CSS2DRenderer`, `Raycaster`), Vanilla JS / HTML5 / CSS3
