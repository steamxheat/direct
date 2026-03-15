import os
import requests
import pandas as pd
import io
import time
from datetime import datetime
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(BASE_DIR, ".env")
load_dotenv(env_path)

TOKEN_DIRECT = os.getenv("YANDEX_DIRECT_TOKEN", "")
HEADERS = {"Authorization": f"Bearer {TOKEN_DIRECT}", "Accept-Language": "ru"}

_logger = print
def set_logger(logger_func): global _logger; _logger = logger_func
def gui_log(msg): 
    if _logger: _logger(msg)

def _get_report(body_params):
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    try:
        while True:
            res = requests.post(url, json={"params": body_params}, headers=h)
            res.encoding = 'utf-8'
            if res.status_code == 200:
                df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
                return df[~df.iloc[:, 0].astype(str).str.contains('Total|Итого', na=False)]
            elif res.status_code in [201, 202]: time.sleep(2)
            else: 
                gui_log(f"Ошибка API: {res.text}")
                return pd.DataFrame()
    except Exception as e:
        gui_log(f"Ошибка: {str(e)}")
        return pd.DataFrame()

# 21. АУДИТ РАСШИРЕНИЙ
def audit_ad_extensions(campaign_id):
    gui_log("Проверка расширений (Быстрые ссылки, Уточнения)...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id"], "TextAdFieldNames": ["SitelinkSetId", "AdExtensionIds"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=body, headers=HEADERS).json()
        if 'error' in res: return False, res['error'].get('error_string')
        
        ads = res.get('result', {}).get('Ads', [])
        missing_sitelinks, missing_callouts = [], []
        
        for ad in ads:
            text_ad = ad.get('TextAd', {})
            if not text_ad.get('SitelinkSetId'): missing_sitelinks.append(str(ad['Id']))
            if not text_ad.get('AdExtensionIds'): missing_callouts.append(str(ad['Id']))
            
        if missing_sitelinks: gui_log(f"⚠️ Без быстрых ссылок: {len(missing_sitelinks)} шт.")
        if missing_callouts: gui_log(f"⚠️ Без уточнений: {len(missing_callouts)} шт.")
        if not missing_sitelinks and not missing_callouts: gui_log("✅ Все объявления заполнены на 100%.")
        return True, "Готово"
    except Exception as e: return False, str(e)

