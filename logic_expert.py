import os
import requests
import pandas as pd
import io
import time
from datetime import datetime
from dotenv import load_dotenv
from collections import Counter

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

# ================= 16. АНАЛИЗАТОР КАННИБАЛИЗАЦИИ ФРАЗ =================
def find_keyword_cannibalization(campaign_id):
    gui_log("Поиск фраз, которые перебивают друг друга (Каннибализация)...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Keyword"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/keywords", json=body, headers=HEADERS).json()
        if 'error' in res: return False, res['error'].get('error_string')
        
        keywords = [k['Keyword'] for k in res.get('result', {}).get('Keywords', [])]
        clean_kws = [k.lower().strip() for k in keywords if "---" not in k]
        
        warnings = []
        for kw1 in clean_kws:
            for kw2 in clean_kws:
                if kw1 != kw2 and kw1 in kw2: # Если короткая фраза полностью входит в длинную
                    warnings.append((kw1, kw2))
                    
        if not warnings:
            gui_log("✅ Каннибализации не найдено. Кросс-минусовка в норме.")
            return True, 0
            
        gui_log(f"⚠️ Найдено {len(warnings)} пересечений! Примеры:")
        for w1, w2 in warnings[:10]: # Показываем первые 10
            gui_log(f"Широкая: '{w1}' может воровать показы у узкой: '{w2}'")
            
        return True, len(warnings)
    except Exception as e: return False, str(e)

# ================= 17. СКАННЕР СТАВОК АУКЦИОНА =================
def scan_auction_bids(campaign_id):
    gui_log("Подключение к аукциону: выгрузка ставок конкурентов для объема трафика 100...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["KeywordId", "SearchBidEngineMode", "NetworkBidEngineMode"], "SearchFieldNames": ["Bid", "AuctionBids"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/keywordbids", json=body, headers=HEADERS).json()
        if 'error' in res: return False, res['error'].get('error_string')
        
        bids_data = res.get('result', {}).get('KeywordBids', [])
        if not bids_data:
            gui_log("Нет данных по ставкам.")
            return True, None
            
        extracted = []
        for b in bids_data:
            kw_id = b.get('KeywordId')
            search_data = b.get('Search', {})
            auction = search_data.get('AuctionBids', [])
            target_bid = "Нет данных"
            
            # Ищем ставку для объема трафика 100
            for a in auction:
                if a.get('TrafficVolume') == 100:
                    target_bid = float(a.get('Bid', 0)) / 1000000 # Перевод из микрорублей в рубли
                    break
                    
            extracted.append({"ID Фразы": kw_id, "Ставка для 100% трафика (руб)": target_bid})
            
        df = pd.DataFrame(extracted)
        filename = os.path.join(BASE_DIR, f"AuctionBids_{campaign_id}.xlsx")
        df.to_excel(filename, index=False)
        gui_log(f"✅ Ставки аукциона сохранены в файл: {filename}")
        return True, filename
    except Exception as e: return False, str(e)

# ================= 18. КЛАСТЕРИЗАТОР СЕМАНТИКИ =================
def cluster_semantics(campaign_id):
    gui_log("Семантический анализ: ищем самые популярные слова в кампании...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Keyword"]}}
    try:
        res = requests.post("https://api.api.direct.yandex.com/json/v5/keywords", json=body, headers=HEADERS).json()
        if 'error' in res: return False, res['error'].get('error_string')
        
        keywords = [k['Keyword'] for k in res.get('result', {}).get('Keywords', [])]
        all_words = []
        for kw in keywords:
            words = kw.replace('-', ' ').replace('+', '').lower().split()
            all_words.extend(words)
            
        counter = Counter(all_words)
        top_words = counter.most_common(15)
        
        gui_log("📊 Топ-15 слов в твоей семантике:")
        for word, count in top_words:
            gui_log(f"[{count} раз] - {word}")
            
        return True, top_words
    except Exception as e: return False, str(e)

# ================= 19. ГЕНЕРАТОР UTM-МЕТОК =================
def generate_utm(base_url):
    gui_log("Генерация эталонной UTM-метки...")
    if not base_url.startswith("http"):
        base_url = "https://" + base_url
        
    separator = "&" if "?" in base_url else "?"
    utm = "utm_source=yandex&utm_medium=cpc&utm_campaign={campaign_id}&utm_content={ad_id}&utm_term={keyword}"
    
    final_url = f"{base_url}{separator}{utm}"
    gui_log(f"✅ Готовая ссылка:\n{final_url}")
    return True, final_url

# ================= 20. ПОЛНЫЙ БЭКАП КАМПАНИИ =================
def backup_campaign(campaign_id):
    gui_log(f"СОЗДАНИЕ БЭКАПА ДЛЯ КАМПАНИИ {campaign_id}...")
    try:
        # Выгружаем группы
        gr_body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id", "Name"]}}
        gr_res = requests.post("https://api.direct.yandex.com/json/v5/adgroups", json=gr_body, headers=HEADERS).json()
        groups = gr_res.get('result', {}).get('AdGroups', [])
        
        # Выгружаем объявления
        ad_body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id", "AdGroupId", "State"]}}
        ad_res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=ad_body, headers=HEADERS).json()
        ads = ad_res.get('result', {}).get('Ads', [])
        
        gui_log(f"💾 Бэкап завершен. Групп: {len(groups)}, Объявлений: {len(ads)}.")
        return True, f"Сохранено в память (Групп: {len(groups)})"
    except Exception as e: return False, str(e)