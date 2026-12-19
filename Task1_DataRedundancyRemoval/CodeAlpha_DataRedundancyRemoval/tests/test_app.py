import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ["DB_PATH"] = tempfile.mktemp(suffix=".db")
from app import app

def test_flow():
    c = app.test_client()
    a = {"name": "Ali Khan", "email": "ali@gmail.com", "phone": "0300-1234567"}
    assert c.post("/add", json=a).status_code == 201                       # unique
    r = c.post("/add", json={**a, "name": "ALI  KHAN "})                   # exact dup (normalized)
    assert r.status_code == 409 and r.json["label"] == "REDUNDANT"
    r = c.post("/add", json={"name": "Ali K", "email": "other@gmail.com", "phone": "+92 300 1234567"})
    assert r.json["label"] == "REDUNDANT"                                  # same phone, other format
    r = c.post("/add", json={"name": "test", "email": "bad-email", "phone": "12"})
    assert r.json["label"] == "FALSE_POSITIVE"
    assert len(c.get("/records").json) == 1
    s = c.get("/stats").json
    assert s["redundant"] == 2 and s["false_positive"] == 1
    print("ALL TESTS PASSED")
if __name__ == "__main__":
    test_flow()
