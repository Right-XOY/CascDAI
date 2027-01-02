"""Local HTTP smoke check through Nginx; uses only an existing seeded demo account."""

import os
import time
import uuid
from urllib.parse import urlparse

import httpx


def main():
    base = os.getenv("CASC_URL", "http://127.0.0.1:8000")
    if urlparse(base).hostname not in ("localhost", "127.0.0.1", "nginx"):
        raise ValueError("Only run the demo smoke test on loopback or the Compose network")
    with httpx.Client(
        base_url=base, headers={"Host": "localhost"}, timeout=30, trust_env=False
    ) as client:

        def get(url):
            res = client.get(url)
            res.raise_for_status()
            return res.json()

        def post(url, body=None):
            res = client.post(url, json=body or {}, headers={"Idempotency-Key": uuid.uuid4().hex})
            if res.status_code >= 400:
                raise RuntimeError(f"{url} {res.status_code} {res.text[:240]}")
            return res.json()

        def job(url, body=None):
            status_url = post(url, body)["status_url"]
            for _ in range(1800 if body and body.get("mode") == "heavy" else 180):
                info = get(status_url)
                if info["status"] == "succeeded":
                    print(info["job_type"], info["status"])
                    return info["result"]
                if info["status"] in ("cancelled", "failed"):
                    raise RuntimeError(info["error_message"])
                time.sleep(1)
            raise TimeoutError(url)

        print(get("/api/v1/healthz"))
        token = post(
            "/api/v1/auth/login",
            {
                "username": "expert",
                "password": os.environ["SEED_EXPERT_PASSWORD"],
            },
        )
        client.headers["Authorization"] = "Bearer " + token["access"]
        root = "/api/v1/events/7e32bda1-fbe3-4cef-9f49-a4d96430a826"
        datasets = job(root + "/ingest-jobs")
        analysis = job(root + "/analysis-jobs", datasets)
        assert analysis["snapshot_id"]
        data = get(root + "/overview")
        assert data["plain"]["level"] == "L2"
        uri = data["plain"]["artifacts"][0]["storage_uri"]
        assert client.get("/media/" + uri).raise_for_status().content.startswith(b"\x89PNG")
        assert client.get("/protected/" + uri).status_code == 404
        for name in ("rulers", "signals", "warning", "warning/windows", "simulation"):
            assert get(root + "/" + name)["snapshot_id"] == data["snapshot_id"]
        assessment = get(root + "/warning")
        assert (
            get("/api/v1/warning-assessments/" + assessment["assessment_id"])["response"]["plain"][
                "level"
            ]
            == "L2"
        )
        r = post(root + "/scenarios", {"params": {"mu": 0.08, "E_w": 0.0007246}})
        assert r["is_scenario"] and r["plain"]["level"] == "L3"
        policy = get("/api/v1/warning-policies?is_active=true")["results"][0]
        preview = post(
            "/api/v1/warning-policies/" + policy["id"] + "/preview",
            {"snapshot_id": data["snapshot_id"]},
        )
        assert preview["plain"]["level"] == "L2"
        if os.getenv("CHECK_HEAVY") == "1":
            heavy = job(
                root + "/scenarios", {"mode": "heavy", "params": {"mu": 0.13, "E_w": 0.0002}}
            )
            scene = get(root + "/simulation?snapshot_id=" + heavy["snapshot_id"])
            assert scene["is_scenario"] and not scene["snapshot_id"] == data["snapshot_id"]
            assert abs(scene["plain"]["tracks"][1]["runout_km"] - 20.7285108) < 0.0001
            assert get(root + "/overview")["snapshot_id"] == data["snapshot_id"]
        report = job(root + "/reports")
        print(report["generated_by"])
        for fmt, prefix in (("pdf", b"%PDF"), ("md", b"##"), ("html", b"<!doctype")):
            result = job("/api/v1/reports/" + report["report_id"] + "/export", {"format": fmt})
            response = client.get(result["download_url"]).raise_for_status()
            content = response.content
            assert len(content) == result["size_bytes"] and content.startswith(prefix)
            if fmt == "html":
                assert "sandbox" in response.headers["Content-Security-Policy"]
                assert response.headers["Content-Disposition"].startswith("attachment")
        rotated = post("/api/v1/auth/refresh", {"refresh": token["refresh"]})
        assert client.get("/api/v1/users/me").status_code == 401
        client.headers["Authorization"] = "Bearer " + rotated["access"]
        assert get("/api/v1/users/me")["username"] == "expert"
        post("/api/v1/auth/logout", {"refresh": rotated["refresh"]})
        assert client.get("/api/v1/users/me").status_code == 401
        print("All API smoke checks passed.")


if __name__ == "__main__":
    main()
