; Reports mIRC's measured IRC server lag in milliseconds.
; Copyright Cjefke 2026 - Https://IRCPlus.nl - irc.IRCPlus.nl

on *:TEXT:!ping:#:{
  var %ping = $lag
  if (!$isnum(%ping) || (%ping < 0)) {
    msg $chan 📶 Server ping is not available yet.
    return
  }
  if (%ping < 50) var %color = Excellent ⚡
  elseif (%ping < 120) var %color = Good 👍
  elseif (%ping < 250) var %color = Average 🙂
  else var %color = Slow 🐢
  msg $chan 📶 Pong! %ping ms ( %color )
}
