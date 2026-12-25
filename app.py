import csv
import os
import re
import smtplib
from email.message import EmailMessage
from pathlib import Path

import yaml
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request


load_dotenv(Path(__file__).resolve().parent / ".env")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
COMPANY_LOGOS_PATH = Path(app.root_path) / "config.yml"
STATIC_PATH = Path(app.root_path) / "static"
SCHEDULE_PATH = Path(app.root_path) / "static" / "tech-cultural-event-schedule.csv"
MAX_PASS_IMAGE_BYTES = 4 * 1024 * 1024
DAY_DATES = {
    "Day 1": "25 DECEMBER",
    "Day 2": "26 DECEMBER",
    "Day 3": "27 DECEMBER",
}
EVENT_DAYS = [
    {
        "key": "Day 1",
        "number": "01",
        "title": "Launch and Announcement",
        "date": "25 December 2026",
        "weekday": "Friday",
    },
    {
        "key": "Day 2",
        "number": "02",
        "title": "Meet & Greet",
        "date": "26 December 2026",
        "weekday": "Saturday",
    },
    {
        "key": "Day 3",
        "number": "03",
        "title": "Cultural Event",
        "date": "27 December 2026",
        "weekday": "Sunday",
    },
]
EVENT_DAY_BY_KEY = {day["key"]: day for day in EVENT_DAYS}
PASS_TYPES = ("Attendee", "Media", "Partner", "Exhibitor", "Volunteers")
PASS_TYPE_COLORS = {
    "Attendee": "#e45b35",
    "Media": "#d6336c",
    "Partner": "#6c4cf1",
    "Exhibitor": "#0f8b7d",
    "Volunteers": "#26333c",
}
PASS_ID_PATTERN = re.compile(r"BF26-[0-9A-F]{32}")
VENUE_NAME = "Biswa Bangla Mela Prangan"
EVENT_CITY = "Kolkata"


def load_schedule():
    with SCHEDULE_PATH.open(encoding="utf-8-sig", newline="") as schedule_file:
        return list(csv.DictReader(schedule_file))


def load_logo_config():
    with COMPANY_LOGOS_PATH.open(encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)

    if not isinstance(config, dict):
        raise ValueError("config.yml must contain companies and partners lists.")

    logo_groups = {}
    for group in ("companies", "partners"):
        entries = config.get(group)
        if not isinstance(entries, list):
            raise ValueError(f"config.yml must contain a '{group}' list.")

        logos = []
        for index, entry in enumerate(entries, start=1):
            if not isinstance(entry, dict):
                raise ValueError(f"{group.title()} entry {index} must be a mapping.")

            name = entry.get("name")
            logo = entry.get("logo")
            width = entry.get("width")
            height = entry.get("height")
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"{group.title()} entry {index} must have a non-empty name.")
            if not isinstance(logo, str) or Path(logo).name != logo:
                raise ValueError(f"{group.title()} entry {index} must use a logo filename in static/.")
            if not (STATIC_PATH / logo).is_file():
                raise ValueError(f"{group.title()} logo does not exist in static/: {logo}")
            if (
                type(width) is not int
                or type(height) is not int
                or not 1 <= width <= 1200
                or not 1 <= height <= 1200
            ):
                raise ValueError(f"{group.title()} entry {index} width and height must be 1-1200 pixels.")

            logos.append({
                "name": name.strip(),
                "logo": logo,
                "width": width,
                "height": height,
            })

        logo_groups[group] = logos

    return logo_groups


def validate_pass_details(details):
    if not isinstance(details, dict):
        return None

    fields = ("name", "email", "age", "passType", "passId")
    values = {field: str(details.get(field, "")).strip() for field in fields}
    outlet_name = str(details.get("outletName", "")).strip()
    partner_name = str(details.get("partnerName", "")).strip()
    partner_email = str(details.get("partnerEmail", "")).strip()
    company_name = str(details.get("companyName", "")).strip()
    company_email = str(details.get("companyEmail", "")).strip()
    selected_day_keys = details.get("days")
    if (
        not values["name"]
        or len(values["name"]) > 48
        or not values["email"]
        or len(values["email"]) > 100
        or "\r" in values["email"]
        or "\n" in values["email"]
        or "@" not in values["email"]
        or not values["age"].isdigit()
        or not 1 <= int(values["age"]) <= 120
        or values["passType"] not in PASS_TYPES
        or not PASS_ID_PATTERN.fullmatch(values["passId"])
        or (
            values["passType"] == "Media"
            and (not outlet_name or len(outlet_name) > 100)
        )
        or (
            values["passType"] == "Partner"
            and (
                not partner_name
                or len(partner_name) > 100
                or not partner_email
                or len(partner_email) > 100
                or "@" not in partner_email
                or "\r" in partner_email
                or "\n" in partner_email
            )
        )
        or (
            values["passType"] == "Exhibitor"
            and (
                not company_name
                or len(company_name) > 100
                or not company_email
                or len(company_email) > 100
                or "@" not in company_email
                or "\r" in company_email
                or "\n" in company_email
            )
        )
        or not isinstance(selected_day_keys, list)
        or not selected_day_keys
        or any(
            not isinstance(day_key, str) or day_key not in EVENT_DAY_BY_KEY
            for day_key in selected_day_keys
        )
        or len(set(selected_day_keys)) != len(selected_day_keys)
    ):
        return None

    values["days"] = [EVENT_DAY_BY_KEY[day_key] for day_key in selected_day_keys]
    values["organizationLabel"] = {
        "Media": "Outlet",
        "Partner": "Partner",
        "Exhibitor": "Company",
    }.get(values["passType"], "")
    values["organizationName"] = {
        "Media": outlet_name,
        "Partner": partner_name,
        "Exhibitor": company_name,
    }.get(values["passType"], "")
    return values


