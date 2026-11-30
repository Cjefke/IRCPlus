
#!/usr/bin/env python3
# ============================================================
# TopicBot v2.0
# Automatic IRC Channel Topic Manager
# IRCPlus.nl
# Python 3 - Standard library only
# ============================================================

import socket
import ssl
import re
import time
import html
import json
import logging
import urllib.request
import os

# ============================================================
# CONFIGURATION
# ============================================================

SERVER = "localhost"
TLS_PORT = 6697
PLAIN_PORT = 6667

USE_SSL = True
SSL_VERIFY = True

NICK = "TopicBot"
IDENT = "topicbot"
REALNAME = "IRC Channel Topic Manager"

SERVER_PASSWORD = ""
NICKSERV_PASSWORD = ""

CHANNELS = [
    "#mIRC",
    "#Eggdrop",
    "#UnrealIRCd",
    "#Anope",
    "#WeeChat",
    "#InspIRCd",
    "#irssi",
    "#HexChat",
]

RECONNECT_DELAY = 30
UPDATE_INTERVAL = 6 * 60 * 60
HTTP_TIMEOUT = 20

MAX_TOPIC_LENGTH = 390

VERSION_CACHE = "versions.json"

# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [TopicBot] %(levelname)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            "topicbot.log",
            encoding="utf-8"
        )
    ]
)

# ============================================================
# VERSION CACHE
# ============================================================

def load_cache():
    try:
        with open(VERSION_CACHE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cache(data):
    try:
        with open(VERSION_CACHE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except Exception as exc:
        logging.warning("Could not save version cache: %s", exc)


version_cache = load_cache()


def cached_version(key, value):
    if value:
        version_cache[key] = value
        save_cache(version_cache)
        return value

    old = version_cache.get(key)

    if old:
        logging.warning(
            "Using cached version for %s: %s",
            key, old
        )
        return old

    return None


# ============================================================
# HTTP FUNCTIONS
# ============================================================

def fetch(url):

    try:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "TopicBot/2.0 IRCPlus",
                "Accept": "text/html,application/json"
            }
        )

        with urllib.request.urlopen(
            request,
            timeout=HTTP_TIMEOUT
        ) as response:

            return response.read().decode(
                "utf-8",
                errors="replace"
            )

    except Exception as exc:

        logging.warning(
            "Website error: %s (%s)",
            url, exc
        )

        return None


def clean_html(data):

    if not data:
        return ""

    data = re.sub(
        r"<script\b[^>]*>.*?</script>",
        " ",
        data,
        flags=re.IGNORECASE | re.DOTALL
    )

    data = re.sub(
        r"<style\b[^>]*>.*?</style>",
        " ",
        data,
        flags=re.IGNORECASE | re.DOTALL
    )

    data = re.sub(r"<[^>]+>", " ", data)

    data = html.unescape(data)

    return re.sub(r"\s+", " ", data).strip()


# ============================================================
# SOFTWARE VERSION CHECKERS
# ============================================================

def get_mirc():

    data = fetch("https://www.mirc.com/get.html")
    version = None

    if data:
        text = clean_html(data)

        match = re.search(
            r"mIRC\s+v?([0-9]+\.[0-9]+)",
            text,
            re.IGNORECASE
        )

        if match:
            version = match.group(1)

    version = cached_version("mirc", version)

    return {
        "version": version,
        "download": "https://www.mirc.com/get.html"
    }


def get_eggdrop():

    data = fetch("https://www.eggheads.org/download/")
    version = None

    if data:
        text = clean_html(data)

        patterns = [
            r"Eggdrop\s+v?([0-9]+\.[0-9]+\.[0-9]+)",
            r"Latest Stable Release.*?([0-9]+\.[0-9]+\.[0-9]+)"
        ]

        for pattern in patterns:

            match = re.search(
                pattern,
                text,
                re.IGNORECASE
            )

            if match:
                version = match.group(1)
                break

    version = cached_version("eggdrop", version)

    return {
        "version": version,
        "download": "https://www.eggheads.org/download/"
    }


