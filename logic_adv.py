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
def set_logger(logger_func): 
    global _logger
    _logger = logger_func

def gui_log(msg): 
    if _logger: _logger(msg)

# ================= 6. ПАРСЕР ПОИСКОВЫХ ЗАПРОСОВ =================
def get_search_queries(campaign_id):
    gui_log(f"Сбор реальных поисковых запросов для кампании {campaign_id}...")
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    body = {
        "params": {
            "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
            "FieldNames": ["Query", "Impressions", "Clicks", "Cost", "Conversions"],
            "ReportName": f"SQ_{campaign_id}_{int(time.time())}",
            "ReportType": "SEARCH_QUERY_PERFORMANCE_REPORT",
            "DateRangeType": "LAST_30_DAYS",
            "Format": "TSV", "IncludeVAT": "NO" 
        }
    }
    try:
        while True:
            res = requests.post(url, json=body, headers=h)
            res.encoding = 'utf-8'
            if res.status_code == 200:
                df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
                df = df[~df.iloc[:, 0].astype(str).str.contains('Total|Итого', na=False)]
                if df.empty: return True, "Нет данных по запросам."
                
                filename = os.path.join(BASE_DIR, f"SearchQueries_{campaign_id}.xlsx")
                df.sort_values(by="Clicks", ascending=False).to_excel(filename, index=False)
                gui_log(f"✅ Запросы сохранены в файл: {filename}")
                return True, filename
            elif res.status_code in [201, 202]: time.sleep(3)
            else: return False, f"Ошибка: {res.text}"
    except Exception as e: return False, str(e)

# ================= 7. АНАЛИЗАТОР ПЛОЩАДОК РСЯ =================
def get_rsya_placements(campaign_id):
    gui_log(f"Анализ площадок РСЯ для кампании {campaign_id}...")
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    body = {
        "params": {
            "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
            "FieldNames": ["Placement", "Impressions", "Clicks", "Cost", "Conversions"],
            "ReportName": f"RSYA_{campaign_id}_{int(time.time())}",
            "ReportType": "CUSTOM_REPORT",
            "DateRangeType": "LAST_30_DAYS",
            "Format": "TSV", "IncludeVAT": "NO" 
        }
    }
    try:
        while True:
            res = requests.post(url, json=body, headers=h)
            res.encoding = 'utf-8'
            if res.status_code == 200:
                df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
                df = df[~df.iloc[:, 0].astype(str).str.contains('Total|Итого', na=False)]
                if df.empty: 
                    gui_log("Нет показов в сетях (РСЯ) для этой кампании.")
                    return True, None
                
                filename = os.path.join(BASE_DIR, f"Placements_{campaign_id}.xlsx")
                df.sort_values(by="Cost", ascending=False).to_excel(filename, index=False)
                gui_log(f"✅ Площадки сохранены в файл: {filename}")
                return True, filename
            elif res.status_code in [201, 202]: time.sleep(3)
            else: return False, f"Ошибка: {res.text}"
    except Exception as e: return False, str(e)

# ================= 8. ПРОВЕРКА БИТЫХ ССЫЛОК (404) =================
def check_broken_links(campaign_id):
    gui_log(f"Сканирование ссылок на ошибку 404 (Кампания {campaign_id})...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id"], "TextAdFieldNames": ["Href"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=body, headers=HEADERS).json()
        if 'error' in res: return False, res['error'].get('error_string')
        
        ads = res.get('result', {}).get('Ads', [])
        broken_ads = []
        checked_urls = set()
        
        gui_log(f"Найдено {len(ads)} объявлений. Начинаю прозвон сайтов...")
        for ad in ads:
            href = ad.get('TextAd', {}).get('Href', '')
            if not href: continue
            
            clean_url = href.split('?')[0] # Убираем параметры для чистой проверки
            if clean_url in checked_urls: continue
            checked_urls.add(clean_url)
            
            try:
                r = requests.get(clean_url, timeout=5)
                if r.status_code >= 400:
                    broken_ads.append((str(ad['Id']), clean_url, r.status_code))
                    gui_log(f"❌ БИТАЯ ССЫЛКА! Код {r.status_code} -> {clean_url}")
            except Exception:
                broken_ads.append((str(ad['Id']), clean_url, "Таймаут"))
                gui_log(f"❌ САЙТ УПАЛ! -> {clean_url}")
                
        if not broken_ads:
            gui_log("✅ Все ссылки работают (200 OK).")
        return True, broken_ads
    except Exception as e: return False, str(e)

# ================= 9. МАССОВАЯ ЗАЛИВКА МИНУС-ФРАЗ =================
def upload_negative_keywords(campaign_id, text_list):
    gui_log("Подготовка к отправке минус-фраз в кампанию...")
    negatives = [n.strip() for n in text_list.replace('\n', ',').split(',') if n.strip()]
    if not negatives: 
        gui_log("Список фраз пуст.")
        return False, "Список пуст."
    
    gui_log(f"Распознано {len(negatives)} фраз. Отправка в API...")
    body = {
        "method": "update",
        "params": {"Campaigns": [{"Id": int(campaign_id), "NegativeKeywords": {"Items": negatives}}]}
    }
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/campaigns", json=body, headers=HEADERS).json()
        if 'error' in res: return False, res['error'].get('error_string')
        gui_log(f"✅ Успех! {len(negatives)} минус-фраз применены к кампании {campaign_id}.")
        return True, len(negatives)
    except Exception as e: return False, str(e)

# ================= 10. ПРОСТОЙ БИДДЕР (ОПТИМИЗАТОР СТАВОК) =================
def simple_bidder(campaign_id):
    gui_log("Запуск Биддера: Поиск фраз с нулевой конверсией и расходом > 300 руб...")
    fields = ["Id", "Criteria", "Cost", "Conversions"]
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    body = {"params": {
        "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
        "FieldNames": fields, "ReportName": f"BID_{campaign_id}_{int(time.time())}",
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
            else: return False, "Ошибка получения статистики"
            
        df = df[~df.iloc[:, 0].astype(str).str.contains('Total|Итого', na=False)]
        df['Cost'] = pd.to_numeric(df['Cost'], errors='coerce').fillna(0)
        df['Conversions'] = pd.to_numeric(df['Conversions'], errors='coerce').fillna(0)
        
        bad_df = df[(df['Cost'] >= 300) & (df['Conversions'] == 0)]
        bad_ids = bad_df['Id'].astype(str).tolist()
        
        if not bad_ids:
            gui_log("✅ Биддер: Нет фраз, требующих срочного снижения ставки.")
            return True, 0
            
        gui_log(f"Найдено {len(bad_ids)} неэффективных фраз (Слив бюджета). В реальном Биддере их ставки снизились бы на 30%.")
        return True, len(bad_ids)
    except Exception as e: return False, str(e)