def send_pass_email(details, pass_image):
    host = os.environ.get("SMTP_HOST")
    sender = os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USERNAME")
    username = os.environ.get("SMTP_USERNAME")
    password = os.environ.get("SMTP_PASSWORD")
    if not host or not sender:
        raise RuntimeError("Set SMTP_HOST and SMTP_FROM to enable pass email.")
    if bool(username) != bool(password):
        raise RuntimeError("Set both SMTP_USERNAME and SMTP_PASSWORD, or neither.")

    port = int(os.environ.get("SMTP_PORT", "25"))
    selected_day_keys = {day["key"] for day in details["days"]}
    schedule = [event for event in load_schedule() if event["Day"] in selected_day_keys]
    message = EmailMessage()
    message["Subject"] = f"Your Bonfire 2026 pass: {details['passType']}"
    message["From"] = sender
    message["To"] = details["email"]
    selected_day_lines = "\n".join(
        f"Day {day['number']}: {day['title']} - {day['weekday']}, {day['date']}"
        for day in details["days"]
    )
    organization_line = (
        f"{details['organizationLabel']}: {details['organizationName']}\n"
        if details["organizationName"]
        else ""
    )
    message.set_content(
        "BONFIRE 2026\n"
        "Ignite. Connect. Celebrate.\n\n"
        f"Pass type: {details['passType']}\n"
        f"Attendee: {details['name']} (Age {details['age']})\n"
        f"{organization_line}"
        f"Selected days:\n{selected_day_lines}\n"
        f"Venue: {VENUE_NAME}, {EVENT_CITY}\n"
        f"Pass ID: {details['passId']}\n\n"
        "Your selected-day schedule is included in the HTML email."
    )
    message.add_alternative(
        render_template(
            "email_pass.html",
            attendee=details,
            schedule=schedule,
            venue_name=VENUE_NAME,
            city=EVENT_CITY,
            pass_color=PASS_TYPE_COLORS[details["passType"]],
        ),
        subtype="html",
    )
    message.add_attachment(
        pass_image,
        maintype="image",
        subtype="png",
        filename="bonfire-2026-pass.png",
    )

    with smtplib.SMTP(host, port, timeout=20) as smtp:
        if os.environ.get("SMTP_STARTTLS", "true").lower() in ("1", "true", "yes"):
            smtp.starttls()
        if username and password:
            smtp.login(username, password)
        smtp.send_message(message)


@app.route("/")
def home():
    logo_groups = load_logo_config()
    return render_template(
        "index.html",
        schedule=load_schedule(),
        day_dates=DAY_DATES,
        event_days=EVENT_DAYS,
        venue_name=VENUE_NAME,
        city=EVENT_CITY,
        companies=logo_groups["companies"],
        partners=logo_groups["partners"],
    )


@app.post("/create-pass")
def create_pass():
    submitted_details = request.form.to_dict()
    submitted_details["days"] = request.form.getlist("days")
    details = validate_pass_details(submitted_details)
    image_upload = request.files.get("passImage")
    if details is None or image_upload is None:
        return jsonify(error="Please enter valid pass details and include your pass image."), 400

    pass_image = image_upload.read(MAX_PASS_IMAGE_BYTES + 1)
    if (
        len(pass_image) > MAX_PASS_IMAGE_BYTES
        or not pass_image.startswith(b"\x89PNG\r\n\x1a\n")
    ):
        return jsonify(error="The pass attachment must be a PNG smaller than 4 MB."), 400

    try:
        send_pass_email(details, pass_image)
    except (OSError, RuntimeError, smtplib.SMTPException, ValueError):
        app.logger.exception("Could not send Bonfire pass email")
        return jsonify(
            error="Your pass was created, but the email could not be sent. "
            "Please check the SMTP configuration and try again."
        ), 503

    return jsonify(message=f"Your Bonfire pass was emailed to {details['email']}.")


if __name__ == "__main__":
    app.run(debug=True)
