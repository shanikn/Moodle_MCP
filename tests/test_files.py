"""The /<secret>/files/... download endpoints of the hosted HTTP app."""
import httpx
from starlette.testclient import TestClient

from moodle_mcp import server

SECRET = "s" * 32
PDF = b"%PDF-1.4 fake exam"


def app_client():
    return TestClient(server.http_app(SECRET))


def test_exam_bank_file_is_sent_as_pdf(monkeypatch):
    calls = []

    def fake_open_file(course, year, semester, moed, lecturer):
        calls.append((course, year, semester, moed, lecturer))
        return {"course_number": "109"}, PDF

    monkeypatch.setattr(server.exam_bank, "open_file", fake_open_file)
    r = app_client().get(f"/{SECRET}/files/exam-bank",
                         params={"course": "109", "year": "2026", "semester": "1", "moed": "2"})
    assert r.status_code == 200
    assert r.content == PDF
    assert r.headers["content-type"] == "application/pdf"
    assert "exam_109_2026_s1_moed2.pdf" in r.headers["content-disposition"]
    assert calls == [("109", 2026, 1, 2, None)]


def test_exam_bank_file_needs_numbers():
    r = app_client().get(f"/{SECRET}/files/exam-bank", params={"course": "109", "year": "x"})
    assert r.status_code == 400


def test_exam_bank_errors_are_plain_text(monkeypatch):
    def not_found(*args):
        raise ValueError("No exam bank file for 109")

    monkeypatch.setattr(server.exam_bank, "open_file", not_found)
    r = app_client().get(f"/{SECRET}/files/exam-bank",
                         params={"course": "109", "year": "2026", "semester": "1", "moed": "1"})
    assert r.status_code == 400
    assert "No exam bank file" in r.text


def test_moodle_file_is_sent_unchanged(moodle):
    route = moodle.router.get(url__regex=r"^https://moodle\.test/2026/webservice/pluginfile\.php/.*").mock(
        return_value=httpx.Response(200, content=PDF, headers={"content-type": "application/pdf"}))
    url = "https://moodle.test/2026/pluginfile.php/5/mod_assign/introattachment/0/%D7%AA%D7%A8%D7%92%D7%99%D7%9C.pdf"
    r = app_client().get(f"/{SECRET}/files/moodle", params={"url": url})
    assert r.status_code == 200
    assert r.content == PDF
    assert r.headers["content-type"] == "application/pdf"
    assert "filename*=UTF-8''%D7%AA%D7%A8%D7%92%D7%99%D7%9C.pdf" in r.headers["content-disposition"]
    assert route.calls.last.request.url.params["token"] == "token-2026"


def test_moodle_file_only_from_own_site(moodle):
    r = app_client().get(f"/{SECRET}/files/moodle", params={"url": "https://example.com/pluginfile.php/1/x.pdf"})
    assert r.status_code == 400
    assert "Only links to your Moodle site" in r.text


def test_moodle_file_error_from_moodle(moodle):
    moodle.router.get(url__regex=r"^https://moodle\.test/2026/webservice/pluginfile\.php/.*").mock(
        return_value=httpx.Response(200, json={"error": "Sorry, the requested file could not be found"}))
    r = app_client().get(f"/{SECRET}/files/moodle",
                         params={"url": "https://moodle.test/2026/pluginfile.php/5/x/0/gone.pdf"})
    assert r.status_code == 502
    assert "could not be found" in r.text


def test_files_need_the_secret():
    r = app_client().get(f"/{'x' * 32}/files/exam-bank", params={"course": "109"})
    assert r.status_code == 404
