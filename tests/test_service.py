"""Exercise HTTP and real scenario calculations without contacting providers."""
import unittest
from importlib.util import find_spec

if find_spec("flask"):
    from flask import Flask
    from risk import service


@unittest.skipUnless(find_spec("flask"), "Install the service with pip install .")
class RiskServiceTests(unittest.TestCase):
    def setUp(self):
        self.client = service.create_app().test_client()

    def test_paired_results_match_engine(self):
        result = self.client.get("/api/v1/risk").get_json()
        self.assertEqual(result["origin"]["mode"], "sample")
        self.assertEqual(result["cost_cny"]["es95"], 298111.66)
        grid = service.simulate(None)["transition"]["shifted"]["cases"]["heat"]["grid"]
        r = self.client.get("/api/v1/risk?case=heat&plan=shifted&mw=0").get_json()
        self.assertEqual(r["cost_cny"], grid[0])
        self.assertEqual(result["decision_all_cases"], r["decision_all_cases"])
        self.assertGreater(r["moved_mwh"], 0)

    def test_standalone_cannot_claim_forecast(self):
        self.assertEqual(self.client.get("/api/v1/risk?mode=forecast").status_code, 503)
        self.assertEqual(self.client.post("/api/v1/risk").status_code, 405)

    def test_fixed_input_domain(self):
        for query in ("mw=-1", "mw=25", "mw=1.5", "case=wrong", "plan=x", "mode=live",
                      "mw=3&mw=4", "paths=99999", "city=beijing", "mode=forecast&city=abc"):
            self.assertEqual(self.client.get("/api/v1/risk?" + query).status_code, 400, query)

    def test_weather_contract(self):
        app = Flask(__name__)
        snapshot = dict(city="shenzhen", day="2026-05-17", risk_ready=True, comparison={},
                        cached=False, quality="dual", fetched_at="2026-05-16T06:00:00Z",
                        sources=["open_meteo", "met_no"], hours=[
                            dict(timestamp=f"2026-05-17T{h:02}:00", temp_c=30, wind80_ms=4,
                                 ghi_wm2=600 if 7 < h < 17 else 0) for h in range(24)])
        app.register_blueprint(service.blueprint(lambda city: snapshot))
        get = lambda: app.test_client().get("/api/v1/risk?mode=forecast")
        r = get().get_json()
        self.assertEqual(r["day"], snapshot["day"])
        self.assertEqual(r["origin"]["wind_height_m"], 80)
        snapshot["hours"][0]["wind80_ms"] = None
        self.assertEqual(get().status_code, 503)
        snapshot["hours"].pop()
        self.assertEqual(get().status_code, 503)
        snapshot["risk_ready"] = False
        self.assertEqual(get().status_code, 503)
