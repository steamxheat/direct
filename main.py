import os
from interface import App

# Папка для отчетов
DESKTOP_DIR = os.path.join(os.path.expanduser("~"), "Desktop", "ETC_KORDA_Reports")
os.makedirs(DESKTOP_DIR, exist_ok=True)
os.chdir(DESKTOP_DIR)

if __name__ == "__main__":
    app = App()
    app.mainloop()