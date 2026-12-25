from io import BytesIO
import os
import unittest
from unittest.mock import patch

import app


class PassEmailTests(unittest.TestCase):
    def setUp(self):
        app.app.config["TESTING"] = True
        self.client = app.app.test_client()
        self.details = {
            "name": "Avery Example",
            "email": "avery@example.com",
            "age": "25",
            "passType": "Attendee",
            "passId": f"BF26-{'A' * 32}",
            "days": ["Day 1", "Day 2", "Day 3"],
        }
        self.pass_image = b"\x89PNG\r\n\x1a\nmock-png-data"

    def post_pass(self, details=None, image=None):
        form_data = dict(details or self.details)
        if image is None:
            image = self.pass_image
        form_data["passImage"] = (BytesIO(image), "bonfire-pass.png")
        return self.client.post("/create-pass", data=form_data)

    @patch.dict(
        os.environ,
        {"SMTP_HOST": "mail.example.test", "SMTP_FROM": "passes@example.test"},
        clear=True,
    )
    @patch("app.smtplib.SMTP")
    def test_sends_html_pass_and_full_schedule_over_port_25(self, smtp_class):
        response = self.post_pass()

        self.assertEqual(response.status_code, 200)
        smtp_class.assert_called_once_with("mail.example.test", 25, timeout=20)
        message = smtp_class.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertEqual(message["To"], "avery@example.com")
        self.assertEqual(message["Subject"], "Your Bonfire 2026 pass: Attendee")
        html_part = message.get_body(("html",))
        html = html_part.get_content()
        self.assertIn("Avery Example", html)
        self.assertIn("Ignite. Connect. Celebrate.", html)
        self.assertIn("ATTENDEE", html)
        self.assertIn("Age 25", html)
        self.assertIn(f"{app.VENUE_NAME}, {app.EVENT_CITY}", html)
        self.assertIn(f"BF26-{'A' * 32}", html)
        self.assertIn("Friday, 25 December 2026", html)
        self.assertIn("Saturday, 26 December 2026", html)
        self.assertIn("Sunday, 27 December 2026", html)
        self.assertIn("Check-In &amp; Welcome Coffee", html)
        self.assertIn("09:00 - 10:00", html)
        self.assertIn("Lobby / Atrium", html)
        self.assertIn("Grand Cultural Gala &amp; Performances", html)
        attachment = next(message.iter_attachments())
        self.assertEqual(attachment.get_filename(), "bonfire-2026-pass.png")
        self.assertEqual(attachment.get_content_type(), "image/png")
        self.assertEqual(attachment.get_payload(decode=True), self.pass_image)

    @patch.dict(
        os.environ,
        {
            "SMTP_HOST": "mail.example.test",
            "SMTP_FROM": "passes@example.test",
            "SMTP_STARTTLS": "true",
        },
        clear=True,
    )
    @patch("app.smtplib.SMTP")
    def test_starts_tls_before_sending(self, smtp_class):
        response = self.post_pass()

        self.assertEqual(response.status_code, 200)
        smtp = smtp_class.return_value.__enter__.return_value
        self.assertEqual([call[0] for call in smtp.method_calls], ["starttls", "send_message"])

    @patch("app.smtplib.SMTP")
    def test_invalid_pass_details_are_rejected_without_sending(self, smtp_class):
        response = self.post_pass(details={**self.details, "age": "0"})

        self.assertEqual(response.status_code, 400)
        smtp_class.assert_not_called()

    @patch("app.smtplib.SMTP")
    def test_volunteer_pass_is_accepted(self, smtp_class):
        response = self.post_pass(details={**self.details, "passType": "Volunteers"})

        self.assertEqual(response.status_code, 200)
        smtp_class.assert_called_once()

    @patch("app.smtplib.SMTP")
    def test_unknown_selected_day_is_rejected_without_sending(self, smtp_class):
        response = self.post_pass(details={**self.details, "days": ["Day 4"]})

        self.assertEqual(response.status_code, 400)
        smtp_class.assert_not_called()

    @patch("app.smtplib.SMTP")
    def test_invalid_pass_id_is_rejected_without_sending(self, smtp_class):
        response = self.post_pass(details={**self.details, "passId": "not-a-pass-id"})

        self.assertEqual(response.status_code, 400)
        smtp_class.assert_not_called()

    @patch("app.smtplib.SMTP")
    def test_partner_pass_requires_partner_name_and_contact_email(self, smtp_class):
        response = self.post_pass(details={**self.details, "passType": "Partner"})

        self.assertEqual(response.status_code, 400)
        smtp_class.assert_not_called()

    @patch("app.smtplib.SMTP")
    def test_partner_contact_email_is_not_in_pass_or_email(self, smtp_class):
        partner_email = "partner-contact@example.test"
        response = self.post_pass(details={
            **self.details,
            "passType": "Partner",
            "partnerName": "Northstar Labs",
            "partnerEmail": partner_email,
        })

        self.assertEqual(response.status_code, 200)
        message = smtp_class.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertEqual(message["To"], "avery@example.com")
        html = message.get_body(("html",)).get_content()
        self.assertIn("Northstar Labs", html)
        self.assertNotIn(partner_email, html)
        self.assertNotIn(partner_email, message.get_body(("plain",)).get_content())

    @patch("app.smtplib.SMTP")
    def test_media_outlet_and_exhibitor_company_are_printed_without_contact_emails(self, smtp_class):
        examples = (
            ("Media", {"outletName": "City Press"}, "City Press", None),
            (
                "Exhibitor",
                {"companyName": "Northstar Labs", "companyEmail": "expo@example.test"},
                "Northstar Labs",
                "expo@example.test",
            ),
        )
        for pass_type, extra_details, organization_name, contact_email in examples:
            response = self.post_pass(details={
                **self.details,
                "passType": pass_type,
                **extra_details,
            })
            self.assertEqual(response.status_code, 200)

        sent_messages = smtp_class.return_value.__enter__.return_value.send_message.call_args_list
        for call, example in zip(sent_messages, examples):
            html = call.args[0].get_body(("html",)).get_content()
            self.assertIn(example[2], html)
            if example[3]:
                self.assertNotIn(example[3], html)

    @patch("app.smtplib.SMTP")
    def test_media_and_exhibitor_passes_require_their_organization_details(self, smtp_class):
        media_response = self.post_pass(details={**self.details, "passType": "Media"})
        exhibitor_response = self.post_pass(details={**self.details, "passType": "Exhibitor"})

        self.assertEqual(media_response.status_code, 400)
        self.assertEqual(exhibitor_response.status_code, 400)
        smtp_class.assert_not_called()

    @patch("app.smtplib.SMTP")
    def test_email_includes_only_selected_day_schedule(self, smtp_class):
        response = self.post_pass(details={**self.details, "days": ["Day 2"]})

        self.assertEqual(response.status_code, 200)
        html_part = smtp_class.return_value.__enter__.return_value.send_message.call_args.args[0].get_body(("html",))
        html = html_part.get_content()
        self.assertIn("Creator &amp; Leadership Meet &amp; Greet", html)
        self.assertNotIn("Check-In &amp; Welcome Coffee", html)
        self.assertNotIn("Grand Cultural Gala &amp; Performances", html)

    @patch("app.smtplib.SMTP")
    def test_non_png_pass_image_is_rejected_without_sending(self, smtp_class):
        response = self.post_pass(image=b"not a PNG")

        self.assertEqual(response.status_code, 400)
        smtp_class.assert_not_called()


if __name__ == "__main__":
    unittest.main()
