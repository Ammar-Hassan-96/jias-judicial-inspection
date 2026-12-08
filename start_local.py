"""Starts JIAS on loopback ONLY and opens the local browser after startup."""
import os
import threading
import time
import urllib.request
import webbrowser

# Ensure network/proxy variables don't redirect local service requests.
URL = "http://127.0.0.1:8000"


def open_when_ready():
    handler = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(90):
        try:
            with handler.open(URL, timeout=1) as response:
                if response.status == 200:
                    webbrowser.open(URL)
                    return
        except Exception:
            pass
        time.sleep(1)
    print("لم يفتح المتصفح تلقائياً. افتح http://127.0.0.1:8000 بعد ظهور رسالة بدء السيرفر.")


def main():
    import uvicorn
    import lan_access
    import main as jias_app
    wifi = False
    cert = key = None
    if lan_access.enabled():
        # Wi-Fi access for phones/tablets: HTTPS only, pairing code required. See lan_access.py and the user guide.
        try:
            cert, key = lan_access.ensure_certificate(jias_app.DATA_DIR)
            wifi = True
        except Exception as exc:
            # Never crash when the certificate cannot be made: fall back to this computer only.
            print("=" * 60)
            print("وضع Wi-Fi غير متاح الآن: تعذر إنشاء شهادة HTTPS لهذا الجهاز (%s: %s)." % (type(exc).__name__, exc))
            print("سيعمل البرنامج على هذا الحاسوب فقط (وضع LOCAL) وبياناتك بأمان.")
            print("لتفعيل وصول الهاتف لاحقًا: تأكد من اكتمال المتطلبات (Install_Requirements) ثم شغّل Run_WiFi.cmd.")
            print("=" * 60)
    if wifi:
        port = int(os.environ.get("JIAS_LAN_PORT", "8443"))
        print("=" * 60)
        print("وضع الوصول من الأجهزة الأخرى مفعّل (HTTPS). تأكد أنك على شبكة Wi-Fi موثوقة وليست عامة.")
        for ip in lan_access.local_ips():
            print(f"  من الهاتف/اللوحي افتح: https://{ip}:{port}")
        print("  (سيحذّر المتصفح من الشهادة لأنها موقّعة ذاتيًا؛ هذا متوقع. تابع بعد التأكد من العنوان.)")
        print(f"  رمز الاقتران لمرة واحدة (صالح 5 دقائق): {jias_app.PAIRING.new_code()}")
        print(f"  على هذا الحاسوب افتح: https://127.0.0.1:{port}")
        print("=" * 60)
        uvicorn.run(jias_app.app, host="0.0.0.0", port=port, ssl_certfile=str(cert), ssl_keyfile=str(key), log_level="info", proxy_headers=False)
        return
    print("JIAS local test build. All data and the local server stay on this PC.")
    print("Local address: http://127.0.0.1:8000")
    threading.Thread(target=open_when_ready, daemon=True).start()
    uvicorn.run("main:app", host="127.0.0.1", port=8000, log_level="info", proxy_headers=False)


if __name__ == "__main__":
    main()
