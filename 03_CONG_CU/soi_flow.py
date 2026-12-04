# Soi trang Flow trong Chrome điều khiển (MO_CHROME_VEO.bat): chụp màn hình + liệt kê nút/ô nhập -> Google Drive XuongVideo/phan_tich/_flow/
import sys, json, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kho import kho
OUT = kho("phan_tich", "_flow")      # trên Google Drive
os.makedirs(OUT, exist_ok=True)
ten = sys.argv[1] if len(sys.argv) > 1 else "soi"
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp(os.environ.get("CDP", "http://127.0.0.1:9340"))
    pages = [pg for c in b.contexts for pg in c.pages]
    pg = next((x for x in pages if "labs.google" in x.url), pages[0])
    print("URL:", pg.url, "| title:", pg.title())
    pg.screenshot(path=os.path.join(OUT, ten + ".png"))
    els = pg.evaluate("""() => [...document.querySelectorAll('button, a, input, textarea, [role=button], [contenteditable=true], [role=combobox], [role=menuitem], [role=option]')]
      .filter(e => e.offsetParent !== null).slice(0, 120).map(e => ({tag: e.tagName, role: e.getAttribute('role'),
        txt: (e.innerText || e.value || '').trim().slice(0, 60), aria: e.getAttribute('aria-label'), ph: e.getAttribute('placeholder'),
        type: e.getAttribute('type'), href: e.getAttribute('href')}))""")
    for e in els:
        print({k: v for k, v in e.items() if v})
