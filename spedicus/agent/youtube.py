"""Post finished videos to the user's own YouTube channel, through YouTube's official way in.

The user makes a free Google "client" once and signs in on Google's page. Spedicus
never sees the password, and may only upload: it cannot read or delete anything there.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlencode

from .transfers import Transfer

SIGN_IN = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"
PIECE = 8 << 20  # Bytes sent at a time. YouTube wants a multiple of 256 KB.
WHO = ("public", "unlisted", "private")


class PostError(Exception):
    pass


def read_post(folder):
    """(title, description) from post.txt, which the user may have edited."""
    try:
        text = (folder / "post.txt").read_text(encoding="utf-8-sig").replace("<", "").replace(">", "")
    except FileNotFoundError:
        raise PostError(f"There is no post.txt in {folder}. Write one: the title on the first line, then the text.") from None
    title, _, rest = text.strip().partition("\n")
    if not title.strip():
        raise PostError("post.txt is empty. Put the title on its first line.")
    return title.strip()[:100], rest.strip().encode()[:4900].decode("utf-8", "ignore")


class YouTube:
    def __init__(self, home):
        self.path = Path(home) / "youtube.json"
        self.waiting = {}  # Sign-ins that have begun: state -> (verifier, address to come back to).

    def _load(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}

    def _save(self, saved):
        draft = self.path.with_suffix(".tmp")
        draft.touch(mode=0o600)
        draft.write_text(json.dumps(saved), encoding="utf-8")
        os.replace(draft, self.path)

    @property
    def connected(self):
        return bool(self._load().get("refresh"))

    def begin(self, client, back):
        """Take the file from Google and return the address of Google's sign-in page."""
        try:
            client = json.loads(client)["installed"]
            self._save({"id": client["client_id"], "secret": client["client_secret"]})
        except (ValueError, KeyError, TypeError):
            raise PostError("This is not the right file. In Google Cloud, make a client of the type "
                            "\"Desktop app\" and download its JSON file.") from None
        verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(24)
        self.waiting = {state: (verifier, back)}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        return SIGN_IN + "?" + urlencode({
            "client_id": client["client_id"], "redirect_uri": back, "response_type": "code", "scope": SCOPE,
            "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
            "access_type": "offline", "prompt": "consent"})

    def finish(self, state, code):
        """The user came back from Google's page."""
        if state not in self.waiting or not code:
            raise PostError("The sign-in was not finished. Try again from Settings.")
        verifier, back = self.waiting.pop(state)
        saved = self._load()
        reply = self._token(saved, grant_type="authorization_code", code=code, code_verifier=verifier, redirect_uri=back)
        if SCOPE not in reply.get("scope", SCOPE).split() or not reply.get("refresh_token"):
            raise PostError("Google did not give permission to upload. Try again and tick the box for YouTube.")
        self._save({**saved, "refresh": reply["refresh_token"]})

    def disconnect(self):
        token = self._load().get("refresh")
        self.path.unlink(missing_ok=True)
        if token:
            try:
                self._send("POST", REVOKE, urlencode({"token": token}).encode(),
                           {"Content-Type": "application/x-www-form-urlencoded"})
            except PostError:
                pass  # Forgotten here in any case.

    def _token(self, saved, **more):
        body = urlencode({"client_id": saved["id"], "client_secret": saved["secret"], **more}).encode()
        return json.loads(self._send("POST", TOKEN, body, {"Content-Type": "application/x-www-form-urlencoded"})[2])

    def _send(self, method, url, body, headers):
        """Return (status, headers, body). A 308 means: go on with the rest of the file."""
        request = urllib.request.Request(url, body, headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=120) as reply:
                return reply.status, reply.headers, reply.read()
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            if exc.code == 308:
                return 308, exc.headers, raw
            raise self._explain(exc.code, raw) from None
        except OSError as exc:
            problem = PostError(f"Could not reach Google: {getattr(exc, 'reason', exc)}")
            problem.again = True
            raise problem from None

    @staticmethod
    def _explain(status, raw):
        try:
            error = json.loads(raw)
            detail = error.get("error_description") or error["error"]["message"]
            why = error["error"] if isinstance(error["error"], str) else (error["error"].get("errors") or [{}])[0].get("reason", "")
        except (ValueError, KeyError, TypeError, AttributeError):
            detail = why = ""
        text = {"invalid_grant": "The sign-in has ended. Connect YouTube again in Settings. If this happens every "
                                 "week, the Google app is still set to Testing: see the guide.",
                "quotaExceeded": "YouTube's limit for today is used up. Try again tomorrow.",
                "uploadLimitExceeded": "This channel has posted as many videos as YouTube allows for now.",
                "youtubeSignupRequired": "This Google account has no YouTube channel yet.",
                "accessNotConfigured": "Turn on \"YouTube Data API v3\" for your project in Google Cloud first.",
                }.get(why) or f"Google refused with error {status}. {re.sub('<[^>]+>', '', detail)[:300]}".strip()
        problem = PostError(text)
        problem.again = status >= 500
        return problem

    def post(self, video, title, description, who, stopping):
        """Upload a video. Returns its address."""
        saved = self._load()
        if not saved.get("refresh"):
            raise PostError("YouTube is not connected yet. Tell the user to open Settings and connect it.")
        access = self._token(saved, grant_type="refresh_token", refresh_token=saved["refresh"])["access_token"]
        size, allowed = video.stat().st_size, {"Authorization": f"Bearer {access}"}
        about = {"snippet": {"title": title, "description": description},
                 # The voice is made by a computer, so say so.
                 "status": {"privacyStatus": who, "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
        _, headers, _ = self._send("POST", UPLOAD, json.dumps(about).encode(), {
            **allowed, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/*",
            "X-Upload-Content-Length": str(size)})
        address, done, failed = headers["Location"], 0, 0
        with Transfer("YouTube: " + title, video.name, size, "up") as shown, open(video, "rb") as file:
            while True:
                if stopping.is_set():
                    raise PostError("Stopped by the user. Nothing was posted.")
                file.seek(done)
                piece = file.read(PIECE)
                span = f"bytes {done}-{done + len(piece) - 1}/{size}"
                try:
                    if failed:  # Ask how much arrived.
                        piece, span = b"", f"bytes */{size}"
                    status, headers, body = self._send("PUT", address, piece, {**allowed, "Content-Range": span})
                except PostError as exc:
                    failed += 1
                    if not getattr(exc, "again", False) or failed > 5:
                        raise
                    time.sleep(min(30, 2 ** failed))
                    continue
                failed = 0
                if status != 308:
                    return "https://youtu.be/" + json.loads(body)["id"]
                arrived = re.search(r"-(\d+)$", headers.get("Range") or "")
                done = int(arrived[1]) + 1 if arrived else 0
                shown.at(done)
