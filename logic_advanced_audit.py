import os
import requests
import pandas as pd
import io
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

TOKEN_DIRECT = os.getenv("YANDEX_DIRECT_TOKEN", "")
HEADERS = {"Authorization": f"Bearer {TOKEN_DIRECT}", "Accept-Language": "ru"}

_logger = print
def set_logger(logger_func): global _logger; _logger = logger_func
def gui_log(msg): 
    if _logger: _logger(msg)

# 39. ПОИСК ОБЪЯВЛЕНИЙ БЕЗ ВТОРОГО ЗАГОЛОВКА
def find_missing_title2(campaign_id):
    gui_log(f"Анализ заголовков в кампании {campaign_id}...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id"], "TextAdFieldNames": ["Title2"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=body, headers=HEADERS).json()
        ads = res.get('result', {}).get('Ads', [])
        missing = [str(a['Id']) for a in ads if not a.get('TextAd', {}).get('Title2')]
        if missing: gui_log(f"⚠️ Найдено {len(missing)} объявлений без Второго заголовка. Это снижает CTR!")
        else: gui_log("✅ Все объявления имеют второй заголовок.")
        return True, len(missing)
    except Exception as e: return False, str(e)

# 40. ДЕТЕКТОР ОБЪЯВЛЕНИЙ БЕЗ КАРТИНОК (РСЯ)
def check_missing_images(campaign_id):
    gui_log(f"Проверка наличия изображений для РСЯ...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id"], "TextAdFieldNames": ["AdImageHash"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=body, headers=HEADERS).json()
        ads = res.get('result', {}).get('Ads', [])
        no_image = [str(a['Id']) for a in ads if not a.get('TextAd', {}).get('AdImageHash')]
        if no_image: gui_log(f"❌ Найдено {len(no_image)} объявлений БЕЗ КАРТИНОК. В РСЯ они почти не будут показываться!")
        else: gui_log("✅ Все объявления с картинками.")
        return True, len(no_image)
    except Exception as e: return False, str(e)

# 41. КОНФЛИКТЫ: МИНУС-СЛОВА БЛОКИРУЮТ КЛЮЧИ
def check_negative_conflicts(campaign_id):
    gui_log("Поиск блокирующих минус-слов...")
    try:
        # Получаем ключи
        k_body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Keyword"]}}
        k_res = requests.post("https://api.direct.yandex.com/json/v5/keywords", json=k_body, headers=HEADERS).json()
        keywords = [k['Keyword'].lower() for k in k_res.get('result', {}).get('Keywords', [])]
        
        # Получаем минус-слова кампании
        c_body = {"method": "get", "params": {"SelectionCriteria": {"Ids": [int(campaign_id)]}, "FieldNames": ["NegativeKeywords"]}}
        c_res = requests.post("https://api.direct.yandex.com/json/v5/campaigns", json=c_body, headers=HEADERS).json()
        negatives = c_res.get('result', {}).get('Campaigns', [{}])[0].get('NegativeKeywords', {}).get('Items', [])
        
        conflicts = []
        for kw in keywords:
            for neg in negatives:
                if neg.lower() in kw:
                    conflicts.append(f"Ключ '{kw}' заблокирован минусом '{neg}'")
        
        if conflicts:
            for c in conflicts[:10]: gui_log(f"🚨 КОНФЛИКТ: {c}")
            gui_log(f"Всего конфликтов: {len(conflicts)}")
        else: gui_log("✅ Конфликтов не обнаружено.")
        return True, len(conflicts)
    except Exception as e: return False, str(e)

# 42. ПРОГНОЗ ОБНУЛЕНИЯ БАЛАНСА
def forecast_exhaustion_date():
    gui_log("Анализ темпа трат за 7 дней...")
    try:
        # 1. Получаем баланс
        acc_res = requests.post("https://api.direct.yandex.com/json/v5/accountmanagement", 
                                json={"method": "get", "params": {"SelectionCriteria": {}, "FieldNames": ["Amount"]}}, headers=HEADERS).json()
        balance = float(acc_res['result']['Accounts'][0]['Amount']) / 1000000
        
        # 2. Получаем средний расход
        url = "https://api.direct.yandex.com/json/v5/reports"
        body = {"params": {"FieldNames": ["Cost"], "ReportName": f"FORECAST_{int(time.time())}", 
                          "ReportType": "ACCOUNT_PERFORMANCE_REPORT", "DateRangeType": "LAST_7_DAYS", "Format": "TSV", "IncludeVAT": "NO"}}
        h = HEADERS.copy(); h.update({"processingMode": "auto", "skipReportHeader": "true", "skipReportSummary": "true"})
        r = requests.post(url, json=body, headers=h)
        df = pd.read_csv(io.StringIO(r.text.strip()), sep='\t')
        avg_spend = pd.to_numeric(df['Cost']).sum() / 7
        
        if avg_spend <= 0:
            gui_log("Движения средств не обнаружено.")
            return True, None
            
        days_left = balance / avg_spend
        target_date = datetime.now() + timedelta(days=days_left)
        gui_log(f"💰 Баланс: {balance:,.0f}₽ | Расход: {avg_spend:,.0f}₽/день")
        gui_log(f"📅 ДЕНЬГИ ЗАКОНЧАТСЯ: {target_date.strftime('%d.%m.%Y %H:%M')}")
        return True, target_date
    except Exception as e: return False, str(e)

# 43. ПОИСК "МЕРТВЫХ" КЛЮЧЕЙ (0 ПОКАЗОВ ЗА 90 ДНЕЙ)
def find_dead_keywords(campaign_id):
    gui_log("Поиск фраз с нулевым охватом за 90 дней...")
    url = "https://api.direct.yandex.com/json/v5/reports"
    body = {"params": {
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["Criteria", "Impressions"], "ReportName": f"DEAD_{int(time.time())}", 
        "ReportType": "CRITERIA_PERFORMANCE_REPORT", "DateRangeType": "LAST_90_DAYS", "Format": "TSV", "IncludeVAT": "NO"
    }}
    try:
        h = HEADERS.copy(); h.update({"processingMode": "auto", "skipReportHeader": "true", "skipReportSummary": "true"})
        res = requests.post(url, json=body, headers=h)
        df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
        df['Impressions'] = pd.to_numeric(df['Impressions'])
        dead = df[df['Impressions'] == 0]
        if not dead.empty:
            gui_log(f"💀 Найдено {len(dead)} фраз без показов. Рекомендуется удалить или расширить.")
        else: gui_log("✅ Все фразы работают.")
        return True, len(dead)
    except Exception as e: return False, str(e)