# 22. ДЕТЕКТОР ДНЕВНЫХ ЛИМИТОВ
def check_daily_budget(campaign_id):
    gui_log("Проверка дневных лимитов...")
    body = {"method": "get", "params": {"SelectionCriteria": {"Ids": [int(campaign_id)]}, "FieldNames": ["DailyBudget"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/campaigns", json=body, headers=HEADERS).json()
        camp = res.get('result', {}).get('Campaigns', [])[0]
        budget = camp.get('DailyBudget', {}).get('Amount', 0) / 1000000
        
        df = _get_report({
            "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
            "FieldNames": ["Cost"], "ReportName": f"BUDGET_{int(time.time())}", "ReportType": "CAMPAIGN_PERFORMANCE_REPORT",
            "DateRangeType": "YESTERDAY", "Format": "TSV", "IncludeVAT": "NO"
        })
        
        cost_yesterday = pd.to_numeric(df['Cost']).sum() if not df.empty else 0
        gui_log(f"Лимит: {budget} ₽ | Потрачено вчера: {cost_yesterday} ₽")
        if budget > 0 and cost_yesterday >= (budget * 0.95):
            gui_log("🔴 АЛАРМ! Кампания упирается в лимит и отключается раньше времени!")
        else:
            gui_log("✅ Лимита хватает на весь день.")
        return True, "Готово"
    except Exception as e: return False, str(e)

# 23. ОТЧЕТ ПО ДЕМОГРАФИИ
def report_demographics(campaign_id):
    gui_log("Выгрузка отчета по полу и возрасту...")
    df = _get_report({
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["Gender", "Age", "Impressions", "Clicks", "Cost", "Conversions"],
        "ReportName": f"DEMO_{int(time.time())}", "ReportType": "CUSTOM_REPORT", "DateRangeType": "LAST_30_DAYS", "Format": "TSV", "IncludeVAT": "NO"
    })
    if df.empty: return True, "Нет данных"
    filename = os.path.join(BASE_DIR, f"Demographics_{campaign_id}.xlsx")
    df.to_excel(filename, index=False)
    gui_log(f"✅ Сохранено в: {filename}")
    return True, filename

# 24. ОТЧЕТ ПО ГЕО (РЕГИОНЫ)
def report_geo(campaign_id):
    gui_log("Выгрузка отчета по регионам показа...")
    df = _get_report({
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["LocationOfPresenceId", "Impressions", "Clicks", "Cost", "Conversions"],
        "ReportName": f"GEO_{int(time.time())}", "ReportType": "CUSTOM_REPORT", "DateRangeType": "LAST_30_DAYS", "Format": "TSV", "IncludeVAT": "NO"
    })
    if df.empty: return True, "Нет данных"
    filename = os.path.join(BASE_DIR, f"GEO_{campaign_id}.xlsx")
    df.to_excel(filename, index=False)
    gui_log(f"✅ Сохранено в: {filename} (ID регионов можно сверить в справочнике Яндекса)")
    return True, filename

# 25. ОТЧЕТ ПО ЧАСАМ (НОЧНЫЕ СЛИВЫ)
def report_hourly(campaign_id):
    gui_log("Выгрузка статистики по часам суток...")
    df = _get_report({
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["Hour", "Impressions", "Clicks", "Cost", "Conversions"],
        "ReportName": f"HOUR_{int(time.time())}", "ReportType": "CUSTOM_REPORT", "DateRangeType": "LAST_30_DAYS", "Format": "TSV", "IncludeVAT": "NO"
    })
    if df.empty: return True, "Нет данных"
    filename = os.path.join(BASE_DIR, f"Hourly_{campaign_id}.xlsx")
    df.to_excel(filename, index=False)
    gui_log(f"✅ Сохранено в: {filename}")
    return True, filename

# 26. ПОИСК ПУСТЫХ ГРУПП
def find_empty_adgroups(campaign_id):
    gui_log("Поиск брошенных (пустых) групп объявлений...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id", "Name"]}}
    try:
        gr_res = requests.post("https://api.direct.yandex.com/json/v5/adgroups", json=body, headers=HEADERS).json()
        groups = {str(g['Id']): g['Name'] for g in gr_res.get('result', {}).get('AdGroups', [])}
        
        ad_body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["AdGroupId"]}}
        ad_res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=ad_body, headers=HEADERS).json()
        active_group_ids = set(str(a['AdGroupId']) for a in ad_res.get('result', {}).get('Ads', []))
        
        empty = [name for gid, name in groups.items() if gid not in active_group_ids]
        if empty:
            gui_log(f"⚠️ Найдено {len(empty)} пустых групп! Первые 5: {', '.join(empty[:5])}")
        else:
            gui_log("✅ Пустых групп нет.")
        return True, len(empty)
    except Exception as e: return False, str(e)

