#!/usr/bin/env python3
# TranslateBot - IRCPlus multilingual IRC translator
# Python 3.9+, standard library only.

import json
import logging
import os
import queue
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict

# ------------------------- CONFIGURATION -------------------------

IRC_HOST = os.getenv("IRC_HOST", "ircplus.nl")
IRC_PORT = int(os.getenv("IRC_PORT", "6667"))
IRC_NICK = os.getenv("IRC_NICK", "TranslateBot")
IRC_USER = os.getenv("IRC_USER", "translatebot")
IRC_REALNAME = os.getenv("IRC_REALNAME", "IRCPlus Translation Bot")
IRC_CHANNEL = os.getenv("IRC_CHANNEL", "#IRCPlus")
IRC_PASSWORD = os.getenv("IRC_PASSWORD", "")  # Optional IRC server password

# LibreTranslate:
# Self-hosted default: http://127.0.0.1:5000
# Public hosted instances may require an API key.
TRANSLATE_URL = os.getenv("TRANSLATE_URL", "http://127.0.0.1:5000/translate")
TRANSLATE_API_KEY = os.getenv("TRANSLATE_API_KEY", "")
TARGET_LANGUAGE = "en"

AUTO_TRANSLATE = True
MIN_TEXT_LENGTH = 3
MAX_TEXT_LENGTH = 450
MIN_CONFIDENCE = 35.0
TRANSLATION_COOLDOWN = 1.2
COMMAND_COOLDOWN = 3.0
RECONNECT_DELAY = 15
SOCKET_TIMEOUT = 1.0

LOG_FILE = os.getenv("TRANSLATE_LOG", "translatebot.log")

# ----------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("TranslateBot")

IRC_LINE_LIMIT = 510
IRC_PREFIXES = ("#", "&", "+", "!")


def parse_irc_line(line):
    prefix = ""
    if line.startswith(":"):
        prefix, _, line = line[1:].partition(" ")
    if " :" in line:
        before, trailing = line.split(" :", 1)
    else:
        before, trailing = line, ""
    parts = before.split()
    if not parts:
        return prefix, "", [], trailing
    return prefix, parts[0].upper(), parts[1:], trailing


def nick_from_prefix(prefix):
    return prefix.split("!", 1)[0] if prefix else ""


def clean_text(text):
    # Remove common IRC formatting/control codes before sending to translation.
    text = re.sub(r"\x03(?:\d{1,2}(?:,\d{1,2})?)?", "", text)
    text = re.sub(r"[\x00-\x02\x04-\x1f\x7f]", "", text)
    return text.strip()


