"""Search the web and fetch pages. Standard library only, no accounts or keys."""
import html
import ipaddress
import json
import re
import socket
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote_plus, urljoin, urlsplit

AGENT = "Mozilla/5.0 (compatible; Spedicus personal assistant)"
MAX_BYTES = 3_000_000
MAX_PICTURE = 25_000_000
LONGEST_WAIT = 30  # Seconds to wait when a site asks for a pause.
SEARCH = "https://html.duckduckgo.com/html/?q="
WIKIPEDIA = ("https://en.wikipedia.org/w/api.php?action=query&list=search&format=json"
             "&srlimit=6&srsearch=")
ARTICLE = "https://en.wikipedia.org/wiki/"
BING = "https://www.bing.com/search?format=rss&q="  # Meant for programs, unlike the page.
# The user wants the internet to be used, whatever the model thinks that it knows.
WANTED = re.compile(r"\b(look|search|find|check|use|using|browse|get|see|go|from|with|read)\b[^.?!\n]{0,60}\b(online|internet|the web|google|wikipedia)\b"
                    r"|\bgoogle (it|this|that|him|her|them|for|what|who|how)\b|\blook (\S+ ){1,5}up\b|\blook up\b|\bsearch (it|this|that) up\b", re.I)

# "Can you use the internet?" only asks whether he can.
WHETHER = re.compile(r"^\W*(?:so |and |but |hey |ok(?:ay)? )*(?:can|could|do|are) you\b[^.?!\n]{0,30}\b(?:use|access|have|connected|get|go|browse|search)\b[^.?!\n]{0,20}\b(?:online|internet|web)\b(?: access)?(?: now| yet)?\W*$", re.I)


class WebError(Exception):
    wait = None  # Seconds the site asked us to wait, if it did.


def check_address(url):
    """Allow only public web addresses, so that a page cannot point Spedicus at the
    router, other devices at home, or programs on this computer."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise WebError(f"Not a web address: {url}")
    try:
        found = {item[4][0] for item in socket.getaddrinfo(parts.hostname, None)}
    except (OSError, UnicodeError):
        return  # Unknown name: the request itself will fail and say so.
    if not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in found):
        raise WebError(f"{parts.hostname} is on this computer or the home network, not the web.")


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_address(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    """Return (final address, content type, text)."""
    return _open(url, _as_text)


def download(url, kinds=("image/",)):
    """Return the bytes of a picture."""
    def as_picture(reply):
        if not reply.headers.get_content_type().startswith(kinds):
            raise WebError("This is not a picture.")
        raw = reply.read(MAX_PICTURE + 1)
        if len(raw) > MAX_PICTURE:
            raise WebError("This picture is too large.")
        return raw
    return patiently(lambda: _open(url, as_picture))


def patiently(attempt):
    """Try up to twice more if a site asks for a short pause."""
    for more in (True, True, False):
        try:
            return attempt()
        except WebError as exc:
            if not more or exc.wait is None or exc.wait > LONGEST_WAIT:
                raise
            time.sleep(exc.wait + 1)


def patient_fetch(url):
    return patiently(lambda: fetch(url))


def _as_text(reply):
    kind = reply.headers.get_content_type()
    if not (kind.startswith("text/") or "json" in kind or "xml" in kind):
        raise WebError(f"This is a {kind} file, not a page that can be read.")
    raw = reply.read(MAX_BYTES)
    charset = reply.headers.get_content_charset() or "utf-8"
    try:
        text = raw.decode(charset, "replace")
    except LookupError:
        text = raw.decode("utf-8", "replace")
    return reply.geturl(), kind, text


def _open(url, use):
    check_address(url)
    request = urllib.request.Request(url, headers={
        "User-Agent": AGENT, "Accept": "text/html,text/plain,application/json;q=0.9,*/*;q=0.5",
        "Accept-Language": "en"})
    try:
        with urllib.request.build_opener(_Redirects).open(request, timeout=20) as reply:
            return use(reply)
    except urllib.error.HTTPError as exc:
        problem = WebError("The site says it is getting too many requests." if exc.code == 429
                           else f"The site answered with error {exc.code}.")
        after = exc.headers.get("Retry-After") or ""
        # Some do not say how long.
        problem.wait = (int(after) if after.isdigit() else 8) if exc.code == 429 else None
        raise problem from exc
    except (OSError, ValueError) as exc:
        raise WebError(f"Could not open the page: {getattr(exc, 'reason', exc)}") from exc


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg", "nav", "footer", "form",
            "header", "aside", "iframe", "select", "button"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section",
             "article", "pre", "table", "ul", "ol", "dt", "dd", "blockquote", "main"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.title, self.skipping, self.in_title = [], "", [], False

    def handle_starttag(self, tag, attrs):
        if tag == "title" and not self.title:
            self.in_title = True
        elif tag in self.SKIP:
            self.skipping.append(tag)
        elif tag in self.BLOCK:
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append(" | ")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag in self.skipping:
            # Also closes anything left open inside it.
            del self.skipping[len(self.skipping) - 1 - self.skipping[::-1].index(tag):]
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skipping:
            self.out.append(data)


def page_text(source):
    """Return (title, readable text) of an HTML page."""
    parser = _Text()
    parser.feed(source)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.out).splitlines())
    return " ".join(parser.title.split()), "\n".join(line for line in lines if line.strip(" |"))


def read(url):
    """Return (final address, title, text)."""
    if "://" not in url:
        url = "https://" + url
    final, kind, text = fetch(url)
    title = ""
    if "html" in kind or text.lstrip()[:15].lower().startswith(("<!doctype html", "<html")):
        title, text = page_text(text)
    if len(text.strip()) < 40:
        raise WebError("The page has no readable text. It may need a real browser.")
    return final, title or urlsplit(final).hostname, text


def _plain(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def parse_results(source):
    """Pick (title, address, summary) out of DuckDuckGo's plain results page."""
    found = []
    for block in re.split(r'<div[^>]+class="[^"]*\bresult\b[^"]*"', source)[1:]:
        link = re.search(r'<a[^>]+class="result__a"[^>]*>(.*?)</a>', block, re.S)
        address = link and re.search(r'href="([^"]+)"', link[0])
        if not address:
            continue
        address = urljoin("https://duckduckgo.com/", html.unescape(address[1]))
        parts = urlsplit(address)
        if (parts.hostname or "").endswith("duckduckgo.com"):
            address = parse_qs(parts.query).get("uddg", [""])[0]  # Empty for adverts.
        if not address.startswith("http"):
            continue
        summary = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', block, re.S)
        found.append((_plain(link[1]), address, _plain(summary[1]) if summary else ""))
    return found


