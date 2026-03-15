import customtkinter as ctk
from datetime import datetime
import threading
import actions
import logic, logic_adv, logic_pro, logic_expert, logic_ultimate, logic_visual, logic_extra, logic_enterprise, logic_advanced_audit

# === ЦВЕТОВАЯ СПЕЦИФИКАЦИЯ DEEP SLATE ===
BG_MAIN = "#12131A"
BG_SIDE = "#1C1E26"
BG_CARD = "#21232D"
BORDER = "#2B2E3B"
ACCENT = "#3964D8"
ACCENT_HOVER = "#2D51B3"
TEXT_PRIMARY = "#F3F3F5"
TEXT_SECONDARY = "#8B8D9F"
OUTLINE_BORDER = "#5A5D6E"
OUTLINE_HOVER = "#3A3E52"

ctk.set_appearance_mode("dark")

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("ETC KORDA | Enterprise Advertising OS")
        self.geometry("1450x950")
        self.minsize(1250, 850)
        self.configure(fg_color=BG_MAIN)
        
        self.campaigns = []
        self.trash_ids = []

        # Регистрация логгеров во всех модулях
        modules = [logic, logic_adv, logic_pro, logic_expert, logic_ultimate, logic_extra, logic_enterprise, logic_advanced_audit]
        for m in modules: m.set_logger(self.write_log)

        # Шрифты по спецификации
        self.f_h1 = ctk.CTkFont(family="Helvetica", size=24, weight="bold")
        self.f_h2 = ctk.CTkFont(family="Helvetica", size=18, weight="bold")
        self.f_std = ctk.CTkFont(family="Helvetica", size=13)
        self.f_bold = ctk.CTkFont(family="Helvetica", size=13, weight="bold")
        self.f_log = ctk.CTkFont(family="Menlo", size=12)

        # Сетка: Сайдбар (0) и Основная область (1)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # --- SIDEBAR (ЛЕВАЯ ПАНЕЛЬ) ---
        self.nav_frame = ctk.CTkFrame(self, width=280, corner_radius=0, fg_color=BG_SIDE, border_color=BORDER, border_width=1)
        self.nav_frame.grid(row=0, column=0, sticky="nsew")
        
        ctk.CTkLabel(self.nav_frame, text="ETC KORDA", font=self.f_h1, text_color=TEXT_PRIMARY).pack(pady=40)

        self.nav_btns = {}
        menu = [
            ("ПАНЕЛЬ УПРАВЛЕНИЯ", "dash"), ("ОЧИСТКА ДАННЫХ", "clean"), ("ОТЧЕТНОСТЬ", "reps"),
            ("АВТОМАТИЗАЦИЯ", "auto"), ("PRO-ИНСТРУМЕНТЫ", "pro"), ("ЭКСПЕРТНЫЙ АУДИТ", "exp"),
            ("УЛЬТИМАТИВНЫЙ КОНТРОЛЬ", "ult"), ("ДОПОЛНИТЕЛЬНО", "ext"), ("КОРПОРАТИВНЫЙ УРОВЕНЬ", "ent"),
            ("АУДИТ ОБЪЯВЛЕНИЙ", "adv_a"), ("НАСТРОЙКИ СИСТЕМЫ", "set")
        ]

        for name, tag in menu:
            btn = ctk.CTkButton(self.nav_frame, text=f"  {name}", font=self.f_bold, fg_color="transparent", 
                                text_color=TEXT_SECONDARY, hover_color=OUTLINE_HOVER, anchor="w", height=45, corner_radius=4,
                                command=lambda t=tag: self.select_frame(t))
            btn.pack(fill="x", padx=15, pady=2)
            self.nav_btns[tag] = btn

        ctk.CTkButton(self.nav_frame, text="ВЫХОД", font=self.f_bold, text_color="#E74C3C", 
                      fg_color="transparent", hover_color="#2D1111", command=self.destroy).pack(side="bottom", pady=40)

        # --- КОНТЕНТНАЯ ОБЛАСТЬ ---
        self.main_area = ctk.CTkFrame(self, fg_color="transparent")
        self.main_area.grid(row=0, column=1, sticky="nsew", padx=30, pady=30)
        self.main_area.grid_columnconfigure(0, weight=1)
        self.main_area.grid_rowconfigure(0, weight=1)

        self.container = ctk.CTkFrame(self.main_area, fg_color=BG_CARD, border_color=BORDER, border_width=1, corner_radius=12)
        self.container.grid(row=0, column=0, sticky="nsew")
        self.container.grid_columnconfigure(0, weight=1)
        self.container.grid_rowconfigure(0, weight=1)

        self.frames = {}
        self._create_all_frames()

        # Футер: Прогресс-бар и Консоль
        self.footer = ctk.CTkFrame(self.main_area, fg_color="transparent")
        self.footer.grid(row=1, column=0, sticky="ew", pady=(20, 0))
        
        self.progressbar = ctk.CTkProgressBar(self.footer, fg_color=BG_SIDE, progress_color=ACCENT, height=6)
        self.progressbar.pack(fill="x", pady=(0, 15))
        self.progressbar.set(0)

        self.txt_log = ctk.CTkTextbox(self.footer, height=180, fg_color="#080A0C", text_color="#A9B2BD", 
                                      font=self.f_log, border_color=BORDER, border_width=1)
        self.txt_log.pack(fill="x")

        self.select_frame("dash")

    def select_frame(self, tag):
        for b in self.nav_btns.values(): b.configure(fg_color="transparent", text_color=TEXT_SECONDARY)
        self.nav_btns[tag].configure(fg_color=OUTLINE_HOVER, text_color=TEXT_PRIMARY)
        for f in self.frames.values(): f.grid_forget()
        self.frames[tag].grid(row=0, column=0, sticky="nsew", padx=40, pady=40)

    # Вспомогательная функция для создания Outline кнопок
    def btn_out(self, parent, text, cmd, row, col, span=1, color=TEXT_PRIMARY, bg="transparent", border=OUTLINE_BORDER):
        b = ctk.CTkButton(parent, text=text, font=self.f_bold, fg_color=bg, border_width=1, 
                          border_color=border, text_color=color, hover_color=OUTLINE_HOVER, height=45, command=cmd)
        b.grid(row=row, column=col, columnspan=span, padx=5, pady=5, sticky="ew")
        return b

    def _create_all_frames(self):
        def make_f(tag):
            f = ctk.CTkFrame(self.container, fg_color="transparent")
            f.grid_columnconfigure((0,1,2), weight=1)
            self.frames[tag] = f
            return f

        # 1. ПАНЕЛЬ УПРАВЛЕНИЯ
        f = make_f("dash")
        self.btn_out(f, "ОБНОВИТЬ СТАТИСТИКУ И ГРАФИК", lambda: actions.action_refresh_dashboard(self), 0, 0, 3, bg=ACCENT, border=ACCENT)
        self.lbl_dash_bal = self._create_card(f, 1, 0, "ТЕКУЩИЙ БАЛАНС")
        self.lbl_dash_days = self._create_card(f, 1, 1, "ПРОГНОЗ ДО ОБНУЛЕНИЯ")
        self.lbl_dash_spend = self._create_card(f, 1, 2, "РАСХОД (24 ЧАСА)")
        self.lbl_dash_cpa = self._create_card(f, 2, 1, "СРЕДНИЙ CPA")
        self.chart_container = ctk.CTkFrame(f, fg_color=BG_MAIN, height=380, border_width=1, border_color=BORDER)
        self.chart_container.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=20)

        # 2. ОЧИСТКА ДАННЫХ
        f = make_f("clean")
        self.combo_audit = self._create_combo(f); self.combo_audit.grid(row=0, column=0, columnspan=3, pady=(0,30), sticky="ew")
        self.btn_out(f, "ПРОВЕРИТЬ UTM", lambda: self.run_task(logic.run_utm_audit, self._get_selected_camp(self.combo_audit)[0]), 1, 0)
        self.btn_out(f, "АНАЛИЗ A/B ТЕСТОВ", lambda: self.run_task(logic.run_ab_test_analysis, self._get_selected_camp(self.combo_audit)[0]), 1, 1)
        self.btn_out(f, "НАЙТИ МУСОРНЫЕ ФРАЗЫ", lambda: actions.action_find_trash(self), 1, 2)
        self.btn_suspend_trash = self.btn_out(f, "ОСТАНОВИТЬ МУСОР", lambda: actions.action_suspend_trash(self), 2, 2, color="#E74C3C")
        self.btn_suspend_trash.configure(state="disabled")

        # 3. ОТЧЕТНОСТЬ
        f = make_f("reps")
        self.btn_load_camp = self.btn_out(f, "СИНХРОНИЗИРОВАТЬ СПИСОК КАМПАНИЙ", lambda: actions.action_load_campaigns(self), 0, 0, 3, bg=ACCENT, border=ACCENT)
        self.combo_rep = self._create_combo(f); self.combo_rep.grid(row=1, column=0, columnspan=3, pady=20, sticky="ew")
        self.btn_out(f, "МАСТЕР-ОТЧЕТ (8 ЛИСТОВ)", lambda: self.run_task(logic.build_master_report, *self._get_selected_camp(self.combo_rep)), 2, 0)
        self.btn_out(f, "РЕЙТИНГ КЛЮЧЕВЫХ ФРАЗ", lambda: self.run_task(logic.build_keyword_rating, *self._get_selected_camp(self.combo_rep)), 2, 1)
        self.btn_out(f, "ВСЕ КЛЮЧИ АККАУНТА", lambda: self.run_task(logic.build_all_keywords_rating, self.campaigns), 2, 2)

        # 4. АВТОМАТИЗАЦИЯ
        f = make_f("auto")
        self.combo_adv = self._create_combo(f); self.combo_adv.grid(row=0, column=0, columnspan=3, pady=20, sticky="ew")
        self.btn_out(f, "ВЫГРУЗИТЬ ЗАПРОСЫ", lambda: self.run_task(logic_adv.get_search_queries, self._get_selected_camp(self.combo_adv)[0]), 1, 0)
        self.btn_out(f, "АНАЛИЗ ПЛОЩАДОК РСЯ", lambda: self.run_task(logic_adv.get_rsya_placements, self._get_selected_camp(self.combo_adv)[0]), 1, 1)
        self.btn_out(f, "ПОИСК БИТЫХ ССЫЛОК", lambda: self.run_task(logic_adv.check_broken_links, self._get_selected_camp(self.combo_adv)[0]), 1, 2)
        self.btn_out(f, "ЗАПУСК БИДДЕРА 1.0", lambda: self.run_task(logic_adv.simple_bidder, self._get_selected_camp(self.combo_adv)[0]), 2, 0, 3)
        self.txt_negatives = ctk.CTkTextbox(f, height=100, fg_color=BG_MAIN, border_color=BORDER, border_width=1); self.txt_negatives.grid(row=3, column=0, columnspan=2, pady=15, sticky="ew")
        self.btn_out(f, "ЗАЛИТЬ МИНУСЫ", lambda: self.run_task(logic_adv.upload_negative_keywords, self._get_selected_camp(self.combo_adv)[0], self.txt_negatives.get("1.0", "end")), 3, 2)

        # 5. PRO-ИНСТРУМЕНТЫ
        f = make_f("pro")
        self.combo_pro = self._create_combo(f); self.combo_pro.grid(row=0, column=0, columnspan=3, pady=20, sticky="ew")
        self.btn_out(f, "МОНИТОР МОДЕРАЦИИ", lambda: self.run_task(logic_pro.check_rejected_ads, self._get_selected_camp(self.combo_pro)[0]), 1, 0)
        self.btn_out(f, "ОТКАЗЫ > 80%", lambda: self.run_task(logic_pro.find_high_bounce_keywords, self._get_selected_camp(self.combo_pro)[0]), 1, 1)
        self.btn_out(f, "ОТЧЕТ ПК / МОБ", lambda: self.run_task(logic_pro.get_device_report, self._get_selected_camp(self.combo_pro)[0]), 1, 2)
        self.btn_out(f, "ПОИСК ДУБЛЕЙ ФРАЗ", lambda: self.run_task(logic_pro.find_keyword_duplicates, self._get_selected_camp(self.combo_pro)[0]), 2, 0, 3)
        self.ent_cpa = ctk.CTkEntry(f, placeholder_text="ЦЕЛЕВАЯ CPA", height=45, fg_color=BG_MAIN, border_color=BORDER); self.ent_cpa.grid(row=3, column=0, columnspan=2, pady=15, sticky="ew")
        self.btn_out(f, "РАЗГОН КЛЮЧЕЙ", lambda: self.run_task(logic_pro.boost_top_keywords, self._get_selected_camp(self.combo_pro)[0], self.ent_cpa.get()), 3, 2, color="#27AE60")

        # 6. ЭКСПЕРТНЫЙ АУДИТ
        f = make_f("exp")
        self.combo_exp = self._create_combo(f); self.combo_exp.grid(row=0, column=0, columnspan=3, pady=20, sticky="ew")
        self.btn_out(f, "КАННИБАЛИЗАЦИЯ", lambda: self.run_task(logic_expert.find_keyword_cannibalization, self._get_selected_camp(self.combo_exp)[0]), 1, 0)
        self.btn_out(f, "СТАВКИ АУКЦИОНА", lambda: self.run_task(logic_expert.scan_auction_bids, self._get_selected_camp(self.combo_exp)[0]), 1, 1)
        self.btn_out(f, "СЛОВАРЬ СЕМАНТИКИ", lambda: self.run_task(logic_expert.cluster_semantics, self._get_selected_camp(self.combo_exp)[0]), 1, 2)
        self.btn_out(f, "РЕЗЕРВНАЯ КОПИЯ (БЭКАП)", lambda: self.run_task(logic_expert.backup_campaign, self._get_selected_camp(self.combo_exp)[0]), 2, 0, 3, color="#E74C3C")
        self.ent_utm_gen = ctk.CTkEntry(f, placeholder_text="URL для UTM", height=45, fg_color=BG_MAIN, border_color=BORDER); self.ent_utm_gen.grid(row=3, column=0, columnspan=2, pady=15, sticky="ew")
        self.btn_out(f, "СОЗДАТЬ UTM", lambda: logic_expert.generate_utm(self.ent_utm_gen.get()), 3, 2)

        # 7. УЛЬТИМАТИВНЫЙ КОНТРОЛЬ
        f = make_f("ult")
        self.combo_ult = self._create_combo(f); self.combo_ult.grid(row=0, column=0, columnspan=3, pady=20, sticky="ew")
        u_funcs = [("АУДИТ РАСШИРЕНИЙ", logic_ultimate.audit_ad_extensions), ("ЛИМИТЫ БЮДЖЕТА", logic_ultimate.check_daily_budget), 
                   ("ПУСТЫЕ ГРУППЫ", logic_ultimate.find_empty_adgroups), ("ДЕМОГРАФИЯ", logic_ultimate.report_demographics), 
                   ("АНАЛИЗ РЕГИОНОВ", logic_ultimate.report_geo), ("НОЧНЫЕ СЛИВЫ", logic_ultimate.report_hourly),
                   ("КЛИКИ > 500Р", lambda cid: logic_ultimate.find_expensive_clicks(cid, 500)),
                   ("ДЛИНА ЗАГОЛОВКОВ", logic_ultimate.check_ad_length),
                   ("ИСКРЕННЯЯ СТАВКА", lambda cid: logic_ultimate.calc_true_bid(cid, 1500))]
        for i, (name, fn) in enumerate(u_funcs):
            self.btn_out(f, name, lambda f=fn: self.run_task(f, self._get_selected_camp(self.combo_ult)[0]), (i//3)+1, i%3)

        # 8. ДОПОЛНИТЕЛЬНО (EXTRA)
        f = make_f("ext")
        self.tx_m1 = ctk.CTkTextbox(f, height=180, fg_color=BG_MAIN, border_color=BORDER, border_width=1); self.tx_m1.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        self.tx_m2 = ctk.CTkTextbox(f, height=180, fg_color=BG_MAIN, border_color=BORDER, border_width=1); self.tx_m2.grid(row=0, column=1, padx=10, pady=10, sticky="ew")
        self.btn_out(f, "СГЕНЕРИРОВАТЬ МНОЖИТЕЛЬ", lambda: logic_extra.multiply_keywords(self.tx_m1.get("1.0", "end"), self.tx_m2.get("1.0", "end")), 1, 0, 2)
        self.combo_ext = self._create_combo(f); self.combo_ext.grid(row=2, column=0, columnspan=2, pady=20, sticky="ew")
        self.btn_out(f, "HEALTH SCORE", lambda: self.run_task(logic_extra.get_health_score, self._get_selected_camp(self.combo_ext)[0]), 3, 0)
        self.en_margin_roi = ctk.CTkEntry(f, placeholder_text="МАРЖА (РУБ)", height=45, fg_color=BG_MAIN, border_color=BORDER); self.en_margin_roi.grid(row=3, column=1, pady=10, sticky="ew")
        self.btn_out(f, "РАСЧЕТ ПРИБЫЛИ И ROI", lambda: self.run_task(logic_extra.calculate_roi_stats, self._get_selected_camp(self.combo_ext)[0], self.en_margin_roi.get()), 4, 0, 2, bg="#27AE60")

        # 9. КОРПОРАТИВНЫЙ УРОВЕНЬ (ENTERPRISE)
        f = make_f("ent")
        self.combo_ent = self._create_combo(f); self.combo_ent.grid(row=0, column=0, columnspan=3, pady=20, sticky="ew")
        self.btn_out(f, "СКОРОСТЬ САЙТА", lambda: self.run_task(logic_enterprise.check_site_speed, self._get_selected_camp(self.combo_ent)[0]), 1, 0)
        self.btn_out(f, "АУДИТ ТЕКСТОВ", lambda: self.run_task(logic_enterprise.audit_description_length, self._get_selected_camp(self.combo_ent)[0]), 1, 1)
        self.btn_out(f, "ДОЛЯ ПОКАЗОВ (%)", lambda: self.run_task(logic_enterprise.get_impression_share, self._get_selected_camp(self.combo_ent)[0]), 1, 2)
        self.btn_out(f, "CTR: ПК VS МОБ", lambda: self.run_task(logic_enterprise.analyze_device_ctr, self._get_selected_camp(self.combo_ent)[0]), 2, 0)
        self.ent_stop_limit = ctk.CTkEntry(f, placeholder_text="ЛИМИТ СЛИВА", height=45, fg_color=BG_MAIN, border_color=BORDER); self.ent_stop_limit.grid(row=2, column=1, pady=15, sticky="ew")
        self.btn_out(f, "СТОП-ЛОСС СЕГОДНЯ", lambda: self.run_task(logic_enterprise.check_today_stop_loss, self._get_selected_camp(self.combo_ent)[0], self.ent_stop_limit.get()), 2, 2, color="#E74C3C")

        # 10. АУДИТ ОБЪЯВЛЕНИЙ (ADV AUDIT)
        f = make_f("adv_a")
        self.combo_adv_audit = self._create_combo(f); self.combo_adv_audit.grid(row=0, column=0, columnspan=3, pady=20, sticky="ew")
        self.btn_out(f, "НЕТ ЗАГОЛОВКА 2", lambda: self.run_task(logic_advanced_audit.find_missing_title2, self._get_selected_camp(self.combo_adv_audit)[0]), 1, 0)
        self.btn_out(f, "НЕТ КАРТИНОК (РСЯ)", lambda: self.run_task(logic_advanced_audit.check_missing_images, self._get_selected_camp(self.combo_adv_audit)[0]), 1, 1)
        self.btn_out(f, "КОНФЛИКТЫ МИНУСОВ", lambda: self.run_task(logic_advanced_audit.check_negative_conflicts, self._get_selected_camp(self.combo_adv_audit)[0]), 1, 2)
        self.btn_out(f, "МЕРТВЫЕ КЛЮЧИ", lambda: self.run_task(logic_advanced_audit.find_dead_keywords, self._get_selected_camp(self.combo_adv_audit)[0]), 2, 0)
        self.btn_out(f, "ПРОГНОЗ ОБНУЛЕНИЯ", lambda: self.run_task(logic_advanced_audit.forecast_exhaustion_date), 2, 1, 2, bg=ACCENT)

        # 11. НАСТРОЙКИ СИСТЕМЫ
        f = make_f("set")
        ctk.CTkLabel(f, text="КОНФИГУРАЦИЯ API ДОСТУПА", font=self.f_h2).grid(row=0, column=0, columnspan=3, pady=(0,40))
        self.e_t_dir = ctk.CTkEntry(f, width=500, height=45, fg_color=BG_MAIN, border_color=BORDER); self.e_t_dir.grid(row=1, column=0, columnspan=3, pady=10); self.e_t_dir.insert(0, logic.TOKEN_DIRECT)
        self.e_t_ws = ctk.CTkEntry(f, width=500, height=45, fg_color=BG_MAIN, border_color=BORDER); self.e_t_ws.grid(row=2, column=0, columnspan=3, pady=10); self.e_t_ws.insert(0, logic.TOKEN_WORDSTAT)
        self.btn_out(f, "СОХРАНИТЬ ПАРАМЕТРЫ", lambda: actions.action_save_settings(self), 3, 0, 3, bg=ACCENT, border=ACCENT)

    def _create_card(self, tab, row, col, title):
        f = ctk.CTkFrame(tab, fg_color=BG_MAIN, corner_radius=10, border_width=1, border_color=BORDER)
        f.grid(row=row, column=col, padx=10, pady=10, sticky="ew")
        ctk.CTkLabel(f, text=title, text_color=TEXT_SECONDARY, font=self.f_std).pack(pady=(15, 0))
        lbl = ctk.CTkLabel(f, text="---", text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=26, weight="bold"))
        lbl.pack(pady=(0, 15)); return lbl

    def _create_combo(self, f):
        return ctk.CTkComboBox(f, values=["СИНХРОНИЗИРУЙТЕ ДАННЫЕ..."], height=45, font=self.f_std, fg_color=BG_MAIN, border_color=BORDER, button_color=BG_SIDE)

    def write_log(self, text): self.after(0, lambda: self._write_log_safe(text))
    def _write_log_safe(self, text):
        now = datetime.now().strftime("%H:%M:%S")
        self.txt_log.configure(state='normal'); self.txt_log.insert("end", f"[{now}] {text}\n"); self.txt_log.see("end"); self.txt_log.configure(state='disabled')

    def run_task(self, target, *args):
        self.progressbar.start()
        def wrapper():
            try: target(*args)
            except Exception as e: self.write_log(f"СИСТЕМНЫЙ СБОЙ: {e}")
            finally: self.after(0, self.progressbar.stop); self.after(0, lambda: self.progressbar.set(0))
        threading.Thread(target=wrapper, daemon=True).start()

    def _get_selected_camp(self, combo):
        sel = combo.get()
        if "СИНХРОНИЗИРУЙТЕ" in sel or not sel: return None, None
        try: return int(sel.split("]")[0].replace("[", "")), sel.split("] ")[1]
        except: return None, None