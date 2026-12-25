Ad Shield  --  system-wide ad & tracker blocker for Windows
===========================================================

Blocks ad, tracker, malware and (optionally) gambling/adult domains for your
WHOLE PC (every browser and app) by pointing them at 0.0.0.0 in the Windows
hosts file. One button on/off, plus a Settings window to tune everything.

RUN IT (if Python is installed)
  Double-click  AdShield.pyw  -- it should pop a Windows admin (UAC) prompt;
  click Yes. The hosts file is protected, so Ad Shield needs admin to switch
  blocking on and off (and to change categories / the YouTube toggle while
  blocking is ON).

  If double-clicking AdShield.pyw does NOT ask for admin:
    Double-click  run-adshield-as-admin.bat  instead -- it forces the UAC
    prompt. (Windows doesn't offer "Run as administrator" on .pyw files, which
    is why this helper exists.) The built .exe always prompts for admin too.

MAKE A STANDALONE .EXE (no Python needed afterwards)
  Double-click  build-adshield-windows.bat
  It installs PyInstaller + the tray libraries, then builds  dist\Ad Shield.exe
  (Put your adshield.ico next to the files first if you want the icon.)

MAIN WINDOW
  Turn ON / OFF    - switch blocking for the whole PC.
  Settings         - categories, YouTube toggle, startup, tray, auto-update,
                     block list and whitelist (see below).
  Block a site     - quickly add any site to your personal block list.
  Update           - download fresh copies of your chosen lists now.
  Restore          - put your hosts file back exactly as it was, blocking off.

SETTINGS
  Categories       - tick what to block:
                       * Ads & trackers   (on by default)
                       * Malware & phishing (on by default)
                       * Gambling         (off by default)
                       * Adult            (off by default)
                     Turning a category on downloads its list the first time.
  Block YouTube / Google ad domains
                   - cuts ad tracking and some ads. CANNOT remove in-video
                     YouTube ads (same servers as the videos) -- use uBlock
                     Origin in your browser for those.
  Start Ad Shield when Windows starts
                   - launches it at login (it lands in the tray if enabled).
                     Note: blocking stays on across reboots even without this,
                     because the hosts entries persist.
  Close button minimises to the system tray
                   - keeps Ad Shield running quietly in the tray; right-click
                     the tray icon for Show / on-off / Update / Quit.
                     (Needs the pystray + Pillow libraries; the build .bat
                     installs them. Without them this option is greyed out.)
  Auto-update lists every N days
                   - refreshes your lists automatically (0 = never). Shows when
                     they were last updated, with an "Update now" button.
  Sites you want blocked / whitelist
                   - your own block list, and sites to keep unblocked. The
                     whitelist always wins.

HOW IT KEEPS YOUR PC SAFE
  * It only edits its OWN section of the hosts file, between two marker lines.
    Everything else in your hosts file is left untouched.
  * The first time it changes anything it saves an untouched copy of your
    original hosts file in  %LOCALAPPDATA%\AdShield\hosts.original
    ("Restore" uses it). After each change it flushes the DNS cache.

WHERE IT KEEPS ITS DATA
  %LOCALAPPDATA%\AdShield\
    settings.json     - all your choices
    cat_ads.txt, cat_malware.txt, ...  - the downloaded lists per category
    hosts.original    - your untouched original hosts file

BLOCKLIST SOURCES
  Ads & trackers : StevenBlack/hosts
  Malware        : RPiList/specials
  Gambling/Adult : StevenBlack/hosts category lists

by King Coder & Tecspypie