def parse_feed(source):
    """The same out of a list of results made for programs (RSS)."""
    found = []
    for item in re.findall(r"<item>(.*?)</item>", source, re.S):
        title, address, summary = (_plain(html.unescape(m[1])) if (m := re.search(rf"<{tag}>(.*?)</{tag}>", item, re.S)) else ""
                                   for tag in ("title", "link", "description"))
        if title and address.startswith("http"):
            found.append((title, address, summary))
    return found


def _ask_wikipedia(query):
    reply = json.loads(fetch(WIKIPEDIA + quote_plus(query))[2])
    if "error" in reply:  # Sent like any other answer, mostly when it is busy.
        busy = WebError(f"It answered: {_plain(str(reply['error'].get('info')))[:200]}")
        busy.wait = 5
        raise busy
    return reply["query"]["search"]


def _from_wikipedia(hits):
    return [(h["title"], ARTICLE + h["title"].replace(" ", "_"), _plain(h.get("snippet", ""))) for h in hits]


def search(query, limit=6):
    """Return (where the results came from, [(title, address, summary)])."""
    try:
        page = fetch(SEARCH + quote_plus(query))[2]
        found = parse_results(page)
        if found:
            return "DuckDuckGo", found[:limit]
        problem = ("It asked for proof that a person is searching." if "anomaly" in page
                   else "It gave no results.")
    except WebError as exc:
        problem = str(exc)
    # DuckDuckGo sometimes turns programs away. Take the no, and ask somebody else.
    try:
        found = parse_feed(fetch(BING + quote_plus(query))[2])
        wanted = set(re.findall(r"\w{3,}", query.lower()))

        def fits(result):
            return len(wanted & set(re.findall(r"\w{3,}", f"{result[0]} {result[2]}".lower())))
        if found and max(map(fits, found)) * 2 > len(wanted):
            return "Bing", sorted(found, key=fits, reverse=True)[:limit]
        # It often follows only the first word, so that a character called Levi becomes a pair of jeans.
        if found:
            try:
                found += _from_wikipedia(patiently(lambda: _ask_wikipedia(query)))
            except (WebError, ValueError, KeyError, TypeError):
                pass
            return "Bing and Wikipedia", sorted(found, key=fits, reverse=True)[:limit]
        problem += " Bing gave no results."
    except WebError as exc:
        problem += f" Bing: {exc}"
    try:
        hits = patiently(lambda: _ask_wikipedia(query))
    except (WebError, ValueError, KeyError, TypeError) as exc:
        raise WebError(f"Search is not working right now. DuckDuckGo: {problem} Wikipedia: {exc} "
                       "Do not search or study again now. Tell the user, and mark anything you "
                       "answer from memory as unchecked.") from exc
    return f"Wikipedia only (DuckDuckGo: {problem})", _from_wikipedia(hits)[:limit]


def wanted(text):
    return bool(WANTED.search(text)) and not WHETHER.match(text)
