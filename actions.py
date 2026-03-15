import tkinter.messagebox as messagebox
import os
import logic, logic_adv, logic_pro, logic_expert, logic_ultimate, logic_visual, logic_extra, logic_enterprise, logic_advanced_audit

def action_refresh_dashboard(app):
    app.write_log("Запрос актуальных показателей API...")
    def task():
        success, data = logic.get_dashboard_and_health()
        if success:
            app.after(0, lambda: app.lbl_dash_bal.configure(text=f"{data['balance']:,.0f} ₽"))
            app.after(0, lambda: app.lbl_dash_days.configure(text=f"{data['days_left']}"))
            app.after(0, lambda: app.lbl_dash_spend.configure(text=f"{data['y_cost']:,.0f} ₽"))
            app.after(0, lambda: app.lbl_dash_cpa.configure(text=f"{data['cpa']:,.0f} ₽"))
            for alert in data['alerts']: app.write_log(alert)
        
        for widget in app.chart_container.winfo_children(): widget.destroy()
        chart = logic_visual.create_dashboard_chart(app.chart_container)
        if chart: 
            app.after(0, lambda: chart.pack(fill="both", expand=True, padx=15, pady=15))
            app.write_log("Визуализация данных завершена.")
    app.run_task(task)

def action_find_trash(app):
    c_id = app._get_selected_camp(app.combo_audit)[0]
    if not c_id: return
    def task():
        ok, res = logic.find_trash_keywords(c_id)
        if ok and res:
            app.trash_ids = [r[0] for r in res]
            app.after(0, lambda: app.btn_suspend_trash.configure(state="normal", text=f"ОСТАНОВИТЬ ФРАЗЫ ({len(app.trash_ids)})"))
            app.write_log(f"Анализ завершен. Найдено {len(app.trash_ids)} объектов для деактивации.")
    app.run_task(task)

def action_suspend_trash(app):
    if not app.trash_ids or not messagebox.askyesno("Подтверждение", "Деактивировать выбранные фразы?"): return
    def task():
        if logic.suspend_keywords_api(app.trash_ids)[0]:
            app.trash_ids = []
            app.after(0, lambda: app.btn_suspend_trash.configure(state="disabled", text="ДЕАКТИВАЦИЯ ВЫПОЛНЕНА"))
            app.write_log("Выбранные фразы успешно переведены в статус 'Остановлено'.")
    app.run_task(task)

def action_load_campaigns(app):
    app.btn_load_camp.configure(state="disabled", text="СИНХРОНИЗАЦИЯ...")
    def task():
        ok, camps = logic.get_campaigns_api()
        if ok and camps:
            app.campaigns = camps
            names = [f"[{c['Id']}] {c['Name']}" for c in app.campaigns]
            combos = [app.combo_rep, app.combo_audit, app.combo_adv, app.combo_pro, 
                      app.combo_exp, app.combo_ult, app.combo_ext, app.combo_ent, app.combo_adv_audit]
            for cb in combos:
                app.after(0, lambda c=cb: (c.configure(values=names), c.set(names[0])))
            app.write_log(f"Синхронизировано кампаний: {len(app.campaigns)}.")
        app.after(0, lambda: app.btn_load_camp.configure(state="normal", text="СИНХРОНИЗИРОВАТЬ ДАННЫЕ"))
    app.run_task(task)

def action_save_settings(app):
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    with open(env_path, "w") as f:
        f.write(f"YANDEX_DIRECT_TOKEN={app.e_t_dir.get().strip()}\n")
        f.write(f"YANDEX_WORDSTAT_TOKEN={app.e_t_ws.get().strip()}\n")
    app.write_log("Системная конфигурация обновлена.")
    messagebox.showinfo("Успех", "Настройки сохранены.")