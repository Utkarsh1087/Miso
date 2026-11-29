"""Google Workspace (Gmail & Google Calendar) standalone integration for Riko.
Allows Miso to check emails, read unread messages, list calendar events, and schedule meetings.
"""
import datetime
import os
import re
from typing import List, Optional

from riko.config import ROOT

SCOPES = [
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose"
]

CREDENTIALS_FILE = ROOT / "credentials.json"
TOKEN_FILE = ROOT / "token.json"


def is_available() -> bool:
    """Returns True if credentials.json or token.json is present."""
    return TOKEN_FILE.exists() or CREDENTIALS_FILE.exists()


def get_credentials():
    """Retrieves valid user OAuth credentials from token.json or refreshes them."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = None
    if TOKEN_FILE.exists():
        try:
            # Load with token's authorized scopes so existing credentials never fail on new optional scopes
            creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
        except Exception:
            creds = None

    if creds:
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                with open(str(TOKEN_FILE), "w", encoding="utf-8") as token_out:
                    token_out.write(creds.to_json())
            except Exception:
                creds = None

    if not creds or not creds.valid:
        return None

    return creds


# ── Google Calendar Service ──────────────────────────────────────────────────

def get_upcoming_events(days: int = 1, max_results: int = 6) -> str:
    """Fetches upcoming Google Calendar events for the next N days."""
    creds = get_credentials()
    if not creds:
        return "Google Calendar is not connected yet, senpai! Place credentials.json in the folder first."

    try:
        from googleapiclient.discovery import build
        service = build("calendar", "v3", credentials=creds)

        now = datetime.datetime.now(datetime.timezone.utc)
        time_min = now.isoformat()
        time_max = (now + datetime.timedelta(days=days)).isoformat()

        events_result = service.events().list(
            calendarId="primary",
            timeMin=time_min,
            timeMax=time_max,
            maxResults=max_results,
            singleEvents=True,
            orderBy="startTime"
        ).execute()

        events = events_result.get("items", [])
        if not events:
            day_label = "today" if days == 1 else f"the next {days} days"
            return f"You don't have any scheduled events on your calendar for {day_label}, senpai! Your schedule is completely clear."

        lines = [f"Here is your calendar schedule for the next {days} day(s), senpai:"]
        for ev in events:
            summary = ev.get("summary", "Untitled Event")
            start = ev.get("start", {}).get("dateTime", ev.get("start", {}).get("date", ""))
            # Format time if dateTime string present
            if "T" in start:
                try:
                    dt = datetime.datetime.fromisoformat(start)
                    time_str = dt.strftime("%b %d at %I:%M %p").lstrip("0")
                except Exception:
                    time_str = start
            else:
                time_str = f"All day ({start})"
            lines.append(f"• {summary} ({time_str})")

        return "\n".join(lines)
    except Exception as e:
        return f"Could not fetch calendar events: {e}"


def create_calendar_event(summary: str, start_dt: datetime.datetime, duration_mins: int = 60, description: str = "") -> str:
    """Creates a new event on senpai's primary Google Calendar."""
    creds = get_credentials()
    if not creds:
        return "Google Calendar is not connected yet, senpai! Place credentials.json in the folder first."

    try:
        from googleapiclient.discovery import build
        service = build("calendar", "v3", credentials=creds)

        end_dt = start_dt + datetime.timedelta(minutes=duration_mins)
        event_body = {
            "summary": summary,
            "description": description or f"Created by Miso for senpai",
            "start": {
                "dateTime": start_dt.isoformat(),
                "timeZone": "UTC",
            },
            "end": {
                "dateTime": end_dt.isoformat(),
                "timeZone": "UTC",
            },
        }

        created = service.events().insert(calendarId="primary", body=event_body).execute()
        time_str = start_dt.strftime("%b %d at %I:%M %p").lstrip("0")
        return f"Scheduled '{summary}' on your Google Calendar for {time_str}, senpai!"
    except Exception as e:
        return f"Failed to schedule calendar event: {e}"


# ── Gmail Service ────────────────────────────────────────────────────────────

def get_unread_emails(max_results: int = 5) -> str:
    """Fetches recent unread emails from Gmail inbox."""
    creds = get_credentials()
    if not creds:
        return "Gmail is not connected yet, senpai! Place credentials.json in the folder first."

    try:
        from googleapiclient.discovery import build
        service = build("gmail", "v1", credentials=creds)

        results = service.users().messages().list(
            userId="me",
            q="is:unread label:INBOX",
            maxResults=max_results
        ).execute()

        messages = results.get("messages", [])
        if not messages:
            return "You don't have any unread emails in your Gmail inbox right now, senpai! Zero unread!"

        email_summaries = []
        for msg_info in messages:
            msg = service.users().messages().get(userId="me", id=msg_info["id"], format="metadata").execute()
            headers = msg.get("payload", {}).get("headers", [])
            sender = "Unknown"
            subject = "(No Subject)"
            date_str = ""

            for h in headers:
                name = h.get("name", "").lower()
                if name == "from":
                    sender = h.get("value", "Unknown")
                    if "<" in sender:
                        sender = sender.split("<")[0].strip()
                elif name == "subject":
                    subject = h.get("value", "(No Subject)")
                elif name == "date":
                    date_str = h.get("value", "")

            snippet = msg.get("snippet", "")[:90]
            email_summaries.append(f"• From: {sender} | Subject: '{subject}' — {snippet}...")

        header = f"You have {len(messages)} unread email(s) in your inbox, senpai:\n"
        return header + "\n".join(email_summaries)
    except Exception as e:
        return f"Could not check Gmail: {e}"


