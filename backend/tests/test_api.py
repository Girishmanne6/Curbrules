"""API integration tests against the seeded SQLite dev database."""


class TestHealthAndCurbs:
    def test_health(self, client):
        body = client.get("/health").json()
        assert body["status"] == "ok"

    def test_list_curbs_returns_seeded_featurecollection(self, client):
        body = client.get("/curbs").json()
        assert body["type"] == "FeatureCollection"
        assert 20 <= len(body["features"]) <= 40
        feature = body["features"][0]
        assert feature["geometry"]["type"] == "LineString"
        assert feature["properties"]["status"] in {"LEGAL", "ILLEGAL", "CAUTION", "UNKNOWN"}

    def test_bbox_filter(self, client):
        all_count = len(client.get("/curbs").json()["features"])
        narrow = client.get(
            "/curbs", params={"bbox": "-122.4250,37.7765,-122.4230,37.7770"}
        ).json()
        assert 0 < len(narrow["features"]) < all_count

    def test_get_curb_and_rules(self, client):
        seg_id = "seg-hayes-st-franklin-st-gough-st-n"
        seg = client.get(f"/curbs/{seg_id}").json()
        assert seg["street_name"] == "Hayes St"
        rules = client.get(f"/curbs/{seg_id}/rules").json()
        assert len(rules) >= 2
        types = {r["rule"]["type"] for r in rules}
        assert {"METERED", "STREET_CLEANING"} <= types

    def test_404_for_unknown_segment(self, client):
        assert client.get("/curbs/seg-nope").status_code == 404


class TestLegalityEndpoint:
    def test_street_cleaning_illegal(self, client):
        response = client.post(
            "/legality/check",
            json={
                "curb_segment_id": "seg-hayes-st-franklin-st-gough-st-n",
                "at": "2026-06-16T10:35:00",  # Tuesday, inside 10-12 sweeping
            },
        )
        body = response.json()
        assert body["status"] == "ILLEGAL"
        assert body["explanation_steps"]
        assert body["next_rule_change"] is not None

    def test_unknown_segment_with_no_rules(self, client):
        body = client.post(
            "/legality/check",
            json={
                "curb_segment_id": "seg-grove-st-octavia-blvd-laguna-st-s",
                "at": "2026-06-16T10:35:00",
            },
        ).json()
        assert body["status"] == "UNKNOWN"


class TestDemoScenarios:
    def test_all_scenarios_evaluate_to_expected_status(self, client):
        scenarios = client.get("/demo/scenarios").json()
        assert len(scenarios) >= 8
        for scenario in scenarios:
            body = client.post(
                "/legality/check",
                json={
                    "curb_segment_id": scenario["curb_segment_id"],
                    "at": scenario["at"],
                    "vehicle": {
                        "has_permit": scenario["has_permit"],
                        "is_loading": scenario["is_loading"],
                        "intended_duration_minutes": scenario["intended_duration_minutes"],
                    },
                },
            ).json()
            assert body["status"] == scenario["expected_status"], (
                f"Scenario {scenario['id']}: expected {scenario['expected_status']}, "
                f"got {body['status']} ({body.get('reason')})"
            )


class TestTimelineEndpoint:
    def test_timeline_shape_and_statuses(self, client):
        body = client.get(
            "/legality/timeline",
            params={"start": "2026-06-16T08:00:00", "hours": 6, "step_minutes": 30},
        ).json()
        assert body["step_minutes"] == 30
        assert len(body["steps"]) == 13  # 6h at 30-min steps, inclusive
        n_segments = len(client.get("/curbs").json()["features"])
        assert len(body["segments"]) == n_segments
        for statuses in body["segments"].values():
            assert len(statuses) == 13
            assert set(statuses) <= {"LEGAL", "ILLEGAL", "CAUTION", "UNKNOWN"}

    def test_timeline_captures_street_cleaning_transition(self, client):
        body = client.get(
            "/legality/timeline",
            params={"start": "2026-06-16T09:00:00", "hours": 4, "step_minutes": 60},
        ).json()
        # Tuesday: 9 AM legal, 10/11 AM street cleaning, 12 PM ends (half-open)
        statuses = body["segments"]["seg-hayes-st-franklin-st-gough-st-n"]
        assert statuses == ["LEGAL", "ILLEGAL", "ILLEGAL", "LEGAL", "LEGAL"]


