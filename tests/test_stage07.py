"""Stage 07 navigation, scope enforcement and canonical projection regressions."""

import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import test_stage05_api
from fastapi.testclient import TestClient

from backend.access import Principal, provision
from backend.app import create_app
from backend.database import transaction
from backend.errors import Fault
from backend.settings import Settings
from frontend.access import COOKIE, SESSION_SECONDS, BrowserSessions
from frontend.catalog import AUDIENCE, CATALOG, Platform, platform_root
from frontend.views import badge

ORIGIN = "http://127.0.0.1:8000"
API = "/api/v1/workspace"


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.settings = Settings(root, workspace_origin=ORIGIN)
        self.app = create_app(self.settings)
        self.client = self.enterContext(TestClient(self.app, base_url=ORIGIN))

    def grant(self, platform, role="operator", scope=None, purpose=None):
        audience, default = AUDIENCE[platform]
        principal = Principal(uuid4().hex, scope or uuid4().hex, audience, purpose or default, role)
        token = uuid4().hex + uuid4().hex
        with transaction(self.settings.database, write=True) as connection:
            provision(connection, principal, token)
        return principal, token

    def login(self, platform, grant, *, origin=ORIGIN, body=None):
        principal, token = grant
        return self.client.post(
            f"{API}/session",
            headers={"Origin": origin},
            json=body
            if body is not None
            else {"platform": platform, "scope": principal.scope, "token": token},
        )

    def session(self, grant, label="Synthetic capture"):
        principal, token = grant
        response = self.client.post(
            f"/api/v1/scopes/{principal.scope}/sessions",
            json={"label": label},
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": uuid4().hex},
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def test_public_and_private_pages_deny_by_default(self):
        self.assertEqual(self.client.get("/").url.path, "/ai")
        for path in ("/ai", "/ai/research", "/ai/evolution"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIn("default-src 'none'", response.headers["Content-Security-Policy"])
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        for path in (
            "/control",
            "/control/models",
            "/control/admin",
            "/ai/studio",
            "/ai/inspect",
            f"/restaurants/{uuid4().hex}",
        ):
            self.assertEqual(self.client.get(path).status_code, 401, path)
        for platform in Platform:
            response = self.client.get(f"{API}/{platform}/overview")
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json()["error"]["code"], "authentication_required")

    def test_each_registered_route_has_active_navigation_and_semantic_main(self):
        for platform in Platform:
            grant = self.grant(
                platform, "administrator" if platform is Platform.CONTROL else "operator"
            )
            root = platform_root(platform, grant[0].scope)
            self.assertEqual(self.login(platform, grant).json(), {"path": root})
            for _, group in CATALOG[platform]:
                for page in group:
                    path = f"{root}/{page.slug}".rstrip("/")
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 200, path)
                    self.assertIn('<main id="main-content"', response.text)
                    self.assertEqual(response.text.count('aria-current="page"'), 1)
                    self.assertNotIn(grant[1], response.text)
        self.assertEqual(self.client.get("/control/missing").status_code, 404)

    def test_cookie_is_opaque_and_revocation_is_rechecked(self):
        grant = self.grant(Platform.CONTROL)
        response = self.login(Platform.CONTROL, grant)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("HttpOnly", response.headers["Set-Cookie"])
        self.assertIn("SameSite=strict", response.headers["Set-Cookie"])
        self.assertIn(f"Max-Age={SESSION_SECONDS}", response.headers["Set-Cookie"])
        self.assertNotIn(grant[1], response.headers["Set-Cookie"])
        self.assertEqual(self.client.get("/control").status_code, 200)
        with transaction(self.settings.database, write=True) as connection:
            connection.execute(
                "UPDATE grants SET active=0 WHERE token_sha256=?",
                (sha256(grant[1].encode()).hexdigest(),),
            )
        self.assertEqual(self.client.get("/control").status_code, 401)
        self.assertEqual(self.client.get(f"{API}/control/overview").status_code, 401)

    def test_login_and_logout_enforce_host_origin_and_strict_types(self):
        platform = Platform.RESEARCH
        grant = self.grant(platform)
        self.assertEqual(
            self.login(platform, grant, origin="https://foreign.example").status_code, 403
        )
        forgery = self.client.post(
            f"{API}/session",
            headers={"Host": "foreign.example", "Origin": ORIGIN},
            json={"platform": platform, "scope": grant[0].scope, "token": grant[1]},
        )
        self.assertEqual(forgery.status_code, 403)
        self.assertEqual(
            self.login(
                platform,
                grant,
                body={"platform": 1, "scope": grant[0].scope, "token": grant[1], "extra": True},
            ).status_code,
            422,
        )
        self.assertEqual(self.login(platform, grant).status_code, 200)
        key = self.client.cookies.get(COOKIE)
        self.assertEqual(self.login(platform, grant).status_code, 200)
        self.assertNotEqual(key, self.client.cookies.get(COOKIE))
        self.assertEqual(
            self.client.request(
                "DELETE", f"{API}/session", headers={"Origin": "https://foreign.example"}, json={}
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/ai/studio").status_code, 200)
        self.assertEqual(
            self.client.request(
                "DELETE", f"{API}/session", headers={"Origin": ORIGIN}, json={}
            ).status_code,
            204,
        )
        self.assertEqual(self.client.get("/ai/studio").status_code, 401)
        with self.assertRaisesRegex(ValueError, "exact local HTTP origin"):
            Settings(self.settings.root, workspace_origin="https://example.org")

    def test_browser_sessions_expire(self):
        store = BrowserSessions()
        with patch("frontend.access.monotonic", return_value=50):
            key = store.issue("unused", "scope", None)
            self.assertEqual(store.get(key).scope, "scope")
        with patch("frontend.access.monotonic", return_value=50 + SESSION_SECONDS):
            with self.assertRaises(Fault) as error:
                store.get(key)
            self.assertEqual(error.exception.status, 401)

    def test_restaurant_scope_never_resolves_research_or_another_tenant(self):
        owner = self.grant(Platform.RESTAURANT)
        other = self.grant(Platform.RESTAURANT)
        private = self.grant(Platform.RESEARCH)
        own, foreign, research = (self.session(actor) for actor in (owner, other, private))
        self.assertEqual(self.login(Platform.RESTAURANT, owner).status_code, 200)
        view = f"{API}/restaurant/records/session"
        self.assertEqual(
            self.client.get(f"{view}/{own}").json()["processing_status"], "capture_only"
        )
        for identifier in (research, foreign):
            self.assertEqual(self.client.get(f"{view}/{identifier}").status_code, 404)
        for path in (
            "/control",
            "/ai/experiments",
            f"{API}/control/overview",
            f"{API}/restaurant/records/model/{own}",
        ):
            self.assertEqual(self.client.get(path).status_code, 403, path)
        self.assertEqual(self.client.get(f"/restaurants/{other[0].scope}/capture").status_code, 404)
        self.assertEqual(self.login(Platform.CONTROL, owner).status_code, 403)

    def test_ordinary_control_role_and_locked_test_are_denied(self):
        ordinary = self.grant(Platform.CONTROL, "reader")
        self.assertEqual(self.login(Platform.CONTROL, ordinary).status_code, 200)
        page = self.client.get("/control")
        self.assertNotIn('href="/control/admin"', page.text)
        self.assertEqual(self.client.get("/control/admin").status_code, 403)
        self.assertEqual(self.client.get("/control/backup").status_code, 403)
        locked = self.grant(Platform.CONTROL, "custodian", purpose="locked_test")
        self.assertEqual(self.login(Platform.CONTROL, locked).status_code, 403)

    def test_owned_projection_and_bounded_overview(self):
        owner = self.grant(Platform.CONTROL)
        colleague = self.grant(Platform.CONTROL, scope=owner[0].scope)
        admin = self.grant(Platform.CONTROL, "administrator", scope=owner[0].scope)
        self.assertEqual(self.login(Platform.CONTROL, owner).status_code, 200)
        empty = self.client.get(f"{API}/control/overview")
        self.assertEqual(empty.json(), {"source": "scoped_development", "sessions": []})
        foreign = self.session(colleague, "Other member")
        ids = {self.session(owner, str(index)) for index in range(7)}
        summary = self.client.get(f"{API}/control/overview").json()
        self.assertEqual(len(summary["sessions"]), 6)
        self.assertTrue({row["id"] for row in summary["sessions"]} <= ids)
        self.assertEqual(
            self.client.get(f"{API}/control/records/session/{foreign}").status_code, 404
        )
        self.assertEqual(self.login(Platform.CONTROL, admin).status_code, 200)
        result = self.client.get(f"{API}/control/records/session/{foreign}")
        self.assertEqual(set(result.json()), {"kind", "id", "label", "status", "processing_status"})
        self.assertEqual(result.json()["processing_status"], "awaiting_capture")

    def test_canonical_model_configuration_and_job_reads(self):
        actor = self.grant(Platform.CONTROL, "administrator")
        session = self.session(actor)
        canonical = test_stage05_api.APITests()
        canonical.actor, canonical.scope, canonical.client = actor, actor[0].scope, self.client
        _, _, job = canonical.pinned_job(session)
        self.assertEqual(self.login(Platform.CONTROL, actor).status_code, 200)
        prefix = f"{API}/control/records"
        job_view = self.client.get(f"{prefix}/job/{job}").json()
        self.assertEqual(job_view["session_id"], session)
        model = self.client.get(f"{prefix}/model/{job_view['model_id']}").json()
        config = self.client.get(f"{prefix}/configuration/{job_view['config_id']}").json()
        self.assertEqual(set(model), {"kind", "id", "model_key", "model_revision"})
        self.assertEqual(set(config), {"kind", "id", "profile_id", "revision"})
        self.assertEqual(config["revision"], "1")
        self.assertEqual(self.client.get(f"{prefix}/evidence/{job}").status_code, 422)
        self.assertEqual(self.client.get(f"{prefix}/session/invalid").status_code, 422)
        paths = self.client.get("/openapi.json").json()["paths"]
        self.assertIn(f"{API}/{{platform}}/records/{{kind}}/{{record_id}}", paths)

    def test_result_returns_structural_status_without_private_evidence_or_artifacts(self):
        actor = self.grant(Platform.CONTROL, "administrator")
        canonical = test_stage05_api.APITests()
        canonical.actor, canonical.scope, canonical.client = actor, actor[0].scope, self.client
        session = self.session(actor)
        first = canonical.transition(canonical.capture(session), canonical.initial(session))
        canonical.success(canonical.save_revision(first))
        preview = canonical.transition(canonical.capture(session, 2), first.after, preview=True)
        canonical.success(canonical.save_revision(preview))
        geometry = preview.after.geometry.value.identifier
        result = canonical.success(
            canonical.request(
                "POST",
                "/results",
                body={"session_id": session, "revision": 2, "artifact_id": geometry},
            )
        )
        self.assertEqual(self.login(Platform.CONTROL, actor).status_code, 200)
        path = f"{API}/control/records/result/{result['id']}"
        response = self.client.get(path)
        self.assertEqual(
            response.json(),
            {
                "kind": "result",
                "id": result["id"],
                "session_id": session,
                "revision": "2",
                "evidence_status": "staged",
            },
        )
        self.assertNotIn(geometry, response.text)
        other = self.grant(Platform.CONTROL, "administrator")
        self.assertEqual(self.login(Platform.CONTROL, other).status_code, 200)
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_public_customer_and_qr_pages_expose_no_records(self):
        key = uuid4().hex
        for path in (
            f"/menu/{key}",
            f"/menu/{key}/ar/{key}",
            f"/menu/{key}/orders",
            f"/r/level/{key}",
            f"/r/result/{key}",
        ):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200)
            self.assertIn("Unavailable", page.text)
            self.assertNotIn(key, page.text)
            self.assertNotIn('id="workspace-nav"', page.text)
            self.assertNotIn("data-lookup", page.text)

    def test_component_escapes_text_and_static_assets_are_served(self):
        self.assertIn("&lt;script&gt;", badge("<script>"))
        for asset in ("workspace.css", "workspace.js", "api.js"):
            response = self.client.get(f"/workspace-static/{asset}")
            self.assertEqual(response.status_code, 200, asset)
            self.assertNotIn("text/html", response.headers["Content-Type"])
