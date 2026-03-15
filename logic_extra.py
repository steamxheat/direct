import os
import requests
import pandas as pd
import io
import time
from itertools import product
from dotenv import load_dotenv

# Загрузка переменных окружения
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(BASE_DIR, ".env")
load_dotenv(env_path)

TOKEN_DIRECT = os.getenv("YANDEX_DIRECT_TOKEN", "")
HEADERS = {"Authorization": f"Bearer {TOKEN_DIRECT}", "Accept-Language": "ru"}

# Настройка логгера для вывода в интерфейс
_logger = print
def set_logger(logger_func):
    global _logger
    _logger = logger_func

def gui_log(msg):
    if _logger: _logger(msg)

# ================= 31. МНОЖИТЕЛЬ КЛЮЧЕЙ =================
def multiply_keywords(list_a, list_b):
    gui_log("Генерация комбинаций фраз...")
    a = [i.strip() for i in list_a.split('\n') if i.strip()]
    b = [i.strip() for i in list_b.split('\n') if i.strip()]
    
    if not a or not b:
        gui_log("Ошибка: Один из списков пуст.")
        return []
        
    combined = [" ".join(x) for x in product(a, b)]
    gui_log(f"✅ Сгенерировано {len(combined)} уникальных комбинаций. Проверьте терминал.")
    for phrase in combined:
        print(phrase) # Выводим в системную консоль для копирования
    return combined

# ================= 32. РАСЧЕТ ПРИБЫЛИ И ROI =================
def calculate_roi_stats(campaign_id, margin_per_sale):
    gui_log(f"Финансовый расчет для Кампании {campaign_id}...")
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    body = {
        "params": {
            "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
            "FieldNames": ["Cost", "Conversions"],
            "ReportName": f"ROI_{int(time.time())}",
            "ReportType": "CAMPAIGN_PERFORMANCE_REPORT",
            "DateRangeType": "LAST_30_DAYS",
            "Format": "TSV", "IncludeVAT": "NO"
        }
    }
    try:
        res = requests.post(url, json=body, headers=h)
        if res.status_code != 200:
            gui_log(f"Ошибка API: {res.text}")
            return False, 0

        df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
        if df.empty:
            gui_log("Нет данных по расходам и конверсиям за 30 дней.")
            return True, 0
            
        cost = pd.to_numeric(df.iloc[0]['Cost'], errors='coerce') or 0
        conv = pd.to_numeric(df.iloc[0]['Conversions'], errors='coerce') or 0
        
        revenue = conv * float(margin_per_sale or 0)
        profit = revenue - cost
        roi = (profit / cost * 100) if cost > 0 else 0
        
        gui_log(f"📊 Итог за 30 дней:")
        gui_log(f"👉 Расход: {cost:,.0f} ₽ | Лидов: {conv}")
        gui_log(f"👉 Доход (ориент.): {revenue:,.0f} ₽")
        gui_log(f"👉 ЧИСТАЯ ПРИБЫЛЬ: {profit:,.0f} ₽")
        gui_log(f"👉 ROI: {roi:.1f}%")
        return True, profit
    except Exception as e:
        gui_log(f"Ошибка расчета: {e}")
        return False, 0

# ================= 33. ИНДЕКС ЗДОРОВЬЯ (HEALTH SCORE) =================
def get_health_score(campaign_id):
    gui_log(f"🩺 Анализ здоровья кампании {campaign_id}...")
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    body = {
        "params": {
            "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
            "FieldNames": ["Ctr", "BounceRate", "Clicks"],
            "ReportName": f"HEALTH_{int(time.time())}",
            "ReportType": "CAMPAIGN_PERFORMANCE_REPORT",
            "DateRangeType": "LAST_30_DAYS",
            "Format": "TSV", "IncludeVAT": "NO"
        }
    }
    try:
        res = requests.post(url, json=body, headers=h)
        df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
        if df.empty:
            gui_log("Недостаточно данных для анализа (нужны клики за 30 дней).")
            return True, 0

        ctr = pd.to_numeric(df.iloc[0]['Ctr'], errors='coerce') or 0
        bounce = pd.to_numeric(df.iloc[0]['BounceRate'], errors='coerce') or 0
        
        score = 100
        reasons = []
        
        if ctr < 0.5: 
            score -= 30
            reasons.append("Низкий CTR (<0.5%)")
        if bounce > 25: 
            score -= 20
            reasons.append("Высокие отказы (>25%)")
        if bounce > 40: 
            score -= 25
            reasons.append("Критический уровень отказов!")

        gui_log(f"Результат: {score}/100")
        if reasons:
            gui_log(f"Проблемы: {', '.join(reasons)}")
        else:
            gui_log("Кампания работает идеально!")
            
        return True, score
    except Exception as e:
        gui_log(f"Ошибка анализа: {e}")
        return False, 0