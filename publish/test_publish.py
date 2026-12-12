"""Offline tests: every platform call is answered by a fake. Run: python3 -m unittest publish/test_publish.py"""
import contextlib
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("publish_script", Path(__file__).with_name("publish.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

UTC = dt.timezone.utc


class FakeHttp(P.Http):
    """Answers requests from a list of (method, url-substring, status, headers, body)."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def send(self, method, url, headers=None, body=None, timeout=300):
        self.calls.append((method, url, headers or {}, body))
        for m, frag, status, h, b in self.routes:
            if m == method and frag in url:
                return status, h, json.dumps(b).encode() if not isinstance(b, bytes) else b
        raise AssertionError(f"unexpected request {method} {url}")

    def bodies(self, frag):
        return [json.loads(b) for m, u, h, b in self.calls if frag in u and b and b[:1] == b"{"]


YT_ROUTES = [
    ("POST", "oauth2.googleapis.com/token", 200, {}, {"access_token": "yt-access"}),
    ("GET", "youtube/v3/channels", 200, {}, {"items": [{"id": "UC_geo", "snippet": {"title": "Map Says So"},
                                                         "contentDetails": {"relatedPlaylists": {"uploads": "UU_geo"}}}]}),
    ("GET", "youtube/v3/playlistItems", 200, {}, {"items": []}),
    ("POST", "upload/youtube/v3/videos", 200, {"Location": "https://upload.example/session1"}, {}),
    ("PUT", "upload.example/session1", 200, {}, {"id": "VID123"}),
]
IG_ROUTES = [
    ("GET", "/me?fields=user_id,username", 200, {}, {"user_id": "1789", "username": "mapsaysso"}),
    ("GET", "/1789/media?fields", 200, {}, {"data": []}),
    ("POST", "/1789/media_publish", 200, {}, {"id": "IGMEDIA9"}),
    ("POST", "/1789/media", 200, {}, {"id": "CONT1"}),
    ("GET", "/CONT1?fields=status_code", 200, {}, {"status_code": "FINISHED"}),
    ("GET", "/IGMEDIA9?fields=permalink", 200, {}, {"permalink": "https://instagram.com/reel/x"}),
]
TT_ROUTES = [
    ("POST", "v2/oauth/token", 200, {}, {"access_token": "tt-access", "refresh_token": "tt-refresh",
                                          "open_id": "OPEN1"}),
    ("POST", "inbox/video/init", 200, {}, {"data": {"publish_id": "PUB1", "upload_url": "https://tt.example/up"},
                                            "error": {"code": "ok"}}),
    ("PUT", "tt.example/up", 201, {}, b""),
]
SECRETS = {"YT_CLIENT_ID": "c", "YT_CLIENT_SECRET": "s", "YT_REFRESH_TOKEN": "r",
           "IG_ACCESS_TOKEN": "IGtoken", "TIKTOK_CLIENT_KEY": "k", "TIKTOK_CLIENT_SECRET": "s",
           "TIKTOK_REFRESH_TOKEN": "tt-refresh"}
CONFIG = {"channel": "Test", "timezone": "Europe/Berlin", "language": "en",
          "youtube": {"channel_id": "UC_geo", "category_id": "27"},
          "instagram": {"username": "mapsaysso", "user_id": "", "api_version": "v27.0"},
          "tiktok": {"open_id": "OPEN1"}}


@contextlib.contextmanager
def fake_public_url(path):
    yield "https://fake.trycloudflare.com/video.mp4"


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "videos").mkdir()
        self.video = self.root / "v.mp4"
        self.video.write_bytes(b"x" * 1000)
        patches = [mock.patch.object(P, "ROOT", self.root), mock.patch.dict(P.CONFIG, CONFIG),
                   mock.patch.object(P.time, "sleep", lambda s: None),
                   mock.patch.object(P, "serve_publicly", fake_public_url),
                   mock.patch.dict(os.environ, SECRETS), mock.patch.dict(os.environ, {"GITHUB_ACTIONS": ""})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.root)

    def add_post(self, slug="nemo", **over):
        post = {"approved": True, "publish_at": "2026-11-20 19:00",
                "youtube": {"title": "The Loneliest Place", "description": "d", "tags": ["a", "b c"]},
                "instagram": {"caption": "cap #geo", "thumb_offset_ms": 3750},
                "tiktok": {"caption": "cap"}}
        post.update(over)
        d = self.root / "videos" / slug
        d.mkdir(exist_ok=True)
        (d / "post.json").write_text(json.dumps(post))
        return d

    def state(self, slug="nemo"):
        f = self.root / "videos" / slug / "published.json"
        return json.loads(f.read_text()) if f.exists() else {}

    def run_at(self, when, routes):
        http = FakeHttp(routes)
        fails = P.run(http=http, now=when, fetch=lambda slug, post: self.video)
        return http, fails


BEFORE = dt.datetime(2026, 11, 20, 12, 0, tzinfo=UTC)   # 13:00 Berlin, before the slot
AFTER = dt.datetime(2026, 11, 20, 18, 5, tzinfo=UTC)    # 19:05 Berlin, after the slot


class PlanningTests(Base):
    def test_local_time_is_read_in_config_timezone(self):
        self.assertEqual(P.iso_utc(P.parse_when("2026-11-20 19:00")), "2026-11-20T18:00:00Z")
        self.assertEqual(P.iso_utc(P.parse_when("2026-07-20 19:00")), "2026-07-20T17:00:00Z")  # summer time

    def test_unapproved_posts_are_never_touched(self):
        self.add_post(approved=False)
        http, fails = self.run_at(AFTER, [])
        self.assertEqual(http.calls, [])
        self.assertEqual(fails, 0)

    def test_validation_catches_bad_fields(self):
        errs = P.validate("x", {"publish_at": "tomorrow", "youtube": {"title": "a" * 101}})
        self.assertEqual(len(errs), 2)
        errs = P.validate("x", {"publish_at": "2026-11-20 19:00",
                                "youtube": {"title": "ok", "tags": ["x" * 300, "y" * 300]}})
        self.assertIn("500", errs[0])


class FlowTests(Base):
    def test_before_slot_only_youtube_is_scheduled(self):
        self.add_post()
        http, fails = self.run_at(BEFORE, YT_ROUTES + IG_ROUTES + TT_ROUTES)
        self.assertEqual(fails, 0)
        meta = http.bodies("upload/youtube/v3/videos")[0]
        self.assertEqual(meta["status"]["privacyStatus"], "private")
        self.assertEqual(meta["status"]["publishAt"], "2026-11-20T18:00:00Z")
        self.assertEqual(meta["snippet"]["categoryId"], "27")
        s = self.state()
        self.assertTrue(s["youtube"]["done"])
        self.assertEqual(s["youtube"]["id"], "VID123")
        self.assertNotIn("instagram", s)
        self.assertFalse(any("graph.instagram.com" in c[1] for c in http.calls))

    def test_after_slot_instagram_and_tiktok_go_and_nothing_repeats(self):
        self.add_post()
        self.run_at(BEFORE, YT_ROUTES)
        http, fails = self.run_at(AFTER, YT_ROUTES + IG_ROUTES + TT_ROUTES)
        self.assertEqual(fails, 0)
        s = self.state()
        self.assertTrue(all(s[p]["done"] for p in ("youtube", "instagram", "tiktok")))
        self.assertFalse(any("upload/youtube" in c[1] for c in http.calls), "YouTube uploaded twice")
        ig = http.bodies("/1789/media")[0]
        self.assertEqual(ig["media_type"], "REELS")
        self.assertEqual(ig["video_url"], "https://fake.trycloudflare.com/video.mp4")
        self.assertEqual(ig["thumb_offset"], 3750)
        init = http.bodies("inbox/video/init")[0]["source_info"]
        self.assertEqual((init["video_size"], init["chunk_size"], init["total_chunk_count"]), (1000, 1000, 1))
        put = [c for c in http.calls if c[0] == "PUT" and "tt.example" in c[1]][0]
        self.assertEqual(put[2]["Content-Range"], "bytes 0-999/1000")
        http2, _ = self.run_at(AFTER, [])
        self.assertEqual(http2.calls, [], "a finished post was touched again")

    def test_business_token_uploads_file_directly(self):
        self.add_post(youtube=None, tiktok=None)
        routes = [
            ("GET", "graph.facebook.com/v27.0/1789?fields=id,username", 200, {}, {"id": "1789", "username": "mapsaysso"}),
            ("GET", "/1789/media?fields", 200, {}, {"data": []}),
            ("POST", "/1789/media_publish", 200, {}, {"id": "IGMEDIA9"}),
            ("POST", "graph.facebook.com/v27.0/1789/media", 200, {}, {"id": "CONT1", "uri": "https://rupload.facebook.com/ig-api-upload/v27.0/CONT1"}),
            ("POST", "rupload.facebook.com", 200, {}, {"success": True}),
            ("GET", "/CONT1?fields=status_code", 200, {}, {"status_code": "FINISHED"}),
            ("GET", "/IGMEDIA9?fields=permalink", 200, {}, {"permalink": "https://instagram.com/reel/x"}),
        ]
        with mock.patch.dict(os.environ, {"IG_ACCESS_TOKEN": "EAAbusiness"}), \
             mock.patch.dict(P.CONFIG["instagram"], {"user_id": "1789"}), \
             mock.patch.object(P, "serve_publicly", side_effect=AssertionError("no tunnel needed")):
            http, fails = self.run_at(AFTER, routes)
        self.assertEqual(fails, 0)
        body = http.bodies("graph.facebook.com/v27.0/1789/media")[0]
        self.assertEqual(body["upload_type"], "resumable")
        self.assertNotIn("video_url", body)
        up = [c for c in http.calls if "rupload" in c[1]][0]
        self.assertEqual((up[2]["offset"], up[2]["file_size"], up[2]["Authorization"]), ("0", "1000", "OAuth EAAbusiness"))
        self.assertEqual(up[3], b"x" * 1000)
        self.assertTrue(self.state()["instagram"]["done"])

    def test_business_token_without_user_id_is_refused(self):
        self.add_post(youtube=None, tiktok=None)
        with mock.patch.dict(os.environ, {"IG_ACCESS_TOKEN": "EAAbusiness"}), \
             mock.patch.dict(P.CONFIG["instagram"], {"user_id": ""}):
            http, fails = self.run_at(AFTER, [])
        self.assertEqual(fails, 1)
        self.assertIn("user_id", self.state()["instagram"]["last_error"])

    def test_past_publish_time_goes_public_immediately(self):
        self.add_post(instagram=None, tiktok=None)
        http, _ = self.run_at(AFTER, YT_ROUTES)
        self.assertEqual(http.bodies("upload/youtube/v3/videos")[0]["status"]["privacyStatus"], "public")

    def test_wrong_youtube_channel_is_refused(self):
        self.add_post(instagram=None, tiktok=None)
        routes = [r if "channels" not in r[1] else
                  ("GET", "youtube/v3/channels", 200, {}, {"items": [{"id": "UC_history", "snippet": {"title": "History"},
                   "contentDetails": {"relatedPlaylists": {"uploads": "UU_h"}}}]}) for r in YT_ROUTES]
        http, fails = self.run_at(AFTER, routes)
        self.assertEqual(fails, 1)
        self.assertFalse(any("upload/youtube" in c[1] for c in http.calls))
        self.assertIn("refusing", self.state()["youtube"]["last_error"])

    def test_wrong_instagram_account_is_refused(self):
        self.add_post(youtube=None, tiktok=None)
        routes = [("GET", "/me?fields", 200, {}, {"user_id": "5", "username": "history_shorts"})] + IG_ROUTES
        http, fails = self.run_at(AFTER, routes)
        self.assertEqual(fails, 1)
        self.assertFalse(any(c[0] == "POST" for c in http.calls))

    def test_existing_youtube_upload_is_recorded_not_duplicated(self):
        self.add_post(instagram=None, tiktok=None)
        routes = [r if "playlistItems" not in r[1] else
                  ("GET", "playlistItems", 200, {}, {"items": [{"snippet": {"title": "The Loneliest Place",
                   "resourceId": {"videoId": "OLD1"}}}]}) for r in YT_ROUTES]
        http, _ = self.run_at(AFTER, routes)
        self.assertFalse(any("upload/youtube" in c[1] for c in http.calls))
        self.assertEqual(self.state()["youtube"]["id"], "OLD1")

    def test_missing_secrets_skip_platform_without_failing(self):
        self.add_post(youtube=None, instagram=None)
        with mock.patch.dict(os.environ, {"TIKTOK_REFRESH_TOKEN": ""}):
            http, fails = self.run_at(AFTER, [])
        self.assertEqual(fails, 0)
        self.assertEqual(self.state(), {})

    def test_failures_stop_after_three_attempts(self):
        self.add_post(youtube=None, instagram=None)
        bad = [("POST", "v2/oauth/token", 400, {}, {"error": "invalid_grant"})]
        for _ in range(4):
            self.run_at(AFTER, bad)
        self.assertEqual(self.state()["tiktok"]["attempts"], 3)

    def test_rotated_tiktok_token_is_saved(self):
        self.add_post(youtube=None, instagram=None)
        routes = [("POST", "v2/oauth/token", 200, {}, {"access_token": "a", "refresh_token": "NEW", "open_id": "OPEN1"})]
        with mock.patch.object(P, "set_github_secret") as saved:
            self.run_at(AFTER, routes + TT_ROUTES[1:])
        saved.assert_called_once_with("TIKTOK_REFRESH_TOKEN", "NEW")

    def test_large_tiktok_video_is_chunked(self):
        self.video.write_bytes(b"x" * (70 * 1024 * 1024 + 5))
        self.add_post(youtube=None, instagram=None)
        http, _ = self.run_at(AFTER, TT_ROUTES)
        init = http.bodies("inbox/video/init")[0]["source_info"]
        self.assertEqual(init["total_chunk_count"], 7)
        ranges = [c[2]["Content-Range"] for c in http.calls if c[0] == "PUT"]
        self.assertEqual(len(ranges), 7)
        self.assertTrue(ranges[-1].endswith(f"-{70 * 1024 * 1024 + 4}/{70 * 1024 * 1024 + 5}"))


if __name__ == "__main__":
    unittest.main()
