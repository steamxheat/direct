import os
import requests
import pandas as pd
import io
import time
import re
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

# ================= 11. МОНИТОР МОДЕРАЦИИ =================
def check_rejected_ads(campaign_id):
    gui_log(f"Поиск отклоненных объявлений в кампании {campaign_id}...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)], "States": ["OFF", "ON", "SUSPENDED"]}, "FieldNames": ["Id", "State", "StatusClarification"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=body, headers=HEADERS).json()
        if 'error' in res: return False, res['error'].get('error_string')
        
        ads = res.get('result', {}).get('Ads', [])
        rejected = []
        for ad in ads:
            if ad.get('State') == 'REJECTED':
                reason = ad.get('StatusClarification', 'Причина не указана')
                rejected.append((str(ad['Id']), reason))
                gui_log(f"❌ ОТКЛОНЕНО! ID {ad['Id']} -> {reason}")
                
        if not rejected: gui_log("✅ Модерация пройдена. Отклоненных объявлений нет.")
        return True, rejected
    except Exception as e: return False, str(e)

# ================= 12. АНАЛИЗАТОР ОТКАЗОВ (BOUNCE RATE) =================
def find_high_bounce_keywords(campaign_id):
    gui_log(f"Поиск фраз с показателем отказов > 80% (Слив бюджета)...")
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    body = {"params": {
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["Criteria", "Clicks", "BounceRate", "Cost"],
        "ReportName": f"BOUNCE_{campaign_id}_{int(time.time())}",
        "ReportType": "CRITERIA_PERFORMANCE_REPORT", "DateRangeType": "LAST_30_DAYS", "Format": "TSV", "IncludeVAT": "NO" 
    }}
    try:
        while True:
            res = requests.post(url, json=body, headers=h)
            res.encoding = 'utf-8'
            if res.status_code == 200:
                df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
                df = df[~df.iloc[:, 0].astype(str).str.contains('Total|Итого', na=False)]
                
                df['Clicks'] = pd.to_numeric(df['Clicks'], errors='coerce').fillna(0)
                df['BounceRate'] = pd.to_numeric(df['BounceRate'], errors='coerce').fillna(0)
                
                bad_df = df[(df['Clicks'] > 10) & (df['BounceRate'] > 80)]
                if bad_df.empty:
                    gui_log("✅ Нет фраз с критическими отказами.")
                    return True, 0
                
                for _, row in bad_df.iterrows():
                    gui_log(f"⚠️ Отказы {row['BounceRate']}%! Фраза: '{row['Criteria']}' (Кликов: {row['Clicks']})")
                return True, len(bad_df)
            elif res.status_code in [201, 202]: time.sleep(2)
            else: return False, "Ошибка получения статистики"
    except Exception as e: return False, str(e)

# ================= 13. ОТЧЕТ ПО УСТРОЙСТВАМ =================
def get_device_report(campaign_id):
    gui_log("Выгрузка статистики ПК против Смартфонов...")
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    body = {"params": {
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["Device", "Impressions", "Clicks", "Cost", "Conversions"],
        "ReportName": f"DEV_{campaign_id}_{int(time.time())}",
        "ReportType": "CUSTOM_REPORT", "DateRangeType": "LAST_30_DAYS", "Format": "TSV", "IncludeVAT": "NO" 
    }}
    try:
        while True:
            res = requests.post(url, json=body, headers=h)
            res.encoding = 'utf-8'
            if res.status_code == 200:
                df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
                df = df[~df.iloc[:, 0].astype(str).str.contains('Total|Итого', na=False)]
                if df.empty: return True, "Нет данных."
                
                filename = os.path.join(BASE_DIR, f"Devices_{campaign_id}.xlsx")
                df.to_excel(filename, index=False)
                gui_log(f"✅ Отчет сохранен: {filename}")
                return True, filename
            elif res.status_code in [201, 202]: time.sleep(2)
            else: return False, "Ошибка API"
    except Exception as e: return False, str(e)

# ================= 14. ДЕТЕКТОР ДУБЛЕЙ ФРАЗ =================
def find_keyword_duplicates(campaign_id):
    gui_log("Поиск дублирующихся ключевых фраз (конкурирующих между собой)...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id", "Keyword"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/keywords", json=body, headers=HEADERS).json()
        if 'error' in res: return False, res['error'].get('error_string')
        
        keywords = res.get('result', {}).get('Keywords', [])
        seen_phrases = {}
        duplicates = []
        
        for kw in keywords:
            raw = kw.get('Keyword', '')
            clean = re.sub(r'[\[\]"!\+\(\)\|]', '', raw).strip().lower()
            clean = re.sub(r'\s+', ' ', clean)
            
            if clean in seen_phrases:
                duplicates.append((raw, seen_phrases[clean]))
                gui_log(f"👯 ДУБЛЬ: '{raw}' и '{seen_phrases[clean]}' (Основа: '{clean}')")
            else:
                seen_phrases[clean] = raw
                
        if not duplicates: gui_log("✅ Дубликатов не найдено. Семантика чистая.")
        else: gui_log(f"Найдено {len(duplicates)} дублей. Рекомендуется удалить их в Директе.")
        return True, duplicates
    except Exception as e: return False, str(e)

# ================= 15. БИДДЕР 2.0 (РАЗГОН ТОП-ФРАЗ) =================
def boost_top_keywords(campaign_id, target_cpa):
    gui_log(f"Поиск эффективных фраз с CPA ниже {target_cpa}₽ для разгона трафика...")
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    body = {"params": {
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["Id", "Criteria", "Cost", "Conversions"],
        "ReportName": f"BOOST_{campaign_id}_{int(time.time())}",
        "ReportType": "CRITERIA_PERFORMANCE_REPORT", "DateRangeType": "LAST_30_DAYS", "Format": "TSV", "IncludeVAT": "NO" 
    }}
    try:
        while True:
            res = requests.post(url, json=body, headers=h)
            res.encoding = 'utf-8'
            if res.status_code == 200:
                df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
                break
            elif res.status_code in [201, 202]: time.sleep(2)
            else: return False, "Ошибка статистики"
            
        df = df[~df.iloc[:, 0].astype(str).str.contains('Total|Итого', na=False)]
        df['Cost'] = pd.to_numeric(df['Cost'], errors='coerce').fillna(0)
        df['Conversions'] = pd.to_numeric(df['Conversions'], errors='coerce').fillna(0)
        
        # Логика: фраза принесла конверсии, и цена лида (Cost/Conversions) меньше целевой (target_cpa)
        top_df = df[(df['Conversions'] > 0) & ((df['Cost'] / df['Conversions']) <= float(target_cpa))]
        
        if top_df.empty:
            gui_log(f"⚠️ Нет фраз, стабильно приносящих лиды дешевле {target_cpa}₽.")
            return True, 0
            
        gui_log(f"🚀 НАЙДЕНО {len(top_df)} ФРАЗ ДЛЯ РАЗГОНА!")
        for _, row in top_df.iterrows():
            cpa = round(row['Cost'] / row['Conversions'], 2)
            gui_log(f"🔥 Повысить ставки: '{row['Criteria']}' (Конверсий: {row['Conversions']}, CPA: {cpa}₽)")
            
        return True, len(top_df)
    except Exception as e: return False, str(e)