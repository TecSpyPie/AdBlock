#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ad Shield  --  system-wide ad & tracker blocker for Windows
===========================================================

Blocks ad, tracker, malware and (optionally) gambling/adult domains for the
WHOLE computer by pointing them at 0.0.0.0 in the Windows hosts file.

Features
  * One button on/off, whole-PC blocking.
  * Settings: pick categories (Ads & trackers, Malware & phishing, Gambling,
    Adult), a YouTube/Google ad-domain toggle, your own block list, and a
    whitelist.
  * Start with Windows (optional).
  * Auto-update the blocklists on a schedule.
  * Minimise to the system tray (if pystray + Pillow are present).

Safety
  * It only ever edits its OWN section of the hosts file, between two marker
    lines. Everything else is left exactly as it was.
  * The first time it changes anything it saves an untouched copy of your
    original hosts file (Restore original puts it back).

Note on YouTube: a hosts blocker can reduce Google/YouTube ad tracking, but it
cannot remove in-video YouTube ads (same servers as the videos). Use uBlock
Origin in your browser for those.

by King Coder & Tecspypie
"""

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

APP_NAME = "Ad Shield"
VERSION = "2.2"
REDIRECT_IP = "0.0.0.0"
MARK_START = "# ===== AD SHIELD START (managed automatically - do not edit below) ====="
MARK_END = "# ===== AD SHIELD END ====="

SEED_DOMAINS = [
    "doubleclick.net", "pagead2.googlesyndication.com", "googlesyndication.com",
    "www.googletagmanager.com", "www.googletagservices.com", "adservice.google.com",
    "ssl.google-analytics.com", "www.google-analytics.com", "analytics.google.com",
    "stats.g.doubleclick.net", "ad.doubleclick.net", "ads.yahoo.com",
    "adnxs.com", "advertising.com", "scorecardresearch.com", "quantserve.com",
    "moatads.com", "adsafeprotected.com", "taboola.com", "cdn.taboola.com",
    "outbrain.com", "criteo.com", "criteo.net", "doubleverify.com",
    "rubiconproject.com", "pubmatic.com", "openx.net", "casalemedia.com",
    "3lift.com", "bidswitch.net", "amazon-adsystem.com", "adservice.google.co.uk",
    "securepubads.g.doubleclick.net", "zedo.com", "adform.net", "smartadserver.com",
    "yieldmo.com", "sharethrough.com", "contextweb.com", "gumgum.com",
]

YT_AD_DOMAINS = [
    "ads.youtube.com", "googleads.g.doubleclick.net", "googleads4.g.doubleclick.net",
    "static.doubleclick.net", "pubads.g.doubleclick.net", "securepubads.g.doubleclick.net",
    "www.googleadservices.com", "pagead2.googlesyndication.com", "pagead.l.google.com",
    "ad.doubleclick.net", "partnerad.l.google.com", "video-stats.l.google.com",
]

# key, label, download URL, default-on, built-in seed
CATEGORIES = [
    ("ads", "Ads & trackers",
     "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts", True, SEED_DOMAINS),
    ("malware", "Malware & phishing",
     "https://raw.githubusercontent.com/RPiList/specials/master/Blocklisten/malware", True, []),
    ("gambling", "Gambling",
     "https://raw.githubusercontent.com/StevenBlack/hosts/master/alternates/gambling-only/hosts", False, []),
    ("adult", "Adult",
     "https://raw.githubusercontent.com/StevenBlack/hosts/master/alternates/porn-only/hosts", False, []),
]
CAT_URL = {k: u for (k, _l, u, _d, _s) in CATEGORIES}
CAT_SEED = {k: s for (k, _l, _u, _d, s) in CATEGORIES}
CAT_DEFAULT = {k: d for (k, _l, _u, d, _s) in CATEGORIES}


# --------------------------------------------------------------------------
# Pure helpers (no Windows calls) -- unit-tested.
# --------------------------------------------------------------------------
def valid_domain(d):
    if not d or len(d) > 253 or "." not in d:
        return False
    if d in ("localhost", "localhost.localdomain", "local", "broadcasthost"):
        return False
    for lab in d.split("."):
        if not lab or len(lab) > 63:
            return False
        if not all(ch.isalnum() or ch == "-" for ch in lab):
            return False
        if lab.startswith("-") or lab.endswith("-"):
            return False
    return True


def clean_domain(s):
    if not s:
        return ""
    s = s.strip().lower()
    for pre in ("https://", "http://"):
        if s.startswith(pre):
            s = s[len(pre):]
    s = s.split("/")[0].split(":")[0].lstrip("*.").rstrip(".")
    return s if valid_domain(s) else ""


def extract_domains(text):
    """Read hosts-format lines AND AdBlock-style '||domain^' lines."""
    out = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] in "#!":
            continue
        if line.startswith("||") and line.endswith("^"):
            cand = line[2:-1]
            if any(c in cand for c in "/$*|"):
                continue
            d = cand.strip().lower().rstrip(".")
            if valid_domain(d):
                out.add(d)
            continue
        parts = line.split()
        cand = None
        if len(parts) >= 2 and parts[0] in ("0.0.0.0", "127.0.0.1", "::1", "::"):
            cand = parts[1]
        elif len(parts) == 1:
            cand = parts[0]
        if not cand:
            continue
        d = cand.strip().lower().rstrip(".")
        if valid_domain(d):
            out.add(d)
    return out


def strip_section(hosts_text):
    out = []
    skip = False
    for ln in hosts_text.splitlines():
        s = ln.strip()
        if s == MARK_START:
            skip = True
            continue
        if s == MARK_END:
            skip = False
            continue
        if not skip:
            out.append(ln)
    while out and out[-1].strip() == "":
        out.pop()
    return "\n".join(out)


def build_section(domains):
    lines = [MARK_START]
    for d in sorted(domains):
        lines.append("%s %s" % (REDIRECT_IP, d))
    lines.append(MARK_END)
    return "\n".join(lines)


def effective_domains(cat_sets, settings):
    """Final set to block: enabled categories + YouTube group + your own list,
    minus your whitelist."""
    d = set()
    cats = settings.get("categories", {})
    for key, on in cats.items():
        if on and key in cat_sets:
            d |= cat_sets[key]
    d |= set(settings.get("custom_block", []))
    if settings.get("block_youtube"):
        d |= set(YT_AD_DOMAINS)
    d -= set(settings.get("whitelist", []))
    return d


def compose_hosts(original_text, domains, enabled):
    base = strip_section(original_text)
    if enabled and domains:
        return base.rstrip("\n") + "\n\n" + build_section(domains) + "\n"
    return base.rstrip("\n") + "\n"


def needs_update(last_ts, days):
    """True if the lists are older than `days` (0 = never auto-update)."""
    try:
        days = float(days)
    except Exception:
        return False
    if days <= 0:
        return False
    return (time.time() - float(last_ts or 0)) >= days * 86400


# --------------------------------------------------------------------------
# Windows plumbing (only runs on Windows at runtime)
# --------------------------------------------------------------------------
def hosts_path():
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return os.path.join(root, "System32", "drivers", "etc", "hosts")


def data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "AdShield")
    os.makedirs(d, exist_ok=True)
    return d


def is_admin():
    import ctypes
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def relaunch_as_admin():
    import ctypes
    params = " ".join('"%s"' % a for a in sys.argv)
    # ShellExecuteW returns >32 on success; <=32 means UAC was declined/failed.
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)


def read_hosts():
    with open(hosts_path(), "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def backup_once():
    b = os.path.join(data_dir(), "hosts.original")
    if not os.path.exists(b):
        shutil.copyfile(hosts_path(), b)


def write_hosts(text):
    backup_once()
    p = hosts_path()
    try:
        os.chmod(p, 0o666)   # clear the read-only attribute if it's set
    except Exception:
        pass
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def restore_original():
    b = os.path.join(data_dir(), "hosts.original")
    if os.path.exists(b):
        shutil.copyfile(b, hosts_path())
    else:
        write_hosts(strip_section(read_hosts()) + "\n")
    flush_dns()


def flush_dns():
    try:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        subprocess.run(["ipconfig", "/flushdns"], startupinfo=si,
                       capture_output=True, timeout=15)
    except Exception:
        pass


def fetch_url(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "AdShield/%s" % VERSION})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


# ---- start with Windows (registry Run key) ----
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Ad Shield"


def startup_command():
    if getattr(sys, "frozen", False):
        return '"%s"' % sys.executable
    return '"%s" "%s"' % (sys.executable, os.path.abspath(sys.argv[0]))


def set_startup(enable):
    import winreg
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                         winreg.KEY_SET_VALUE | winreg.KEY_READ)
    try:
        if enable:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass
    finally:
        winreg.CloseKey(key)


def is_startup_enabled():
    import winreg
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ)
        try:
            winreg.QueryValueEx(key, RUN_NAME)
            return True
        except FileNotFoundError:
            return False
        finally:
            winreg.CloseKey(key)
    except Exception:
        return False


# ---- settings + per-category caches ----
def load_settings():
    p = os.path.join(data_dir(), "settings.json")
    try:
        with open(p, encoding="utf-8") as f:
            s = json.load(f)
    except Exception:
        s = {}
    s.setdefault("enabled", False)
    s.setdefault("whitelist", [])
    s.setdefault("custom_block", [])
    s.setdefault("block_youtube", True)
    s.setdefault("start_with_windows", False)
    s.setdefault("minimise_to_tray", True)
    s.setdefault("autoupdate_days", 3)
    s.setdefault("last_update", 0)
    cats = s.setdefault("categories", {})
    for k in CAT_URL:
        cats.setdefault(k, CAT_DEFAULT[k])
    return s


def save_settings(s):
    with open(os.path.join(data_dir(), "settings.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, indent=2)


def cat_cache_path(key):
    return os.path.join(data_dir(), "cat_%s.txt" % key)


def load_category(key):
    try:
        with open(cat_cache_path(key), encoding="utf-8") as f:
            d = extract_domains(f.read())
        if d:
            return d
    except Exception:
        pass
    return set(CAT_SEED.get(key, []))


def save_category(key, domains):
    with open(cat_cache_path(key), "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(domains)))


def load_all_categories():
    return {k: load_category(k) for k in CAT_URL}


# --------------------------------------------------------------------------
# Tray (optional -- needs pystray + Pillow)
# --------------------------------------------------------------------------
try:
    import pystray
    from PIL import Image, ImageDraw
    HAVE_TRAY = True
except Exception:
    HAVE_TRAY = False


def _tray_image(on):
    img = Image.new("RGB", (64, 64), "#0d1117")
    d = ImageDraw.Draw(img)
    colour = "#3fb950" if on else "#f85149"
    d.polygon([(32, 6), (56, 16), (56, 34), (32, 58), (8, 34), (8, 16)], fill=colour)
    return img


# --------------------------------------------------------------------------
# The window
# --------------------------------------------------------------------------
BG = "#0d1117"
CARD = "#161b22"
FG = "#e6edf3"
MUTED = "#8b949e"


def run_gui():
    import tkinter as tk
    from tkinter import messagebox, simpledialog

    settings = load_settings()
    state = {"cats": load_all_categories(), "busy": False, "tray": None}

    root = tk.Tk()
    root.title("%s %s" % (APP_NAME, VERSION))
    root.geometry("460x440")
    root.resizable(False, False)
    root.configure(bg=BG)
    try:
        ico = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "adshield.ico")
        if os.path.exists(ico):
            root.iconbitmap(ico)
    except Exception:
        pass

    tk.Label(root, text="Ad Shield", font=("Segoe UI", 22, "bold"), fg=FG, bg=BG).pack(pady=(16, 2))
    tk.Label(root, text="System-wide ad & tracker blocker", font=("Segoe UI", 10),
             fg=MUTED, bg=BG).pack()

    # If we're not elevated, nothing can be written to the hosts file. Say so
    # plainly and give a one-click way to relaunch with admin rights.
    admin_now = (os.name != "nt") or is_admin()
    if not admin_now:
        warn = tk.Frame(root, bg="#3d1418")
        warn.pack(fill="x", padx=12, pady=(8, 0))
        tk.Label(warn, text="\u26a0 Not running as administrator -\nblocking changes can't be saved.",
                 bg="#3d1418", fg="#ffb3ba", font=("Segoe UI", 9, "bold"),
                 justify="left").pack(side="left", padx=8, pady=6)

        def restart_admin():
            try:
                if relaunch_as_admin() > 32:
                    root.destroy()
                    return
            except Exception:
                pass
            messagebox.showwarning(APP_NAME, "Windows didn't grant admin.\nClick Yes on the "
                                   "prompt, or use run-adshield-as-admin.bat.")
        tk.Button(warn, text="Restart as admin", command=restart_admin, relief="flat",
                  bg="#f85149", fg="white", font=("Segoe UI", 9, "bold"),
                  cursor="hand2", padx=8).pack(side="right", padx=8, pady=6)

    status = tk.Label(root, text="", font=("Segoe UI", 15, "bold"), bg=BG)
    status.pack(pady=(16, 6))
    count_lbl = tk.Label(root, text="", font=("Segoe UI", 9), fg=MUTED, bg=BG, wraplength=420)
    count_lbl.pack()
    toggle_btn = tk.Button(root, font=("Segoe UI", 13, "bold"), width=22, relief="flat", cursor="hand2")
    toggle_btn.pack(pady=14)

    def apply_now():
        domains = effective_domains(state["cats"], settings)
        write_hosts(compose_hosts(read_hosts(), domains, settings["enabled"]))
        flush_dns()

    def guarded_apply():
        try:
            apply_now()
            save_settings(settings)
            return True
        except (PermissionError, OSError) as e:
            if not ((os.name != "nt") or is_admin()):
                messagebox.showerror(APP_NAME, "Couldn't write the hosts file - Ad Shield "
                    "isn't running as administrator.\nUse Run-AdShield-Admin.vbs, or the built .exe.")
            else:
                messagebox.showerror(APP_NAME,
                    "Windows blocked writing the hosts file - even though Ad Shield IS running as "
                    "administrator.\n\nThis is almost always Controlled Folder Access (ransomware "
                    "protection), a third-party antivirus, or security software guarding the hosts "
                    "file.\n\nFix: Windows Security > Virus & threat protection > Ransomware "
                    "protection > Controlled folder access -> turn Off, or 'Allow an app through "
                    "Controlled folder access' and add pythonw.exe (and Ad Shield.exe if you built "
                    "it).\n\nTechnical detail:\n%s" % e)
        except Exception as e:
            messagebox.showerror(APP_NAME, "Something went wrong:\n%s" % e)
        return False

    def refresh():
        on = settings["enabled"]
        status.config(text="BLOCKING IS ON" if on else "BLOCKING IS OFF",
                      fg="#3fb950" if on else "#f85149")
        n = len(effective_domains(state["cats"], settings))
        cats_on = [lbl for (k, lbl, _u, _d, _s) in CATEGORIES if settings["categories"].get(k)]
        yt = " + YouTube ad hosts" if settings["block_youtube"] else ""
        count_lbl.config(text="%d domains blocked%s\nCategories: %s"
                              % (n, yt, ", ".join(cats_on) or "none"))
        toggle_btn.config(text=("Turn OFF" if on else "Turn ON"),
                          bg=("#f85149" if on else "#3fb950"), fg="white")
        if state["tray"] is not None:
            try:
                state["tray"].icon = _tray_image(on)
                state["tray"].title = "Ad Shield - %s" % ("ON" if on else "OFF")
            except Exception:
                pass

    def do_toggle():
        if state["busy"]:
            return
        settings["enabled"] = not settings["enabled"]
        if not guarded_apply():
            settings["enabled"] = not settings["enabled"]
        refresh()

    toggle_btn.config(command=do_toggle)

    # ---- background fetch of one or more categories ----
    def fetch_categories(keys, done_msg=True):
        if state["busy"]:
            return
        state["busy"] = True
        status.config(text="Updating lists...", fg="#d29922")
        root.update_idletasks()

        def work():
            fetched, failed = 0, []
            for k in keys:
                try:
                    dom = extract_domains(fetch_url(CAT_URL[k]))
                    if k == "ads":
                        dom |= set(SEED_DOMAINS)
                    if dom:
                        save_category(k, dom)
                        state["cats"][k] = dom
                        fetched += 1
                    else:
                        failed.append(k)
                except Exception:
                    failed.append(k)
            settings["last_update"] = time.time()
            try:
                if settings["enabled"]:
                    apply_now()
                save_settings(settings)
            except Exception:
                pass
            state["busy"] = False

            def finish():
                refresh()
                if done_msg:
                    if fetched and not failed:
                        messagebox.showinfo(APP_NAME, "Lists updated (%d categories)." % fetched)
                    elif fetched:
                        messagebox.showwarning(APP_NAME, "Updated %d, but couldn't fetch: %s "
                                               "(no internet?)." % (fetched, ", ".join(failed)))
                    else:
                        messagebox.showwarning(APP_NAME, "Couldn't download the lists (no internet?).")
            root.after(0, finish)

        threading.Thread(target=work, daemon=True).start()

    def do_update():
        if state["busy"]:
            messagebox.showinfo(APP_NAME, "Ad Shield is already updating the lists - "
                                "give it a few seconds, then try again.")
            return
        on_cats = [k for k in CAT_URL if settings["categories"].get(k)]
        fetch_categories(on_cats or ["ads"])

    # ---------------- Settings window ----------------
    def open_settings():
        win = tk.Toplevel(root)
        win.title("Ad Shield - Settings")
        win.geometry("470x720")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(root)
        try:
            win.grab_set()
        except Exception:
            pass

        tk.Label(win, text="Settings", font=("Segoe UI", 16, "bold"), fg=FG, bg=BG).pack(pady=(12, 6))

        # categories
        cfr = tk.Frame(win, bg=CARD)
        cfr.pack(fill="x", padx=12, pady=6)
        tk.Label(cfr, text="Block these categories", bg=CARD, fg=FG,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(8, 2))
        for key, label, _u, _d, _s in CATEGORIES:
            var = tk.BooleanVar(value=settings["categories"].get(key, False))

            def make(k, v):
                def cb():
                    settings["categories"][k] = v.get()
                    if v.get() and not state["cats"].get(k):
                        fetch_categories([k], done_msg=False)  # download first use
                    elif settings["enabled"]:
                        guarded_apply()
                    else:
                        save_settings(settings)
                    refresh()
                return cb
            tk.Checkbutton(cfr, text=label, variable=var, command=make(key, var),
                           bg=CARD, fg=FG, selectcolor=BG, activebackground=CARD,
                           activeforeground=FG, font=("Segoe UI", 10)).pack(anchor="w", padx=16)
        tk.Label(cfr, text="", bg=CARD).pack(pady=1)

        # youtube
        yt = tk.BooleanVar(value=settings["block_youtube"])

        def toggle_yt():
            settings["block_youtube"] = yt.get()
            if settings["enabled"]:
                guarded_apply()
            else:
                save_settings(settings)
            refresh()
        yfr = tk.Frame(win, bg=CARD)
        yfr.pack(fill="x", padx=12, pady=6)
        tk.Checkbutton(yfr, text="Block YouTube / Google ad domains", variable=yt,
                       command=toggle_yt, bg=CARD, fg=FG, selectcolor=BG,
                       activebackground=CARD, activeforeground=FG,
                       font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(8, 0))
        tk.Label(yfr, text="Cuts ad tracking & some ads. Cannot remove in-video YouTube\n"
                 "ads (use uBlock Origin for those).", bg=CARD, fg=MUTED,
                 font=("Segoe UI", 8), justify="left").pack(anchor="w", padx=10, pady=(0, 8))

        # behaviour: start with windows, tray, auto-update
        bfr = tk.Frame(win, bg=CARD)
        bfr.pack(fill="x", padx=12, pady=6)
        tk.Label(bfr, text="Behaviour", bg=CARD, fg=FG,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(8, 2))

        sw = tk.BooleanVar(value=is_startup_enabled())

        def toggle_sw():
            try:
                set_startup(sw.get())
                settings["start_with_windows"] = sw.get()
                save_settings(settings)
            except Exception as e:
                messagebox.showwarning(APP_NAME, "Couldn't change startup setting:\n%s" % e)
                sw.set(is_startup_enabled())
        tk.Checkbutton(bfr, text="Start Ad Shield when Windows starts", variable=sw,
                       command=toggle_sw, bg=CARD, fg=FG, selectcolor=BG,
                       activebackground=CARD, activeforeground=FG,
                       font=("Segoe UI", 10)).pack(anchor="w", padx=16)

        tray = tk.BooleanVar(value=settings["minimise_to_tray"])

        def toggle_tray():
            settings["minimise_to_tray"] = tray.get()
            save_settings(settings)
        tc = tk.Checkbutton(bfr, text="Close button minimises to the system tray",
                            variable=tray, command=toggle_tray, bg=CARD, fg=FG,
                            selectcolor=BG, activebackground=CARD, activeforeground=FG,
                            font=("Segoe UI", 10))
        tc.pack(anchor="w", padx=16)
        if not HAVE_TRAY:
            tc.config(state="disabled")
            tk.Label(bfr, text="(tray needs the pystray + Pillow libraries)", bg=CARD,
                     fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", padx=36)

        aur = tk.Frame(bfr, bg=CARD)
        aur.pack(anchor="w", padx=16, pady=(4, 2))
        tk.Label(aur, text="Auto-update lists every", bg=CARD, fg=FG,
                 font=("Segoe UI", 10)).pack(side="left")
        days = tk.StringVar(value=str(settings["autoupdate_days"]))
        ent = tk.Entry(aur, textvariable=days, width=4, justify="center")
        ent.pack(side="left", padx=6)
        tk.Label(aur, text="days (0 = off)", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")

        def save_days(*_a):
            try:
                settings["autoupdate_days"] = max(0, int(float(days.get())))
            except Exception:
                settings["autoupdate_days"] = 0
            save_settings(settings)
        days.trace_add("write", save_days)
        last = settings.get("last_update", 0)
        when = time.strftime("%d %b %Y", time.localtime(last)) if last else "never"
        tk.Label(bfr, text="Lists last updated: %s" % when, bg=CARD, fg=MUTED,
                 font=("Segoe UI", 8)).pack(anchor="w", padx=16, pady=(0, 2))
        tk.Button(bfr, text="Update lists now", command=do_update, relief="flat",
                  bg="#1f6feb", fg="white", font=("Segoe UI", 9), padx=10, cursor="hand2").pack(anchor="w", padx=16, pady=(2, 10))

        # list editors
        def list_editor(parent, title, key, hint):
            fr = tk.Frame(parent, bg=CARD)
            fr.pack(fill="x", padx=12, pady=6)
            tk.Label(fr, text=title, bg=CARD, fg=FG, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(8, 0))
            tk.Label(fr, text=hint, bg=CARD, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", padx=10)
            lb = tk.Listbox(fr, height=3, bg=BG, fg=FG, selectbackground="#30363d",
                            borderwidth=0, highlightthickness=0, font=("Consolas", 9))
            lb.pack(fill="x", padx=10, pady=6)

            def redraw():
                lb.delete(0, "end")
                for d in sorted(settings[key]):
                    lb.insert("end", d)

            def add():
                raw = simpledialog.askstring(title, "Enter a domain (e.g. example.com):", parent=win)
                d = clean_domain(raw or "")
                if not d:
                    if raw:
                        messagebox.showwarning(APP_NAME, "That doesn't look like a domain.")
                    return
                if d not in settings[key]:
                    settings[key].append(d)
                    guarded_apply() if settings["enabled"] else save_settings(settings)
                    redraw()
                    refresh()

            def remove():
                sel = lb.curselection()
                if sel:
                    d = lb.get(sel[0])
                    if d in settings[key]:
                        settings[key].remove(d)
                        guarded_apply() if settings["enabled"] else save_settings(settings)
                        redraw()
                        refresh()

            b = tk.Frame(fr, bg=CARD)
            b.pack(anchor="w", padx=10, pady=(0, 10))
            tk.Button(b, text="Add", command=add, relief="flat", bg="#238636", fg="white",
                      font=("Segoe UI", 9), padx=12, cursor="hand2").pack(side="left", padx=(0, 6))
            tk.Button(b, text="Remove selected", command=remove, relief="flat", bg="#21262d",
                      fg=FG, font=("Segoe UI", 9), padx=12, cursor="hand2").pack(side="left")
            redraw()

        list_editor(win, "Sites you want blocked", "custom_block",
                    "Your own block list - any site added here is blocked.")
        list_editor(win, "Sites to keep unblocked (whitelist)", "whitelist",
                    "Never blocked, even if on an ad list. The whitelist always wins.")

        tk.Button(win, text="Close", command=win.destroy, relief="flat", bg="#21262d",
                  fg=FG, font=("Segoe UI", 10), padx=20, pady=4, cursor="hand2").pack(pady=8)

    def block_a_site():
        raw = simpledialog.askstring("Block a site", "Enter a site to block (e.g. example.com):", parent=root)
        d = clean_domain(raw or "")
        if not d:
            if raw:
                messagebox.showwarning(APP_NAME, "That doesn't look like a domain.")
            return
        if d not in settings["custom_block"]:
            settings["custom_block"].append(d)
            guarded_apply() if settings["enabled"] else save_settings(settings)
            messagebox.showinfo(APP_NAME, "Now blocking: %s" % d)
        else:
            messagebox.showinfo(APP_NAME, "%s is already on your block list." % d)
        refresh()

    def do_restore():
        if messagebox.askyesno(APP_NAME, "Put your hosts file back exactly as it was before "
                               "Ad Shield, and turn blocking off?"):
            try:
                restore_original()
                settings["enabled"] = False
                save_settings(settings)
            except Exception as e:
                messagebox.showerror(APP_NAME, "Couldn't restore:\n%s" % e)
            refresh()

    row = tk.Frame(root, bg=BG)
    row.pack(side="bottom", pady=12)

    def small(text, cmd, accent=False):
        return tk.Button(row, text=text, command=cmd, font=("Segoe UI", 9), relief="flat",
                         bg=("#1f6feb" if accent else "#21262d"), fg="white" if accent else FG,
                         activebackground="#30363d", activeforeground="white",
                         cursor="hand2", padx=10, pady=4)

    small("Settings", open_settings, accent=True).pack(side="left", padx=3)
    small("Block a site", block_a_site).pack(side="left", padx=3)
    small("Update", do_update).pack(side="left", padx=3)
    small("Restore", do_restore).pack(side="left", padx=3)

    # ---------------- tray ----------------
    def start_tray():
        if not HAVE_TRAY:
            return
        def act_show(icon=None, item=None):
            root.after(0, root.deiconify)
        def act_toggle(icon=None, item=None):
            root.after(0, do_toggle)
        def act_update(icon=None, item=None):
            root.after(0, do_update)
        def act_quit(icon=None, item=None):
            try:
                state["tray"].stop()
            except Exception:
                pass
            root.after(0, root.destroy)
        menu = pystray.Menu(
            pystray.MenuItem("Show Ad Shield", act_show, default=True),
            pystray.MenuItem("Turn blocking on/off", act_toggle),
            pystray.MenuItem("Update lists", act_update),
            pystray.MenuItem("Quit", act_quit),
        )
        state["tray"] = pystray.Icon("adshield", _tray_image(settings["enabled"]), "Ad Shield", menu)
        threading.Thread(target=state["tray"].run, daemon=True).start()

    def on_close():
        if HAVE_TRAY and settings.get("minimise_to_tray") and state["tray"] is not None:
            root.withdraw()
        else:
            try:
                if state["tray"] is not None:
                    state["tray"].stop()
            except Exception:
                pass
            root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)

    # ---------------- startup actions ----------------
    try:
        apply_now()
    except Exception:
        pass
    start_tray()
    refresh()

    # auto-update on launch if the lists are stale
    if needs_update(settings.get("last_update", 0), settings.get("autoupdate_days", 0)):
        root.after(1500, lambda: fetch_categories(
            [k for k in CAT_URL if settings["categories"].get(k)] or ["ads"], done_msg=False))

    root.mainloop()


def main():
    if os.name == "nt" and not is_admin():
        try:
            if relaunch_as_admin() > 32:
                return   # an elevated copy is starting; this one steps aside
        except Exception:
            pass
        # elevation was declined or unavailable: open anyway so the user still
        # sees the window and the clear "run as administrator" guidance.
    run_gui()


if __name__ == "__main__":
    main()
