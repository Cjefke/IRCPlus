
; IRCPlus Encode / Decode
; Correct mIRC encoding switches

dialog encdec {
  title "IRCPlus - Encode / Decode"
  size -1 -1 310 205
  option dbu
  tab "Encode", 1, 8 8 294 188
  tab "Decode", 2
  box "Input", 3, 17 35 276 55, 1
  edit "", 4, 25 48 260 30, multi return autovs
  box "Live Preview", 5, 17 96 276 65, 1
  edit "", 6, 25 109 260 42, multi read
  text "Method:", 7, 20 169 35 10
  combo 8, 58 166 75 60, drop
  button "Copy", 9, 155 165 55 18
  button "Clear", 10, 218 165 55 18
  button "Close", 11, 243 181 50 14, cancel
}

alias encdec {
  dialog -m encdec encdec
}

on *:dialog:encdec:init:0:{
  did -a encdec 8 MIME (Base64)
  did -a encdec 8 Base32
  did -a encdec 8 UUEncode
  did -a encdec 8 Z85
  did -a encdec 8 URL Encode
  did -a encdec 8 Punycode
  did -c encdec 8 1
}

on *:dialog:encdec:edit:4:{
  .timerencdec 1 0 encdec_update
}

on *:dialog:encdec:sclick:1,2:{
  encdec_update
}

on *:dialog:encdec:sclick:9:{
  clipboard $did(encdec,6)
}

on *:dialog:encdec:sclick:10:{
  did -r encdec 4
  did -r encdec 6
}

on *:dialog:encdec:close:*:{
  .timerencdec off
}

on *:dialog:encdec:sel:8:{
  encdec_update
}

alias encdec_update {
  var %input = $did(encdec,4)
  var %choice = $did(encdec,8).sel
  var %mode = $did(encdec,1).state
  if (%input == $null) {
    did -r encdec 6
    return
  }
  if (%choice == 1) var %method = m
  if (%choice == 2) var %method = a
  if (%choice == 3) var %method = u
  if (%choice == 4) var %method = v
  if (%choice == 5) var %method = x
  if (%choice == 6) var %method = y
  if (%mode == 1) {
    var %result = $encode(%input,%method)
  }
  else {
    var %result = $decode(%input,%method)
  }
  did -ra encdec 6 %result
}
