"""Met à jour data/site.json avec les soirées publiques de l'organisateur sur GetYourTickets.

Ouvre la page publique de l'organisateur dans un navigateur headless, lit la liste
des soirées qu'elle charge, ajoute le code affilié à chaque lien, télécharge les
flyers dans img/ et fusionne les textes écrits à la main dans config.json.
Si rien n'est trouvé, le fichier existant n'est pas touché.
"""
import io
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/Malta")
BASE = "https://www.getyourtickets.com"


def parse_date(txt, now):
    """'Saturday 19 December 23:00' -> datetime (année déduite)."""
    for year in (now.year, now.year + 1):
        d = datetime.strptime(f"{txt} {year}", "%A %d %B %H:%M %Y").replace(tzinfo=TZ)
        if d >= now - timedelta(days=2):
            return d
    return d


def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def event_times(page, url):
    """Lit 'Door Opening', 'Start' et 'End' sur la page publique de la soirée."""
    try:
        res = page.request.get(url, timeout=60000)
        txt = re.sub(r"<[^>]+>", " ", res.text()) if res.ok else ""
    except Exception as e:
        print("horaires", url, e, file=sys.stderr)
        txt = ""
    txt = re.sub(r"\s+", " ", txt)
    m = re.search(r"Organized by:\s*(.+?)\s+Location:", txt)
    org = m.group(1).strip() if m else ""
    out = []
    for label in ("Start", "End", "Door Opening"):
        m = re.search(label + r":\s*\w+ (\d{1,2} \w+ \d{4}) / (\d{1,2}:\d{2})", txt)
        out.append(datetime.strptime(f"{m.group(1)} {m.group(2)}", "%d %B %Y %H:%M").replace(tzinfo=TZ) if m else None)
    return out[0], out[1], out[2], org


def main():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    code = cfg["affiliate_code"]
    overrides = cfg.get("events", {})
    now = datetime.now(TZ)
    partners = {norm(x) for x in cfg.get("partners", [])}

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="en-GB")
        records, seen = [], set()
        # 1) toutes les soirées publiées sur le site, 2) la page de Life Events en secours
        pages = ["/events-period/all-events", f"/organized/{cfg['organizer']}"]
        for path in pages:
            try:
                with page.expect_response(lambda r: "getEvSearch" in r.url, timeout=60000) as info:
                    page.goto(f"{BASE}{path}", wait_until="domcontentloaded")
                data = info.value.json()
            except Exception as e:
                print("liste", path, e, file=sys.stderr)
                continue
            for cat in (data.get("records", {}).get("categorie") or {}).values():
                for r in cat.get("records", []):
                    if r["urlEv"] not in seen:
                        seen.add(r["urlEv"])
                        records.append(r)

        events = []
        (ROOT / "img").mkdir(exist_ok=True)
        for r in records:
            slug = r["urlEv"].rstrip("/").split("/")[-1]
            ov = overrides.get(slug, {})
            if ov.get("hide"):
                continue
            start, end, doors, org = event_times(page, r["urlEv"])
            # seulement les organisateurs avec qui j'ai un compte affilié (config.json "partners")
            if partners and norm(org) not in partners and f"/{cfg['organizer']}/" not in r["urlEv"]:
                print("ignoré (pas partenaire)", org, r["urlEv"], file=sys.stderr)
                continue
            if not start:
                start = parse_date(r["dataEv"], now)
            if not end or end <= start:
                end = start.replace(hour=4, minute=0, second=0)  # par défaut : fin à 4h
                if end <= start:
                    end += timedelta(days=1)
            if end <= now:
                continue
            img_rel = f"img/{slug}.jpg"
            img_path = ROOT / img_rel
            if not img_path.exists():
                for src in (r["tmbLoc"].replace("_400.", "_1920."), r["tmbLoc"]):
                    try:
                        res = page.request.get(src, timeout=60000)
                        if res.ok:
                            im = Image.open(io.BytesIO(res.body())).convert("RGB")
                            im.thumbnail((900, 1400))
                            im.save(img_path, quality=80, optimize=True)
                            break
                    except Exception as e:  # image manquante : la carte affiche le titre
                        print("image", slug, e, file=sys.stderr)
            events.append({
                "slug": slug,
                "name": ov.get("name") or r["titleEv"],
                "start": start.isoformat(),
                "end": end.isoformat(),
                "doors": ov.get("doors") or (doors.strftime("%H:%M") if doors and doors < start else None),
                "place": r.get("luoEv", ""),
                "dest": ov.get("dest") or r.get("nomeLoc") or "Malta",
                "img": img_rel if img_path.exists() else r["tmbLoc"],
                "link": f"{r['urlEv'].rstrip('/')}/{code}",
                "line": ov.get("line", ""),
                "from": ov.get("from"),
                "extra": ov.get("extra", ""),
                "tag": ov.get("tag", ""),
            })
        browser.close()

    if not events:
        print("Aucune soirée trouvée : site.json laissé tel quel.", file=sys.stderr)
        sys.exit(1)

    events.sort(key=lambda e: e["start"])
    site = {k: cfg.get(k, "") for k in ("name", "tagline", "instagram", "tiktok")}
    site["top10"] = cfg.get("top10", [])
    site["events"] = events
    site["updated"] = now.isoformat(timespec="minutes")
    out = ROOT / "data" / "site.json"
    out.parent.mkdir(exist_ok=True)
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    old.pop("updated", None)
    if {k: v for k, v in site.items() if k != "updated"} == old:
        print("Rien de nouveau.")
        return
    out.write_text(json.dumps(site, ensure_ascii=False, indent=2), encoding="utf-8")

    used = {Path(e["img"]).name for e in events}
    for f in (ROOT / "img").glob("*.jpg"):
        if f.name not in used:
            f.unlink()
    print(f"{len(events)} soirées publiées.")


if __name__ == "__main__":
    main()
