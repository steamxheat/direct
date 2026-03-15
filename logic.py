import os
import requests
import pandas as pd
import io
import time
import re
from datetime import datetime, timedelta
from dotenv import load_dotenv

# ================= ЗАГРУЗКА НАСТРОЕК =================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(BASE_DIR, ".env")
load_dotenv(env_path)

TOKEN_DIRECT = os.getenv("YANDEX_DIRECT_TOKEN", "")
TOKEN_WORDSTAT = os.getenv("YANDEX_WORDSTAT_TOKEN", TOKEN_DIRECT)
HEADERS = {"Authorization": f"Bearer {TOKEN_DIRECT}", "Accept-Language": "ru"}

# Система логгирования для передачи сообщений в интерфейс
_logger = print

def set_logger(logger_func):
    global _logger
    _logger = logger_func

def gui_log(msg):
    if _logger:
        _logger(msg)

# ================= МЕТОДЫ ДЛЯ ИНТЕРФЕЙСА =================

def check_balance_api():
    try:
        res = requests.post("https://api.direct.yandex.ru/live/v4/json/", json={"method": "AccountManagement", "token": TOKEN_DIRECT, "param": {"Action": "Get"}}).json()
        if 'error_code' in res:
            return False, f"Ошибка API: {res.get('error_str', 'Unknown')}"
        amount = float(res['data']['Accounts'][0]['Amount'])
        return True, amount
    except Exception as e:
        return False, str(e)

def get_campaigns_api():
    try:
        body = {"method": "get", "params": {"SelectionCriteria": {"States": ["ON", "SUSPENDED"]}, "FieldNames": ["Id", "Name"]}}
        res = requests.post("https://api.direct.yandex.com/json/v5/campaigns", json=body, headers=HEADERS).json()
        if 'error' in res:
            return False, res['error'].get('error_string')
        campaigns = res.get('result', {}).get('Campaigns', [])
        return True, campaigns
    except Exception as e:
        return False, str(e)

# ================= НОВЫЕ ФУНКЦИИ (ЭТАП 1) =================

def get_dashboard_and_health():
    gui_log("Сбор данных для дашборда и Health Check...")
    bal_ok, balance = check_balance_api()
    if not bal_ok: return False, "Ошибка баланса"

    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    def get_stats_for_days(days_back):
        date_str = (datetime.now() - timedelta(days=days_back)).strftime('%Y-%m-%d')
        body = {
            "params": {
                "FieldNames": ["Date", "Cost", "Conversions", "Clicks"],
                "ReportName": f"DASH_{days_back}_{int(time.time())}",
                "ReportType": "ACCOUNT_PERFORMANCE_REPORT",
                "DateRangeType": "CUSTOM_DATE",
                "CustomDateRange": {"StartDate": date_str, "EndDate": date_str},
                "Format": "TSV", "IncludeVAT": "NO" 
            }
        }
        while True:
            res = requests.post(url, json=body, headers=h)
            if res.status_code == 200:
                df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
                df = df[~df.iloc[:, 0].astype(str).str.contains('Total|Итого', na=False)]
                cost = pd.to_numeric(df['Cost']).sum() if not df.empty else 0
                conv = pd.to_numeric(df['Conversions']).sum() if not df.empty else 0
                return cost, conv
            elif res.status_code in [201, 202]: time.sleep(2)
            else: return 0, 0

    y_cost, y_conv = get_stats_for_days(1) # Вчера
    db_cost, db_conv = get_stats_for_days(2) # Позавчера

    cpa = round(y_cost / y_conv, 2) if y_conv > 0 else 0
    days_left = round(balance / y_cost) if y_cost > 0 else "∞"

    alerts = []
    if y_cost > (db_cost * 1.5) and db_cost > 0:
        alerts.append(f"⚠️ АНОМАЛИЯ: Расход вырос более чем на 50% (Вчера: {y_cost}₽, Позавчера: {db_cost}₽)")
    if y_conv == 0 and db_conv > 2:
        alerts.append(f"🔴 АНОМАЛИЯ: Резкое падение конверсий до 0 (Позавчера было {db_conv})")
    
    if not alerts: alerts.append("✅ Health Check: Показатели в норме, резких скачков нет.")

    return True, {
        "balance": balance, "y_cost": y_cost, "y_conv": y_conv, 
        "cpa": cpa, "days_left": days_left, "alerts": alerts
    }

