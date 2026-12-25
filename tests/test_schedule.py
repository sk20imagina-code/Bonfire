import unittest

import app


class EventScheduleTests(unittest.TestCase):
    def setUp(self):
        app.app.config["TESTING"] = True
        self.client = app.app.test_client()

    def test_homepage_renders_all_csv_schedule_events(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertEqual(html.count('class="schedule-event"'), len(app.load_schedule()))
        self.assertIn("Launch and Announcement", html)
        self.assertIn("Meet &amp; Greet", html)
        self.assertIn("The Big Launch Keynote", html)
        self.assertIn("09:00 - 10:00", html)
        self.assertIn("Lobby / Atrium", html)
        self.assertIn("Grand Cultural Gala &amp; Performances", html)

    def test_homepage_renders_company_logos_from_config_with_sizes(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        companies = app.load_logo_config()["companies"]
        self.assertEqual(html.count('class="company-logo"'), len(companies))
        for company in companies:
            self.assertIn(f'alt="{company["name"]}"', html)
            self.assertIn(
                f'--logo-width: {company["width"]}px; --logo-height: {company["height"]}px;',
                html,
            )

    def test_homepage_renders_configured_partner_logos(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        partners = app.load_logo_config()["partners"]
        self.assertEqual(len(partners), 5)
        self.assertEqual(html.count('class="partner-logo"'), len(partners))
        for partner in partners:
            self.assertIn(f'alt="{partner["name"]}"', html)
            self.assertIn(
                f'--logo-width: {partner["width"]}px; --logo-height: {partner["height"]}px;',
                html,
            )

    def test_pass_form_offers_day_selection_and_pass_types(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('name="days" value="Day 1"', html)
        self.assertIn("Friday · 25 December 2026", html)
        self.assertIn("Saturday · 26 December 2026", html)
        self.assertIn("Sunday · 27 December 2026", html)
        for pass_type in ("Attendee", "Media", "Partner", "Exhibitor", "Volunteers"):
            self.assertIn(f'<option value="{pass_type}">{pass_type}</option>', html)
        self.assertIn("Ignite. Connect. Celebrate.", html)


if __name__ == "__main__":
    unittest.main()
