import json
import os
import urllib.error
import urllib.request

CLE = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or input("Colle ta clé API Gemini : ").strip()

MODELES = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.1-pro-preview",
]

for modele in MODELES:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent?key={CLE}"
    corps = json.dumps({"contents": [{"parts": [{"text": "Réponds seulement : OK"}]}]}).encode("utf-8")
    requete = urllib.request.Request(url, data=corps, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(requete, timeout=30) as r:
            texte = json.loads(r.read())["candidates"][0]["content"]["parts"][0]["text"].strip()
            print(f"[OK]  {modele} -> {texte}")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="ignore")
        try:
            detail = json.loads(detail)["error"]["message"][:200]
        except Exception:
            detail = detail[:200]
        print(f"[ERREUR {e.code}] {modele} -> {detail}")
    except Exception as e:
        print(f"[ERREUR] {modele} -> {e}")