def get_unrealircd():

    # Official UnrealIRCd FAQ:
    # https://www.unrealircd.org/docs/FAQ

    data = fetch(
        "https://www.unrealircd.org/docs/FAQ"
    )

    version = None

    if data:
        text = clean_html(data)

        patterns = [
            r"latest Stable version is\s+([0-9]+\.[0-9]+\.[0-9]+)",
            r"UnrealIRCd\s+([0-9]+\.[0-9]+\.[0-9]+)\s+released"
        ]

        for pattern in patterns:

            match = re.search(
                pattern,
                text,
                re.IGNORECASE
            )

            if match:
                version = match.group(1)
                break

    version = cached_version("unrealircd", version)

    return {
        "version": version,
        "download": "https://www.unrealircd.org/download/"
    }


def get_anope():

    # Official Anope homepage:
    # https://www.anope.org/

    data = fetch("https://www.anope.org/")

    stable = None
    development = None

    if data:
        text = clean_html(data)

        stable_match = re.search(
            r"Latest Stable Release:\s*Anope\s+([0-9]+\.[0-9]+\.[0-9]+)",
            text,
            re.IGNORECASE
        )

        development_match = re.search(
            r"Latest Development Release:\s*Anope\s+([0-9]+\.[0-9]+\.[0-9]+)",
            text,
            re.IGNORECASE
        )

        if stable_match:
            stable = stable_match.group(1)

        if development_match:
            development = development_match.group(1)

    stable = cached_version("anope_stable", stable)

    development = cached_version(
        "anope_development",
        development
    )

    return {
        "version": stable,
        "development": development,
        "download": "https://www.anope.org/"
    }


def get_weechat():

    data = fetch("https://weechat.org/")
    version = None

    if data:
        text = clean_html(data)

        match = re.search(
            r"v([0-9]+\.[0-9]+\.[0-9]+)",
            text
        )

        if match:
            version = match.group(1)

    version = cached_version("weechat", version)

    return {
        "version": version,
        "download": "https://weechat.org/download/"
    }


# ============================================================
# BUILD CHANNEL TOPICS
# ============================================================

def build_topics():

    logging.info("Checking official software websites...")

    mirc = get_mirc()
    eggdrop = get_eggdrop()
    unreal = get_unrealircd()
    anope = get_anope()
    weechat = get_weechat()

    topics = {}

    # --------------------------------------------------------
    # mIRC
    # --------------------------------------------------------

    topics["#mIRC"] = (
        f"mIRC {mirc['version'] or 'IRC Client'} "
        ":: Official Windows IRC Client "
        f":: Download {mirc['download']} "
        ":: FAQ https://www.mirc.com/faq.html "
        ":: News https://www.mirc.com/news.html "
        ":: Ask your questions and stay a while! "
        ":: More than 3 lines of script? Use a pastebin!"
    )

    # --------------------------------------------------------
    # Eggdrop
    # --------------------------------------------------------

    topics["#Eggdrop"] = (
        "The Eggdrop IRC Bot "
        f":: Latest stable: Eggdrop {eggdrop['version'] or 'see website'} "
        f":: Download {eggdrop['download']} "
        ":: Documentation https://docs.eggheads.org/ "
        ":: Wiki https://wiki.eggheads.org/ "
        ":: Development https://github.com/eggheads/eggdrop "
        ":: Scripts https://tclarchive.github.io/ "
        ":: Forum https://forum.eggheads.org/"
    )

    # --------------------------------------------------------
    # UnrealIRCd
    # --------------------------------------------------------

    topics["#UnrealIRCd"] = (
        "UnrealIRCd - Advanced IRC Server Software "
        f":: Latest stable: UnrealIRCd {unreal['version'] or 'see website'} "
        f":: Download {unreal['download']} "
        ":: FAQ https://www.unrealircd.org/docs/FAQ "
        ":: Documentation https://www.unrealircd.org/docs/ "
        ":: GitHub https://github.com/unrealircd/unrealircd "
        ":: Keep your IRC network secure and updated!"
    )

    # --------------------------------------------------------
    # Anope
    # --------------------------------------------------------

    topics["#Anope"] = (
        "Anope IRC Services "
        f":: Latest stable: {anope['version'] or 'see website'} "
        f":: Development: {anope['development'] or 'see website'} "
        f":: Download {anope['download']} "
        ":: Documentation https://docs.anope.org/ "
        ":: GitHub https://github.com/anope/anope "
        ":: Powerful and flexible IRC Services!"
    )

    # --------------------------------------------------------
    # WeeChat
    # --------------------------------------------------------

    topics["#WeeChat"] = (
        f"WeeChat {weechat['version'] or 'IRC Client'} "
        ":: Fast, light and extensible IRC client "
        f":: Download {weechat['download']} "
        ":: Documentation https://weechat.org/doc/ "
        ":: Scripts https://weechat.org/scripts/ "
        ":: GitHub https://github.com/weechat/weechat"
    )

    # --------------------------------------------------------
    # InspIRCd
    # --------------------------------------------------------

    topics["#InspIRCd"] = (
        "InspIRCd :: Modular IRC Server Software "
        ":: Website https://www.inspircd.org/ "
        ":: Documentation https://docs.inspircd.org/ "
        ":: GitHub https://github.com/inspircd/inspircd "
        ":: Questions, support and development welcome!"
    )

    # --------------------------------------------------------
    # irssi
    # --------------------------------------------------------

    topics["#irssi"] = (
        "irssi :: The terminal-based IRC client "
        ":: Website https://irssi.org/ "
        ":: Documentation https://irssi.org/documentation/ "
        ":: GitHub https://github.com/irssi/irssi "
        ":: Scripts and support welcome!"
    )

    # --------------------------------------------------------
    # HexChat
    # --------------------------------------------------------

    topics["#HexChat"] = (
        "HexChat :: IRC Client for Windows and Linux "
        ":: Website https://hexchat.github.io/ "
        ":: GitHub https://github.com/hexchat/hexchat "
        ":: Questions, scripts and support welcome!"
    )

    return topics