def run_utm_audit(campaign_id):
    gui_log(f"Запуск аудита UTM для кампании {campaign_id}...")
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id"], "TextAdFieldNames": ["Href"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=body, headers=HEADERS).json()
        if 'error' in res: return False, res['error'].get('error_string')
        
        ads = res.get('result', {}).get('Ads', [])
        bad_ads = []
        for ad in ads:
            href = ad.get('TextAd', {}).get('Href', '')
            if href and 'utm_source=' not in href:
                bad_ads.append(str(ad['Id']))
        
        if bad_ads:
            gui_log(f"❌ НАЙДЕНЫ ОШИБКИ! Объявления без UTM-меток ({len(bad_ads)} шт): {', '.join(bad_ads)}")
        else:
            gui_log("✅ Аудит UTM пройден. Все ссылки размечены корректно.")
        return True, bad_ads
    except Exception as e: return False, str(e)

def run_ab_test_analysis(campaign_id):
    gui_log(f"Запуск анализа A/B тестов объявлений...")
    fields = ["AdGroupId", "AdId", "Impressions", "Clicks", "Conversions"]
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    body = {
        "params": {
            "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
            "FieldNames": fields,
            "ReportName": f"AB_{campaign_id}_{int(time.time())}",
            "ReportType": "AD_PERFORMANCE_REPORT",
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
                if df.empty: return True, "Нет данных для анализа."
                
                df['Impressions'] = pd.to_numeric(df['Impressions'], errors='coerce').fillna(0)
                df['Clicks'] = pd.to_numeric(df['Clicks'], errors='coerce').fillna(0)
                df['CTR'] = (df['Clicks'] / df['Impressions'] * 100).fillna(0)
                
                groups = df.groupby('AdGroupId')
                findings = 0
                for name, group in groups:
                    if len(group) > 1 and group['Impressions'].sum() > 100:
                        sorted_g = group.sort_values(by='CTR', ascending=False)
                        best = sorted_g.iloc[0]
                        worst = sorted_g.iloc[-1]
                        if best['CTR'] > (worst['CTR'] * 1.5):
                            gui_log(f"💡 Группа {name}: Объявление {worst['AdId']} (CTR {worst['CTR']:.2f}%) работает сильно хуже лидера {best['AdId']} (CTR {best['CTR']:.2f}%).")
                            findings += 1
                if findings == 0:
                    gui_log("✅ Явных лузеров в A/B тестах не найдено.")
                return True, "Анализ завершен"
            elif res.status_code in [201, 202]: time.sleep(2)
            else: return False, "Ошибка API"
    except Exception as e: return False, str(e)

def find_trash_keywords(campaign_id, cost_limit=1000, min_clicks=15):
    gui_log(f"Поиск слов-паразитов (Расход > {cost_limit}₽, Клики > {min_clicks}, 0 конверсий)...")
    fields = ["Id", "Criteria", "Cost", "Clicks", "Conversions"]
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    body = {
        "params": {
            "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
            "FieldNames": fields,
            "ReportName": f"TRASH_{campaign_id}_{int(time.time())}",
            "ReportType": "CRITERIA_PERFORMANCE_REPORT",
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
                
                df['Cost'] = pd.to_numeric(df['Cost'], errors='coerce').fillna(0)
                df['Clicks'] = pd.to_numeric(df['Clicks'], errors='coerce').fillna(0)
                df['Conversions'] = pd.to_numeric(df['Conversions'], errors='coerce').fillna(0)
                
                trash_df = df[(df['Cost'] >= cost_limit) & (df['Clicks'] >= min_clicks) & (df['Conversions'] == 0)]
                
                trash_list = []
                for _, row in trash_df.iterrows():
                    trash_list.append((str(row['Id']), row['Criteria'], row['Cost']))
                    gui_log(f"🗑️ Мусор: '{row['Criteria']}' (ID: {row['Id']}) - Потратил {row['Cost']}₽ впустую.")
                
                if not trash_list: gui_log("✅ Мусорных фраз не найдено! Кампания чистая.")
                return True, trash_list
            elif res.status_code in [201, 202]: time.sleep(2)
            else: return False, "Ошибка API"
    except Exception as e: return False, str(e)

def suspend_keywords_api(keyword_ids):
    gui_log(f"Отправка команды на остановку {len(keyword_ids)} фраз...")
    url = "https://api.direct.yandex.com/json/v5/keywords"
    body = {"method": "suspend", "params": {"SelectionCriteria": {"Ids": [int(kid) for kid in keyword_ids]}}}
    try:
        res = requests.post(url, json=body, headers=HEADERS).json()
        if 'error' in res: return False, res['error'].get('error_string')
        return True, len(keyword_ids)
    except Exception as e: return False, str(e)


# ================= ОРИГИНАЛЬНЫЕ ФУНКЦИИ ГЕНЕРАЦИИ ОТЧЕТОВ =================
# --- ФУНКЦИЯ ПАРСИНГА WORDSTAT (ПО ОДНОМУ СЛОВУ) ---
def append_wordstat_data(df, keyword_col="Criteria"):
    if df.empty: 
        return df
        
    unique_phrases = df[keyword_col].dropna().unique().tolist()
    
    clean_to_raw = {}
    for raw in unique_phrases:
        if str(raw) in ['---autotargeting', 'Автотаргетинг']: 
            continue
            
        clean = str(raw).split(' -')[0]
        clean = re.sub(r'[\[\]"!\+\(\)\|]', '', clean)
        clean = re.sub(r'\s+', ' ', clean).strip().lower()
        
        if not clean:
            continue
            
        if clean not in clean_to_raw:
            clean_to_raw[clean] = []
        clean_to_raw[clean].append(raw)
        
    clean_phrases_list = list(clean_to_raw.keys())
    
    if not clean_phrases_list:
        df["Частотность (Wordstat)"] = 0
        df["Рейтинг (Wordstat)"] = "Нет данных"
        return df

    gui_log(f"Запрос к API Вордстата. Очередь: {len(clean_phrases_list)} уник. фраз. Ожидайте...")
    wordstat_dict = {}
    
    url = "https://api.wordstat.yandex.net/v1/topRequests"
    headers_ws = {
        "Content-type": "application/json;charset=utf-8",
        "Authorization": f"Bearer {TOKEN_WORDSTAT}"
    }
    
    for i, clean_phrase in enumerate(clean_phrases_list):
        try:
            res = requests.post(url, json={"phrase": clean_phrase}, headers=headers_ws)
            
            if res.status_code == 403 or res.status_code == 401:
                gui_log(f"❌ Ошибка токена Вордстата. Проверь права: {res.text}")
                break
                
            if res.status_code == 429: 
                gui_log("⚠️ Лимит запросов. Ждем пару секунд...")
                time.sleep(2)
                res = requests.post(url, json={"phrase": clean_phrase}, headers=headers_ws)
            
            if res.status_code != 200:
                gui_log(f"Ошибка {res.status_code} по фразе '{clean_phrase}': {res.text}")
                continue
                
            data = res.json()
            
            if "error" in data:
                gui_log(f"Вордстат отклонил '{clean_phrase}': {data['error']}")
                freq = 0
            else:
                freq = data.get("totalCount", 0)
                
            for raw in clean_to_raw.get(clean_phrase, []):
                wordstat_dict[raw] = freq
                
            if (i + 1) % 10 == 0 or (i + 1) == len(clean_phrases_list):
                gui_log(f"✅ Успешно проверено {i + 1} из {len(clean_phrases_list)} фраз. (Пример: '{clean_phrase}' -> {freq})")
                
        except Exception as e:
            gui_log(f"Сбой на фразе '{clean_phrase}': {e}")
            
        time.sleep(0.15)
            
    df["Частотность (Wordstat)"] = df[keyword_col].apply(lambda x: wordstat_dict.get(str(x), 0))
    
    def get_ws_rating(freq):
        if freq > 5000: return "Высокий спрос"
        elif freq > 500: return "Средний спрос"
        elif freq > 50: return "Низкий спрос"
        elif freq > 0: return "Микро-спрос"
        else: return "Нет спроса"
        
    df["Рейтинг (Wordstat)"] = df["Частотность (Wordstat)"].apply(get_ws_rating)
    return df

# --- 1. ФУНКЦИЯ ДЛЯ СТАТИСТИКИ (Reports API) ---
def fetch_report(report_type, campaign_id, field_names):
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    body = {
        "params": {
            "SelectionCriteria": {"Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(campaign_id)]}]},
            "FieldNames": field_names,
            "ReportName": f"R_{report_type}_{campaign_id}_{int(time.time())}",
            "ReportType": report_type,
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
                return df[~df.iloc[:, 0].astype(str).str.contains('Total|Итого', na=False)]
            elif res.status_code in [201, 202]:
                time.sleep(5)
            else:
                gui_log(f"Ошибка Яндекса ({report_type}): {res.text}")
                return pd.DataFrame() 
    except Exception as e:
        gui_log(f"Ошибка кода ({report_type}): {e}")
        return pd.DataFrame()

# --- 2. ФУНКЦИЯ ДЛЯ КЛЮЧЕЙ ---
def fetch_keywords(campaign_id):
    url = "https://api.direct.yandex.com/json/v5/keywords"
    body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["AdGroupId", "Keyword", "State", "Status"]}}
    data = []
    try:
        res = requests.post(url, json=body, headers=HEADERS).json()
        if 'result' in res and 'Keywords' in res['result']:
            for kw in res['result']['Keywords']:
                phrase = "Автотаргетинг" if kw.get("Keyword") == "---autotargeting" else kw.get("Keyword")
                data.append({"ID группы": str(kw.get("AdGroupId")), "Ключевая фраза": phrase, "Состояние": kw.get("State", ""), "Статус": kw.get("Status", "")})
        return pd.DataFrame(data)
    except Exception as e:
        gui_log(f"Сбой ключей: {e}")
        return pd.DataFrame()

# --- 3. ФУНКЦИЯ ДЛЯ МИНУС-ФРАЗ ---
def fetch_negative_keywords(campaign_id):
    negatives = set() 
    def extract_list(obj, key):
        val = obj.get(key)
        if isinstance(val, list): return val
        if isinstance(val, dict) and 'Items' in val: return val['Items']
        if isinstance(val, str): return [val]
        return []

    gui_log(f"Сбор минус-фраз для ID {campaign_id}...")
    camp_body = {"method": "get", "params": {"SelectionCriteria": {"Ids": [int(campaign_id)]}, "FieldNames": ["Id", "NegativeKeywords"], "TextCampaignFieldNames": ["NegativeKeywordSharedSetIds"], "DynamicTextCampaignFieldNames": ["NegativeKeywordSharedSetIds"]}}
    shared_ids = []
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/campaigns", json=camp_body, headers=HEADERS).json()
        if 'result' in res and 'Campaigns' in res['result']:
            camp = res['result']['Campaigns'][0]
            c_negs = extract_list(camp, 'NegativeKeywords')
            negatives.update(c_negs)
            for c_type in ['TextCampaign', 'DynamicTextCampaign']:
                if c_type in camp: shared_ids.extend(extract_list(camp[c_type], 'NegativeKeywordSharedSetIds'))
    except Exception: pass

    if shared_ids:
        shared_ids = list(set(shared_ids))
        for i in range(0, len(shared_ids), 30):
            set_body = {"method": "get", "params": {"SelectionCriteria": {"Ids": shared_ids[i:i+30]}, "FieldNames": ["NegativeKeywords"]}}
            try:
                set_res = requests.post("https://api.direct.yandex.com/json/v5/negativekeywordsharedsets", json=set_body, headers=HEADERS).json()
                if 'result' in set_res and 'NegativeKeywordSharedSets' in set_res['result']:
                    for s in set_res['result']['NegativeKeywordSharedSets']:
                        s_negs = extract_list(s, 'NegativeKeywords')
                        negatives.update(s_negs)
            except Exception: pass

    offset, limit = 0, 10000
    while True:
        gr_body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["NegativeKeywords"], "Page": {"Limit": limit, "Offset": offset}}}
        try:
            res_gr = requests.post("https://api.direct.yandex.com/json/v5/adgroups", json=gr_body, headers=HEADERS).json()
            if 'result' in res_gr and 'AdGroups' in res_gr['result']:
                for gr in res_gr['result']['AdGroups']:
                    g_negs = extract_list(gr, 'NegativeKeywords')
                    negatives.update(g_negs)
                limited_by = res_gr['result'].get('LimitedBy')
                if limited_by: offset = limited_by
                else: break
            else: break
        except Exception: break
            
    neg_list = sorted(list(negatives))
    return pd.DataFrame({"Минус-фразы": neg_list}) if neg_list else pd.DataFrame({"Минус-фразы": ["Минус-фраз не найдено"]})

# --- 4. ФУНКЦИЯ ДЛЯ ТЕКСТОВ ОБЪЯВЛЕНИЙ ---
def fetch_ads_info(campaign_id):
    ads_data = []
    limit, offset = 10000, 0
    gui_log("Сбор текстов объявлений...")
    while True:
        body = {"method": "get", "params": {"SelectionCriteria": {"CampaignIds": [int(campaign_id)]}, "FieldNames": ["Id", "AdGroupId", "Type", "State", "Status"], "TextAdFieldNames": ["Title", "Title2", "Text", "Href"], "DynamicTextAdFieldNames": ["Text"], "MobileAppAdFieldNames": ["Title", "Text", "TrackingUrl"], "TextImageAdFieldNames": ["Href"], "Page": {"Limit": limit, "Offset": offset}}}
        try:
            res = requests.post("https://api.direct.yandex.com/json/v5/ads", json=body, headers=HEADERS).json()
            if 'result' in res and 'Ads' in res['result']:
                for ad in res['result']['Ads']:
                    ad_type = ad.get('Type', '')
                    title, title2, text, href = "", "", "", ""
                    if ad_type == 'TEXT_AD' and 'TextAd' in ad:
                        title, title2, text, href = ad['TextAd'].get('Title',''), ad['TextAd'].get('Title2',''), ad['TextAd'].get('Text',''), ad['TextAd'].get('Href','')
                    elif ad_type == 'DYNAMIC_TEXT_AD' and 'DynamicTextAd' in ad: text = ad['DynamicTextAd'].get('Text', '')
                    elif ad_type == 'MOBILE_APP_AD' and 'MobileAppAd' in ad:
                        title, text, href = ad['MobileAppAd'].get('Title',''), ad['MobileAppAd'].get('Text',''), ad['MobileAppAd'].get('TrackingUrl','')
                    elif ad_type == 'IMAGE_AD' and 'TextImageAd' in ad: href = ad['TextImageAd'].get('Href', '')

                    ads_data.append({"ID объявления": str(ad.get("Id")), "ID группы": str(ad.get("AdGroupId")), "Тип": ad_type, "Состояние": ad.get("State", ""), "Статус": ad.get("Status", ""), "Заголовок 1": title, "Заголовок 2": title2, "Текст": text, "Ссылка": href})
                limited_by = res['result'].get('LimitedBy')
                if limited_by: offset = limited_by
                else: break
            else: break
        except Exception: break
    return pd.DataFrame(ads_data)

# --- 5. ФУНКЦИЯ ДЛЯ СПРАВОЧНИКОВ ---
def fetch_dictionaries():
    gui_log("Сбор справочников и лимитов...")
    body = {"method": "get", "params": {"DictionaryNames": ["Currencies", "Constants"]}}
    try:
        res = requests.post("https://api.direct.yandex.com/json/v5/dictionaries", json=body, headers=HEADERS).json()
        result = res.get('result', {})
        
        combined_data = [["--- КУРСЫ ВАЛЮТ ---", ""]]
        for cur in result.get('Currencies', []):
            props = cur.get('Properties', [])
            prop_str = " | ".join([f"{p.get('Name')}: {p.get('Value')}" for p in props])
            if not prop_str: prop_str = "Нет данных"
            combined_data.append([cur.get('Currency'), prop_str])
            
        combined_data.extend([["", ""], ["--- ТЕХНИЧЕСКИЕ ЛИМИТЫ (КОНСТАНТЫ) ---", ""]])
        for const in result.get('Constants', []): 
            combined_data.append([const.get('Name'), const.get('Value')])
            
        return pd.DataFrame(combined_data, columns=["Параметр", "Значение / Описание"])
    except Exception: 
        return pd.DataFrame([["Ошибка", ""]], columns=["Параметр", "Значение"])

# --- 6. ФУНКЦИЯ ДЛЯ РЕТАРГЕТИНГА ---
def fetch_retargeting_lists():
    gui_log("Сбор ретаргетинга...")
    limit, offset, ret_data = 10000, 0, []
    while True:
        body = {"method": "get", "params": {"FieldNames": ["Id", "Name", "Description", "Type", "IsAvailable", "Scope", "Rules"], "Page": {"Limit": limit, "Offset": offset}}}
        try:
            res = requests.post("https://api.direct.yandex.com/json/v5/retargetinglists", json=body, headers=HEADERS).json()
            if 'result' in res and 'RetargetingLists' in res['result']:
                for r_list in res['result']['RetargetingLists']:
                    rules_str = ""
                    if 'Rules' in r_list:
                        rules_parsed = []
                        for rule in r_list['Rules']:
                            op = rule.get('Operator', '')
                            args = [f"ID:{arg.get('ExternalId', '')}({arg.get('MembershipLifeSpan', '')}дн)" for arg in rule.get('Arguments', [])]
                            rules_parsed.append(f"[{op}: {', '.join(args)}]")
                        rules_str = " | ".join(rules_parsed)

                    ret_data.append({"ID списка": str(r_list.get("Id", "")), "Название": r_list.get("Name", ""), "Тип": r_list.get("Type", ""), "Описание": r_list.get("Description", ""), "Доступен": r_list.get("IsAvailable", ""), "Область применения": r_list.get("Scope", ""), "Правила": rules_str})
                limited_by = res['result'].get('LimitedBy')
                if limited_by: offset = limited_by
                else: break
            else: break
        except Exception: break
    return pd.DataFrame(ret_data) if ret_data else pd.DataFrame([["Условий ретаргетинга не найдено"]], columns=["Информация"])

# --- 7. СБОРКА ВСЕГО ФАЙЛА (8 ЛИСТОВ) ---
def build_master_report(campaign_id, campaign_name):
    gui_log(f"Начат сбор данных для кампании '{campaign_name}' (ID: {campaign_id}). Подождите...")

    base_fields = ["Impressions", "Clicks", "Ctr", "Cost", "AvgCpc", "AvgPageviews", "ConversionRate", "CostPerConversion", "Conversions"]
    
    df_campaign = fetch_report("CAMPAIGN_PERFORMANCE_REPORT", campaign_id, ["Date"] + base_fields)
    df_groups = fetch_report("ADGROUP_PERFORMANCE_REPORT", campaign_id, ["AdGroupId", "AdGroupName"] + base_fields)
    df_ads_stats = fetch_report("AD_PERFORMANCE_REPORT", campaign_id, ["AdId", "AdGroupId"] + base_fields)
    
    df_ads_info = fetch_ads_info(campaign_id) 
    df_keys = fetch_keywords(campaign_id)
    df_negatives = fetch_negative_keywords(campaign_id)
    df_dict = fetch_dictionaries()
    df_ret = fetch_retargeting_lists()

    if df_campaign.empty and df_groups.empty and df_ads_stats.empty and df_ads_info.empty and df_keys.empty and df_negatives.empty:
        gui_log("ОШИБКА: Нет данных для формирования отчета.")
        return None

    rename_common = {
        "Date": "Дата", "Impressions": "Показы", "Clicks": "Клики", "Ctr": "CTR (%)",
        "Cost": "Расход (руб.)", "AvgCpc": "Ср. цена клика", "AvgPageviews": "Глубина",
        "ConversionRate": "Конверсия (%)", "CostPerConversion": "Цена цели", "Conversions": "Конверсии"
    }
    date_str = f"{(datetime.now() - pd.Timedelta(days=30)).strftime('%Y-%m-%d')} - {datetime.now().strftime('%Y-%m-%d')}"
    header_str = f'Кампания "{campaign_name}" ({campaign_id}), период {date_str}'
    
    filename = os.path.join(BASE_DIR, f"Direct_Master_{campaign_id}.xlsx")

    with pd.ExcelWriter(filename, engine='openpyxl') as writer:
        def write_sheet(df, name, rename_map=None, group_map=None, custom_header=None):
            if df.empty: return
            if rename_map: df = df.rename(columns=rename_map)
            if group_map and 'ID группы' in df.columns:
                df['Название группы'] = df['ID группы'].astype(str).map(group_map).fillna("Неизвестно")
                cols = df.columns.tolist()
                cols.insert(1 if name == 'Ключевые фразы' else 2, cols.pop(cols.index("Название группы")))
                df = df[cols]
            
            head = custom_header if custom_header else header_str
            pd.DataFrame([[head]]).to_excel(writer, index=False, header=False, sheet_name=name, startrow=0)
            df.to_excel(writer, index=False, sheet_name=name, startrow=2)

        gr_map = dict(zip(df_groups['AdGroupId'].astype(str), df_groups['AdGroupName'])) if not df_groups.empty else {}

        write_sheet(df_campaign, 'Кампания', rename_common)
        write_sheet(df_groups, 'Группы', {**rename_common, "AdGroupId": "ID группы", "AdGroupName": "Название группы"})
        write_sheet(df_ads_stats, 'Объявления (Стат.)', {**rename_common, "AdId": "ID объявления", "AdGroupId": "ID группы"}, gr_map)
        write_sheet(df_ads_info, 'Тексты объявлений', None, gr_map)
        write_sheet(df_keys, 'Ключевые фразы', None, gr_map)
        write_sheet(df_negatives, 'Минус-фразы')
        
        if not df_dict.empty:
            write_sheet(df_dict, 'Доп. информация', custom_header="Справочная информация API Директа")
        if not df_ret.empty:
            write_sheet(df_ret, 'Ретаргетинг', custom_header="Все условия ретаргетинга и аудиторий аккаунта")

        for sheet_name in writer.sheets:
            ws = writer.sheets[sheet_name]
            for col in ws.columns:
                max_len = 0
                col_letter = col[0].column_letter
                for cell in col:
                    try:
                        if len(str(cell.value)) > max_len: max_len = len(str(cell.value))
                    except: pass
                ws.column_dimensions[col_letter].width = min(max_len + 2, 70)

    gui_log(f"УСПЕШНО! Файл сохранен:\n{filename}")
    return filename

# --- 8. РЕЙТИНГ КЛЮЧЕЙ ДЛЯ ОДНОЙ КАМПАНИИ ---
def build_keyword_rating(campaign_id, campaign_name):
    gui_log(f"Начат анализ фраз для '{campaign_name}'...")
    
    fields = ["Criteria", "Impressions", "Clicks", "Ctr", "Cost", "Conversions", "CostPerConversion"]
    df = fetch_report("CRITERIA_PERFORMANCE_REPORT", campaign_id, fields)

    if df is None or df.empty:
        gui_log("Нет данных для построения рейтинга.")
        return None

    try:
        df['Criteria'] = df['Criteria'].astype(str)
        for col in ["Impressions", "Clicks", "Cost", "Conversions"]:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)

        df = append_wordstat_data(df, "Criteria")

        def calculate_rating(row):
            if row['Conversions'] > 0:
                return "Высокая эффективность (Есть конверсии)"
            elif row['Clicks'] > 20 and row['Conversions'] == 0:
                return "Низкая эффективность (Клики без конверсий)"
            elif row['Cost'] > 500 and row['Conversions'] == 0:
                return "Критический расход (Высокая стоимость без конверсий)"
            elif row['Impressions'] > 200 and row['Clicks'] == 0:
                return "Низкая кликабельность (Показы без кликов)"
            elif row['Clicks'] > 0:
                return "Ожидание данных (Есть трафик, нет конверсий)"
            else:
                return "Недостаточно данных"

        df['Статус (Директ)'] = df.apply(calculate_rating, axis=1)
        
        rename_map = {
            "Criteria": "Ключевая фраза", "Impressions": "Показы", "Clicks": "Клики", 
            "Ctr": "CTR (%)", "Cost": "Расход (руб.)", 
            "Conversions": "Конверсии", "CostPerConversion": "Цена цели (CPA)"
        }
        df = df.rename(columns=rename_map)
        
        cols_to_keep = ["Ключевая фраза", "Частотность (Wordstat)", "Рейтинг (Wordstat)", "Показы", "Клики", "CTR (%)", "Расход (руб.)", "Конверсии", "Цена цели (CPA)", "Статус (Директ)"]
        df = df[[c for c in cols_to_keep if c in df.columns]]
        df = df.sort_values(by=['Конверсии', 'Расход (руб.)'], ascending=[False, False])

        filename = os.path.join(BASE_DIR, f"Rating_Keywords_{campaign_id}.xlsx")
        
        with pd.ExcelWriter(filename, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Рейтинг Фраз')
            ws = writer.sheets['Рейтинг Фраз']
            for col in ws.columns:
                col_letter = col[0].column_letter
                max_len = 0
                for cell in col:
                    try:
                        if cell.value and len(str(cell.value)) > max_len:
                            max_len = len(str(cell.value))
                    except: pass
                ws.column_dimensions[col_letter].width = min(max_len + 2, 50)

        gui_log(f"Готово! Сохранен как '{filename}'.")
        return filename
    except Exception as e:
        gui_log(f"Ошибка при обработке рейтинга: {e}")
        return None

# --- 9. РЕЙТИНГ КЛЮЧЕЙ ПО ВСЕМ КАМПАНИЯМ ---
def build_all_keywords_rating(campaigns_list):
    gui_log(f"Сбор ключей по всем кампаниям ({len(campaigns_list)} шт.)...")
    
    all_data = []
    fields = ["Criteria", "CampaignId", "Impressions", "Clicks", "Ctr", "Cost", "Conversions", "CostPerConversion"]
    
    for camp in campaigns_list:
        c_id = camp['Id']
        c_name = camp['Name']
        df = fetch_report("CRITERIA_PERFORMANCE_REPORT", c_id, fields)
        if df is not None and not df.empty:
            df['Название кампании'] = c_name
            all_data.append(df)

    if not all_data:
        gui_log("Нет данных ни по одной кампании.")
        return None

    try:
        master_df = pd.concat(all_data, ignore_index=True)
        master_df['Criteria'] = master_df['Criteria'].astype(str)
        for col in ["Impressions", "Clicks", "Cost", "Conversions"]:
            master_df[col] = pd.to_numeric(master_df[col], errors='coerce').fillna(0)

        master_df = append_wordstat_data(master_df, "Criteria")

        def calculate_rating(row):
            if row['Conversions'] > 0:
                return "Высокая эффективность (Есть конверсии)"
            elif row['Clicks'] > 20 and row['Conversions'] == 0:
                return "Низкая эффективность (Клики без конверсий)"
            elif row['Cost'] > 500 and row['Conversions'] == 0:
                return "Критический расход (Высокая стоимость без конверсий)"
            elif row['Impressions'] > 200 and row['Clicks'] == 0:
                return "Низкая кликабельность (Показы без кликов)"
            elif row['Clicks'] > 0:
                return "Ожидание данных (Есть трафик, нет конверсий)"
            else:
                return "Недостаточно данных"

        master_df['Статус (Директ)'] = master_df.apply(calculate_rating, axis=1)
        
        rename_map = {
            "Название кампании": "Кампания",
            "CampaignId": "ID кампании",
            "Criteria": "Ключевая фраза", 
            "Impressions": "Показы", 
            "Clicks": "Клики", 
            "Ctr": "CTR (%)", 
            "Cost": "Расход (руб.)", 
            "Conversions": "Конверсии", 
            "CostPerConversion": "Цена цели (CPA)"
        }
        master_df = master_df.rename(columns=rename_map)
        
        cols_to_keep = ["Кампания", "ID кампании", "Ключевая фраза", "Частотность (Wordstat)", "Рейтинг (Wordstat)", "Показы", "Клики", "CTR (%)", "Расход (руб.)", "Конверсии", "Цена цели (CPA)", "Статус (Директ)"]
        master_df = master_df[[c for c in cols_to_keep if c in master_df.columns]]

        master_df = master_df.sort_values(by=['Конверсии', 'Расход (руб.)'], ascending=[False, False])

        filename = os.path.join(BASE_DIR, "Rating_Keywords_ALL_CAMPAIGNS.xlsx")
        
        with pd.ExcelWriter(filename, engine='openpyxl') as writer:
            master_df.to_excel(writer, index=False, sheet_name='Все ключи аккаунта')
            ws = writer.sheets['Все ключи аккаунта']
            for col in ws.columns:
                col_letter = col[0].column_letter
                max_len = 0
                for cell in col:
                    try:
                        if cell.value and len(str(cell.value)) > max_len:
                            max_len = len(str(cell.value))
                    except: pass
                ws.column_dimensions[col_letter].width = min(max_len + 2, 50)

        gui_log(f"Готово! Сводный файл сохранен:\n{filename}")
        return filename
    except Exception as e:
        gui_log(f"Ошибка при формировании общего отчета: {e}")
        return None