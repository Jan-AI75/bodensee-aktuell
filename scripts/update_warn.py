#!/usr/bin/env python3
"""Starkwind- und Sturmwarnung Bodensee -> warn.json (Rückfall für die Apps; die App
„Bodensee aktuell“ lädt die Warnungen zuerst selbst live beim DWD).
Quelle: Binnenseewarnungen des Deutschen Wetterdienstes (Sturmwarndienst Bodensee,
RWB Stuttgart mit MeteoSchweiz). Warngebiete West 208439000, Mitte 208438000, Ost 208440000;
Ereignis 57 = Starkwind (Stufe 1), 58 = Sturm (Stufe 2).
Ohne --touch wird die Datei nur bei geänderter Warnlage neu geschrieben
(für den 5-Minuten-Job), mit --touch immer (aktualisiert den Prüfzeitpunkt)."""
import datetime as dt, json, os, sys, time, urllib.request
OUT = os.path.join(os.path.dirname(__file__), "..", "warn.json")
URL = ("https://maps.dwd.de/geoserver/dwd/ows?service=WFS&version=2.0.0&request=GetFeature"
       "&typeName=dwd:Warnungen_Binnenseen&outputFormat=application/json"
       "&propertyName=WARNCELLID,EC_II,EVENT,ONSET,EXPIRES")
INFO = "https://www.wettergefahren.de/warnungen/binnenseewarnungen.html"
CELLS = {"208439000": "west", "208438000": "mitte", "208440000": "ost"}
NAMES = {0: "keine Warnung", 1: "Starkwindwarnung", 2: "Sturmwarnung"}
req = urllib.request.Request(URL, headers={"User-Agent": "bodensee-aktuell/1.0 (+https://jan-ai75.github.io/bodensee-aktuell/)"})

# Bei kurzen Aussetzern bis zu dreimal versuchen; klappt es nicht, bleibt warn.json unverändert
# und der Lauf gilt als erfolgreich (keine Fehlermail). Die Apps zeigen den Stand mit Uhrzeit.
data = None
for attempt, wait in enumerate((0, 15, 30), start=1):
    time.sleep(wait)
    try:
        data = json.loads(urllib.request.urlopen(req, timeout=20).read())
        break
    except Exception as e:
        print(f"Versuch {attempt}: {e}", file=sys.stderr)
if data is None:
    print("::warning::Binnenseewarnungen des DWD nicht erreichbar, Stand bleibt unverändert.")
    sys.exit(0)
if not isinstance(data.get("features"), list):
    sys.exit("Antwort des DWD hat ein unerwartetes Format – Abruf prüfen")

now = dt.datetime.now(dt.timezone.utc)
level = {k: 0 for k in CELLS.values()}
for f in data["features"]:
    p = f.get("properties") or {}
    key = CELLS.get(str(p.get("WARNCELLID")))
    if not key:
        continue
    onset, expires = p.get("ONSET"), p.get("EXPIRES")
    if onset and dt.datetime.fromisoformat(onset.replace("Z", "+00:00")) > now:
        continue
    if expires and dt.datetime.fromisoformat(expires.replace("Z", "+00:00")) <= now:
        continue
    ec, ev = str(p.get("EC_II", "")), str(p.get("EVENT", "")).upper()
    lv = 2 if ec == "58" or "STURM" in ev else 1 if ec == "57" or "STARKWIND" in ev else 0
    level[key] = max(level[key], lv)

regions = {k: {"text": NAMES[v], "level": v} for k, v in level.items()}
stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
old = json.load(open(OUT)) if os.path.exists(OUT) else {}
changed = old.get("regions") != regions
if changed or "--touch" in sys.argv:
    out = {"source": "Deutscher Wetterdienst (Binnenseewarnungen)", "url": INFO, "checked": stamp,
           "since": stamp if changed else old.get("since", stamp), "regions": regions}
    json.dump(out, open(OUT, "w"), separators=(",", ":"))
print("geändert" if changed else "unverändert", regions)
