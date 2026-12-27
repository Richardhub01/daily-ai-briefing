import os
import smtplib
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.message import EmailMessage
from google import genai
from google.genai import errors, types


GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
SENDER_EMAIL = os.environ["SENDER_EMAIL"]
EMAIL_APP_PASSWORD = os.environ["EMAIL_APP_PASSWORD"]
RECEIVER_EMAIL = os.environ["RECEIVER_EMAIL"]

RSS_URL = "https://news.google.com/rss/search?q=artificial+intelligence+OR+AI+when:1d&hl=en-US&gl=US&ceid=US:en"
req = urllib.request.Request(RSS_URL, headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req) as resp:
    xml_data = resp.read()

root = ET.fromstring(xml_data)
headlines = []
for item in root.findall("./channel/item")[:12]:
    title = item.findtext("title", "")
    link = item.findtext("link", "")
    if title:
        headlines.append(f"- {title} ({link})")

news_text = "\n".join(headlines) if headlines else "No major headlines found today."

client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(
        retry_options=types.HttpRetryOptions(
            attempts=4,
            initial_delay=1.0,
            max_delay=20.0,
        )
    ),
)
prompt = f"""
You are a concise AI news analyst. Based on today's headlines below, write a crisp Daily AI Briefing email in clean HTML format (no markdown, no asterisks, no ```html fences).
Include:
- An <h3>Big Picture</h3> heading followed by a 2-sentence summary in a <p> tag.
- An <h3>Top Stories</h3> heading followed by a <ul> list of the top 5 stories. Each <li> should have a <strong>short headline</strong>, a 1-2 sentence takeaway, and a neat clickable <a href="URL">source link</a>.
- An <h3>Why It Matters</h3> heading followed by one takeaway sentence in a <p> tag.

Headlines:
{news_text}
"""

MODELS = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]

briefing_body = None
for model in MODELS:
    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
        )
        briefing_body = response.text
        break
    except errors.APIError as e:
        if e.code in (429, 503):
            print(f"[WARN] {model} returned {e.code}; trying fallback...")
            continue
        raise

if not briefing_body:
    print("[WARN] All Gemini models unavailable; sending raw headlines fallback.")
    items_html = "".join(f"<li>{line.lstrip('- ')}</li>" for line in headlines) or "<li>No major headlines found today.</li>"
    briefing_body = f"""
    <h3>AI Summary Temporarily Unavailable</h3>
    <p>Gemini was experiencing high demand today, so here are the raw headlines instead:</p>
    <ul>{items_html}</ul>
    """

today = datetime.now().strftime("%B %d, %Y")
msg = EmailMessage()
msg["Subject"] = f"Daily AI Briefing — {today}"
msg["From"] = SENDER_EMAIL
receivers = [email.strip() for email in RECEIVER_EMAIL.split(",") if email.strip()]
msg["To"] = ", ".join(receivers)
msg.add_alternative(briefing_body, subtype="html")
with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
    smtp.login(SENDER_EMAIL, EMAIL_APP_PASSWORD)
    smtp.send_message(msg)

print("Daily AI Briefing sent successfully!")
