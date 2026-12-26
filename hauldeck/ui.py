"""HaulDeck Tracker desktop UI — professional dashboard (own branding).

Layout: left sidebar navigation (Dashboard / Current Job / Live Map /
Activity Log / Settings), top status bar, card-based pages, circular
speed gauge, route progress and a live mini-map with position trail.
Pure tkinter, no extra dependencies.
"""
import math
import threading
import time

BG = "#09090B"
SIDEBAR = "#0F0F12"
CARD = "#16161A"
CARD2 = "#1F1F25"
CARD3 = "#26262E"
LINE = "#2B2B33"
AMBER = "#FF9A1F"
AMBER2 = "#FFC24D"
AMBER_D = "#B96A08"
AMBER_TINT = "#2A1E0E"
TEXT = "#F7F5F2"
MUTED = "#A8A29E"
FAINT = "#77716A"
GREEN = "#34D399"
RED = "#F87171"
BLUE = "#5EA8FF"
VIOLET = "#B79CFF"
FONT = "Segoe UI"


def _truck_label(snap):
    brand = str(snap.get("truck_brand") or "").strip()
    name = str(snap.get("truck_name") or "").strip()
    if name.lower().startswith(brand.lower()) and brand:
        return name
    return f"{brand} {name}".strip()


def _fmt_eta(seconds):
    try:
        s = int(seconds or 0)
    except (TypeError, ValueError):
        return "—"
    if s <= 0:
        return "—"
    h, m = divmod(s // 60, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


class TrackerUI:
    def __init__(self, cfg, *, core, Tracker, test_key, default_api,
                 save_config, resource_path):
        import tkinter as tk
        from tkinter import scrolledtext
        self.tk = tk
        self.cfg = cfg
        self.core = core
        self.Tracker = Tracker
        self.test_key = test_key
        self.default_api = default_api
        self.save_config = save_config
        self.resource_path = resource_path
        self.scrolledtext = scrolledtext

        self.root = tk.Tk()
        self.root.title("HaulDeck Tracker")
        self.root.geometry("1240x800")
        self.root.minsize(1080, 700)
        self.root.configure(bg=BG)
        try:
            self.root.iconbitmap(resource_path("logo.ico"))
        except Exception:
            pass

        self.state = {"t": None, "thread": None}
        self.snap = None
        self.detected = False
        self.trail = []
        self.started_at = None
        self.pages = {}
        self.nav_btns = {}
        self.current_page = None

        self._manual_stop = False   # user pressed Stop: don't auto-restart
        self._watch_state = None
        self._vars()
        self._build()
        self._show("dashboard")
        self._refresh_stats()
        self.log("HaulDeck Tracker ready.")
        threading.Thread(target=self._auto_install_plugin,
                         daemon=True).start()
        if self.auto_detect_var.get() and not self.sim_var.get():
            self.log("Auto-detection is on. Tracking and job logging start "
                     "automatically when ETS2 or HaulMP launches. "
                     "Live status stays private unless you enable it "
                     "in Settings.")
            threading.Thread(target=self._watch, daemon=True).start()
        else:
            self.log("Telemetry plugin auto-installs into ETS2/ATS "
                     "when the tracker starts.")
        self.root.after(1000, self._tick)

    # ---------- helpers ----------
    def _vars(self):
        tk, cfg = self.tk, self.cfg
        self.key_var = tk.StringVar(value=cfg.get("tracker_api_key", ""))
        self.sim_var = tk.BooleanVar(value=bool(cfg.get("simulator_mode")))
        self.auto_var = tk.BooleanVar(value=bool(cfg.get("auto_start")))
        self.auto_detect_var = tk.BooleanVar(
            value=bool(cfg.get("auto_detect", True)))
        self.rpc_var = tk.BooleanVar(value=bool(cfg.get("discord_rpc", False)))
        labels = {"public": "Public", "vtc": "VTC only",
                  "private": "Private", "off": "Off"}
        self.privacy_var = tk.StringVar(value=labels.get(
            str(cfg.get("rpc_privacy", "private")).lower(), "Private"))
        self.live_var = tk.StringVar(value=labels.get(
            str(cfg.get("live_map_privacy", "private")).lower(), "Private"))
        self.live_server_var = tk.StringVar(value=cfg.get("live_map_server", ""))
        self.btn_web_var = tk.BooleanVar(value=bool(cfg.get("rpc_button_website", True)))
        self.btn_disc_var = tk.BooleanVar(value=bool(cfg.get("rpc_button_discord", True)))
        self.party_cur_var = tk.StringVar(value=str(cfg.get("party_current", 0) or 0))
        self.party_max_var = tk.StringVar(value=str(cfg.get("party_max", 0) or 0))
        self.driver_var = tk.StringVar(value=cfg.get("driver_name", ""))
        self.api_var = tk.StringVar(
            value=cfg.get("api_base") or self.default_api)
        self.ets2_var = tk.StringVar(value=cfg.get("ets2_folder", ""))
        self.webhook_var = tk.StringVar(
            value=cfg.get("discord_webhook_url", ""))
        self.fuel_price_var = tk.StringVar(
            value=str(cfg.get("fuel_price_per_litre", 1.65)))
        self.start_km_var = tk.StringVar(
            value=str(cfg.get("starting_mileage_km", 0) or 0))
        self.icons_var = tk.BooleanVar(
            value=bool(cfg.get("rpc_status_icons", True)))
        self.details_tpl_var = tk.StringVar(
            value=cfg.get("details_template", ""))
        self.state_tpl_var = tk.StringVar(
            value=cfg.get("state_template", ""))
        self.party_id_var = tk.StringVar(value=cfg.get("party_id", ""))
        self.ats_var = tk.StringVar(value=cfg.get("ats_folder", ""))
        self.detect_dlc_var = tk.BooleanVar(value=bool(cfg.get("detect_dlc", True)))
        self.detect_mods_var = tk.BooleanVar(value=bool(cfg.get("detect_mods", True)))
        server_labels = {"auto": "Auto detect", "haulmp": "HaulMP",
                         "haulmp_europe_1": "HaulMP Europe 1",
                         "haulmp_europe_2": "HaulMP Europe 2",
                         "convoy": "SCS Convoy", "single": "Single player",
                         "online": "Online multiplayer"}
        self.server_mode_var = tk.StringVar(value=server_labels.get(
            str(cfg.get("server_mode", "auto")).lower(), "Auto detect"))
        self.units_var = tk.StringVar(value="Imperial (mph / miles)"
            if str(cfg.get("units", "metric")).lower() == "imperial"
            else "Metric (km/h / km)")
        self.auto_upload_var = tk.BooleanVar(value=bool(cfg.get("auto_upload", True)))
        self.map_interval_var = tk.StringVar(
            value=str(cfg.get("live_map_interval_sec", 5) or 5))
        self.speed_warn_var = tk.BooleanVar(
            value=bool(cfg.get("speed_limit_warning", True)))
        self.job_alerts_var = tk.BooleanVar(
            value=bool(cfg.get("job_alerts", True)))
        self.rpc_server_var = tk.BooleanVar(value=bool(cfg.get("rpc_show_server", False)))
        self.rpc_trailer_var = tk.BooleanVar(value=bool(cfg.get("rpc_show_trailer", False)))
        self.game_info = {}

    def _lbl(self, parent, text, size=10, bold=False, fg=TEXT, bg=None, **kw):
        return self.tk.Label(parent, text=text,
                             font=(FONT, size, "bold" if bold else "normal"),
                             fg=fg, bg=bg or parent["bg"], **kw)

    def _card(self, parent, accent=None, **pack):
        f = self.tk.Frame(parent, bg=CARD, highlightbackground=LINE,
                          highlightthickness=1)
        if accent:
            self.tk.Frame(f, bg=accent, height=3).pack(fill="x")
        if pack:
            f.pack(**pack)
        return f

    def _btn(self, parent, text, cmd, primary=False, **pack):
        b = self.tk.Button(parent, text=text, command=cmd, relief="flat",
                           cursor="hand2", font=(FONT, 10, "bold"),
                           bg=AMBER if primary else CARD2,
                           fg="#141414" if primary else TEXT,
                           activebackground=AMBER_D if primary else LINE,
                           activeforeground="#141414" if primary else TEXT,
                           padx=16, pady=9, bd=0,
                           highlightthickness=1,
                           highlightbackground=AMBER if primary else LINE,
                           disabledforeground="#5C4A2A" if primary else FAINT)
        base = AMBER if primary else CARD2
        hover = AMBER2 if primary else CARD3
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=base))
        if pack:
            b.pack(**pack)
        return b

    def _check(self, parent, text, var):
        return self.tk.Checkbutton(
            parent, text=text, variable=var, bg=parent["bg"], fg=TEXT,
            selectcolor=CARD2, activebackground=parent["bg"], highlightthickness=0, bd=0,
            activeforeground=TEXT, font=(FONT, 10), anchor="w")

    def _entry(self, parent, var, width=None, show=None):
        e = self.tk.Entry(parent, textvariable=var, bg=CARD2, fg=TEXT,
                          insertbackground=AMBER, relief="flat", highlightthickness=1,
                          highlightbackground=LINE, highlightcolor=AMBER,
                          font=(FONT, 10), width=width, show=show or "")
        return e

    def _dropdown(self, parent, var, options=None):
        m = self.tk.OptionMenu(parent, var,
                               *(options or ("Public", "VTC only",
                                             "Private", "Off")))
        m.configure(bg=CARD2, fg=TEXT, activebackground=LINE,
                    activeforeground=TEXT, relief="flat", font=(FONT, 10),
                    highlightthickness=0, bd=0)
        m["menu"].configure(bg=CARD2, fg=TEXT, activebackground=AMBER,
                            activeforeground="#141414")
        return m

    # ---------- layout ----------
    def _build(self):
        tk = self.tk
        # Sidebar
        side = tk.Frame(self.root, bg=SIDEBAR, width=242,
                        highlightbackground=LINE, highlightthickness=1)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = tk.Frame(side, bg=SIDEBAR)
        brand.pack(fill="x", padx=20, pady=(22, 4))
        try:
            img = tk.PhotoImage(file=self.resource_path("logo.png"))
            # logo.png is large; shrink to ~44px
            factor = max(1, img.width() // 44)
            img = img.subsample(factor, factor)
            lab = tk.Label(brand, image=img, bg=SIDEBAR)
            lab.pack(side="left")
            self.root._logo = img
        except Exception:
            pass
        name = tk.Frame(brand, bg=SIDEBAR)
        name.pack(side="left", padx=(10, 0))
        self._lbl(name, "HaulDeck", 16, True, AMBER, SIDEBAR).pack(anchor="w")
        self._lbl(name, "TRACKER", 8, True, MUTED, SIDEBAR).pack(anchor="w")
        self._lbl(side, "Every haul. One deck.", 9, False, FAINT,
                  SIDEBAR).pack(anchor="w", padx=20, pady=(2, 14))
        tk.Frame(side, bg=LINE, height=1).pack(fill="x", padx=20,
                                               pady=(0, 14))
        self._lbl(side, "MENU", 8, True, FAINT, SIDEBAR).pack(
            anchor="w", padx=20, pady=(0, 6))

        nav = [("dashboard", "01   Dashboard"), ("job", "02   Current Job"),
               ("game", "03   Game and DLC"), ("map", "04   Live Map"),
               ("log", "05   Activity Log"), ("settings", "06   Settings")]
        for key, text in nav:
            wrap = tk.Frame(side, bg=SIDEBAR)
            wrap.pack(fill="x", padx=10, pady=2)
            bar = tk.Frame(wrap, bg=SIDEBAR, width=4)
            bar.pack(side="left", fill="y")
            b = tk.Button(wrap, text=text, anchor="w", relief="flat", bd=0,
                          cursor="hand2", font=(FONT, 11),
                          bg=SIDEBAR, fg=MUTED, activebackground=CARD2,
                          activeforeground=TEXT, padx=14, pady=11,
                          highlightthickness=0,
                          command=lambda k=key: self._show(k))
            b.pack(side="left", fill="x", expand=True)
            self.nav_btns[key] = (b, bar)

        # Sidebar footer: tracking controls
        foot = tk.Frame(side, bg=SIDEBAR)
        foot.pack(side="bottom", fill="x", padx=16, pady=16)
        status_card = tk.Frame(foot, bg=CARD, highlightbackground=LINE,
                               highlightthickness=1)
        status_card.pack(fill="x", pady=(0, 10))
        self._lbl(status_card, "TRACKER STATUS", 7, True, FAINT,
                  CARD).pack(anchor="w", padx=12, pady=(9, 1))
        self.side_status = self._lbl(
            status_card,
            "●  Watching for ETS2…" if self.cfg.get("auto_detect", True)
            else "●  Ready to track",
                                     10, True, MUTED, CARD)
        self.side_status.pack(anchor="w", padx=12, pady=(0, 9))
        self.start_btn = self._btn(foot, "Start tracking", self._start,
                                   primary=True)
        self.start_btn.pack(fill="x", pady=(0, 6))
        self.stop_btn = self._btn(foot, "Stop", self._stop)
        self.stop_btn.pack(fill="x")
        self._lbl(foot, "Version 1.8  |  hauldeck.pages.dev", 8, False, FAINT,
                  SIDEBAR).pack(pady=(10, 0))

        # Main column
        main = tk.Frame(self.root, bg=BG)
        main.pack(side="left", fill="both", expand=True)

        top = tk.Frame(main, bg=BG)
        top.pack(fill="x", padx=24, pady=(18, 8))
        titles = tk.Frame(top, bg=BG)
        titles.pack(side="left")
        self.page_title = self._lbl(titles, "Dashboard", 22, True, TEXT, BG)
        self.page_title.pack(anchor="w")
        self.page_sub = self._lbl(
            titles, "Live telemetry, job progress and your record.",
            9, False, FAINT, BG)
        self.page_sub.pack(anchor="w", pady=(1, 0))
        self.status_pill = tk.Label(
            top,
            text="●  Watching for ETS2…" if self.cfg.get("auto_detect", True)
            else "●  ETS2 not detected",
                                    font=(FONT, 10, "bold"), fg=AMBER if self.cfg.get("auto_detect", True) else RED,
                                    bg=CARD, padx=16, pady=8,
                                    highlightbackground=LINE,
                                    highlightthickness=1)
        self.status_pill.pack(side="right")
        self.session_lbl = tk.Label(top, text="", font=(FONT, 9, "bold"),
                                    fg=AMBER, bg=BG, padx=12,
                                    pady=8)
        self.session_lbl.pack(side="right", padx=(0, 10))

        self.body = tk.Frame(main, bg=BG)
        self.body.pack(fill="both", expand=True, padx=24, pady=(8, 20))

        self._page_dashboard()
        self._page_job()
        self._page_game()
        self._page_map()
        self._page_log()
        self._page_settings()

    def _show(self, key):
        titles = {"dashboard": "Dashboard", "job": "Current Job",
                  "game": "Game and DLC", "map": "Live Map",
                  "log": "Activity Log", "settings": "Settings"}
        for k, page in self.pages.items():
            page.pack_forget()
        self.pages[key].pack(fill="both", expand=True)
        self.page_title.config(text=titles[key])
        subs = {"dashboard": "Live telemetry, job progress and your record.",
                "job": "Cargo, route, income and delivery details.",
                "game": "Detected game, DLC, maps, truck, trailer and server.",
                "map": "Your live position and route trail.",
                "log": "Everything the tracker has done this session.",
                "settings": "Detection, account, tracking, presence, live map and test."}
        self.page_sub.config(text=subs[key])
        for k, (b, bar) in self.nav_btns.items():
            active = k == key
            b.configure(bg=AMBER_TINT if active else SIDEBAR,
                        fg=AMBER if active else MUTED,
                        font=(FONT, 11, "bold" if active else "normal"))
            bar.configure(bg=AMBER if active else SIDEBAR)
        self.current_page = key
        if key == "map":
            self._draw_map()
        if key == "game":
            self._refresh_game_page()

    # ---------- pages ----------
    def _stat_card(self, parent, title, icon="", accent=AMBER):
        card = self._card(parent, accent=accent)
        card.pack(side="left", fill="both", expand=True, padx=(0, 10))
        head = self.tk.Frame(card, bg=CARD)
        head.pack(fill="x", padx=16, pady=(13, 3))
        self._lbl(head, title.upper(), 8, True, FAINT, CARD).pack(side="left")
        self._lbl(head, icon, 8, True, accent, CARD).pack(side="right")
        val = self._lbl(card, "—", 23, True, TEXT, CARD)
        val.pack(anchor="w", padx=16)
        sub = self._lbl(card, "", 9, False, MUTED, CARD)
        sub.pack(anchor="w", padx=16, pady=(1, 14))
        return val, sub

    def _page_dashboard(self):
        tk = self.tk
        page = tk.Frame(self.body, bg=BG)
        self.pages["dashboard"] = page

        row = tk.Frame(page, bg=BG)
        row.pack(fill="x", pady=(0, 14))
        self.d_speed, self.d_speed_sub = self._stat_card(
            row, "Speed", "KM/H", AMBER)
        self.d_left, self.d_left_sub = self._stat_card(
            row, "Distance left", "KM", BLUE)
        self.d_fuel, self.d_fuel_sub = self._stat_card(
            row, "Fuel", "LITRES", GREEN)
        self.d_eta, self.d_eta_sub = self._stat_card(
            row, "ETA", "TIME", VIOLET)
        # remove trailing pad effect visually is fine

        mid = tk.Frame(page, bg=BG)
        mid.pack(fill="both", expand=True)
        # Speed gauge card
        gauge_card = self._card(mid, accent=AMBER)
        gauge_card.pack(side="left", fill="y", padx=(0, 14))
        ghead = tk.Frame(gauge_card, bg=CARD)
        ghead.pack(fill="x", padx=16, pady=(13, 0))
        self._lbl(ghead, "SPEEDOMETER", 8, True, FAINT, CARD).pack(side="left")
        self._lbl(ghead, "● LIVE", 8, True, GREEN, CARD).pack(side="right")
        self.gauge = tk.Canvas(gauge_card, width=292, height=228, bg=CARD,
                               highlightthickness=0)
        self.gauge.pack(padx=10, pady=(2, 0))
        self._draw_gauge(0)
        tk.Frame(gauge_card, bg=LINE, height=1).pack(fill="x", padx=16,
                                                      pady=(4, 10))
        self.g_fuel = self._lbl(gauge_card, "Fuel  —", 10, False,
                                MUTED, CARD)
        self.g_fuel.pack(anchor="w", padx=16)
        self.g_fuel_bg = tk.Frame(gauge_card, bg=CARD2, height=7)
        self.g_fuel_bg.pack(fill="x", padx=16, pady=(6, 10))
        self.g_fuel_bar = tk.Frame(self.g_fuel_bg, bg=GREEN, height=7, width=0)
        self.g_fuel_bar.place(x=0, y=0, relheight=1.0)
        self.g_damage = self._lbl(gauge_card, "Cargo damage  —", 10,
                                  False, MUTED, CARD)
        self.g_damage.pack(anchor="w", padx=16)
        self.g_dmg_bg = tk.Frame(gauge_card, bg=CARD2, height=7)
        self.g_dmg_bg.pack(fill="x", padx=16, pady=(6, 16))
        self.g_dmg_bar = tk.Frame(self.g_dmg_bg, bg=AMBER, height=7, width=0)
        self.g_dmg_bar.place(x=0, y=0, relheight=1.0)

        # Current job summary card
        job_card = self._card(mid, accent=AMBER)
        job_card.pack(side="left", fill="both", expand=True)
        jhead = tk.Frame(job_card, bg=CARD)
        jhead.pack(fill="x", padx=18, pady=(14, 4))
        self._lbl(jhead, "CURRENT JOB", 8, True, FAINT, CARD).pack(side="left")
        self.d_job_chip = tk.Label(jhead, text="○  WAITING", font=(FONT, 8, "bold"),
                                   fg=MUTED, bg=CARD2, padx=10, pady=4)
        self.d_job_chip.pack(side="right")
        self.d_route = self._lbl(job_card, "No active job", 21, True, TEXT, CARD)
        self.d_route.pack(anchor="w", padx=18)
        self.d_cargo = self._lbl(job_card, "Start tracking and take a job "
                                 "in ETS2 — it will appear here.", 10,
                                 False, MUTED, CARD)
        self.d_cargo.pack(anchor="w", padx=18, pady=(3, 2))
        self.d_detect = self._lbl(job_card, "", 9, False, FAINT, CARD)
        self.d_detect.pack(anchor="w", padx=18, pady=(0, 6))
        # route timeline
        self.route_canvas = tk.Canvas(job_card, height=58, bg=CARD,
                                      highlightthickness=0)
        self.route_canvas.pack(fill="x", padx=18, pady=(2, 4))
        self._route_state = (0.0, "", "")
        self.route_canvas.bind("<Configure>",
                               lambda e: self._draw_route())
        self._draw_route()
        # progress bar + %
        prow = tk.Frame(job_card, bg=CARD)
        prow.pack(fill="x", padx=18)
        self.d_prog_bg = tk.Frame(prow, bg=CARD2, height=12)
        self.d_prog_bg.pack(side="left", fill="x", expand=True)
        self.d_prog = tk.Frame(self.d_prog_bg, bg=AMBER, height=12, width=0)
        self.d_prog.place(x=0, y=0, relheight=1.0)
        self.d_pct = self._lbl(prow, "0%", 15, True, AMBER, CARD)
        self.d_pct.pack(side="right", padx=(14, 0))
        self.d_prog_lbl = self._lbl(job_card, "", 9, False, MUTED, CARD)
        self.d_prog_lbl.pack(anchor="w", padx=18, pady=(6, 12))
        # mini detail grid
        grid = tk.Frame(job_card, bg=CARD)
        grid.pack(fill="x", padx=18, pady=(0, 14))
        self.d_mini = {}
        for key, label in (("income", "INCOME"), ("mass", "CARGO MASS"),
                           ("damage", "DAMAGE"), ("odo", "ODOMETER")):
            box = tk.Frame(grid, bg=CARD2, highlightbackground=LINE,
                           highlightthickness=1)
            box.pack(side="left", fill="both", expand=True, padx=(0, 8))
            self._lbl(box, label, 7, True, FAINT, CARD2).pack(
                anchor="w", padx=10, pady=(8, 1))
            v = self._lbl(box, "—", 12, True, TEXT, CARD2)
            v.pack(anchor="w", padx=10, pady=(0, 8))
            self.d_mini[key] = v
        self._btn(job_card, "Open job details  →",
                  lambda: self._show("job"), primary=True).pack(
                      anchor="w", padx=18, pady=(0, 16))

        # Lifetime stats strip
        strip = self._card(page, accent=GREEN)
        strip.pack(fill="x", pady=(14, 0))
        self._lbl(strip, "YOUR HAULDECK RECORD", 8, True, FAINT, CARD).pack(
            anchor="w", padx=18, pady=(12, 4))
        cols = tk.Frame(strip, bg=CARD)
        cols.pack(fill="x", padx=18, pady=(0, 14))
        self.d_record = {}
        for key, label in (("jobs", "JOBS"), ("km", "DISTANCE"),
                           ("profit", "PROFIT"),
                           ("points", "HAUL POINTS")):
            col = tk.Frame(cols, bg=CARD)
            col.pack(side="left", fill="x", expand=True)
            self._lbl(col, label, 8, True, FAINT, CARD).pack(anchor="w")
            v = self._lbl(col, "—", 16, True, TEXT, CARD)
            v.pack(anchor="w", pady=(2, 0))
            self.d_record[key] = v

    def _detail_row(self, parent, label, alt=False):
        bg = CARD2 if alt else CARD
        row = self.tk.Frame(parent, bg=bg)
        row.pack(fill="x", padx=16, pady=2)
        self._lbl(row, label, 10, False, MUTED, bg).pack(
            side="left", padx=10, pady=6)
        val = self._lbl(row, "—", 10, True, TEXT, bg)
        val.pack(side="right", padx=10, pady=6)
        return val

    def _page_job(self):
        tk = self.tk
        page = tk.Frame(self.body, bg=BG)
        self.pages["job"] = page
        card = self._card(page, accent=AMBER)
        card.pack(fill="both", expand=True)
        self._lbl(card, "JOB DETAILS", 8, True, FAINT, CARD).pack(
            anchor="w", padx=16, pady=(14, 4))
        self.j_route = self._lbl(card, "No active job", 20, True, TEXT, CARD)
        self.j_route.pack(anchor="w", padx=16)
        self.j_sub = self._lbl(card, "Waiting for a job in ETS2…", 10,
                               False, MUTED, CARD)
        self.j_sub.pack(anchor="w", padx=16, pady=(2, 12))
        self.j_prog_bg = tk.Frame(card, bg=CARD2, height=12)
        self.j_prog_bg.pack(fill="x", padx=16)
        self.j_prog = tk.Frame(self.j_prog_bg, bg=AMBER, height=12, width=0)
        self.j_prog.place(x=0, y=0, relheight=1.0)
        self.j_prog_lbl = self._lbl(card, "", 9, False, MUTED, CARD)
        self.j_prog_lbl.pack(anchor="w", padx=16, pady=(6, 14))
        self.j = {}
        cols = tk.Frame(card, bg=CARD)
        cols.pack(fill="both", expand=True, padx=8, pady=(0, 12))
        left = tk.Frame(cols, bg=CARD); left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(cols, bg=CARD); right.pack(side="left", fill="both", expand=True)
        rows = [("cargo", "Cargo"), ("mass", "Cargo mass"),
                ("truck", "Truck"), ("trailer", "Trailer"),
                ("income", "Job income"), ("market", "Job market"),
                ("planned", "Planned distance"), ("left", "Distance left"),
                ("eta", "ETA"), ("damage", "Cargo damage"),
                ("fuel", "Fuel"), ("odo", "Odometer"),
                ("game", "Game"), ("server", "Server"),
                ("map", "Map / DLC"), ("countries", "Countries")]
        for i, (key, label) in enumerate(rows):
            self.j[key] = self._detail_row(
                left if i % 2 == 0 else right, label, alt=bool((i // 2) % 2))


    def _page_game(self):
        tk = self.tk
        page = tk.Frame(self.body, bg=BG)
        self.pages["game"] = page
        canvas = tk.Canvas(page, bg=BG, highlightthickness=0)
        scroll = tk.Scrollbar(page, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=BG)
        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(
            int(-e.delta / 120), "units") if self.current_page == "game"
            else None)
        head = tk.Frame(inner, bg=BG)
        head.pack(fill="x", pady=(0, 12))
        self._lbl(head, "DETECTION", 8, True, FAINT, BG).pack(side="left")
        self._btn(head, "Rescan game and DLC",
                  self._rescan_game).pack(side="right")
        self.g = {}
        sections = [
            ("Game", [("game", "Game"), ("version", "Game version"),
                      ("build", "Steam build"), ("folder", "Install folder"),
                      ("plugin", "Telemetry plugin"), ("server", "Server / mode"),
                      ("mods", "Mods detected")]),
            ("Maps and DLC", [("map_dlc", "Map DLC installed"),
                              ("cargo_dlc", "Cargo DLC"),
                              ("trailer_dlc", "Trailer DLC"),
                              ("truck_dlc", "Truck / tuning DLC"),
                              ("other_dlc", "Accessory / paint DLC"),
                              ("dlc_total", "Total DLC packages")]),
            ("Truck, trailer and cargo",
             [("truck", "Truck"), ("plate", "Truck plate"),
              ("trailer", "Trailer"), ("trailer_body", "Trailer body / chain"),
              ("cargo", "Cargo"), ("cargo_id", "Cargo ID"),
              ("market", "Job market"), ("special", "Special job")]),
            ("Route map", [("route", "Route"), ("countries", "Countries"),
                           ("route_map", "Map DLC on route"),
                           ("intl", "International route")]),
        ]
        for title, rows in sections:
            card = self._card(inner, accent=AMBER)
            card.pack(fill="x", pady=(0, 12))
            self._lbl(card, title.upper(), 8, True, FAINT, CARD).pack(
                anchor="w", padx=16, pady=(12, 6))
            for i, (key, label) in enumerate(rows):
                self.g[key] = self._detail_row(card, label, alt=bool(i % 2))
            tk.Frame(card, bg=CARD, height=8).pack()

    def _rescan_game(self):
        self._persist(quiet=True)
        def run():
            try:
                from .gameinfo import find_installs
                self.game_info = find_installs(
                    self.ets2_var.get().strip(), self.ats_var.get().strip(),
                    include_mods=self.detect_mods_var.get())
                found = [g for g, i in self.game_info.items()
                         if i.get("installed")]
                self.log("Game scan complete: " + (", ".join(
                    f"{g} {self.game_info[g]['dlc_count']} DLC"
                    for g in found) or "no game install found"))
            except Exception as e:
                self.log(f"Game scan failed: {e}")
            self._ui_call(self._refresh_game_page)
        threading.Thread(target=run, daemon=True).start()

    def _refresh_game_page(self):
        if not hasattr(self, "g"):
            return
        if not self.game_info:
            self._rescan_game()
            return
        snap = self.snap or {}
        game = snap.get("game") or next(
            (g for g, i in self.game_info.items() if i.get("installed")),
            "ETS2")
        info = self.game_info.get(game, {})
        def setv(key, value):
            if key in self.g:
                self.g[key].config(text=str(value) if value not in ("", None)
                                   else "Not detected")
        setv("game", info.get("game_name") or snap.get("game_name"))
        setv("version", snap.get("game_version_label") or snap.get("game_version"))
        setv("build", info.get("build_id"))
        setv("folder", info.get("folder"))
        setv("plugin", "Installed" if info.get("plugin_installed")
             else "Missing - install from Settings")
        setv("server", snap.get("server"))
        setv("mods", (info.get("mods") or {}).get("count", 0)
             if info.get("installed") else "")
        join = lambda names: ", ".join(names) if names else "None detected"
        setv("map_dlc", join(info.get("map_dlcs") or []))
        setv("cargo_dlc", join(info.get("cargo_dlcs") or []))
        setv("trailer_dlc", join(info.get("trailer_dlcs") or []))
        setv("truck_dlc", join(info.get("truck_dlcs") or []))
        setv("other_dlc", join(info.get("accessory_dlcs") or []))
        setv("dlc_total", info.get("dlc_count", 0) if info.get("installed") else "")
        setv("truck", snap.get("truck_label") or _truck_label(snap))
        plate = snap.get("truck_plate") or ""
        country = snap.get("truck_plate_country") or ""
        setv("plate", f"{plate} ({country})" if plate and country else plate)
        trailer = snap.get("trailer") or {}
        setv("trailer", snap.get("trailer_label"))
        body = " / ".join(x for x in (trailer.get("body_type"),
                                      trailer.get("chain_type")) if x)
        setv("trailer_body", body)
        setv("cargo", snap.get("cargo"))
        setv("cargo_id", snap.get("cargo_id"))
        setv("market", snap.get("job_market"))
        setv("special", "Yes" if snap.get("special_job") else "No"
             if snap else "")
        route = ""
        if snap.get("city_src") or snap.get("city_dst"):
            route = f"{snap.get('city_src','?')} to {snap.get('city_dst','?')}"
        setv("route", route)
        countries = " to ".join(x for x in (snap.get("country_src"),
                                            snap.get("country_dst")) if x)
        setv("countries", countries)
        setv("route_map", join(snap.get("map_dlcs_route") or []))
        setv("intl", "Yes" if snap.get("international") else "No"
             if countries else "")

    def _page_map(self):
        tk = self.tk
        page = tk.Frame(self.body, bg=BG)
        self.pages["map"] = page
        card = self._card(page)
        card.pack(fill="both", expand=True)
        head = tk.Frame(card, bg=CARD)
        head.pack(fill="x", padx=16, pady=(12, 6))
        self._lbl(head, "LIVE POSITION", 8, True, FAINT, CARD).pack(side="left")
        self.map_lbl = self._lbl(head, "Waiting for telemetry…", 9, False,
                                 MUTED, CARD)
        self.map_lbl.pack(side="right")
        self.map_canvas = tk.Canvas(card, bg="#101216",
                                    highlightthickness=0)
        self.map_canvas.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.map_canvas.bind("<Configure>", lambda e: self._draw_map())

    def _page_log(self):
        tk = self.tk
        page = tk.Frame(self.body, bg=BG)
        self.pages["log"] = page
        card = self._card(page)
        card.pack(fill="both", expand=True)
        head = tk.Frame(card, bg=CARD)
        head.pack(fill="x", padx=16, pady=(12, 6))
        self._lbl(head, "ACTIVITY LOG", 8, True, FAINT, CARD).pack(side="left")
        self._btn(head, "Clear", lambda: self.box.delete("1.0", "end")).pack(
            side="right")
        self.box = self.scrolledtext.ScrolledText(
            card, bg="#101216", fg=TEXT, font=("Consolas", 9),
            insertbackground=AMBER, relief="flat", bd=0)
        self.box.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    def _section(self, parent, title):
        card = self._card(parent, accent=AMBER)
        card.pack(fill="x", pady=(0, 12))
        self._lbl(card, title.upper(), 8, True, FAINT, CARD).pack(
            anchor="w", padx=16, pady=(12, 8))
        inner = self.tk.Frame(card, bg=CARD)
        inner.pack(fill="x", padx=16, pady=(0, 14))
        return inner

    def _field(self, parent, label, var, width=None, show=None,
               hint=None):
        tk = self.tk
        self._lbl(parent, label, 10, False, MUTED, CARD).pack(anchor="w")
        self._entry(parent, var, width=width, show=show).pack(
            fill="x", pady=(3, 2), ipady=6)
        if hint:
            self._lbl(parent, hint, 8, False, FAINT, CARD).pack(
                anchor="w", pady=(0, 6))
        else:
            tk.Frame(parent, bg=CARD, height=4).pack()

    def _page_settings(self):
        tk = self.tk
        page = tk.Frame(self.body, bg=BG)
        self.pages["settings"] = page

        # scrollable settings
        canvas = tk.Canvas(page, bg=BG, highlightthickness=0)
        scroll = tk.Scrollbar(page, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=BG)
        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(
            int(-e.delta / 120), "units") if self.current_page == "settings"
            else None)

        # 1. Auto detection
        s = self._section(inner, "Auto Detection")
        self._check(s, "Auto-detect ETS2 / HaulMP and start tracking "
                       "automatically", self.auto_detect_var).pack(anchor="w")
        self._lbl(s, "When ETS2 or HaulMP opens, tracking, Discord "
                     "presence, live map and job logging start on "
                     "their own. When the game closes, tracking stops "
                     "and the tracker waits for the next launch.",
                  9, False, MUTED, CARD, wraplength=880,
                  justify="left").pack(anchor="w", pady=(2, 6))
        self._check(s, "Auto-start tracker with Windows",
                    self.auto_var).pack(anchor="w")
        tk.Frame(s, bg=CARD, height=6).pack()
        self._field(s, "ETS2 install folder (leave empty for auto-find)",
                    self.ets2_var,
                    hint="Example: C:\\Program Files (x86)\\Steam\\"
                         "steamapps\\common\\Euro Truck Simulator 2")
        self._field(s, "ATS install folder (leave empty for auto-find)",
                    self.ats_var,
                    hint="American Truck Simulator is detected the same way.")
        self._check(s, "Detect installed DLC (maps, cargo, trailers, trucks)",
                    self.detect_dlc_var).pack(anchor="w")
        self._check(s, "Detect mods in Documents mod folder",
                    self.detect_mods_var).pack(anchor="w")
        row = tk.Frame(s, bg=CARD); row.pack(fill="x", pady=6)
        self._lbl(row, "Server detection:", 10, False, MUTED, CARD).pack(side="left")
        self._dropdown(row, self.server_mode_var,
                       ("Auto detect", "HaulMP", "HaulMP Europe 1",
                        "HaulMP Europe 2", "SCS Convoy", "Single player",
                        "Online multiplayer")).pack(side="left", padx=8)
        row = tk.Frame(s, bg=CARD); row.pack(fill="x", pady=(0, 6))
        self._lbl(row, "Units:", 10, False, MUTED, CARD).pack(side="left")
        self._dropdown(row, self.units_var,
                       ("Metric (km/h / km)", "Imperial (mph / miles)")
                       ).pack(side="left", padx=8)
        row = tk.Frame(s, bg=CARD)
        row.pack(fill="x", pady=(2, 2))
        self._btn(row, "Install / check telemetry plugin",
                  self._install_plugin).pack(side="left")
        self.plugin_lbl = self._lbl(row, "", 9, False, MUTED, CARD)
        self.plugin_lbl.pack(side="left", padx=10)
        self._plugin_status()

        # 2. Account
        s = self._section(inner, "Account")
        self._field(s, "Driver name (shown on job cards)",
                    self.driver_var)
        self._lbl(s, "Tracker API key  (website > Settings > Desktop "
                     "tracker)", 10, False, MUTED, CARD).pack(anchor="w")
        key_row = tk.Frame(s, bg=CARD)
        key_row.pack(fill="x", pady=(3, 6))
        self._entry(key_row, self.key_var, show="\u2022").pack(
            side="left", fill="x", expand=True, ipady=6)
        self._btn(key_row, "Test key", self._testkey,
                  primary=True).pack(side="left", padx=(8, 0))
        self._field(s, "HaulDeck server address", self.api_var,
                    hint="Default: https://hauldeck.pages.dev")

        # 3. Job and fuel
        s = self._section(inner, "Job and Fuel")
        row = tk.Frame(s, bg=CARD)
        row.pack(fill="x")
        col = tk.Frame(row, bg=CARD)
        col.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self._field(col, "Fuel price per litre (EUR)",
                    self.fuel_price_var,
                    hint="Used to calculate job profit.")
        col = tk.Frame(row, bg=CARD)
        col.pack(side="left", fill="x", expand=True)
        self._field(col, "Starting mileage (km)", self.start_km_var,
                    hint="Added to your lifetime distance.")

        # Tracking and uploads
        s = self._section(inner, "Tracking and Uploads")
        self._check(s, "Auto-upload completed jobs to HaulDeck website",
                    self.auto_upload_var).pack(anchor="w")
        self._check(s, "Speed limit warning in activity log",
                    self.speed_warn_var).pack(anchor="w")
        self._check(s, "Job alerts (low fuel and delivery soon)",
                    self.job_alerts_var).pack(anchor="w")
        self._field(s, "Live map update interval (seconds, minimum 5)",
                    self.map_interval_var,
                    hint="How often your position is sent while driving.")

        # Discord presence
        s = self._section(inner, "Discord Rich Presence")
        self._check(s, "Show my driving on Discord (Rich Presence) - off by default, private",
                    self.rpc_var).pack(anchor="w")
        self._check(s, "Status icons (on job / cruising / idle)",
                    self.icons_var).pack(anchor="w")
        self._check(s, "Show server (HaulMP / Convoy / single player)",
                    self.rpc_server_var).pack(anchor="w")
        self._check(s, "Show trailer in presence rotation",
                    self.rpc_trailer_var).pack(anchor="w")
        self._check(s, "Show \u201cHaulDeck Website\u201d button",
                    self.btn_web_var).pack(anchor="w")
        self._check(s, "Show \u201cJoin Discord\u201d button",
                    self.btn_disc_var).pack(anchor="w")
        row = tk.Frame(s, bg=CARD)
        row.pack(fill="x", pady=6)
        self._lbl(row, "Presence privacy:", 10, False, MUTED,
                  CARD).pack(side="left")
        self._dropdown(row, self.privacy_var).pack(side="left", padx=8)
        self._lbl(s, "Private by default. Public or VTC only shares your "
                     "live route and cargo on Discord - only turn it on "
                     "if you want that.", 9, False, FAINT, CARD,
                  wraplength=640, justify="left").pack(anchor="w", pady=(0, 6))
        self._field(s, "Details template (optional)", self.details_tpl_var,
                    hint="Placeholders: {city_src} {city_dst} {cargo} "
                         "{truck} {trailer} {server} {game} {speed} {km_left}")
        self._field(s, "State template (optional)", self.state_tpl_var,
                    hint="Leave empty for the professional default text.")
        row = tk.Frame(s, bg=CARD)
        row.pack(fill="x", pady=(2, 2))
        self._lbl(row, "Convoy party size:", 10, False, MUTED,
                  CARD).pack(side="left")
        self._entry(row, self.party_cur_var, width=4).pack(
            side="left", padx=(8, 2), ipady=4)
        self._lbl(row, "/", 10, False, MUTED, CARD).pack(side="left")
        self._entry(row, self.party_max_var, width=4).pack(
            side="left", padx=2, ipady=4)
        tk.Frame(s, bg=CARD, height=6).pack()
        self._field(s, "Convoy party ID (optional)", self.party_id_var)

        # 5. Live map
        s = self._section(inner, "Live Map")
        row = tk.Frame(s, bg=CARD)
        row.pack(fill="x", pady=(0, 6))
        self._lbl(row, "Live map privacy:", 10, False, MUTED,
                  CARD).pack(side="left")
        self._dropdown(row, self.live_var).pack(side="left", padx=8)
        self._lbl(s, "Private by default: your live position is stored "
                     "for your own profile and never shown publicly. "
                     "Choose Public or VTC only to share it.", 9, False,
                  FAINT, CARD, wraplength=640,
                  justify="left").pack(anchor="w", pady=(0, 6))
        self._field(s, "Server label (optional)", self.live_server_var,
                    hint="Example: HaulMP Europe 1. Auto-filled when "
                         "HaulMP is detected.")

        # 6. Discord job cards (webhook)
        s = self._section(inner, "Discord Job Cards")
        self._field(s, "Discord webhook URL (optional)",
                    self.webhook_var, show="\u2022",
                    hint="Completed jobs are also posted to this "
                         "channel. Leave empty to use the HaulDeck "
                         "job-logs channel only.")

        # 7. Test
        s = self._section(inner, "Test")
        self._check(s, "Simulator mode (test without the game)",
                    self.sim_var).pack(anchor="w")
        row = tk.Frame(s, bg=CARD)
        row.pack(fill="x", pady=(6, 0))
        self._btn(row, "Run simulator job", self._simulator).pack(
            side="left")
        self._lbl(row, "  Sends a labelled test job to your profile "
                  "and the Discord job-logs channel.", 9, False,
                  MUTED, CARD).pack(side="left")

        self._btn(inner, "Save settings", self._persist,
                  primary=True).pack(anchor="w", pady=(2, 10))

    def _plugin_status(self):
        try:
            from . import detect
            installed, _path = detect.plugin_installed(
                self.ets2_var.get().strip())
        except Exception:
            installed = None
        text = {True: "Plugin installed.",
                False: "Plugin not installed yet.",
                None: "ETS2 folder will be auto-found on install."}
        self.plugin_lbl.config(
            text=text[installed],
            fg=GREEN if installed else MUTED)

    def _auto_install_plugin(self):
        try:
            from .installer import auto_install_plugin
            auto_install_plugin(self.cfg, self.log)
        except Exception as e:
            self.log(f"Plugin auto-install failed: {e}")
        self._ui_call(self._plugin_status)

    def _install_plugin(self):
        self._persist(quiet=True)

        def run():
            try:
                from .installer import install_plugin
                ok, msg = install_plugin(self.ets2_var.get().strip(),
                                         ats_folder=self.ats_var.get().strip())
                self.log(("Plugin: " if ok else "Plugin install failed: ")
                         + msg)
            except Exception as e:
                self.log(f"Plugin install failed: {e}")
            self._ui_call(self._plugin_status)
        threading.Thread(target=run, daemon=True).start()

    # ---------- drawing ----------
    def _draw_gauge(self, speed):
        c = self.gauge
        c.delete("all")
        cx, cy, r = 146, 132, 108
        spd = float(speed or 0)
        # soft outer ring + background arc 210°..-30° (240° sweep)
        c.create_arc(cx - r - 9, cy - r - 9, cx + r + 9, cy + r + 9,
                     start=210, extent=-240, style="arc", outline="#1D1A14",
                     width=2)
        c.create_arc(cx - r, cy - r, cx + r, cy + r, start=210, extent=-240,
                     style="arc", outline=CARD2, width=17)
        frac = max(0.0, min(spd / 160.0, 1.0))
        # gradient arc: amber -> light amber, drawn in segments
        segs = 48
        for i in range(segs):
            f0, f1 = i / segs, (i + 1) / segs
            if f0 >= frac:
                break
            t = i / max(segs - 1, 1)
            col = "#%02X%02X%02X" % (255, int(0x9A + (0xC2 - 0x9A) * t),
                                     int(0x1F + (0x4D - 0x1F) * t))
            c.create_arc(cx - r, cy - r, cx + r, cy + r,
                         start=210 - 240 * f0,
                         extent=-240 * (min(f1, frac) - f0) - 0.6,
                         style="arc", outline=col, width=17)
        if frac > 0:  # glowing tip
            ang = math.radians(210 - 240 * frac)
            tx, ty = cx + r * math.cos(ang), cy - r * math.sin(ang)
            c.create_oval(tx - 10, ty - 10, tx + 10, ty + 10,
                          fill=AMBER2, outline="")
            c.create_oval(tx - 4, ty - 4, tx + 4, ty + 4,
                          fill="#FFF7E8", outline="")
        for v in range(0, 161, 20):
            ang = math.radians(210 - 240 * v / 160.0)
            major = v % 40 == 0
            r1 = r - (20 if major else 17)
            x1, y1 = cx + r1 * math.cos(ang), cy - r1 * math.sin(ang)
            x2, y2 = cx + (r - 27) * math.cos(ang), cy - (r - 27) * math.sin(ang)
            c.create_line(x1, y1, x2, y2, fill=FAINT if major else LINE,
                          width=2 if major else 1)
            if major:
                xt = cx + (r - 42) * math.cos(ang)
                yt = cy - (r - 42) * math.sin(ang)
                c.create_text(xt, yt, text=str(v), fill=FAINT,
                              font=(FONT, 8))
        c.create_text(cx, cy - 14, text=f"{spd:.0f}",
                      fill=TEXT, font=(FONT, 46, "bold"))
        c.create_text(cx, cy + 22, text="km/h", fill=MUTED, font=(FONT, 10))
        state = ("STOPPED" if spd < 2 else "CITY DRIVING" if spd < 55
                 else "CRUISING" if spd < 95 else "HIGHWAY")
        c.create_text(cx, cy + 44, text=state, fill=AMBER,
                      font=(FONT, 8, "bold"))

    def _draw_route(self):
        c = getattr(self, "route_canvas", None)
        if c is None:
            return
        w = c.winfo_width()
        if w < 80:
            w = 560
        c.delete("all")
        pct, src, dst = self._route_state
        y, x0, x1 = 20, 16, w - 16
        c.create_line(x0, y, x1, y, fill=CARD3, width=4)
        xm = x0 + (x1 - x0) * max(0.0, min(pct, 1.0))
        if pct > 0:
            c.create_line(x0, y, xm, y, fill=AMBER, width=4)
        for x, col in ((x0, GREEN), (x1, AMBER)):
            c.create_oval(x - 7, y - 7, x + 7, y + 7, fill=col,
                          outline=BG, width=2)
        c.create_oval(xm - 13, y - 13, xm + 13, y + 13, fill=AMBER,
                      outline=BG, width=2)
        c.create_text(xm, y, text="H", fill="#141414",
                      font=(FONT, 10, "bold"))
        c.create_text(x0, y + 24, text=src or "Start", fill=MUTED,
                      font=(FONT, 9, "bold"), anchor="w")
        c.create_text(x1, y + 24, text=dst or "Destination", fill=MUTED,
                      font=(FONT, 9, "bold"), anchor="e")

    def _draw_map(self):
        c = getattr(self, "map_canvas", None)
        if c is None:
            return
        w, h = c.winfo_width(), c.winfo_height()
        if w < 50 or h < 50:
            return
        c.delete("all")
        # grid
        step = 56
        for x in range(step, w, step):
            c.create_line(x, 0, x, h, fill="#1A1D24")
        for y in range(step, h, step):
            c.create_line(0, y, w, y, fill="#1A1D24")
        # compass
        c.create_text(w - 26, 22, text="N ↑", fill=MUTED, font=(FONT, 10, "bold"))
        pts = self.trail
        if not pts:
            c.create_text(w / 2, h / 2,
                          text="Your truck will appear here\nonce telemetry is live.",
                          fill=FAINT, font=(FONT, 12), justify="center")
            return
        xs = [p[0] for p in pts]
        zs = [p[1] for p in pts]
        pad = 4000.0
        minx, maxx = min(xs) - pad, max(xs) + pad
        minz, maxz = min(zs) - pad, max(zs) + pad
        span = max(maxx - minx, maxz - minz, 1.0)
        cxw, czw = (minx + maxx) / 2, (minz + maxz) / 2
        scale = min(w, h) / span

        def xy(x, z):
            return (w / 2 + (x - cxw) * scale, h / 2 + (z - czw) * scale)

        if len(pts) > 1:
            coords = []
            for x, z in pts:
                coords.extend(xy(x, z))
            c.create_line(*coords, fill=AMBER_D, width=3, smooth=True)
        x, y = xy(*pts[-1])
        # heading arrow
        heading = float((self.snap or {}).get("heading") or 0)
        ang = math.radians(heading)
        c.create_line(x, y, x + 26 * math.sin(ang), y - 26 * math.cos(ang),
                      fill=AMBER, width=3, arrow="last")
        c.create_oval(x - 11, y - 11, x + 11, y + 11, fill=AMBER,
                      outline="#141414", width=2)
        c.create_text(x, y, text="H", fill="#141414",
                      font=(FONT, 10, "bold"))
        route = ""
        if self.snap and self.snap.get("on_job"):
            route = (f"  •  {self.snap.get('city_src','?')} → "
                     f"{self.snap.get('city_dst','?')}")
        self.map_lbl.config(
            text=f"X {pts[-1][0]:,.0f}  •  Z {pts[-1][1]:,.0f}{route}")

    # ---------- behaviour ----------
    def log(self, msg):
        stamp = time.strftime("%H:%M:%S")
        self.root.after(0, lambda: (
            self.box.insert("end", f"[{stamp}] {msg}\n"),
            self.box.see("end")))

    def _refresh_stats(self):
        try:
            s = self.core.stats()
            self.d_record["jobs"].config(text=f"{s['jobs']}")
            self.d_record["km"].config(text=f"{s['km']:,.0f} km")
            self.d_record["profit"].config(text=f"€{s['profit']:,.0f}")
            self.d_record["points"].config(text=f"{s['points']:,}")
        except Exception:
            pass

    def _tick(self):
        if self.started_at and self._is_tracking():
            el = int(time.time() - self.started_at)
            self.session_lbl.config(bg=AMBER_TINT,
                text=f"Session {el // 3600}:{(el % 3600) // 60:02d}:{el % 60:02d}")
        self.root.after(1000, self._tick)

    def _persist(self, quiet=False):
        cfg = self.cfg
        cfg["tracker_api_key"] = self.key_var.get().strip()
        cfg["simulator_mode"] = self.sim_var.get()
        cfg["auto_start"] = self.auto_var.get()
        cfg["auto_detect"] = self.auto_detect_var.get()
        cfg["auto_start_tracking"] = self.auto_detect_var.get()
        cfg["discord_rpc"] = self.rpc_var.get()
        cfg["live_status_privacy_v1"] = True  # user choice from here on
        rev = {"Public": "public", "VTC only": "vtc",
               "Private": "private", "Off": "off"}
        cfg["rpc_privacy"] = rev[self.privacy_var.get()]
        cfg["live_map_privacy"] = rev[self.live_var.get()]
        cfg["live_map_server"] = self.live_server_var.get().strip()
        cfg["rpc_button_website"] = self.btn_web_var.get()
        cfg["rpc_button_discord"] = self.btn_disc_var.get()
        cfg["driver_name"] = self.driver_var.get().strip()
        cfg["api_base"] = self.api_var.get().strip() or self.default_api
        cfg["ets2_folder"] = self.ets2_var.get().strip()
        cfg["discord_webhook_url"] = self.webhook_var.get().strip()
        cfg["rpc_status_icons"] = self.icons_var.get()
        cfg["details_template"] = self.details_tpl_var.get().strip()
        cfg["state_template"] = self.state_tpl_var.get().strip()
        cfg["party_id"] = self.party_id_var.get().strip()
        cfg["ats_folder"] = self.ats_var.get().strip()
        cfg["detect_dlc"] = self.detect_dlc_var.get()
        cfg["detect_mods"] = self.detect_mods_var.get()
        server_rev = {"Auto detect": "auto", "HaulMP": "haulmp",
                      "HaulMP Europe 1": "haulmp_europe_1",
                      "HaulMP Europe 2": "haulmp_europe_2",
                      "SCS Convoy": "convoy", "Single player": "single",
                      "Online multiplayer": "online"}
        cfg["server_mode"] = server_rev.get(self.server_mode_var.get(), "auto")
        cfg["units"] = ("imperial" if self.units_var.get().startswith("Imperial")
                        else "metric")
        cfg["auto_upload"] = self.auto_upload_var.get()
        cfg["speed_limit_warning"] = self.speed_warn_var.get()
        cfg["job_alerts"] = self.job_alerts_var.get()
        cfg["rpc_show_server"] = self.rpc_server_var.get()
        cfg["rpc_show_trailer"] = self.rpc_trailer_var.get()
        try:
            cfg["live_map_interval_sec"] = max(
                int(float(self.map_interval_var.get() or 10)), 5)
        except ValueError:
            cfg["live_map_interval_sec"] = 5
        try:
            cfg["fuel_price_per_litre"] = max(
                float(self.fuel_price_var.get() or 0), 0.0)
        except ValueError:
            cfg["fuel_price_per_litre"] = 1.65
        try:
            cfg["starting_mileage_km"] = max(
                float(self.start_km_var.get() or 0), 0.0)
        except ValueError:
            cfg["starting_mileage_km"] = 0
        for var, key in ((self.party_cur_var, "party_current"),
                         (self.party_max_var, "party_max")):
            try:
                cfg[key] = max(int(var.get() or 0), 0)
            except ValueError:
                cfg[key] = 0
        self.save_config(cfg)
        if not quiet:
            ok, msg = self.core.set_autostart(self.auto_var.get())
            self.log(msg if ok else f"Auto-start: {msg}")
            self.log("Settings saved.")

    def _is_tracking(self):
        th = self.state.get("thread")
        return bool(self.state["t"]
                    and not self.state["t"].stop_flag.is_set()
                    and (th is None or th.is_alive()))

    def _start(self, auto=False):
        if self._is_tracking():
            if not auto:
                self.log("Already tracking")
            return
        self._manual_stop = False
        self._persist(quiet=auto)
        t = self.Tracker(self.cfg, log=self.log, on_snapshot=self._on_snapshot)
        self.state["t"] = t
        self.started_at = time.time()
        th = threading.Thread(target=t.run, daemon=True)
        self.state["thread"] = th
        th.start()
        self.side_status.config(text="●  Tracking live", fg=GREEN)
        self.start_btn.config(text="●  Tracking…", state="disabled")
        self.log("Auto tracking started." if auto
                 else "Tracking started.")

    def _stop(self, auto=False):
        if not auto:
            self._manual_stop = True
        if self.state["t"]:
            self.state["t"].stop_flag.set()
            self.side_status.config(text="●  Ready to track", fg=MUTED)
            self.start_btn.config(text="Start tracking", state="normal")
            self.log("Game closed. Tracking stopped; watching for the "
                     "next launch." if auto else "Tracking stopped.")
            self.session_lbl.config(text="")

    def _ui_call(self, fn):
        try:
            self.root.after(0, fn)
        except Exception:
            pass  # window closing / main loop gone

    def _watch(self):
        """Auto-detect ETS2/HaulMP: start tracking on launch, stop on
        close, keep watching. Manual Stop suppresses auto-restart until
        the game closes and launches again."""
        from . import detect
        state = detect.AutoDetect()
        self._watch_state = state
        while True:
            try:
                events = state.poll()
            except Exception:
                events = []
            tracking = self._is_tracking()
            if "game_started" in events:
                self._manual_stop = False
                self.log("ETS2 detected. Auto tracking started.")
            if "haulmp_online" in events:
                self.log("HaulMP online detected. Discord presence and job "
                         "logging use the HaulMP label automatically.")
            if "plugin_missing" in events:
                self.log("Warning: ETS2 is running but the telemetry plugin "
                         "is missing. Install it from Settings, then "
                         "restart ETS2.")
            if "game_closed" in events:
                self._manual_stop = False
                self._ui_call(lambda: self._stop(auto=True))
            elif state.active and not tracking and not self._manual_stop:
                self._ui_call(lambda: self._start(auto=True))
            text, colour = state.status_text(), (
                GREEN if state.telemetry else
                AMBER if state.active or state.haulmp else MUTED)
            def apply_pill(text=text, colour=colour):
                # Live snapshot owns the pill while telemetry flows.
                if not self.detected:
                    self.status_pill.config(text=text, fg=colour)
                if not self._is_tracking():
                    self.side_status.config(text=text, fg=colour)
                    self.start_btn.config(text="Start tracking",
                                          state="normal")
            self._ui_call(apply_pill)
            time.sleep(3)

    def _testkey(self):
        self._persist()

        def run():
            try:
                out = self.test_key(self.cfg["tracker_api_key"],
                                    self.cfg.get("api_base") or self.default_api)
                self.log(f"Key verified. Driver: "
                         f"{(out.get('user') or {}).get('name', '?')}")
            except Exception as e:
                self.log(f"Key check failed: {e}")
        threading.Thread(target=run, daemon=True).start()

    def _simulator(self):
        self._persist()
        cfg = {**self.cfg, "simulator_mode": True}
        threading.Thread(
            target=lambda: self.Tracker(
                cfg, log=self.log, on_snapshot=self._on_snapshot).run(),
            daemon=True).start()

    def _on_snapshot(self, snap, detected):
        self.root.after(0, lambda: self._apply(snap, detected))

    def _apply(self, snap, detected):
        self.snap = snap
        self.detected = bool(detected)
        if detected:
            online = getattr(self._watch_state, "haulmp", False)
            game = (snap or {}).get("game") or "ETS2"
            server = (snap or {}).get("server") or ("HaulMP" if online else "")
            self.status_pill.config(
                text=f"●  {game} + {server} — auto tracking" if server
                else f"●  {game} connected — auto tracking", fg=GREEN)
            if self._is_tracking():
                self.side_status.config(text="●  Tracking live", fg=GREEN)
        elif not self.auto_detect_var.get():
            self.status_pill.config(text="●  ETS2 not detected", fg=RED)
        if not snap:
            return
        speed = abs(float(snap.get("speed_kmh") or 0))
        fuel = float(snap.get("fuel_litres") or 0)
        self._draw_gauge(speed)
        imperial = str(self.cfg.get("units", "metric")).lower() == "imperial"
        if imperial:
            self.d_speed.config(text=f"{speed * 0.621371:.0f}")
            self.d_speed_sub.config(text="mph")
            self.d_fuel.config(text=f"{fuel * 0.264172:,.0f} gal")
        else:
            self.d_speed.config(text=f"{speed:.0f}")
            self.d_speed_sub.config(text="km/h")
            self.d_fuel.config(text=f"{fuel:,.0f} L")
        cap = float(snap.get("fuel_capacity_litres") or 0)
        self.d_fuel_sub.config(
            text=f"in tank • {fuel / cap * 100:.0f}% full" if cap else "in tank")
        self.g_fuel.config(text=f"Fuel  {fuel:,.0f} L"
                           + (f"  ({fuel / cap * 100:.0f}%)" if cap else ""))
        dmg = float(snap.get("cargo_damage") or 0) * 100
        self.g_damage.config(text=f"Cargo damage  {dmg:.1f}%")
        self.g_fuel_bar.place(x=0, y=0, relheight=1.0,
                              relwidth=min(fuel / cap, 1.0) if cap else 0)
        self.g_dmg_bar.place(x=0, y=0, relheight=1.0,
                             relwidth=min(dmg / 100.0, 1.0))
        # trail for map
        x, z = snap.get("x"), snap.get("z")
        if x is not None and z is not None and (x or z):
            if not self.trail or abs(x - self.trail[-1][0]) > 50 or \
                    abs(z - self.trail[-1][1]) > 50:
                self.trail.append((float(x), float(z)))
                self.trail = self.trail[-400:]
            if self.current_page == "map":
                self._draw_map()
        if snap.get("on_job"):
            src = snap.get("city_src") or "?"
            dst = snap.get("city_dst") or "?"
            cargo = snap.get("cargo") or ""
            planned = float(snap.get("planned_distance_km") or 0)
            left = float(snap.get("route_distance_km") or 0)
            done = max(planned - left, 0) if planned else 0
            pct = (done / planned * 100) if planned else 0
            route = f"{src}  →  {dst}"
            self.d_route.config(text=route)
            truck0 = _truck_label(snap)
            self.d_cargo.config(
                text=f"{cargo}" + (f"   |   {truck0}" if truck0 else ""))
            detect_bits = [snap.get("game") or "ETS2",
                           snap.get("server") or "",
                           snap.get("trailer_label") or "",
                           ", ".join(snap.get("map_dlcs_route") or [])]
            self.d_detect.config(text="   |   ".join(
                str(b) for b in detect_bits if b))
            self.d_job_chip.config(text="●  ON JOB", fg=GREEN, bg="#12271C")
            self._route_state = (pct / 100.0, src, dst)
            self._draw_route()
            self.d_pct.config(text=f"{pct:.0f}%")
            self.j_route.config(text=route)
            self.j_sub.config(
                text=f"{snap.get('comp_src','')}  →  {snap.get('comp_dst','')}")
            for bg, bar, lbl in ((self.d_prog_bg, self.d_prog, self.d_prog_lbl),
                                 (self.j_prog_bg, self.j_prog, self.j_prog_lbl)):
                bar.place(x=0, y=0, relwidth=min(pct, 100) / 100,
                          relheight=1.0)
                lbl.config(text=f"{pct:.0f}%  •  {done:,.0f} / "
                           f"{planned:,.0f} km  •  {left:,.0f} km left")
            self.d_left.config(text=f"{left * 0.621371:,.0f} mi"
                               if imperial else f"{left:,.0f} km")
            self.d_left_sub.config(text=f"to {dst}")
            eta_s = float(snap.get("route_time_s") or 0)
            if eta_s <= 0 and speed > 5 and left > 0:
                eta_s = left / speed * 3600
            if eta_s > 0:
                clock = time.strftime("%H:%M",
                                      time.localtime(time.time() + eta_s))
                self.d_eta.config(text=clock)
                self.d_eta_sub.config(
                    text=f"delivery time • {_fmt_eta(eta_s)} left")
            elif False:
                pass
            else:
                self.d_eta.config(text="—")
                self.d_eta_sub.config(text="estimated")
            truck = _truck_label(snap)
            self.j["cargo"].config(text=cargo or "—")
            mass = float(snap.get("cargo_mass_kg") or 0)
            self.j["mass"].config(text=f"{mass:,.0f} kg" if mass else "—")
            self.j["truck"].config(text=truck or "—")
            income = float(snap.get("job_income") or 0)
            self.j["income"].config(text=f"€{income:,.0f}" if income else "—")
            self.j["planned"].config(text=f"{planned:,.0f} km")
            self.j["left"].config(text=f"{left:,.0f} km")
            _eta = eta_s if eta_s > 0 else (left / speed * 3600 if speed > 5 and left > 0 else 0)
            self.j["eta"].config(text=(time.strftime("%H:%M", time.localtime(time.time() + _eta)) + f" ({_fmt_eta(_eta)} left)") if _eta > 0 else "—")
            self.j["damage"].config(
                text=f"{float(snap.get('cargo_damage') or 0) * 100:.1f}%")
            self.j["fuel"].config(text=f"{fuel:,.0f} L")
            odo = float(snap.get("odometer_km") or 0)
            self.j["odo"].config(text=f"{odo:,.0f} km" if odo else "—")
            self.d_mini["income"].config(
                text=f"€{income:,.0f}" if income else "—")
            self.d_mini["mass"].config(
                text=f"{mass / 1000:.0f} t" if mass else "—")
            self.d_mini["damage"].config(
                text=f"{float(snap.get('cargo_damage') or 0) * 100:.1f}%")
            self.d_mini["odo"].config(
                text=f"{odo:,.0f} km" if odo else "—")
            self.j["trailer"].config(text=snap.get("trailer_label") or "—")
            self.j["market"].config(text=snap.get("job_market") or "—")
            self.j["game"].config(text=snap.get("game_name")
                                  or snap.get("game") or "—")
            self.j["server"].config(text=snap.get("server") or "—")
            self.j["map"].config(text=", ".join(
                snap.get("map_dlcs_route") or []) or "—")
            self.j["countries"].config(text=" to ".join(
                x for x in (snap.get("country_src"),
                            snap.get("country_dst")) if x) or "—")
        else:
            self.d_job_chip.config(text="○  FREE ROAM", fg=MUTED, bg=CARD2)
            self._route_state = (0.0, "", "")
            self._draw_route()
            self.d_pct.config(text="0%")
            self.d_route.config(text="Free roam")
            self.d_cargo.config(text="No active job — take one in ETS2 and "
                                "it will log automatically on delivery.")
            self.j_route.config(text="No active job")
            self.j_sub.config(text="Waiting for a job in ETS2…")
            self.d_left.config(text="—")
            self.d_left_sub.config(text="no route")
            self.d_eta.config(text="—")
            self.d_eta_sub.config(text="")
        now = time.time()
        if now - getattr(self, "_last_stats_at", 0) >= 10:
            self._last_stats_at = now
            self._refresh_stats()
        if self.current_page == "game" and \
                now - getattr(self, "_last_game_at", 0) >= 5:
            self._last_game_at = now
            self._refresh_game_page()

    def run(self):
        self.root.mainloop()


def launch(cfg, *, core, Tracker, test_key, default_api, save_config,
           resource_path):
    TrackerUI(cfg, core=core, Tracker=Tracker, test_key=test_key,
              default_api=default_api, save_config=save_config,
              resource_path=resource_path).run()