def search_emails(query: str, max_results: int = 4) -> str:
    """Searches Gmail inbox for a specific query or sender."""
    creds = get_credentials()
    if not creds:
        return "Gmail is not connected yet, senpai! Place credentials.json in the folder first."

    try:
        from googleapiclient.discovery import build
        service = build("gmail", "v1", credentials=creds)

        results = service.users().messages().list(
            userId="me",
            q=query,
            maxResults=max_results
        ).execute()

        messages = results.get("messages", [])
        if not messages:
            return f"No emails matched your search for '{query}', senpai."

        email_summaries = []
        for msg_info in messages:
            msg = service.users().messages().get(userId="me", id=msg_info["id"], format="metadata").execute()
            headers = msg.get("payload", {}).get("headers", [])
            sender = "Unknown"
            subject = "(No Subject)"

            for h in headers:
                name = h.get("name", "").lower()
                if name == "from":
                    sender = h.get("value", "Unknown")
                    if "<" in sender:
                        sender = sender.split("<")[0].strip()
                elif name == "subject":
                    subject = h.get("value", "(No Subject)")

            snippet = msg.get("snippet", "")[:80]
            email_summaries.append(f"• From: {sender} | Subject: '{subject}' ({snippet}...)")

        return f"Found {len(messages)} email(s) for '{query}':\n" + "\n".join(email_summaries)
    except Exception as e:
        return f"Email search failed: {e}"


def classify_urgency(sender: str, subject: str, snippet: str) -> str:
    """Classifies an email as URGENT, NORMAL, or NEWSLETTER based on keywords and sender."""
    import re
    combined = f"{sender} {subject} {snippet}".lower()
    urgent_signals = [r"\burgent\b", r"\baction required\b", r"\basap\b", r"\bdeadline\b", r"\binterview\b", r"\boffer\b", r"\balert\b", r"\bsecurity\b", r"\bexam\b", r"\bwarning\b", r"\bpayment failed\b"]
    newsletter_signals = [r"\bnewsletter\b", r"\bunsubscribe\b", r"\bsale\b", r"\bdiscount\b", r"\bdigest\b", r"\bno-reply\b", r"\bnoreply\b", r"\bpromo\b", r"\bmarketing\b", r"\bweekly update\b"]

    if any(re.search(pat, combined) for pat in urgent_signals):
        return "🚨 URGENT"
    if any(re.search(pat, combined) for pat in newsletter_signals):
        return "📰 NEWSLETTER"
    return "📌 NORMAL"


def triage_emails(max_results: int = 6) -> str:
    """Fetches unread emails and sorts them by urgency tier (Urgent, Normal, Newsletter)."""
    creds = get_credentials()
    if not creds:
        return "Gmail is not connected yet, senpai! Place credentials.json in the project folder first."

    try:
        from googleapiclient.discovery import build
        service = build("gmail", "v1", credentials=creds)

        results = service.users().messages().list(
            userId="me",
            q="is:unread label:INBOX",
            maxResults=max_results
        ).execute()

        messages = results.get("messages", [])
        if not messages:
            return "Inbox zero, senpai! You have no unread emails right now."

        triaged = []
        for msg_info in messages:
            msg = service.users().messages().get(userId="me", id=msg_info["id"], format="metadata").execute()
            headers = msg.get("payload", {}).get("headers", [])
            sender = "Unknown"
            subject = "(No Subject)"
            for h in headers:
                name = h.get("name", "").lower()
                if name == "from":
                    sender = h.get("value", "Unknown")
                    if "<" in sender:
                        sender = sender.split("<")[0].strip()
                elif name == "subject":
                    subject = h.get("value", "(No Subject)")
            snippet = msg.get("snippet", "")[:75]
            tier = classify_urgency(sender, subject, snippet)
            triaged.append((tier, f"[{tier}] From: {sender} | Subject: '{subject}' ({snippet}...)"))

        # Sort so URGENT comes first, then NORMAL, then NEWSLETTER
        order = {"🚨 URGENT": 0, "📌 NORMAL": 1, "📰 NEWSLETTER": 2}
        triaged.sort(key=lambda x: order.get(x[0], 9))

        lines = [item[1] for item in triaged]
        return f"Triaged {len(messages)} unread email(s):\n" + "\n".join(lines)
    except Exception as e:
        return f"Could not triage emails: {e}"


def create_gmail_draft(to_address: str, subject: str, body: str) -> str:
    """Creates a draft email in senpai's Gmail (strictly draft only, never auto-sends)."""
    creds = get_credentials()
    if not creds:
        return "Gmail is not connected yet, senpai! Place credentials.json in the folder first."

    try:
        has_compose = any("compose" in s or "mail.google.com" in s for s in (creds.scopes or []))
        if not has_compose:
            return "Your Google account is currently connected with read-only permissions, senpai. Reading and triaging emails works, but to let me write drafts, compose scope needs to be granted."

        import base64
        from email.message import EmailMessage
        from googleapiclient.discovery import build
        from riko import memory

        message = EmailMessage()
        message.set_content(body)
        message["To"] = to_address.strip()
        message["Subject"] = subject.strip()

        encoded_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
        create_message = {"message": {"raw": encoded_message}}

        service = build("gmail", "v1", credentials=creds)
        draft = service.users().drafts().create(userId="me", body=create_message).execute()

        memory.add_episode(
            f"Prepared Gmail draft to '{to_address}' with subject '{subject}'.",
            emotion="caring",
            tags=["gmail", "draft", "email"]
        )

        return (
            f"Draft created successfully in your Gmail inbox for '{to_address}' with subject '{subject}'! "
            f"I saved it as a draft so you can review and click Send whenever you're ready, senpai."
        )
    except Exception as e:
        return f"Could not create Gmail draft: {e}"
