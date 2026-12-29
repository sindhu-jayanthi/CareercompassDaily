from pathlib import Path
from email.message import EmailMessage
import os
import smtplib
from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates"

def render_digest(region_name: str, matches: list[dict], stats: dict) -> tuple[str, str]:
    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR),
                      autoescape=select_autoescape(["html", "xml"]))
    template = env.get_template("digest.html")
    subject = f"Remote AI Jobs - {region_name} - {len(matches)} new matches"
    html = template.render(region_name=region_name, matches=matches, stats=stats)
    return subject, html

def send_email(subject: str, html: str) -> None:
    sender = os.getenv("GMAIL_ADDRESS", "").strip()
    password = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "")
    recipient = os.getenv("TO_EMAIL", "").strip()
    cc = [x.strip() for x in os.getenv("CC_EMAILS", "").split(",") if x.strip()]
    missing = [name for name, value in (
        ("GMAIL_ADDRESS", sender), ("GMAIL_APP_PASSWORD", password), ("TO_EMAIL", recipient)
    ) if not value]
    if missing:
        raise RuntimeError("Missing email configuration: " + ", ".join(missing))
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg.set_content("Your email client does not support HTML. Open this message in an HTML-capable client.")
    msg.add_alternative(html, subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:
        smtp.login(sender, password)
        smtp.send_message(msg, to_addrs=[recipient, *cc])
