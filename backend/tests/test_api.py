"""End-to-end API checks with the real ONNX models. Run from backend/: python -m unittest discover -s tests"""
import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import SAMPLES_DIR  # noqa: E402
from app.main import app  # noqa: E402

CLINICAL = dict(age_years=13, gender="male", weight_kg=45, height_cm=150, location="medial")
client = TestClient(app)


def upload(content: bytes, **clinical):
    return client.post("/api/analyze", data={"mode": "real", **(clinical or CLINICAL)}, files={"image": content})


class Api(unittest.TestCase):
    def test_every_sample_case(self):
        want = {"case_normal": "Low", "case_low": "Low", "case_medium": "Medium", "case_high": "High"}
        self.assertEqual({c["id"] for c in client.get("/api/samples").json()}, set(want))
        for sample, level in want.items():
            r = client.post("/api/analyze", data={"mode": "sample", "sample_id": sample})
            self.assertEqual((r.status_code, r.json()["risk_level"]), (200, level), sample)

    def test_models_separate_a_normal_and_a_fractured_knee(self):
        normal = upload((SAMPLES_DIR / "case_normal_age11.png").read_bytes()).json()
        fracture = upload((SAMPLES_DIR / "case_high_sh4_age13_medial.png").read_bytes()).json()
        self.assertEqual((normal["risk_level"], fracture["risk_level"]), ("Low", "High"))
        self.assertEqual(fracture["analysis_mode"], "real")

    def test_no_detection_is_an_error_not_low_risk(self):
        r = upload((SAMPLES_DIR / "case_medium_sh3_age11_lateral.png").read_bytes())   # a fracture C1 misses
        self.assertEqual(r.status_code, 422)
        self.assertIn("No growth plate", r.json()["detail"])

    def test_bad_requests(self):
        self.assertEqual(upload(b"not an image").status_code, 422)
        self.assertEqual(upload(b"x" * (4 * 1024 * 1024 + 1)).status_code, 413)
        self.assertEqual(upload(b"x", age_years=13).status_code, 422)
        self.assertEqual(client.post("/api/analyze", data={"mode": "sample", "sample_id": "nope"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
