"""Stage 07 navigation, scope enforcement and canonical projection regressions."""

import re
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
from frontend.access import CONTEXT_HEADER, COOKIE, SESSION_SECONDS, BrowserSessions
from frontend.catalog import AUDIENCE, CATALOG, Platform, platform_root
from frontend.views import badge

ORIGIN = "http://127.0.0.1:8000"
API = "/api/v1/workspace"
PEER = ("127.0.0.1", 50000)


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.settings = Settings(root, workspace_origin=ORIGIN)
        self.app = create_app(self.settings)
        self.client = self.enterContext(TestClient(self.app, base_url=ORIGIN, client=PEER))

    def grant(self, platform, role="operator", scope=None, purpose=None):
        audience, default = AUDIENCE[platform]
        principal = Principal(uuid4().hex, scope or uuid4().hex, audience, purpose or default, role)
        token = uuid4().hex + uuid4().hex
        with transaction(self.settings.database, write=True) as connection:
            provision(connection, principal, token)
        return principal, token

    def login(self, platform, grant, *, origin=ORIGIN, body=None):
        principal, token = grant
        response = self.client.post(
            f"{API}/session",
            headers={"Origin": origin},
            json=body
            if body is not None
            else {"platform": platform, "scope": principal.scope, "token": token},
        )
        if response.status_code == 200:
            page = self.client.get(response.json()["path"])
            match = re.search(
                r'<meta name="workspace-context" content="([a-f0-9]{32})">', page.text
            )
            self.assertIsNotNone(match)
            self.client.headers[CONTEXT_HEADER] = match[1]
        return response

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
        principal = Principal("actor", "scope", "control", "administration", "reader")
        with patch("frontend.access.monotonic", return_value=50):
            key = store.issue("unused", principal, None)
            self.assertEqual(store.get(key).principal, principal)
        with patch("frontend.access.monotonic", return_value=50 + SESSION_SECONDS):
            with self.assertRaises(Fault) as error:
                store.get(key)
            self.assertEqual(error.exception.status, 401)

    def test_context_requires_current_cookie_and_rejects_absent_or_duplicate_values(self):
        actor = self.grant(Platform.CONTROL, "administrator")
        self.assertEqual(self.login(Platform.CONTROL, actor).status_code, 200)
        page = self.client.get("/control")
        context = self.client.headers.pop(CONTEXT_HEADER)
        cookie = self.client.cookies.get(COOKIE)
        self.assertNotIn(actor[1], page.text)
        self.assertNotIn(cookie, page.text)
        self.assertNotEqual(context, cookie)
        path = f"{API}/control/context"
        bare = TestClient(self.app, base_url=ORIGIN, client=PEER)
        self.addCleanup(bare.close)
        self.assertEqual(bare.get(path, headers={CONTEXT_HEADER: context}).status_code, 401)
        for headers in ({}, {CONTEXT_HEADER: "1" * 32}, [(CONTEXT_HEADER, context)] * 2):
            response = self.client.get(path, headers=headers)
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.json()["error"]["code"], "workspace_context_stale")
        self.assertEqual(self.client.get(path, headers={CONTEXT_HEADER: context}).status_code, 204)
        self.assertEqual(self.client.get(f"{API}/control/readiness").status_code, 409)
        self.assertEqual(
            self.client.get(f"{API}/control/readiness", headers={CONTEXT_HEADER: context}).json(),
            {"status": "ready"},
        )

    def test_same_platform_tenant_switch_rotates_context_and_stale_logout_cannot_clear_it(self):
        first, second = self.grant(Platform.RESTAURANT), self.grant(Platform.RESTAURANT)
        second_id = self.session(second, "Second synthetic tenant")
        self.assertEqual(self.login(Platform.RESTAURANT, first).status_code, 200)
        stale = self.client.headers[CONTEXT_HEADER]
        old_cookie = self.client.cookies.get(COOKIE)
        self.assertEqual(self.login(Platform.RESTAURANT, second).status_code, 200)
        self.assertNotEqual(stale, self.client.headers[CONTEXT_HEADER])
        stale_headers = {CONTEXT_HEADER: stale}
        for path in (f"{API}/restaurant/overview", f"{API}/restaurant/records/session/{second_id}"):
            stale_read = self.client.get(path, headers=stale_headers)
            self.assertEqual(stale_read.status_code, 409)
            self.assertNotIn("Second synthetic tenant", stale_read.text)
        expired_cookie = TestClient(
            self.app, base_url=ORIGIN, client=PEER, cookies={COOKIE: old_cookie}
        )
        self.addCleanup(expired_cookie.close)
        self.assertEqual(
            expired_cookie.get(f"{API}/restaurant/context", headers=stale_headers).status_code, 401
        )
        refused = self.client.request(
            "DELETE", f"{API}/session", json={}, headers={**stale_headers, "Origin": ORIGIN}
        )
        self.assertEqual(refused.status_code, 409)
        view = self.client.get(f"{API}/restaurant/records/session/{second_id}")
        self.assertEqual(view.json()["label"], "Second synthetic tenant")

    def test_canonical_role_identity_or_scope_drift_invalidates_the_session(self):
        for change in ("role", "identity", "scope"):
            with self.subTest(change=change):
                original = self.grant(Platform.CONTROL, "administrator")
                replacement = self.grant(
                    Platform.CONTROL,
                    "reader",
                    scope=None if change == "scope" else original[0].scope,
                )
                self.assertEqual(self.login(Platform.CONTROL, original).status_code, 200)
                token_hash = sha256(original[1].encode()).hexdigest()
                with transaction(self.settings.database, write=True) as connection:
                    if change == "role":
                        connection.execute(
                            "UPDATE grants SET role='reader' WHERE token_sha256=?", (token_hash,)
                        )
                    elif change == "identity":
                        connection.execute(
                            "UPDATE grants SET identity_id=? WHERE token_sha256=?",
                            (replacement[0].identity, token_hash),
                        )
                    else:
                        connection.execute(
                            "UPDATE grants SET scope_id=? WHERE token_sha256=?",
                            (replacement[0].scope, token_hash),
                        )
                response = self.client.get(f"{API}/control/context")
                self.assertEqual(response.status_code, 409)
                self.assertEqual(response.json()["error"]["code"], "workspace_context_stale")
                self.assertEqual(self.client.get("/control/admin").status_code, 401)

    def test_session_rotation_during_a_projection_discards_its_results(self):
        actor = self.grant(Platform.CONTROL)
        self.session(actor, "Synthetic old result")
        self.assertEqual(self.login(Platform.CONTROL, actor).status_code, 200)
        cookie = self.client.cookies.get(COOKIE)
        from frontend.read_api import overview

        def rotate(records):
            value = overview(records)
            self.app.state.browser_sessions.issue(actor[1], actor[0], cookie)
            return value

        with patch("frontend.routes.read_api.overview", side_effect=rotate):
            response = self.client.get(f"{API}/control/overview")
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("Synthetic old result", response.text)

    def test_non_loopback_and_forwarded_transport_fail_closed_only_for_workspace_preview(self):
        actor = self.grant(Platform.CONTROL, "administrator")
        own_session = self.session(actor)
        login = {"platform": "control", "scope": actor[0].scope, "token": actor[1]}
        host = {"Host": "127.0.0.1:8000", "Origin": ORIGIN}
        self.assertEqual(self.login(Platform.CONTROL, actor).status_code, 200)
        local_context = self.client.headers[CONTEXT_HEADER]
        local_cookie = self.client.cookies.get(COOKIE)
        attempts = (
            (ORIGIN, ("192.0.2.42", 50000), host),
            (ORIGIN, ("192.0.2.42", 50000), {**host, "X-Forwarded-For": "127.0.0.1"}),
            ("http://192.0.2.80:8000", PEER, host),
            (ORIGIN, PEER, {**host, "Forwarded": "for=127.0.0.1"}),
        )
        for base_url, peer, headers in attempts:
            with self.subTest(base_url=base_url, peer=peer, forwarded=len(headers) > 2):
                client = TestClient(
                    self.app, base_url=base_url, client=peer, cookies={COOKIE: local_cookie}
                )
                self.addCleanup(client.close)
                refused = client.post(f"{API}/session", headers=headers, json=login)
                self.assertEqual(refused.status_code, 403)
                self.assertEqual(refused.json()["error"]["code"], "workspace_loopback_required")
                self.assertNotIn("Set-Cookie", refused.headers)
                disabled = client.get("/workspace/sign-in", headers=headers)
                self.assertEqual(disabled.status_code, 403)
                self.assertIn("Local workspace sign-in is unavailable", disabled.text)
                read = client.get(
                    f"{API}/control/context", headers={**headers, CONTEXT_HEADER: local_context}
                )
                self.assertEqual(read.status_code, 403)
                canonical_path = f"/api/v1/scopes/{actor[0].scope}/sessions/{own_session}"
                self.assertEqual(client.get(canonical_path, headers=headers).status_code, 401)
                confirmed = client.get(
                    canonical_path, headers={**headers, "Authorization": f"Bearer {actor[1]}"}
                )
                self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(self.client.get(f"{API}/control/context").status_code, 204)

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
        record_path = f"{API}/{{platform}}/records/{{kind}}/{{record_id}}"
        self.assertIn(record_path, paths)
        parameters = paths[record_path]["get"]["parameters"]
        self.assertTrue(any(p["name"] == CONTEXT_HEADER and p["required"] for p in parameters))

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
