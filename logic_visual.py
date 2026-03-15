import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import pandas as pd
import io
import time
import requests
import logic # берем настройки оттуда

def create_dashboard_chart(parent_frame):
    # 1. Получаем данные за последние 30 дней
    url = "https://api.direct.yandex.com/json/v5/reports"
    h = logic.HEADERS.copy()
    h.update({"processingMode": "auto", "returnMoneyInMicros": "false", "skipReportHeader": "true", "skipReportSummary": "true"})
    
    body = {
        "params": {
            "FieldNames": ["Date", "Cost", "Conversions"],
            "ReportName": f"CHART_{int(time.time())}",
            "ReportType": "ACCOUNT_PERFORMANCE_REPORT",
            "DateRangeType": "LAST_30_DAYS",
            "Format": "TSV", "IncludeVAT": "NO" 
        }
    }
    
    try:
        res = requests.post(url, json=body, headers=h)
        if res.status_code != 200: return None
        
        df = pd.read_csv(io.StringIO(res.text.strip()), sep='\t')
        df = df[~df.iloc[:, 0].astype(str).str.contains('Total|Итого', na=False)]
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.sort_values('Date')

        # 2. Рисуем график
        fig, ax1 = plt.subplots(figsize=(10, 4), dpi=100)
        fig.patch.set_facecolor('#21232D') # Цвет фона карточки (Deep Slate)
        ax1.set_facecolor('#12131A')

        ax1.plot(df['Date'], df['Cost'], color='#3964D8', linewidth=2, label='Расход (₽)')
        ax2 = ax1.twinx()
        ax2.bar(df['Date'], df['Conversions'], color='#00aa00', alpha=0.3, label='Конверсии')

        ax1.tick_params(axis='x', colors='#8B8D9F', labelsize=8)
        ax1.tick_params(axis='y', colors='#8B8D9F')
        ax2.tick_params(axis='y', colors='#8B8D9F')
        
        for spine in ax1.spines.values(): spine.set_edgecolor('#2B2E3B')

        # 3. Интегрируем в CustomTkinter
        canvas = FigureCanvasTkAgg(fig, master=parent_frame)
        return canvas.get_tk_widget()
    except:
        return None