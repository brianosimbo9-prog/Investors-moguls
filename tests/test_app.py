import os
import tempfile
import unittest

from app import app, init_database


class InvestorsAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        app.config.update(
            TESTING=True,
            DATABASE=os.path.join(self.temp_dir.name, "test.sqlite3"),
        )
        init_database()
        self.client = app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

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
