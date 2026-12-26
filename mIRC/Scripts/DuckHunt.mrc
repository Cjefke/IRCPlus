; ==========================================
; DuckHunt - mIRC Channel Popup
; Shop menu with all 23 items
; v1.0 by Cjefke - Https://IRCPlus.nl - irc.IRCPlus.nl
; ==========================================

menu channel {
  .DuckHunt 🦆
  ..Shoot Duck (!bang):msg $chan !bang
  ..Reload Weapon (!reload):msg $chan !reload
  ..-
  ..Statistics:msg $chan !duckstats
  ..Last Duck:msg $chan !lastduck
  ..Show Shop:msg $chan !shop
  ..My Inventory:msg $chan !inventory
  ..-

  ..Shop - Buy Items
  ...01 - Extra Bullet (7 XP):dhbuy 1
  ...02 - Extra Clip (20 XP):dhbuy 2
  ...03 - AP Ammo (15 XP):dhbuy 3
  ...04 - Explosive Ammo (25 XP):dhbuy 4
  ...05 - Repurchase Gun (40 XP):dhbuy 5
  ...06 - Grease (8 XP):dhbuy 6
  ...07 - Sight (6 XP):dhbuy 7
  ...08 - Infrared Detector (15 XP):dhbuy 8
  ...09 - Silencer (5 XP):dhbuy 9
  ...10 - Four-leaf Clover (13 XP):dhbuy 10
  ...11 - Sunglasses (5 XP):dhbuy 11
  ...12 - Spare Clothes (7 XP):dhbuy 12
  ...13 - Brush for Gun (7 XP):dhbuy 13
  ...14 - Mirror (7 XP):dhbuy 14
  ...15 - Handful of Sand (7 XP):dhbuy 15
  ...16 - Water Bucket (10 XP):dhbuy 16
  ...17 - Sabotage (14 XP):dhbuy 17
  ...18 - Life Insurance (10 XP):dhbuy 18
  ...19 - Liability Insurance (5 XP):dhbuy 19
  ...20 - Decoy (8 XP):dhbuy 20
  ...21 - Piece of Bread (2 XP):dhbuy 21
  ...22 - Ducks Detector (5 XP):dhbuy 22
  ...23 - Mechanical Duck (50 XP):dhbuy 23

  ..-
  ..Buy For Another Player:dhbuytarget
  ..-
  ..DuckHunt Help:msg $chan !help
}

; ==========================================
; Buy an item
; ==========================================

alias dhbuy {
  if (!$chan) return
  msg $chan !shop $1
}

; ==========================================
; Buy an item for another player
; ==========================================

alias dhbuytarget {
  if (!$chan) return
  var %item = $input(Enter DuckHunt shop item ID (1-23), e, DuckHunt Shop)
  if (!%item) return
  if (%item !isnum 1-23) {
    echo -a Invalid DuckHunt shop item ID.
    return
  }
  var %target = $input(Enter the target nickname, e, DuckHunt Shop)
  if (!%target) return
  msg $chan !shop %item %target
}