class TestFindParkingEndpoint:
    def test_candidates_ranked_legal_first(self, client):
        body = client.post(
            "/legality/find",
            json={"at": "2026-06-16T09:00:00", "duration_minutes": 180, "vehicle": {}},
        ).json()
        candidates = body["candidates"]
        assert len(candidates) >= 20
        # All fully-legal candidates come before any non-legal one.
        flags = [c["legal_for_window"] for c in candidates]
        assert flags == sorted(flags, reverse=True)

    def test_duration_excludes_cleaning_crossers(self, client):
        body = client.post(
            "/legality/find",
            json={"at": "2026-06-16T09:00:00", "duration_minutes": 180, "vehicle": {}},
        ).json()
        by_id = {c["curb_segment_id"]: c for c in body["candidates"]}
        # Tuesday 9 AM + 3h crosses the 10-12 cleaning window on this block.
        crosser = by_id["seg-hayes-st-franklin-st-gough-st-n"]
        assert crosser["legal_for_window"] is False
        assert crosser["minutes_until_restriction"] == 60.0


class TestSignUploadPipeline:
    def test_upload_extract_review_approve(self, client):
        seg_id = "seg-grove-st-octavia-blvd-laguna-st-s"  # the no-rules block
        before = len(client.get(f"/curbs/{seg_id}/rules").json())

        response = client.post(
            f"/curbs/{seg_id}/signs/upload",
            files={"file": ("street_cleaning_sign.png", b"fake-image-bytes", "image/png")},
        )
        assert response.status_code == 202
        sign_id = response.json()["id"]

        # TestClient runs background tasks before returning, so extraction is done.
        sign = client.get(f"/signs/{sign_id}").json()
        assert sign["status"] == "EXTRACTED"
        assert sign["extracted_rules_json"]

        # Human-in-the-loop: rules do NOT reach the engine until approved.
        assert len(client.get(f"/curbs/{seg_id}/rules").json()) == before

        approved = client.post(f"/signs/{sign_id}/approve").json()
        assert approved["status"] == "APPROVED"
        after = client.get(f"/curbs/{seg_id}/rules").json()
        assert len(after) > before

        # Approving twice is rejected.
        assert client.post(f"/signs/{sign_id}/approve").status_code == 409

    def test_rejected_sign_rules_never_materialize(self, client):
        seg_id = "seg-hayes-st-laguna-st-buchanan-st-n"
        before = len(client.get(f"/curbs/{seg_id}/rules").json())
        sign_id = client.post(
            f"/curbs/{seg_id}/signs/upload",
            files={"file": ("meter_sign.png", b"img", "image/png")},
        ).json()["id"]
        rejected = client.post(f"/signs/{sign_id}/reject").json()
        assert rejected["status"] == "REJECTED"
        assert len(client.get(f"/curbs/{seg_id}/rules").json()) == before
        assert client.post(f"/signs/{sign_id}/approve").status_code == 409

    def test_rejects_non_image(self, client):
        response = client.post(
            "/curbs/seg-hayes-st-franklin-st-gough-st-n/signs/upload",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        )
        assert response.status_code == 415

    def test_stateless_ai_endpoint(self, client):
        response = client.post(
            "/ai/extract-sign-rules",
            files={"file": ("permit_sign.png", b"img", "image/png")},
            data={"hint": "permit"},
        )
        body = response.json()
        assert response.status_code == 200
        assert body["rules"][0]["type"] == "PERMIT_ONLY"