class TranslateBot:
    def __init__(self):
        self.sock = None
        self.send_queue = queue.Queue()
        self.translation_queue = queue.Queue(maxsize=250)
        self.running = True
        self.current_nick = IRC_NICK
        self.last_auto_translation = 0.0
        self.last_command = {}
        self.cache = OrderedDict()
        self.cache_limit = 500
        self.seen = OrderedDict()
        self.seen_limit = 300
        self.send_lock = threading.Lock()
        self.languages_cache = {}
        self.languages_cache_time = 0.0
        self.languages_cache_ttl = 3600
        self.language_aliases = {
            "us": "en", "gb": "en", "ukrainian": "uk",
            "english": "en", "dutch": "nl", "nederlands": "nl",
            "german": "de", "deutsch": "de", "french": "fr",
            "spanish": "es", "italian": "it", "portuguese": "pt",
            "russian": "ru", "polish": "pl", "turkish": "tr",
            "ukrainian": "uk", "japanese": "ja", "korean": "ko",
            "chinese": "zh", "arabic": "ar"
        }

    def send_raw(self, line):
        if not self.sock:
            return
        # IRC protocol lines may not exceed 512 bytes including CRLF.
        encoded = line.encode("utf-8", errors="replace")[:IRC_LINE_LIMIT]
        encoded = encoded.decode("utf-8", errors="ignore")
        try:
            with self.send_lock:
                self.sock.sendall((encoded + "\r\n").encode("utf-8"))
        except OSError as exc:
            log.warning("Send failed: %s", exc)

    def send_privmsg(self, target, message):
        message = str(message).replace("\r", " ").replace("\n", " ").strip()
        if not message:
            return
        # Keep a safe margin for nick/channel/protocol overhead.
        max_bytes = 380
        while message:
            chunk = message
            while len(chunk.encode("utf-8")) > max_bytes:
                chunk = chunk[:-1]
            self.send_raw(f"PRIVMSG {target} :{chunk}")
            message = message[len(chunk):].lstrip()
            if message:
                time.sleep(0.25)

    def connect(self):
        log.info("Connecting to %s:%s as %s", IRC_HOST, IRC_PORT, self.current_nick)
        self.sock = socket.create_connection((IRC_HOST, IRC_PORT), timeout=20)
        self.sock.settimeout(SOCKET_TIMEOUT)
        if IRC_PASSWORD:
            self.send_raw(f"PASS {IRC_PASSWORD}")
        self.send_raw(f"NICK {self.current_nick}")
        self.send_raw(f"USER {IRC_USER} 0 * :{IRC_REALNAME}")

    def join_channel(self):
        self.send_raw(f"JOIN {IRC_CHANNEL}")
        log.info("Joining %s", IRC_CHANNEL)

    def translate(self, text, target_language="en"):
        text = clean_text(text)
        if not text:
            raise ValueError("No text to translate")

        cache_key = (text.casefold(), target_language)
        if cache_key in self.cache:
            self.cache.move_to_end(cache_key)
            return self.cache[cache_key], None

        payload = {
            "q": text,
            "source": "auto",
            "target": target_language,
            "format": "text",
        }
        if TRANSLATE_API_KEY:
            payload["api_key"] = TRANSLATE_API_KEY

        request = urllib.request.Request(
            TRANSLATE_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))

        translated = clean_text(result.get("translatedText", ""))
        detected = result.get("detectedLanguage") or {}
        language = detected.get("language")
        confidence = float(detected.get("confidence") or 0)

        if not translated:
            raise ValueError("Translation service returned an empty result")

        self.cache[cache_key] = translated
        self.cache.move_to_end(cache_key)
        while len(self.cache) > self.cache_limit:
            self.cache.popitem(last=False)
        return translated, (language, confidence)

    def queue_translation(self, nick, text, target_language="en", manual=False, reply_target=None):
        try:
            self.translation_queue.put_nowait(
                (nick, text, target_language, manual, reply_target)
            )
        except queue.Full:
            if reply_target:
                self.send_privmsg(reply_target, "Translation queue is busy; please try again shortly.")
            log.warning("Translation queue full; dropped request from %s", nick)

    def translation_worker(self):
        while self.running:
            try:
                item = self.translation_queue.get(timeout=1)
            except queue.Empty:
                continue

            nick, text, target_language, manual, reply_target = item
            try:
                translated, detected = self.translate(text, target_language)

                if manual:
                    source_language = (detected or (None, 0))[0] or "?"
                    self.send_privmsg(
                        reply_target or IRC_CHANNEL,
                        f"[{source_language.upper()} → {target_language.upper()}] {nick}: {translated}",
                    )
                else:
                    language, confidence = detected or (None, 0)
                    # Do not publish English messages or low-confidence guesses.
                    if language == "en":
                        continue
                    if confidence and confidence < MIN_CONFIDENCE:
                        log.info("Skipped low-confidence detection (%s, %.1f%%)", language, confidence)
                        continue
                    if translated.casefold() == clean_text(text).casefold():
                        continue
                    self.send_privmsg(
                        IRC_CHANNEL,
                        f"[EN] {nick}: {translated}",
                    )
                    time.sleep(TRANSLATION_COOLDOWN)

            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    detail = exc.read().decode("utf-8", errors="replace")[:250]
                except Exception:
                    pass
                log.warning("Translation HTTP error %s: %s", exc.code, detail)
                if manual:
                    self.send_privmsg(reply_target or nick, "Translation service error. Check TranslateBot log/config.")
            except Exception as exc:
                log.warning("Translation failed: %s", exc)
                if manual:
                    self.send_privmsg(reply_target or nick, "Sorry, I could not translate that text.")
            finally:
                self.translation_queue.task_done()

    def remember_seen(self, nick, text):
        key = (nick.casefold(), clean_text(text).casefold())
        if key in self.seen:
            return False
        self.seen[key] = time.time()
        while len(self.seen) > self.seen_limit:
            self.seen.popitem(last=False)
        return True

    def get_supported_languages(self, force=False):
        """Fetch all target languages supported by the configured LibreTranslate instance."""
        now = time.time()
        if (not force and self.languages_cache
                and now - self.languages_cache_time < self.languages_cache_ttl):
            return self.languages_cache

        languages_url = TRANSLATE_URL.rsplit("/", 1)[0] + "/languages"
        request = urllib.request.Request(
            languages_url,
            headers={"Accept": "application/json"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                data = json.loads(response.read().decode("utf-8"))
            languages = {}
            for item in data:
                code = str(item.get("code", "")).lower()
                name = str(item.get("name", "")).strip().lower()
                if code:
                    languages[code] = code
                    if name:
                        languages[name] = code
            if languages:
                self.languages_cache = languages
                self.languages_cache_time = now
        except Exception as exc:
            log.warning("Could not retrieve supported languages from %s: %s",
                        languages_url, exc)

        # Fallback if the /languages endpoint is unavailable.
        if not self.languages_cache:
            fallback = (
                "en nl de fr es it pt ru pl tr uk sv no da fi cs sk hu ro bg "
                "el ar he hi id ja ko zh th vi ca et fa gl hr lt lv ms nb "
                "sl sq sr sw tl"
            ).split()
            self.languages_cache = {code: code for code in fallback}
            self.languages_cache_time = now
        return self.languages_cache

    def resolve_language(self, value):
        value = value.strip().lower()
        value = self.language_aliases.get(value, value)
        return self.get_supported_languages().get(value)

    def handle_translate_command(self, nick, target, message):
        # Syntax:
        #   !translate <text>             -> English
        #   !translate <language> <text>  -> requested language
        #   !translate us <text>          -> English (US alias)
        #   !translate uk <text>          -> Ukrainian
        parts = message.strip().split(maxsplit=2)
        if len(parts) < 2:
            self.send_privmsg(
                target,
                "Usage: !translate <text> | !translate <language-code-or-name> <text>"
            )
            return

        language = "en"
        text = message.strip()[len("!translate"):].strip()

        if len(parts) >= 3:
            resolved = self.resolve_language(parts[1])
            if resolved:
                language = resolved
                text = parts[2].strip()

        if not text:
            self.send_privmsg(
                target,
                "Usage: !translate <text> | !translate <language-code-or-name> <text>"
            )
            return
        if len(text) > MAX_TEXT_LENGTH:
            self.send_privmsg(target, f"Please keep translations under {MAX_TEXT_LENGTH} characters.")
            return

        now = time.time()
        last = self.last_command.get(nick.casefold(), 0)
        if now - last < COMMAND_COOLDOWN:
            self.send_privmsg(target, "Please wait a moment before using !translate again.")
            return
        self.last_command[nick.casefold()] = now
        self.queue_translation(nick, text, language, True, target)

    def handle_privmsg(self, nick, target, message):
        if not nick or nick.casefold() == self.current_nick.casefold():
            return

        is_channel = target.casefold() == IRC_CHANNEL.casefold()
        if not is_channel:
            # !translate can also be used in a private message to the bot.
            if target.casefold() == self.current_nick.casefold() and message.lower().startswith("!translate"):
                self.handle_translate_command(nick, nick, message)
            return

        if message.lower().startswith("!translate"):
            self.handle_translate_command(nick, target, message)
            return

        # Do not translate commands, CTCP, URLs-only, or very short messages.
        if not AUTO_TRANSLATE or message.startswith(("!", "/", "\x01")):
            return
        text = clean_text(message)
        if len(text) < MIN_TEXT_LENGTH or len(text) > MAX_TEXT_LENGTH:
            return
        if not re.search(r"[A-Za-zÀ-ÿА-Яа-я\u4e00-\u9fff]", text):
            return
        if not self.remember_seen(nick, text):
            return

        self.queue_translation(nick, text, TARGET_LANGUAGE, False, IRC_CHANNEL)

    def handle_line(self, line):
        prefix, command, params, trailing = parse_irc_line(line)
        nick = nick_from_prefix(prefix)

        if command == "PING":
            self.send_raw(f"PONG :{trailing}")
            return

        if command == "001":
            log.info("IRC registration successful")
            self.join_channel()
            return

        if command == "433":
            self.current_nick = IRC_NICK + "_"
            self.send_raw(f"NICK {self.current_nick}")
            return

        if command == "PRIVMSG" and params:
            self.handle_privmsg(nick, params[0], trailing)

    def run_connection(self):
        self.connect()
        buffer = ""
        while self.running:
            try:
                data = self.sock.recv(4096)
                if not data:
                    raise ConnectionError("IRC server closed the connection")
                buffer += data.decode("utf-8", errors="replace")
                while "\r\n" in buffer:
                    line, buffer = buffer.split("\r\n", 1)
                    if line:
                        log.debug("IRC <- %s", line)
                        self.handle_line(line)
            except socket.timeout:
                continue

    def run(self):
        worker = threading.Thread(target=self.translation_worker, daemon=True)
        worker.start()
        while self.running:
            try:
                self.run_connection()
            except KeyboardInterrupt:
                self.running = False
                break
            except Exception as exc:
                log.warning("Connection error: %s", exc)
            finally:
                if self.sock:
                    try:
                        self.sock.close()
                    except OSError:
                        pass
                    self.sock = None
            if self.running:
                log.info("Reconnecting in %s seconds...", RECONNECT_DELAY)
                time.sleep(RECONNECT_DELAY)


if __name__ == "__main__":
    log.info("TranslateBot starting; channel=%s target=%s", IRC_CHANNEL, TARGET_LANGUAGE)
    log.info("LibreTranslate endpoint: %s", TRANSLATE_URL)
    TranslateBot().run()
