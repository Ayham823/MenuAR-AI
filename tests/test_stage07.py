"""Local workspace navigation, fixed-grant isolation and canonical projection tests."""

import re
import unittest
from dataclasses import replace
from hashlib import sha256
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import test_stage05_api
from fastapi.testclient import TestClient

from backend.access import Principal, provision
from backend.app import create_app, prepare
from backend.database import transaction
from backend.settings import Settings, WorkspaceGrant
from frontend.access import CONTEXT_HEADER, LocalWorkspace
from frontend.catalog import (
    AUDIENCE,
    CATALOG,
    CONTROL_ALIASES,
    CONTROL_MOVED,
    RESEARCH_ALIASES,
    SECTIONS,
    Platform,
    platform_root,
)
from frontend.read_api import overview
from frontend.views import badge

ORIGIN = "http://127.0.0.1:8000"
API = "/api/v1/workspace"
PEER = ("127.0.0.1", 50000)


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        base = Settings(Path(self.enterContext(TemporaryDirectory())))
        prepare(base)
        self.settings = base
        self.readers, self.writers = {}, {}
        for platform, (audience, purpose) in AUDIENCE.items():
            reader = self.grant(audience, purpose, "reader")
            self.readers[platform] = reader
            actor = reader[0]
            self.writers[platform] = self.grant(
                audience, purpose, "operator", scope=actor.scope, identity=actor.identity
            )
        self.settings = replace(
            base,
            workspace_origin=ORIGIN,
            workspace_research=self.configured(Platform.RESEARCH),
            workspace_control=self.configured(Platform.CONTROL),
        )
        self.app = create_app(self.settings)
        self.client = self.enterContext(TestClient(self.app, base_url=ORIGIN, client=PEER))

    def configured(self, platform):
        actor, token = self.readers[platform]
        return WorkspaceGrant(actor.scope, token)

    def grant(self, audience, purpose, role, *, scope=None, identity=None):
        actor = Principal(identity or uuid4().hex, scope or uuid4().hex, audience, purpose, role)
        token = uuid4().hex + uuid4().hex
        with transaction(self.settings.database, write=True) as connection:
            provision(connection, actor, token)
        return actor, token

    def session(self, grant, label="Synthetic capture"):
        actor, token = grant
        response = self.client.post(
            f"/api/v1/scopes/{actor.scope}/sessions",
            json={"label": label},
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": uuid4().hex},
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def bind(self, platform):
        response = self.client.get(platform_root(platform))
        self.assertEqual(response.status_code, 200, response.text)
        match = re.search(
            r'<meta name="workspace-context" content="([a-f0-9]{32})">', response.text
        )
        self.assertIsNotNone(match)
        self.client.headers[CONTEXT_HEADER] = match[1]
        return match[1]

    def test_workspaces_require_explicit_local_enablement(self):
        candidates = (
            Settings(self.settings.root),
            replace(self.settings, workspace_origin=None),
            replace(self.settings, workspace_control=None),
        )
        for settings in candidates:
            with (
                self.subTest(settings=settings),
                TestClient(create_app(settings), base_url=ORIGIN, client=PEER) as client,
            ):
                self.assertEqual(client.get("/").url.path, "/ai")
                for path in ("/ai", "/ai/research", "/ai/evolution", "/control", "/control/models"):
                    page = client.get(path)
                    self.assertEqual(page.status_code, 503, path)
                    self.assertNotIn('name="workspace-context"', page.text)
                    self.assertNotIn('id="workspace-nav"', page.text)
                for platform in Platform:
                    self.assertEqual(client.get(f"{API}/{platform}/overview").status_code, 503)
                self.assertEqual(client.get("/health/ready").status_code, 200)

    def test_each_registered_route_has_active_navigation_and_semantic_main(self):
        sections = [section.path for section in SECTIONS]
        for platform in Platform:
            root = platform_root(platform)
            for _, group in CATALOG[platform]:
                for page in group:
                    path = f"{root}/{page.slug}".rstrip("/")
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 200, path)
                    self.assertIn('<main id="main-content"', response.text)
                    self.assertEqual(response.text.count('aria-current="page"'), 1)
                    menu = response.text.split('id="workspace-nav"', 1)[1].split("</nav>", 1)[0]
                    self.assertEqual(re.findall(r'<a href="([^"]+)"', menu), sections, path)
                    self.assertIn("default-src 'none'", response.headers["Content-Security-Policy"])
                    self.assertEqual(response.headers["Cache-Control"], "no-store")
                    self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
                    self.assertNotIn("Set-Cookie", response.headers)
        self.assertEqual(self.client.get("/control/missing").status_code, 404)

    def test_earlier_addresses_open_the_page_that_now_holds_them(self):
        for root, aliases in (("/ai", RESEARCH_ALIASES), ("/control", CONTROL_ALIASES)):
            for old, new in aliases.items():
                page = self.client.get(f"{root}/{old}", follow_redirects=False)
                self.assertEqual(page.status_code, 200, old)
                current = self.client.get(f"{root}/{new}".rstrip("/")).text
                heading = re.search(r"<h1.*?</h1>", current)[0]
                self.assertIn(heading, page.text, old)
        for old, address in CONTROL_MOVED.items():
            page = self.client.get(f"/control/{old}", follow_redirects=False)
            self.assertEqual((page.status_code, page.headers["Location"]), (307, address))
            self.assertIn("default-src 'none'", page.headers["Content-Security-Policy"])
            self.assertEqual(self.client.get(f"/control/{old}").status_code, 200)
        with TestClient(
            create_app(Settings(self.settings.root)), base_url=ORIGIN, client=PEER
        ) as disabled:
            # A moved page checks access before it names another address.
            for path in ("/control/evolution", "/ai/generate", "/ai/playground/runs"):
                page = disabled.get(path, follow_redirects=False)
                self.assertEqual(page.status_code, 503, path)
                self.assertNotIn('id="workspace-nav"', page.text)

    def test_every_internal_link_and_anchor_resolves(self):
        texts = {
            page.path: self.client.get(page.path).text
            for section in SECTIONS
            for page in section.pages
        }
        index = self.client.get("/ai/search-index").json()
        links = {item["url"] for group in index.values() for item in group if "url" in item}
        for text in texts.values():
            links.update(re.findall(r'<a\b[^>]*\shref="(/[^"]*)"', text))
        self.assertGreater(len(links), 100)
        for link in sorted(links):
            address, _, anchor = unescape(link).partition("#")
            with self.subTest(link):
                if address not in texts:
                    response = self.client.get(address)
                    self.assertEqual(response.status_code, 200)
                    texts[address] = response.text
                if anchor:
                    self.assertIn(f'id="{anchor}"', texts[address])

    def test_grouping_pages_keeps_each_workspace_context(self):
        contexts = {platform: self.bind(platform) for platform in Platform}
        for section in SECTIONS:
            for page in section.pages:
                found = re.findall(
                    r'<meta name="workspace-context" content="([a-f0-9]{32})">',
                    self.client.get(page.path).text,
                )
                self.assertEqual(found, [contexts[page.platform]], page.path)

    def test_search_index_needs_the_read_grant_and_holds_committed_records_only(self):
        for root in ("/ai", "/control"):
            response = self.client.get(f"{root}/search-index")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            index = response.json()
            self.assertEqual(set(index), {"actions", "pages", "records"})
            self.assertEqual(
                [item["url"] for item in index["pages"]],
                [page.path for section in SECTIONS for page in section.pages],
            )
            for actor, token in self.readers.values():
                self.assertNotIn(actor.scope, response.text)
                self.assertNotIn(token, response.text)
        rejected = self.client.get("/ai/search-index", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(rejected.status_code, 403)
        with TestClient(
            create_app(Settings(self.settings.root)), base_url=ORIGIN, client=PEER
        ) as disabled:
            self.assertEqual(disabled.get("/control/search-index").status_code, 503)

    def test_no_browser_credentials_are_issued_or_rendered(self):
        for platform, (actor, token) in self.readers.items():
            self.bind(platform)
            page = self.client.get(platform_root(platform))
            response = self.client.get(f"{API}/{platform}/overview")
            self.assertNotIn("Set-Cookie", response.headers)
            for value in (actor.scope, actor.identity, token):
                self.assertNotIn(value, page.text)
                self.assertNotIn(value, response.text)
            for text in ('type="password"', "Sign in", "Sign out", "scope-id"):
                self.assertNotIn(text, page.text)
        self.assertEqual(len(self.client.cookies), 0)

    def test_exact_origin_listener_port_and_browser_site_are_checked(self):
        self.bind(Platform.RESEARCH)
        for headers in (
            {"Origin": "http://localhost:8000"},
            {"Host": "localhost:8000"},
            {"Sec-Fetch-Site": "same-site"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            self.assertEqual(self.client.get("/ai", headers=headers).status_code, 403)
        client = TestClient(self.app, base_url="http://127.0.0.1:8001", client=PEER)
        self.addCleanup(client.close)
        self.assertEqual(client.get("/ai", headers={"Host": "127.0.0.1:8000"}).status_code, 403)
        self.assertEqual(
            self.client.get(
                "/ai", headers={"Origin": ORIGIN, "Sec-Fetch-Site": "same-origin"}
            ).status_code,
            200,
        )
        with self.assertRaisesRegex(ValueError, "exact local HTTP origin"):
            replace(self.settings, workspace_origin="http://192.0.2.60:8000")

    def test_context_requires_fixed_workspace_and_rejects_absent_or_duplicate_values(self):
        research = self.bind(Platform.RESEARCH)
        control = self.bind(Platform.CONTROL)
        self.assertNotEqual(research, control)
        self.client.headers.pop(CONTEXT_HEADER)
        url = f"{API}/control/context"
        for headers in (
            {},
            {CONTEXT_HEADER: "1" * 32},
            {CONTEXT_HEADER: research},
            [(CONTEXT_HEADER, control)] * 2,
        ):
            response = self.client.get(url, headers=headers)
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.json()["error"]["code"], "workspace_context_stale")
        self.assertEqual(self.client.get(url, headers={CONTEXT_HEADER: control}).status_code, 204)
        self.assertEqual(self.client.get(f"{API}/control/readiness").status_code, 409)
        self.assertEqual(
            self.client.get(f"{API}/control/readiness", headers={CONTEXT_HEADER: control}).json(),
            {"status": "ready"},
        )

    def test_restart_rotates_both_contexts_and_open_tabs_stay_isolated(self):
        old = {platform: self.bind(platform) for platform in Platform}
        self.app.state.local_workspace = LocalWorkspace(self.app.state.service)
        for platform in Platform:
            current = self.bind(platform)
            self.assertNotEqual(old[platform], current)
            route = f"{API}/{platform}/context"
            self.assertEqual(
                self.client.get(route, headers={CONTEXT_HEADER: old[platform]}).status_code, 409
            )
            self.assertEqual(self.client.get(route).status_code, 204)

    def test_canonical_role_identity_scope_or_revocation_drift_invalidates_the_binding(self):
        actor, token = self.readers[Platform.CONTROL]
        original = (actor.role, actor.identity, actor.scope, 1)
        sibling, _ = self.grant("control", "administration", "reader")
        token_hash = sha256(token.encode()).hexdigest()
        cases = (
            ("role", ("operator", actor.identity, actor.scope, 1)),
            ("identity", (actor.role, sibling.identity, actor.scope, 1)),
            ("scope", (actor.role, actor.identity, sibling.scope, 1)),
            ("revocation", (actor.role, actor.identity, actor.scope, 0)),
        )
        for change, updated in cases:
            with self.subTest(change=change):
                self.app.state.local_workspace = LocalWorkspace(self.app.state.service)
                self.bind(Platform.CONTROL)
                sql = "UPDATE grants SET role=?, identity_id=?, scope_id=?, active=? WHERE token_sha256=?"
                try:
                    with transaction(self.settings.database, write=True) as connection:
                        connection.execute(sql, (*updated, token_hash))
                    view = self.client.get(f"{API}/control/context")
                    self.assertEqual(view.status_code, 409)
                    self.assertEqual(view.json()["error"]["code"], "workspace_context_stale")
                    self.assertEqual(self.client.get("/control").status_code, 503)
                    self.assertEqual(self.client.get("/ai").status_code, 200)
                finally:
                    with transaction(self.settings.database, write=True) as connection:
                        connection.execute(sql, (*original, token_hash))
                self.assertEqual(self.client.get("/control").status_code, 503)

    def test_context_invalidation_during_a_projection_discards_its_results(self):
        self.session(self.writers[Platform.CONTROL], "Synthetic old result")
        self.bind(Platform.CONTROL)

        def invalidate(records):
            value = overview(records)
            self.app.state.local_workspace.invalidate(Platform.CONTROL)
            return value

        with patch("frontend.routes.read_api.overview", side_effect=invalidate):
            response = self.client.get(f"{API}/control/overview")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("Synthetic old result", response.text)

    def test_non_loopback_and_forwarded_transport_fail_closed_only_for_workspace_preview(self):
        actor, token = self.writers[Platform.CONTROL]
        own = self.session((actor, token))
        context = self.bind(Platform.CONTROL)
        host = {"Host": "127.0.0.1:8000", "Origin": ORIGIN}
        attempts = (
            (ORIGIN, ("192.0.2.42", 50000), host),
            (ORIGIN, ("192.0.2.42", 50000), {**host, "X-Forwarded-For": "127.0.0.1"}),
            ("http://192.0.2.80:8000", PEER, host),
            (ORIGIN, PEER, {**host, "Forwarded": "for=127.0.0.1"}),
        )
        for base_url, peer, headers in attempts:
            with self.subTest(base_url=base_url, peer=peer, forwarded=len(headers) > 2):
                client = TestClient(self.app, base_url=base_url, client=peer)
                self.addCleanup(client.close)
                self.assertEqual(client.get("/control", headers=headers).status_code, 403)
                denied = client.get(
                    f"{API}/control/context", headers={**headers, CONTEXT_HEADER: context}
                )
                self.assertEqual(denied.status_code, 403)
                self.assertEqual(denied.json()["error"]["code"], "workspace_loopback_required")
                canonical = f"/api/v1/scopes/{actor.scope}/sessions/{own}"
                self.assertEqual(client.get(canonical, headers=headers).status_code, 401)
                self.assertEqual(
                    client.get(
                        canonical, headers={**headers, "Authorization": f"Bearer {token}"}
                    ).status_code,
                    200,
                )
        self.assertEqual(self.client.get(f"{API}/control/context").status_code, 204)

    def test_server_rejects_non_reader_restaurant_locked_test_and_misbound_grants(self):
        commercial = self.grant("restaurant", "restaurant", "reader")
        locked = self.grant("control", "locked_test", "custodian")
        cases = (
            self.writers[Platform.CONTROL],
            self.readers[Platform.RESEARCH],
            commercial,
            locked,
        )
        for actor, token in cases:
            with self.subTest(audience=actor.audience, purpose=actor.purpose, role=actor.role):
                settings = replace(
                    self.settings, workspace_control=WorkspaceGrant(actor.scope, token)
                )
                with TestClient(create_app(settings), base_url=ORIGIN, client=PEER) as client:
                    self.assertEqual(client.get("/control").status_code, 503)
                    self.assertEqual(client.get("/ai").status_code, 503)

    def test_incomplete_or_mismatched_grant_configuration_leaves_canonical_reads_available(self):
        writer = self.writers[Platform.RESEARCH]
        identifier = self.session(writer)
        research = self.configured(Platform.RESEARCH)
        control = self.configured(Platform.CONTROL)
        self.assertNotIn(research.token, repr(self.settings))
        for changed in (
            research,
            WorkspaceGrant(control.scope, research.token),
            WorkspaceGrant(control.scope, uuid4().hex + uuid4().hex),
        ):
            settings = replace(self.settings, workspace_control=changed)
            with TestClient(create_app(settings), base_url=ORIGIN, client=PEER) as client:
                self.assertEqual(client.get("/ai").status_code, 503)
                self.assertEqual(client.get("/control").status_code, 503)
                canonical = f"/api/v1/scopes/{writer[0].scope}/sessions/{identifier}"
                self.assertEqual(client.get(canonical).status_code, 401)
                self.assertEqual(
                    client.get(
                        canonical, headers={"Authorization": f"Bearer {writer[1]}"}
                    ).status_code,
                    200,
                )

    def test_fixed_scope_cannot_be_replaced_by_browser_parameters_or_bearer(self):
        research_id = self.session(self.writers[Platform.RESEARCH], "Synthetic owned research")
        control_id = self.session(self.writers[Platform.CONTROL], "Synthetic owned control")
        commercial = self.grant("restaurant", "restaurant", "operator")
        commercial_id = self.session(commercial, "Synthetic commercial record")
        locked = self.grant("control", "locked_test", "custodian")
        locked_id = self.session(locked, "Synthetic locked record")
        self.bind(Platform.RESEARCH)
        tampered = self.client.get(
            f"{API}/research/overview",
            params={"scope": commercial[0].scope},
            headers={
                "Authorization": f"Bearer {commercial[1]}",
                "X-Workspace-Scope": commercial[0].scope,
            },
        )
        self.assertEqual([row["id"] for row in tampered.json()["sessions"]], [research_id])
        for identifier in (control_id, commercial_id, locked_id):
            self.assertEqual(
                self.client.get(f"{API}/research/records/session/{identifier}").status_code, 404
            )
        self.assertEqual(
            self.client.get(f"{API}/research/records/model/{control_id}").status_code, 403
        )
        self.bind(Platform.CONTROL)
        for identifier in (research_id, commercial_id, locked_id):
            self.assertEqual(
                self.client.get(f"{API}/control/records/session/{identifier}").status_code, 404
            )

    def test_owned_projection_and_bounded_overview(self):
        owner = self.writers[Platform.CONTROL]
        colleague = self.grant("control", "administration", "operator", scope=owner[0].scope)
        self.bind(Platform.CONTROL)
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
        result = self.client.get(f"{API}/control/records/session/{next(iter(ids))}")
        self.assertEqual(set(result.json()), {"kind", "id", "label", "status", "processing_status"})
        self.assertEqual(result.json()["processing_status"], "awaiting_capture")

    def test_canonical_model_configuration_and_job_reads(self):
        actor = self.writers[Platform.CONTROL]
        session = self.session(actor)
        canonical = test_stage05_api.APITests()
        canonical.actor, canonical.scope, canonical.client = actor, actor[0].scope, self.client
        _, _, job = canonical.pinned_job(session)
        self.bind(Platform.CONTROL)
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
        actor = self.writers[Platform.CONTROL]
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
        self.bind(Platform.CONTROL)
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
        self.bind(Platform.RESEARCH)
        self.assertEqual(self.client.get(path).status_code, 409)
        other, token = self.grant("control", "administration", "reader")
        settings = replace(self.settings, workspace_control=WorkspaceGrant(other.scope, token))
        with TestClient(create_app(settings), base_url=ORIGIN, client=PEER) as client:
            html = client.get("/control")
            context = re.search(
                r'<meta name="workspace-context" content="([a-f0-9]{32})">', html.text
            )
            self.assertIsNotNone(context)
            self.assertEqual(
                client.get(path, headers={CONTEXT_HEADER: context[1]}).status_code, 404
            )

    def test_commercial_accounts_and_customer_routes_are_not_active(self):
        key = uuid4().hex
        for path in (
            "/restaurants",
            f"/restaurants/{key}/capture",
            f"/menu/{key}",
            f"/menu/{key}/ar/{key}",
            f"/menu/{key}/orders",
            f"/r/level/{key}",
            f"/r/result/{key}",
            "/workspace/sign-in",
            "/control/admin",
        ):
            result = self.client.get(path)
            self.assertEqual(result.status_code, 404, path)
            self.assertNotIn(key, result.text)
        for verb in ("POST", "DELETE"):
            self.assertEqual(self.client.request(verb, f"{API}/session", json={}).status_code, 404)
        self.assertEqual(self.client.get(f"{API}/restaurant/overview").status_code, 422)
        schema = self.client.get("/openapi.json").json()["paths"]
        self.assertNotIn(f"{API}/session", schema)

    def test_component_escapes_text_and_static_assets_are_served(self):
        self.assertIn("&lt;script&gt;", badge("<script>"))
        for asset in ("workspace.css", "workspace.js", "api.js"):
            response = self.client.get(f"/workspace-static/{asset}")
            self.assertEqual(response.status_code, 200, asset)
            self.assertNotIn("text/html", response.headers["Content-Type"])
