import json
import os
import socket
import tempfile
import unittest
from unittest.mock import patch

import app as app_module
from app import (
    DatabaseConnection,
    _connect_database,
    app,
    get_db,
    init_database,
)


class RecordingConnection:
    def __init__(self):
        self.query = None
        self.parameters = None

    def execute(self, query, parameters):
        self.query = query
        self.parameters = parameters
        return None


class InvestorsAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        app_module._database_ipv4_cache.clear()
        app.config.update(
            TESTING=True,
            DATABASE=os.path.join(self.temp_dir.name, "test.sqlite3"),
            DATABASE_URL=None,
            ADMIN_SETUP_TOKEN=None,
            OPENAI_API_KEY=None,
            OPENAI_MODEL="gpt-6-luna",
        )
        init_database()
        self.client = app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_postgres_adapter_translates_sqlite_placeholders(self):
        connection = RecordingConnection()
        db = DatabaseConnection(connection, is_postgres=True)

        db.execute("SELECT id FROM members WHERE name = ?", ("Jaffar Wesonga",))

        self.assertEqual(
            connection.query, "SELECT id FROM members WHERE name = %s"
        )
        self.assertEqual(connection.parameters, ("Jaffar Wesonga",))

    def test_postgres_connection_resolves_ipv4_and_preserves_tls_hostname(self):
        app.config["DATABASE_URL"] = (
            "postgresql://test-db.example.invalid/investors?sslmode=require"
        )
        resolved = [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("192.0.2.44", 5432),
            )
        ]
        with patch("app.socket.getaddrinfo", return_value=resolved) as getaddrinfo:
            with patch("app.psycopg.connect", return_value=object()) as connect:
                database = _connect_database()

        getaddrinfo.assert_called_once_with(
            "test-db.example.invalid", 5432, socket.AF_INET, socket.SOCK_STREAM
        )
        self.assertEqual(connect.call_args.args[0], app.config["DATABASE_URL"])
        self.assertEqual(connect.call_args.kwargs["host"], "test-db.example.invalid")
        self.assertEqual(connect.call_args.kwargs["hostaddr"], "192.0.2.44")
        self.assertEqual(connect.call_args.kwargs["sslmode"], "require")
        self.assertEqual(connect.call_args.kwargs["connect_timeout"], 15)
        self.assertNotIn("options", connect.call_args.kwargs)
        self.assertNotIn("statement_timeout", str(connect.call_args.kwargs))
        self.assertTrue(database.is_postgres)

    def test_postgres_operational_error_retries_with_fresh_ipv4_resolution(self):
        app.config["DATABASE_URL"] = (
            "postgresql://test-db.example.invalid/investors?sslmode=require"
        )
        resolved_addresses = [
            [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.44", 5432))],
            [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.45", 5432))],
        ]
        with patch(
            "app.socket.getaddrinfo", side_effect=resolved_addresses
        ) as getaddrinfo:
            with patch(
                "app.psycopg.connect",
                side_effect=[
                    app_module.psycopg.OperationalError(
                        "Cannot assign requested address"
                    ),
                    object(),
                ],
            ) as connect:
                database = _connect_database(timeout_seconds=3.5)

        self.assertEqual(getaddrinfo.call_count, 2)
        self.assertEqual(connect.call_count, 2)
        self.assertEqual(connect.call_args_list[0].kwargs["hostaddr"], "192.0.2.44")
        self.assertEqual(connect.call_args_list[1].kwargs["hostaddr"], "192.0.2.45")
        self.assertEqual(connect.call_args_list[1].kwargs["host"], "test-db.example.invalid")
        self.assertEqual(connect.call_args_list[1].kwargs["connect_timeout"], 15)
        self.assertNotIn("options", connect.call_args_list[1].kwargs)
        self.assertNotIn(
            "statement_timeout", str(connect.call_args_list[1].kwargs)
        )
        self.assertTrue(database.is_postgres)

    def test_postgres_connection_strips_unsupported_startup_options_from_url(self):
        app.config["DATABASE_URL"] = (
            "postgresql://test-db.example.invalid/investors?"
            "sslmode=require&options=-c+statement_timeout%3D3500&"
            "statement_timeout=5s&lock_timeout=1s"
        )
        resolved = [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("192.0.2.44", 5432),
            )
        ]
        with patch("app.socket.getaddrinfo", return_value=resolved):
            with patch("app.psycopg.connect", return_value=object()) as connect:
                _connect_database()

        self.assertEqual(
            connect.call_args.args[0],
            "postgresql://test-db.example.invalid/investors?sslmode=require",
        )
        self.assertNotIn("options", connect.call_args.kwargs)
        self.assertNotIn("options=", connect.call_args.args[0])
        self.assertNotIn("statement_timeout", connect.call_args.args[0])
        self.assertNotIn("lock_timeout", connect.call_args.args[0])

    def test_public_apis_return_json_with_configured_postgres_url(self):
        app.config["DATABASE_URL"] = (
            "postgresql://test-db.example.invalid/investors?sslmode=require"
        )
        connect_local_test_database = app_module._connect_database
        closed_connections = 0

        def connect_test_database(*, timeout_seconds=None):
            nonlocal closed_connections
            configured_url = app.config["DATABASE_URL"]
            app.config["DATABASE_URL"] = None
            try:
                database = connect_local_test_database(
                    timeout_seconds=timeout_seconds
                )
                close_connection = database.close

                def close_and_track():
                    nonlocal closed_connections
                    close_connection()
                    closed_connections += 1

                database.close = close_and_track
                return database
            finally:
                app.config["DATABASE_URL"] = configured_url

        with patch(
            "app._connect_database", side_effect=connect_test_database
        ):
            for path in (
                ["/api/public-summary"] * 15 + ["/api/public-data"]
            ):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.content_type, "application/json")
                payload = response.get_json()
                if path == "/api/public-summary":
                    self.assertIn("groupTotalContributed", payload)
                    self.assertIn("members", payload)
                else:
                    self.assertIn("members", payload)
                    self.assertIn("summary", payload)
                response.close()
        self.assertEqual(closed_connections, 16)

    def test_public_summary_reports_database_error_without_returning_connection_url(self):
        app.config["DATABASE_URL"] = (
            "postgresql://test-db.example.invalid/private-test-db"
        )
        with patch(
            "app._connect_database",
            side_effect=app_module.psycopg.OperationalError(
                "Cannot assign requested address"
            ),
        ):
            with self.assertLogs("app", level="ERROR") as logs:
                response = self.client.get("/api/public-summary")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.get_json()["error"],
            "Current public data is temporarily unavailable.",
        )
        self.assertIn("OperationalError", logs.output[0])
        self.assertNotIn(app.config["DATABASE_URL"], logs.output[0])
        response.close()

    def test_remote_admin_setup_requires_the_configured_token(self):
        app.config["ADMIN_SETUP_TOKEN"] = "one-time-deployment-token"
        client = app.test_client()
        remote = {"REMOTE_ADDR": "203.0.113.10"}
        csrf_token = client.get(
            "/api/csrf", environ_overrides=remote
        ).get_json()["csrfToken"]

        setup_page = client.get("/admin/setup", environ_overrides=remote)
        self.assertEqual(setup_page.status_code, 200)
        self.assertIn("Deployment setup token", setup_page.get_data(as_text=True))

        form_data = {
            "csrf_token": csrf_token,
            "username": "siteadmin",
            "password": "StrongTestPassword123!",
            "confirm_password": "StrongTestPassword123!",
        }
        rejected = client.post(
            "/admin/setup",
            data={**form_data, "setup_token": "wrong-token"},
            environ_overrides=remote,
        )
        self.assertEqual(rejected.status_code, 403)

        accepted = client.post(
            "/admin/setup",
            data={**form_data, "setup_token": "one-time-deployment-token"},
            environ_overrides=remote,
        )
        self.assertEqual(accepted.status_code, 302)

    def test_chat_greeting_works_without_openai_configuration(self):
        response = self.client.post(
            "/api/chat",
            json={"messages": [{"role": "user", "content": "Hello there"}]},
            headers={"X-CSRF-Token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("Hello!", response.get_json()["reply"])

    def test_chat_returns_the_requested_fallback_without_openai_configuration(self):
        response = self.client.post(
            "/api/chat",
            json={"messages": [{"role": "user", "content": "Tell me a random fact"}]},
            headers={"X-CSRF-Token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["reply"],
            "Try asking: How do I install the app? When is the next meeting? "
            "How do I join?",
        )

    def test_chat_returns_a_member_contribution_from_first_name_without_openai(self):
        self.add_member("Jaffar Wesonga")
        self.create_admin()
        member_id = self.client.get("/api/public-data").get_json()["members"][0]["id"]
        self.client.post(
            "/admin/contributions",
            data={
                "csrf_token": self.csrf_token(),
                "member_id": member_id,
                "month": "2026-11",
                "amount": "115000",
            },
        )
        response = self.client.post(
            "/api/chat",
            json={"messages": [{"role": "user", "content": "jaffar"}]},
            headers={"X-CSRF-Token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 200)
        reply = response.get_json()["reply"]
        self.assertIn("Jaffar Wesonga", reply)
        self.assertIn("Sh. 115,000", reply)
        self.assertIn("November 2026", reply)

    def test_chat_answers_meeting_question_without_openai(self):
        self.add_meeting()
        response = self.client.post(
            "/api/chat",
            json={"messages": [{"role": "user", "content": "When is the meeting?"}]},
            headers={"X-CSRF-Token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 200)
        reply = response.get_json()["reply"]
        self.assertIn("19 December 2026", reply)
        self.assertIn("Test Location", reply)
        self.assertIn("Test Host", reply)
        self.assertIn("Test Group", reply)

    def test_chat_explains_every_public_page_without_openai(self):
        response = self.client.post(
            "/api/chat",
            json={
                "messages": [
                    {"role": "user", "content": "What can I do on each website page?"}
                ]
            },
            headers={"X-CSRF-Token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 200)
        reply = response.get_json()["reply"]
        for page in ("Home", "Members", "Officials", "Contact", "WhatsApp"):
            self.assertIn(page, reply)
        self.assertIn("RSVP", reply)
        self.assertIn("Pochi", reply)

    def test_chat_suggests_website_topics_without_openai(self):
        response = self.client.post(
            "/api/chat",
            json={
                "messages": [
                    {
                        "role": "user",
                        "content": "What can I ask the chatbot?",
                    }
                ]
            },
            headers={"X-CSRF-Token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 200)
        reply = response.get_json()["reply"]
        for topic in ("purpose", "contributions", "meeting", "officials", "payment"):
            self.assertIn(topic, reply)
        self.assertIn("WhatsApp", reply)

    def test_chat_explains_member_chart_filters_without_openai(self):
        response = self.client.post(
            "/api/chat",
            json={
                "messages": [
                    {
                        "role": "user",
                        "content": "How do I filter the contribution chart?",
                    }
                ]
            },
            headers={"X-CSRF-Token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 200)
        reply = response.get_json()["reply"]
        self.assertIn("last 6 months", reply)
        self.assertIn("last 12 months", reply)
        self.assertIn("all records", reply)

    def test_chat_sends_only_public_group_aggregates_to_openai(self):
        app.config["OPENAI_API_KEY"] = "test-api-key"
        openai_patch = patch("app.OpenAI")
        mock_client = openai_patch.start()
        self.addCleanup(openai_patch.stop)
        mock_client.return_value.responses.create.return_value.output_text = (
            "The meeting is in Nambale."
        )

        response = self.client.post(
            "/api/chat",
            json={"messages": [{"role": "user", "content": "What are the group's values?"}]},
            headers={"X-CSRF-Token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["reply"], "The meeting is in Nambale.")
        request_data = mock_client.return_value.responses.create.call_args.kwargs
        self.assertEqual(request_data["model"], "gpt-6-luna")
        self.assertFalse(request_data["store"])
        self.assertIn("monthlyContributionPerMemberSh", request_data["instructions"])
        self.assertIn("publicPages", request_data["instructions"])
        self.assertIn("monthly group contribution chart", request_data["instructions"])
        self.assertIn("prefilled message", request_data["instructions"])
        self.assertIn("any question that is about this website", request_data["instructions"])
        self.assertNotIn("Jaffar Wesonga", request_data["instructions"])
        self.assertNotIn('"savings"', request_data["instructions"])
        self.assertNotIn("contact-form messages", request_data["instructions"].split(
            "Public website data (JSON):", maxsplit=1
        )[1])

    def csrf_token(self):
        return self.client.get("/api/csrf").get_json()["csrfToken"]

    def add_member(self, name="Test Member", savings=0):
        initials = "".join(part[0] for part in name.split()[:2]).upper()
        with app.app_context():
            cursor = get_db().execute(
                """
                INSERT INTO members (name, initials, savings, accent_color)
                VALUES (?, ?, ?, ?)
                """,
                (name, initials, savings, "#277a70"),
            )
            get_db().commit()
            return cursor.lastrowid

    def add_meeting(self, year=2026):
        with app.app_context():
            get_db().execute(
                """
                INSERT INTO meetings
                    (year, host, host_role, group_name, group_description, location, meeting_date)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    year,
                    "Test Host",
                    "Secretary",
                    "Test Group",
                    "Test meeting",
                    "Test Location",
                    f"{year}-12-19",
                ),
            )
            get_db().commit()

    def create_admin(self):
        token = self.csrf_token()
        response = self.client.post(
            "/admin/setup",
            data={
                "csrf_token": token,
                "username": "siteadmin",
                "password": "StrongTestPassword123!",
                "confirm_password": "StrongTestPassword123!",
            },
        )
        self.assertEqual(response.status_code, 302)
        token = self.csrf_token()
        response = self.client.post(
            "/admin/login",
            data={
                "csrf_token": token,
                "username": "siteadmin",
                "password": "StrongTestPassword123!",
            },
        )
        self.assertEqual(response.status_code, 302)

    def test_public_dashboard_uses_live_contribution_records(self):
        data = self.client.get("/api/public-data").get_json()

        self.assertEqual(data["members"], [])
        self.assertEqual(data["summary"]["monthlyGroupTotal"], 0)
        self.assertEqual(data["summary"]["totalContributions"], 0)
        self.assertEqual(data["summary"]["totalTableBanking"], 0)
        self.assertEqual(data["summary"]["totalIndividualContributions"], 0)
        self.assertEqual(data["summary"]["combinedGroupTotal"], 0)
        self.assertIsNone(data["summary"]["throughMonth"])
        self.assertEqual(data["summary"]["monthlyContribution"], 5000)
        self.assertIsNone(data["meeting"])
        self.assertEqual(data["meetings"], [])
        self.assertEqual(data["announcements"], [])
        self.assertEqual(data["summary"]["months"], [])
        self.assertEqual(
            self.client.get("/api/public-summary").get_json()["groupTarget"], 0
        )
        self.assertEqual(
            data["adminWhatsAppUrl"],
            "https://wa.me/254741461244?text=Hello%2C%20I%20would%20like%20to%20chat%20with%20an%20INVESTORS%20administrator.",
        )
        homepage_response = self.client.get("/")
        homepage = homepage_response.get_data(as_text=True)
        homepage_response.close()
        self.assertNotIn("Ummi Kweya", homepage)
        self.assertNotIn("December 19, 2026", homepage)
        self.assertNotIn("Annual meeting date", homepage)

    def test_members_page_shows_monthly_and_individual_contributions_only(self):
        response = self.client.get("/members/")
        page = response.get_data(as_text=True)
        response.close()

        self.assertIn("Monthly table banking", page)
        self.assertIn("Individual contribution", page)
        self.assertIn("KES ...", page)
        self.assertNotIn("Total table banking", page)
        self.assertNotIn("Member grand total", page)
        self.assertNotIn('id="table-banking-total"', page)
        self.assertNotIn('id="combined-group-total"', page)

    def test_homepage_does_not_wait_for_database_initialization(self):
        with patch("app._database_initialized", False):
            with patch("app.init_database") as initialize_database:
                response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Building wealth", response.data)
        self.assertIn(b'<body id="top" class="home-page">', response.data)
        self.assertIn(b'<div class="home-member-grid"', response.data)
        self.assertIn(b'aria-busy="true"', response.data)
        initialize_database.assert_not_called()
        response.close()

    def test_chatbot_script_is_served_separately_for_lazy_loading(self):
        response = self.client.get("/chatbot.js")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"The INVESTORS", response.data)
        response.close()

    def test_pwa_manifest_service_worker_and_offline_page_are_served(self):
        manifest = self.client.get("/static/manifest.webmanifest")
        self.assertEqual(manifest.status_code, 200)
        self.assertEqual(manifest.get_json()["name"], "Investors Moguls")
        manifest.close()

        service_worker = self.client.get("/service-worker.js")
        self.assertEqual(service_worker.status_code, 200)
        self.assertEqual(service_worker.headers["Service-Worker-Allowed"], "/")
        worker_text = service_worker.get_data(as_text=True)
        self.assertIn(
            'const CACHE_VERSION = "investors-moguls-v7"', worker_text
        )
        self.assertIn("self.skipWaiting()", worker_text)
        self.assertIn("self.clients.claim()", worker_text)
        self.assertIn('url.pathname.startsWith("/api/")', worker_text)
        self.assertIn('url.pathname.startsWith("/admin")', worker_text)
        self.assertIn('fetch(request, { cache: "no-store" })', worker_text)
        service_worker.close()

        offline = self.client.get("/static/offline.html")
        self.assertEqual(offline.status_code, 200)
        self.assertIn(b"You are offline. Reconnect to see latest balances.", offline.data)
        offline.close()

        homepage = self.client.get("/")
        self.assertIn(b'rel="manifest"', homepage.data)
        self.assertIn(b'rel="apple-touch-icon"', homepage.data)
        self.assertIn(b"/style.css?v=3", homepage.data)
        self.assertIn(b"/script.js?v=3", homepage.data)
        homepage.close()

        for path, size in (
            ("/static/icons/icon-192.png", 192),
            ("/static/icons/icon-512.png", 512),
            ("/static/icons/icon-maskable-512.png", 512),
        ):
            icon = self.client.get(path)
            self.assertEqual(icon.status_code, 200)
            self.assertTrue(icon.data.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertEqual(int.from_bytes(icon.data[16:20], "big"), size)
            self.assertEqual(int.from_bytes(icon.data[20:24], "big"), size)
            icon.close()

    def test_public_dashboard_and_apis_are_never_cached(self):
        for path in ("/", "/members/", "/admin/login", "/api/public-data", "/api/public-summary"):
            response = self.client.get(path)
            self.assertEqual(response.headers.get("Cache-Control"), "no-store, max-age=0")
            response.close()

    def test_public_summary_uses_current_database_totals_and_has_no_store_headers(self):
        summary_response = self.client.get("/api/public-summary")
        self.assertEqual(summary_response.status_code, 200)
        self.assertEqual(summary_response.headers.get("Cache-Control"), "no-store, max-age=0")
        self.assertEqual(summary_response.get_json()["groupTotalContributed"], 0)
        self.assertEqual(summary_response.get_json()["groupTarget"], 0)
        self.assertEqual(summary_response.get_json()["totalTableBanking"], 0)
        self.assertEqual(summary_response.get_json()["totalIndividualContributions"], 0)
        self.assertEqual(summary_response.get_json()["combinedGroupTotal"], 0)
        summary_response.close()

    def test_public_financial_totals_keep_the_two_pots_separate(self):
        first_member_id = self.add_member("Member Alpha", savings=400)
        second_member_id = self.add_member("Member Beta", savings=1300)
        self.create_admin()

        def record(member_id, month, amount):
            return self.client.post(
                "/admin/contributions",
                data={
                    "csrf_token": self.csrf_token(),
                    "member_id": member_id,
                    "month": month,
                    "amount": str(amount),
                },
                follow_redirects=True,
            )

        self.assertEqual(record(first_member_id, "2026-01", 5000).status_code, 200)
        self.assertEqual(record(second_member_id, "2026-01", 10000).status_code, 200)
        initial = self.client.get("/api/public-summary").get_json()
        self.assertEqual(initial["totalTableBanking"], 15000)
        self.assertEqual(initial["totalIndividualContributions"], 1700)
        self.assertEqual(initial["combinedGroupTotal"], 16700)
        first_member = next(
            member for member in initial["members"] if member["id"] == first_member_id
        )
        self.assertEqual(first_member["tableBankingTotal"], 5000)
        self.assertEqual(first_member["individualContribution"], 400)
        self.assertEqual(first_member["grandTotal"], 5400)
        self.assertEqual(first_member["savings"], 400)

        self.assertEqual(record(first_member_id, "2026-12", 5000).status_code, 200)
        updated = self.client.get("/api/public-summary").get_json()
        self.assertEqual(updated["totalTableBanking"], 20000)
        self.assertEqual(updated["totalIndividualContributions"], 1700)
        self.assertEqual(updated["combinedGroupTotal"], 21700)
        updated_first_member = next(
            member
            for member in updated["members"]
            if member["id"] == first_member_id
        )
        self.assertEqual(updated_first_member["individualContribution"], 400)
        self.assertEqual(updated_first_member["grandTotal"], 10400)
        full_data = self.client.get("/api/public-data").get_json()
        self.assertEqual(full_data["summary"]["totalTableBanking"], 20000)
        self.assertEqual(full_data["summary"]["combinedGroupTotal"], 21700)

        admin_dashboard = self.client.get("/admin/dashboard").get_data(as_text=True)
        for expected in (
            "Total table banking",
            "Total individual contributions",
            "Combined group total",
            "Sh. 20,000",
            "Sh. 1,700",
            "Sh. 21,700",
        ):
            self.assertIn(expected, admin_dashboard)

    def test_public_data_exposes_only_yes_rsvp_names_for_latest_meeting(self):
        self.add_meeting()
        token = self.csrf_token()
        rsvps = (
            ("Public Attendee", "yes@example.com", "Yes", "Private note"),
            ("Not Attending", "no@example.com", "No", ""),
            ("Undecided", "maybe@example.com", "Maybe", ""),
        )
        for name, contact, attendance, note in rsvps:
            response = self.client.post(
                "/api/rsvp",
                json={
                    "year": 2026,
                    "name": name,
                    "contact": contact,
                    "attendance": attendance,
                    "note": note,
                },
                headers={"X-CSRF-Token": token},
            )
            self.assertEqual(response.status_code, 200)

        public_payload = self.client.get("/api/public-data").get_json()
        self.assertEqual(public_payload["rsvpAttendees"], ["Public Attendee"])
        payload_text = json.dumps(public_payload)
        self.assertNotIn("yes@example.com", payload_text)
        self.assertNotIn("Private note", payload_text)

        summary_payload = self.client.get("/api/public-summary").get_json()
        self.assertEqual(summary_payload["groupTotalContributed"], 0)

    def test_admin_can_update_contributions_and_meeting_details(self):
        self.assertEqual(self.client.get("/admin/dashboard").status_code, 302)
        self.add_member("Jaffar Wesonga")
        self.create_admin()
        token = self.csrf_token()
        member_id = self.client.get("/api/public-data").get_json()["members"][0]["id"]

        contribution_response = self.client.post(
            "/admin/contributions",
            data={
                "csrf_token": token,
                "member_id": member_id,
                "month": "2026-11",
                "amount": "7000",
            },
        )
        self.assertEqual(contribution_response.status_code, 302)
        data = self.client.get("/api/public-data").get_json()
        self.assertEqual(data["summary"]["monthlyGroupTotal"], 7_000)
        self.assertEqual(data["summary"]["totalContributions"], 7_000)

        token = self.csrf_token()
        member_response = self.client.post(
            f"/admin/members/{member_id}/update",
            data={
                "csrf_token": token,
                "name": "Jaffar Wesonga",
                "savings": "2200",
            },
        )
        self.assertEqual(member_response.status_code, 302)
        token = self.csrf_token()
        announcement_response = self.client.post(
            "/admin/announcements",
            data={
                "csrf_token": token,
                "title": "Annual meeting update",
                "body": "The meeting details are ready.",
            },
        )
        self.assertEqual(announcement_response.status_code, 302)
        updated = self.client.get("/api/public-data").get_json()
        self.assertEqual(updated["members"][0]["savings"], 2200)
        self.assertEqual(
            updated["announcements"][0]["title"], "Annual meeting update"
        )

        token = self.csrf_token()
        meeting_response = self.client.post(
            "/admin/meetings",
            data={
                "csrf_token": token,
                "year": "2027",
                "host": "Razia Ibrahim",
                "host_role": "Member",
                "group_name": "The Moguls",
                "group_description": "Annual group gathering",
                "location": "Busia County",
                "meeting_date": "",
            },
        )
        self.assertEqual(meeting_response.status_code, 302)
        updated = self.client.get("/api/public-data").get_json()
        self.assertEqual(updated["meeting"]["year"], 2027)

    def test_admin_contribution_updates_are_immediately_public_and_audited(self):
        self.add_member("Test Member")
        self.create_admin()
        member_id = self.client.get("/api/public-data").get_json()["members"][0]["id"]
        baseline = self.client.get("/api/public-summary").get_json()[
            "groupTotalContributed"
        ]

        def save_contribution(amount):
            return self.client.post(
                "/admin/contributions",
                data={
                    "csrf_token": self.csrf_token(),
                    "member_id": member_id,
                    "month": "2026-12",
                    "amount": str(amount),
                },
                follow_redirects=True,
            )

        saved = save_contribution(1000)
        self.assertEqual(saved.status_code, 200)
        self.assertIn(b"recorded total is Sh. 1,000", saved.data)
        first_summary = self.client.get("/api/public-summary").get_json()
        first_member_total = next(
            member["contributed"]
            for member in first_summary["members"]
            if member["id"] == member_id
        )
        self.assertEqual(first_member_total, 1000)
        self.assertEqual(first_summary["groupTotalContributed"], baseline + 1000)

        updated = save_contribution(1500)
        self.assertEqual(updated.status_code, 200)
        self.assertIn(b"recorded total is Sh. 1,500", updated.data)
        second_summary = self.client.get("/api/public-summary").get_json()
        second_member_total = next(
            member["contributed"]
            for member in second_summary["members"]
            if member["id"] == member_id
        )
        self.assertEqual(second_member_total, 1500)
        self.assertEqual(
            second_summary["groupTotalContributed"] - first_summary["groupTotalContributed"],
            500,
        )

        with app.app_context():
            contribution_id = get_db().execute(
                "SELECT id FROM contributions WHERE member_id = ? AND month = ?",
                (member_id, "2026-12"),
            ).fetchone()["id"]
        deleted = self.client.post(
            f"/admin/contributions/{contribution_id}/delete",
            data={"csrf_token": self.csrf_token()},
            follow_redirects=True,
        )
        self.assertEqual(deleted.status_code, 200)
        final_summary = self.client.get("/api/public-summary").get_json()
        self.assertEqual(final_summary["groupTotalContributed"], baseline)
        final_member_total = next(
            member["contributed"]
            for member in final_summary["members"]
            if member["id"] == member_id
        )
        self.assertEqual(final_member_total, 0)
        audit_page = self.client.get("/admin/dashboard").get_data(as_text=True)
        self.assertIn("Recent contribution changes", audit_page)
        self.assertIn("siteadmin", audit_page)
        self.assertIn("1,500", audit_page)

    def test_admin_delete_missing_records_returns_not_found_without_success(self):
        self.create_admin()
        response = self.client.post(
            "/admin/contributions/999999/delete",
            data={"csrf_token": self.csrf_token()},
        )
        self.assertEqual(response.status_code, 404)

    def test_contact_and_rsvp_are_saved_and_admin_protected(self):
        self.add_meeting()
        token = self.csrf_token()
        contact_response = self.client.post(
            "/api/contact",
            json={
                "name": "Test Visitor",
                "email": "visitor@example.com",
                "subject": "Website question",
                "message": "Please contact me.",
            },
            headers={"X-CSRF-Token": token},
        )
        self.assertEqual(contact_response.status_code, 200)
        self.assertEqual(self.client.get("/admin/dashboard").status_code, 302)
        public_payload = self.client.get("/api/public-data").get_json()
        self.assertNotIn("contact_messages", public_payload)

        rsvp_response = self.client.post(
            "/api/rsvp",
            json={
                "year": 2026,
                "name": "Test Visitor",
                "contact": "visitor@example.com",
                "attendance": "Yes",
                "note": "",
            },
            headers={"X-CSRF-Token": token},
        )
        self.assertEqual(rsvp_response.status_code, 200)

        self.create_admin()
        dashboard = self.client.get("/admin/dashboard").get_data(as_text=True)
        self.assertIn("Please contact me.", dashboard)
        self.assertIn("Test Visitor", dashboard)
        self.assertIn("Meeting RSVPs", dashboard)


if __name__ == "__main__":
    unittest.main()
