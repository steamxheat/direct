import os
import requests
import pandas as pd
import io
import time
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

TOKEN_DIRECT = os.getenv("YANDEX_DIRECT_TOKEN", "")
HEADERS = {"Authorization": f"Bearer {TOKEN_DIRECT}", "Accept-Language": "ru"}

_logger = print
def set_logger(logger_func): global _logger; _logger = logger_func
def gui_log(msg): 
    if _logger: _logger(msg)

# 34. СКАННЕР СКОРОСТИ ОТВЕТА САЙТА
def check_site_speed(campaign_id):
    gui_log(f"Проверка скорости посадочных страниц для ID {campaign_id}...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id"], "TextAdFieldNames": ["Href"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=body, headers=HEADERS).json()
        ads = res.get('result', {}).get('Ads', [])
        urls = list(set([ad['TextAd']['Href'].split('?')[0] for ad in ads if 'TextAd' in ad]))
        
        for url in urls[:5]: # Проверяем первые 5 уникальных ссылок
            start = time.time()
            r = requests.get(url, timeout=10)
            elapsed = round(time.time() - start, 2)
            status = "✅ OK" if elapsed < 1.5 else "⚠️ МЕДЛЕННО"
            gui_log(f"{status} | {elapsed} сек | {url}")
        return True, "Готово"
    except Exception as e: return False, str(e)

# 35. АУДИТ ДЛИНЫ ТЕКСТА (Max 81)
def audit_description_length(campaign_id):
    gui_log("Поиск объявлений с короткими текстами (< 70 симв)...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id"], "TextAdFieldNames": ["Text"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=body, headers=HEADERS).json()
        ads = res.get('result', {}).get('Ads', [])
        short = [str(a['Id']) for a in ads if len(a.get('TextAd', {}).get('Text', '')) < 70]
        if short: gui_log(f"⚠️ Найдено {len(short)} объявлений с коротким текстом. Вы не используете всё место!")
        else: gui_log("✅ Все тексты максимально информативны.")
        return True, len(short)
    except Exception as e: return False, str(e)

# 36. ДОЛЯ ПОКАЗОВ (Impression Share)
def get_impression_share(campaign_id):
    gui_log("Расчет доли показов в поиске...")
    url = "https://api.direct.yandex.com/json/v5/reports"
    body = {"params": {
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["ImpressionShare"], "ReportName": f"SHARE_{int(time.time())}", "ReportType": "CAMPAIGN_PERFORMANCE_REPORT",
        "DateRangeType": "LAST_30_DAYS", "Format": "TSV", "IncludeVAT": "NO"
    }}
    try:
        h = HEADERS.copy(); h.update({"processingMode": "auto", "skipReportHeader": "true", "skipReportSummary": "true"})
        res = requests.post(url, json=body, headers=h)
        df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
        share = df['ImpressionShare'].iloc[0] if not df.empty else "Нет данных"
        gui_log(f"📊 Доля показов: {share}% (Остальное забирают конкуренты)")
        return True, share
    except: return False, 0

# 37. СТОП-ЛОСС (Анализ за СЕГОДНЯ)
def check_today_stop_loss(campaign_id, max_spend=1000):
    gui_log(f"Проверка трат за сегодня (лимит {max_spend}₽)...")
    url = "https://api.direct.yandex.com/json/v5/reports"
    body = {"params": {
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["Cost", "Conversions"], "ReportName": f"STOP_{int(time.time())}", "ReportType": "CAMPAIGN_PERFORMANCE_REPORT",
        "DateRangeType": "TODAY", "Format": "TSV", "IncludeVAT": "NO", "returnMoneyInMicros": "false"
    }}
    try:
        h = HEADERS.copy(); h.update({"processingMode": "auto", "skipReportHeader": "true", "skipReportSummary": "true"})
        res = requests.post(url, json=body, headers=h)
        df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
        if df.empty: return True, 0
        cost = pd.to_numeric(df['Cost']).sum(); conv = pd.to_numeric(df['Conversions']).sum()
        if cost > float(max_spend) and conv == 0:
            gui_log(f"🚨 КРИТИЧЕСКИЙ СЛИВ! Потрачено {cost}₽ за сегодня, конверсий: 0")
        else: gui_log(f"✅ Расход сегодня: {cost}₽. Полет нормальный.")
        return True, cost
    except: return False, 0

# 38. РАЗРЕЗ CTR ПО УСТРОЙСТВАМ
def analyze_device_ctr(campaign_id):
    gui_log("Анализ кликабельности (CTR) по типам устройств...")
    url = "https://api.direct.yandex.com/json/v5/reports"
    body = {"params": {
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": ["Device", "Ctr"], "ReportName": f"DEVCTR_{int(time.time())}", "ReportType": "CUSTOM_REPORT",
        "DateRangeType": "LAST_30_DAYS", "Format": "TSV", "IncludeVAT": "NO"
    }}
    try:
        h = HEADERS.copy(); h.update({"processingMode": "auto", "skipReportHeader": "true", "skipReportSummary": "true"})
        res = requests.post(url, json=body, headers=h)
        df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
        for _, row in df.iterrows():
            gui_log(f"💻 {row['Device']}: CTR {row['Ctr']}%")
        return True, "Готово"
    except: return False, 0