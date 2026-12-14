# CHANGELOG

## 1.0.0 — 2026-12-14

- **תיקון:** האתר עבר לספור את 10 השאלות החינמיות לפי כתובת IP של הלקוח, ולכן איפוס
  `guestId`/`guestAsks` ב-localStorage כבר לא החזיר מכסה. אומת מול `POST /api/stream-token`
  (`429 guest_quota_exhausted` ישירות, `200` דרך IP אחר עם אותו `guestId`).
- **נוסף** `hameshiv_proxy.py`: פרוקסי מקומי על `127.0.0.1:11090` שמעביר רק את
  `hameshiv.com` דרך מנהרת SOCKS5 (`ssh -N -D`) לשרת; שאר התעבורה ישירה.
- **נוסף** `hameshiv_ls.py check [--proxy URL]`: בדיקת אמת מול השרת לפני שמכריזים הצלחה.
- **שונה** `hameshiv-reset-fast.sh`: מפעיל את הפרוקסי, מאפס, בודק מול השרת, ומדווח
  אמת (קודי יציאה 0/1/2/3 במקום הצלחה מדומה).
- **שונה** משגר אוצריא: טוען את הפרוקסי לפני עליית התוכנה (`AAG_HAMESHIV_PROXY=0` מכבה).
- **נוסף** `install.sh` / `install.sh --uninstall`.
