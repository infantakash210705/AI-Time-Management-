"""SMTP delivery over a real socket and Google deletion sync."""
import socketserver
import threading

from app.config import settings
from app.services import notifications


class FakeSMTP(socketserver.StreamRequestHandler):
    received: list = []

    def handle(self):
        self.wfile.write(b"220 ok\r\n")
        data = False
        for raw in self.rfile:
            line = raw.decode(errors="replace").strip()
            if data:
                if line == ".":
                    data = False
                    self.wfile.write(b"250 ok\r\n")
                else:
                    self.received.append(line)
            elif line.upper() == "DATA":
                data = True
                self.wfile.write(b"354 go\r\n")
            elif line.upper() == "QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            else:
                self.wfile.write(b"250 ok\r\n")


def test_email_is_delivered_over_smtp(monkeypatch):
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FakeSMTP)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
        monkeypatch.setattr(settings, "smtp_port", server.server_address[1])
        monkeypatch.setattr(settings, "smtp_user", "")
        assert notifications.send_email("a@example.com", "Hello", "Body text")
        assert "Body text" in FakeSMTP.received
    finally:
        server.shutdown()
        server.server_close()


def test_email_failure_is_reported(monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "")
    assert notifications.send_email("a@example.com", "x", "y") is False


def test_google_deletion_removes_imported_event():
    from sqlalchemy import func, select

    from app.database import Base, SessionLocal, engine
    from app.models import CalendarEvent, User
    from app.services import google

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        u = User(email="sync@example.com", full_name="Sync", hashed_password="x")
        db.add(u)
        db.commit()
        item = {"id": "abc", "summary": "Call", "start": {"dateTime": "2027-01-04T10:00:00Z"}, "end": {"dateTime": "2027-01-04T11:00:00Z"}}
        q = select(func.count(CalendarEvent.id)).where(CalendarEvent.owner_id == u.id)
        google._upsert(db, u, [item])
        assert db.scalar(q) == 1
        google._upsert(db, u, [{"id": "abc", "status": "cancelled"}])
        db.commit()
        assert db.scalar(q) == 0