# ============================================================
# TOPIC BOT
# ============================================================

class TopicBot:

    def __init__(self):

        self.sock = None
        self.connected = False
        self.buffer = b""

        self.channels_joined = set()
        self.privileges = {}

        self.current_topics = {}
        self.topic_templates = {}

        self.prefix_modes = {
            "q": "~",
            "a": "&",
            "o": "@",
            "h": "%",
            "v": "+"
        }

        self.parameter_modes = set()

        self.last_update = 0
        self.registered = False

    # ========================================================
    # IRC SEND
    # ========================================================

    def send(self, line):

        if not self.connected:
            return

        try:
            self.sock.sendall(
                (line + "\r\n").encode("utf-8")
            )

            logging.debug(">> %s", line)

        except Exception as exc:

            logging.error("IRC send error: %s", exc)
            self.connected = False

    # ========================================================
    # CONNECT
    # ========================================================

    def connect(self):

        ports = []

        if USE_SSL:
            ports.append((TLS_PORT, True))

        ports.append((PLAIN_PORT, False))

        for port, use_tls in ports:

            raw = None

            try:

                logging.info(
                    "Connecting to %s:%s SSL=%s",
                    SERVER, port, use_tls
                )

                raw = socket.create_connection(
                    (SERVER, port),
                    timeout=15
                )

                if use_tls:

                    if SSL_VERIFY:
                        context = ssl.create_default_context()
                    else:
                        context = ssl._create_unverified_context()

                    connection = context.wrap_socket(
                        raw,
                        server_hostname=SERVER
                    )

                else:
                    connection = raw

                connection.settimeout(1)

                self.sock = connection
                self.connected = True

                logging.info("Connected successfully.")

                if SERVER_PASSWORD:
                    self.send("PASS " + SERVER_PASSWORD)

                self.send(
                    f"USER {IDENT} 0 * :{REALNAME}"
                )

                self.send("NICK " + NICK)

                return True

            except Exception as exc:

                logging.warning(
                    "Connection failed on port %s: %s",
                    port, exc
                )

                try:
                    if raw:
                        raw.close()
                except Exception:
                    pass

        return False

    # ========================================================
    # PREFIX AND CHANMODES
    # ========================================================

    def parse_server_features(self, line):

        match = re.search(
            r"PREFIX=\(([^)]+)\)(\S+)",
            line
        )

        if match:

            modes = match.group(1)
            symbols = match.group(2)

            self.prefix_modes = dict(
                zip(modes, symbols)
            )

            logging.info(
                "PREFIX detected: %s",
                self.prefix_modes
            )

        match = re.search(
            r"CHANMODES=([^ ]+)",
            line
        )

        if match:

            groups = match.group(1).split(",")

            self.parameter_modes = set(
                groups[0] + groups[1] + groups[2]
            )

    # ========================================================
    # PRIVILEGE CHECK
    # ========================================================

    def has_privileges(self, channel):

        modes = self.privileges.get(
            channel.lower(),
            set()
        )

        return bool(
            modes.intersection({"q", "a", "o", "h"})
        )

    # ========================================================
    # TOPIC UPDATE
    # ========================================================

    def update_topic(self, channel):

        if not self.has_privileges(channel):
            return

        topic = self.topic_templates.get(channel)

        if not topic:
            return

        topic = " ".join(topic.split())

        if len(topic) > MAX_TOPIC_LENGTH:
            topic = topic[:MAX_TOPIC_LENGTH - 3] + "..."

        existing = self.current_topics.get(
            channel.lower()
        )

        if existing == topic:

            logging.info(
                "%s: Topic already up to date.",
                channel
            )

            return

        logging.info(
            "%s: Updating channel topic.",
            channel
        )

        self.send(
            f"TOPIC {channel} :{topic}"
        )

    # ========================================================
    # HANDLE IRC MODE
    # ========================================================

    def handle_mode(self, line):

        match = re.match(
            r":([^ ]+) MODE ([^ ]+) ([^ ]+)(?: (.*))?",
            line
        )

        if not match:
            return

        channel = match.group(2)

        if not channel.startswith("#"):
            return

        mode_string = match.group(3)
        arguments = (match.group(4) or "").split()

        adding = True
        arg_index = 0

        for mode in mode_string:

            if mode == "+":
                adding = True
                continue

            if mode == "-":
                adding = False
                continue

            needs_argument = (
                mode in self.prefix_modes
                or mode in self.parameter_modes
            )

            if mode not in self.prefix_modes:

                if mode in self.parameter_modes and arg_index < len(arguments):
                    if adding or mode in self.parameter_modes:
                        arg_index += 1

                continue

            if arg_index >= len(arguments):
                continue

            target = arguments[arg_index]
            arg_index += 1

            if target.lower() != NICK.lower():
                continue

            channel_key = channel.lower()

            if channel_key not in self.privileges:
                self.privileges[channel_key] = set()

            if mode in ("q", "a", "o", "h"):

                if adding:

                    self.privileges[channel_key].add(mode)

                    logging.info(
                        "Received +%s in %s",
                        mode, channel
                    )

                    self.update_topic(channel)

                else:

                    self.privileges[channel_key].discard(mode)

                    logging.info(
                        "Lost +%s in %s",
                        mode, channel
                    )

    # ========================================================
    # HANDLE NAMES
    # ========================================================

    def handle_names(self, line):

        match = re.search(
            r" 353 \S+ [=*@] (#[^ ]+) :(.*)",
            line
        )

        if not match:
            return

        channel = match.group(1)
        names = match.group(2).split()

        reverse_prefix = {
            symbol: mode
            for mode, symbol in self.prefix_modes.items()
        }

        channel_key = channel.lower()

        for entry in names:

            nick = entry
            found_modes = set()

            while nick and nick[0] in reverse_prefix:

                symbol = nick[0]
                mode = reverse_prefix[symbol]

                found_modes.add(mode)
                nick = nick[1:]

            if nick.lower() == NICK.lower():

                self.privileges[channel_key] = found_modes.intersection(
                    {"q", "a", "o", "h"}
                )

                if self.has_privileges(channel):
                    self.update_topic(channel)

    # ========================================================
    # HANDLE IRC LINES
    # ========================================================

    def handle_line(self, line):

        logging.debug("<< %s", line)

        if line.startswith("PING"):

            self.send(
                "PONG " + line.split(" ", 1)[1]
            )

            return

        if " 005 " in line:
            self.parse_server_features(line)
            return

        # Registration successful

        if " 001 " in line:

            logging.info("IRC registration completed.")

            self.registered = True

            if NICKSERV_PASSWORD:

                self.send(
                    f"PRIVMSG NickServ :IDENTIFY {NICKSERV_PASSWORD}"
                )

            self.topic_templates = build_topics()
            self.last_update = time.time()

            for channel in CHANNELS:

                self.send("JOIN " + channel)
                time.sleep(0.2)

            return

        # Own JOIN

        if " JOIN " in line:

            match = re.search(
                r"^:([^!]+)!.* JOIN :?(#[^ ]+)",
                line
            )

            if match:

                nick = match.group(1)
                channel = match.group(2)

                if nick.lower() == NICK.lower():

                    self.channels_joined.add(
                        channel.lower()
                    )

                    logging.info(
                        "Joined %s",
                        channel
                    )

            return

        # Channel modes

        if " MODE " in line:
            self.handle_mode(line)
            return

        # NAMES reply

        if " 353 " in line:
            self.handle_names(line)
            return

        # Current channel topic

        if " 332 " in line:

            match = re.search(
                r" 332 \S+ (#[^ ]+) :(.*)",
                line
            )

            if match:

                channel = match.group(1)

                self.current_topics[
                    channel.lower()
                ] = match.group(2)

                if self.has_privileges(channel):
                    self.update_topic(channel)

            return

        # Topic changed

        if " TOPIC " in line:

            match = re.search(
                r" TOPIC (#[^ ]+) :(.*)",
                line
            )

            if match:

                self.current_topics[
                    match.group(1).lower()
                ] = match.group(2)

            return

    # ========================================================
    # RECEIVE DATA
    # ========================================================

    def receive(self):

        try:

            data = self.sock.recv(4096)

            if not data:
                raise ConnectionError(
                    "IRC server closed the connection"
                )

            self.buffer += data

            while b"\n" in self.buffer:

                raw_line, self.buffer = self.buffer.split(
                    b"\n", 1
                )

                line = raw_line.rstrip(b"\r").decode(
                    "utf-8",
                    errors="replace"
                )

                if line:
                    self.handle_line(line)

        except socket.timeout:
            return

    # ========================================================
    # PERIODIC VERSION CHECK
    # ========================================================

    def periodic_update(self):

        if not self.registered:
            return

        if time.time() - self.last_update < UPDATE_INTERVAL:
            return

        logging.info("Starting scheduled topic update.")

        self.topic_templates = build_topics()

        for channel in CHANNELS:
            self.update_topic(channel)

        self.last_update = time.time()

    # ========================================================
    # MAIN LOOP
    # ========================================================

    def run(self):

        while True:

            try:

                self.registered = False

                self.buffer = b""
                self.channels_joined.clear()
                self.privileges.clear()
                self.current_topics.clear()

                if not self.connect():

                    logging.error(
                        "Could not connect to IRC."
                    )

                    time.sleep(RECONNECT_DELAY)
                    continue

                while self.connected:

                    self.receive()
                    self.periodic_update()

            except KeyboardInterrupt:

                logging.info("TopicBot shutting down.")
                break

            except Exception as exc:

                logging.error(
                    "IRC error: %s",
                    exc
                )

            finally:

                self.connected = False
                self.registered = False

                try:
                    if self.sock:
                        self.sock.close()
                except Exception:
                    pass

                self.sock = None

                self.channels_joined.clear()
                self.privileges.clear()
                self.current_topics.clear()

            logging.info(
                "Reconnecting in %s seconds...",
                RECONNECT_DELAY
            )

            time.sleep(RECONNECT_DELAY)


# ============================================================
# START
# ============================================================

if __name__ == "__main__":

    logging.info("------------------------------------")
    logging.info(" TopicBot v2.0")
    logging.info(" IRC Automatic Topic Manager")
    logging.info(" Server: %s", SERVER)
    logging.info(" Nick: %s", NICK)
    logging.info(" Channels: %s", len(CHANNELS))
    logging.info("------------------------------------")

    bot = TopicBot()
    bot.run()
