import os
import tempfile
import unittest
from unittest.mock import patch

from app import DatabaseConnection, app, init_database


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

    def test_chat_reports_missing_openai_configuration(self):
        response = self.client.post(
            "/api/chat",
            json={"messages": [{"role": "user", "content": "Hello there"}]},
            headers={"X-CSRF-Token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 503)
        self.assertIn("not configured", response.get_json()["error"])

    def test_chat_returns_a_member_contribution_from_first_name_without_openai(self):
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
        self.assertIn("Sh. 5,000", reply)

    def test_chat_answers_meeting_question_without_openai(self):
        response = self.client.post(
            "/api/chat",
            json={"messages": [{"role": "user", "content": "When is the meeting?"}]},
            headers={"X-CSRF-Token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 200)
        reply = response.get_json()["reply"]
        self.assertIn("19 December 2026", reply)
        self.assertIn("Nambale, Busia County", reply)
        self.assertIn("Ummi Kweya", reply)
        self.assertIn("The Moguls", reply)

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
        self.assertNotIn("Jaffar Wesonga", request_data["instructions"])
        self.assertNotIn('"savings"', request_data["instructions"])

    def csrf_token(self):
        return self.client.get("/api/csrf").get_json()["csrfToken"]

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

    def test_public_dashboard_uses_seeded_contribution_records(self):
        data = self.client.get("/api/public-data").get_json()

        self.assertEqual(len(data["members"]), 12)
        self.assertEqual(data["summary"]["monthlyGroupTotal"], 60_000)
        self.assertEqual(data["summary"]["totalContributions"], 1_380_000)
        self.assertEqual(data["summary"]["throughMonth"], "2026-11")
        self.assertEqual(data["meeting"]["location"], "Nambale, Busia County")
        self.assertEqual(data["meeting"]["meeting_date"], "2026-12-19")
        self.assertEqual(data["announcements"][0]["title"], "Annual meeting date")
        self.assertEqual(
            data["adminWhatsAppUrl"],
            "https://wa.me/254741461244?text=Hello%2C%20I%20would%20like%20to%20chat%20with%20an%20INVESTORS%20administrator.",
        )

    def test_admin_can_update_contributions_and_meeting_details(self):
        self.assertEqual(self.client.get("/admin/dashboard").status_code, 302)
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
        self.assertEqual(data["summary"]["monthlyGroupTotal"], 62_000)
        self.assertEqual(data["summary"]["totalContributions"], 1_382_000)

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

    def test_contact_and_rsvp_are_saved_and_admin_protected(self):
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