# 27. ОТЛОВ ДОРОГИХ КЛИКОВ
def find_expensive_clicks(campaign_id, max_price=500):
    gui_log(f"Поиск кликов дороже {max_price} руб...")
    df = _get_report({
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["Criteria", "Clicks", "Cost"],
        "ReportName": f"EXP_{int(time.time())}", "ReportType": "CRITERIA_PERFORMANCE_REPORT", "DateRangeType": "LAST_30_DAYS", "Format": "TSV", "IncludeVAT": "NO"
    })
    if df.empty: return True, "Нет данных"
    
    df['Clicks'] = pd.to_numeric(df['Clicks'], errors='coerce').fillna(0)
    df['Cost'] = pd.to_numeric(df['Cost'], errors='coerce').fillna(0)
    
    bad = []
    for _, row in df.iterrows():
        if row['Clicks'] > 0:
            cpc = row['Cost'] / row['Clicks']
            if cpc > float(max_price):
                bad.append(f"'{row['Criteria']}' (CPC: {cpc:.0f}₽)")
                
    if bad: gui_log(f"🔴 Найдены перегретые фразы:\n" + "\n".join(bad[:10]))
    else: gui_log("✅ Аномально дорогих кликов нет.")
    return True, len(bad)

# 28. КАЛЬКУЛЯТОР ИСКРЕННЕЙ СТАВКИ
def calc_true_bid(campaign_id, target_cpa=1500):
    gui_log(f"Расчет идеальной ставки (CPA {target_cpa}₽ * Конверсия)...")
    df = _get_report({
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["Criteria", "ConversionRate"],
        "ReportName": f"TRUEBID_{int(time.time())}", "ReportType": "CRITERIA_PERFORMANCE_REPORT", "DateRangeType": "LAST_30_DAYS", "Format": "TSV", "IncludeVAT": "NO"
    })
    if df.empty: return True, "Нет данных"
    
    df['ConversionRate'] = pd.to_numeric(df['ConversionRate'], errors='coerce').fillna(0)
    df['Искренняя ставка'] = (df['ConversionRate'] / 100) * float(target_cpa)
    df = df[df['Искренняя ставка'] > 0]
    
    filename = os.path.join(BASE_DIR, f"TrueBid_{campaign_id}.xlsx")
    df.sort_values(by="Искренняя ставка", ascending=False).to_excel(filename, index=False)
    gui_log(f"✅ Матрица ставок сохранена в: {filename}")
    return True, filename

# 29. ПРОВЕРКА ДЛИНЫ ЗАГОЛОВКОВ
def check_ad_length(campaign_id):
    gui_log("Поиск объявлений с короткими заголовками (<35 символов)...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id"], "TextAdFieldNames": ["Title"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=body, headers=HEADERS).json()
        ads = res.get('result', {}).get('Ads', [])
        short = []
        for ad in ads:
            title = ad.get('TextAd', {}).get('Title', '')
            if len(title) > 0 and len(title) < 35:
                short.append(str(ad['Id']))
        
        if short: gui_log(f"⚠️ Найдено {len(short)} объявлений с короткими заголовками. Вы теряете заметность!")
        else: gui_log("✅ Все заголовки используются по максимуму.")
        return True, len(short)
    except Exception as e: return False, str(e)

# 30. МАССОВАЯ ЗАМЕНА ССЫЛОК
def mass_replace_links(campaign_id, old_url, new_url):
    gui_log(f"ЗАМЕНА ССЫЛОК В КАМПАНИИ! Ищем: '{old_url}'...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id"], "TextAdFieldNames": ["Href"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=body, headers=HEADERS).json()
        ads = res.get('result', {}).get('Ads', [])
        to_update = []
        
        for ad in ads:
            href = ad.get('TextAd', {}).get('Href', '')
            if old_url in href:
                new_href = href.replace(old_url, new_url)
                to_update.append({"Id": ad['Id'], "TextAd": {"Href": new_href}})
                
        if not to_update:
            gui_log("Ссылки не найдены.")
            return True, 0
            
        gui_log(f"Найдено {len(to_update)} объявлений. Отправка в API...")
        upd_body = {"method": "update", "params": {"Ads": to_update}}
        upd_res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=upd_body, headers=HEADERS).json()
        
        if 'error' in upd_res: return False, upd_res['error'].get('error_string')
        gui_log(f"✅ УСПЕШНО заменены ссылки в {len(to_update)} объявлениях!")
        return True, len(to_update)
    except Exception as e: return False, str(e)