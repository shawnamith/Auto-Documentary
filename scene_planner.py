"""Generate a topic-specific, validated 3D storyboard with Gemini. No fixed scene loop."""
import argparse
import json
import os
from pathlib import Path
import requests

ENVIRONMENTS = ["village", "castle", "forest", "desert", "mountains", "coast", "city", "battlefield"]
ACTIONS = ["walk", "run", "stand", "gather", "ride", "fight", "work", "point"]
CAMERAS = ["orbit", "dolly", "crane", "tracking", "wide", "closeup"]
ROLES = ["traveler", "soldier", "villager", "ruler", "merchant", "worker", "explorer"]

def validate(plan):
    shots = plan.get("shots")
    if not isinstance(shots, list) or len(shots) < 3:
        raise ValueError("At least three storyboard shots required")
    for i, s in enumerate(shots):
        for key, options in (("environment", ENVIRONMENTS), ("action", ACTIONS), ("camera", CAMERAS)):
            if s.get(key) not in options:
                raise ValueError(f"Shot {i}: invalid {key}: {s.get(key)}")
        if not isinstance(s.get("characters"), list) or not 1 <= len(s["characters"]) <= 5:
            raise ValueError(f"Shot {i}: 1-5 characters required")
        if any(c not in ROLES for c in s["characters"]):
            raise ValueError(f"Shot {i}: unknown character role")
        if not isinstance(s.get("duration"), (int, float)) or not 2 <= s["duration"] <= 12:
            raise ValueError(f"Shot {i}: invalid duration")
        s["location_name"] = str(s.get("location_name", s["environment"]))[:80]
        s["description"] = str(s.get("description", ""))[:300]
    if len({s["environment"] for s in shots}) < 2 or len({s["camera"] for s in shots}) < 2:
        raise ValueError("Storyboard must vary environments and cameras")
    return plan

def generate(topic, count, api_key):
    prompt = f"""Create {count} sequential cinematic 3D storyboard shots for this topic: {json.dumps(topic)}.
Return ONLY a JSON object with a shots array. Each shot needs:
environment (one of {ENVIRONMENTS}), location_name (specific location appropriate to topic),
characters (1-5 roles chosen from {ROLES}), action (one of {ACTIONS}),
camera (one of {CAMERAS}), duration (number 2-12), description (visual story beat).
Choose historically appropriate settings and cast. Change environment when story moves.
Avoid repeating identical combinations of environment, cast, action and camera.
These are stylized procedural stand-ins, NOT historically accurate 3D reconstructions.
Use no real person likenesses. Distinct, narrative-relevant scene progression."""
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    r = requests.post(url, headers={"x-goog-api-key": api_key}, json={
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7}
    }, timeout=120)
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    result = json.loads("".join(p["text"] for p in parts if "text" in p))
    return validate(result)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--topic", required=True)
    p.add_argument("--shots", type=int, default=6)
    p.add_argument("--out", default="output/scene_plan.json")
    args = p.parse_args()
    if not 3 <= args.shots <= 15:
        p.error("--shots must be 3-15")
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        p.error("GEMINI_API_KEY is required")
    result = generate(args.topic, args.shots, key)
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("Wrote", path, "with", len(result["shots"]), "unique planned shots")

if __name__ == "__main__":
    main()
