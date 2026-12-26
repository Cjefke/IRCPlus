;========================================
;  IRCPlus.nl  |  Copyright Cjefke 2026
;  irc.ircplus.nl  -  https://ircplus.nl
;========================================
;  Simple Away System - v0.1
;  /awaydlg  or  right-click → Away
;========================================

menu channel,status,query {
  -
  Away System
  .Open dialog:/awaydlg
  .Set Away (quick):/away.quick
  .Set Back:/away.back
  -
}

alias awaydlg {
  dialog -m awaydlg awaydlg
}

dialog awaydlg {
  title "Away System"
  size -1 -1 220 145
  option dbu
  box "Away Settings", 1, 8 6 204 95
  text "Away message:", 2, 16 22 60 10
  edit "", 3, 16 34 188 12, autohs
  text "Away nick (optional):", 4, 16 52 80 10
  edit "", 5, 16 64 120 12, autohs
  text "(leave empty = no nick change)", 6, 140 66 70 10
  check "Announce in channels (ame)", 7, 16 84 140 10
  button "Set Away", 10, 16 110 60 18, ok
  button "Set Back", 11, 82 110 60 18
  button "Close", 12, 148 110 60 18, cancel
}

on *:dialog:awaydlg:init:*: {
  if (%away.msg) did -a $dname 3 %away.msg
  if (%away.nick) did -a $dname 5 %away.nick
  if (%away.ame == on) did -c $dname 7
  if ($away) {
    did -b $dname 10
    did -f $dname 11
  }
}

on *:dialog:awaydlg:sclick:10: {
  ; === SET AWAY ===
  var %msg = $did(3).text
  var %anick = $did(5).text
  if (%msg == $null) {
    echo -a 4Away: Please enter an away message first.
    return
  }
  set %away.msg %msg
  set %away.nick %anick
  set %away.time $ctime
  set %away.oldnick $me
  if ($did(7).state) { set %away.ame on } | else { set %away.ame off }
  if (%anick != $null) {
    scid -at1 nick %anick
  }
  scid -at1 away %msg
  if (%away.ame == on) {
    scid -at1 ame is now away: %msg
  }
  echo -a 3Away: You are now away → %msg
  dialog -x awaydlg
}

on *:dialog:awaydlg:sclick:11: {
  ; === SET BACK ===
  if (!$away) {
    echo -a 4Away: You are not away.
    return
  }
  var %duur = $duration($calc($ctime - %away.time))
  scid -at1 away
  if (%away.nick != $null) && (%away.oldnick != $null) {
    scid -at1 nick %away.oldnick
  }
  if (%away.ame == on) {
    scid -at1 ame is back (was away: %away.msg $+ ) − away for: %duur
  }
  echo -a 3Away: You are back! Away for: %duur
  dialog -x awaydlg
}

;========================================
;  Quick aliases (without dialog)
;========================================

alias away.quick {
  if ($1- == $null) {
    echo -a Usage: /away.quick <message>
    return
  }
  set %away.msg $1-
  set %away.time $ctime
  set %away.oldnick $me
  scid -at1 away $1-
  if (%away.ame == on) scid -at1 ame is now away: $1-
  echo -a 3Away: Set → $1-
}

alias away.back {
  if (!$away) {
    echo -a 4Away: You are not away.
    return
  }
  var %duur = $duration($calc($ctime - %away.time))
  scid -at1 away
  if (%away.nick != $null) && (%away.oldnick != $null) {
    scid -at1 nick %away.oldnick
  }
  if (%away.ame == on) {
    scid -at1 ame is back (was away: %away.msg $+ ) − away for: %duur
  }
  echo -a 3Away: You are back! Away for: %duur
}
