# AAG — איפוס המשיב (Hameshiv quota reset)

מאפס את מכסת 10 השאלות החינמיות של התוסף **"המשיב"** (`com.hameshiv.otzaria`) בתוך
[אוצריא](https://github.com/Otzaria/otzaria) — בלי להתחבר לחשבון Google, ובלי לאבד הגדרות.

Resets the 10 free daily questions of the Otzaria plugin **Hameshiv** (`hameshiv.com`),
without signing in and without losing any settings.

---

## למה איפוס ה-localStorage כבר לא הספיק

התוסף הוא עטיפה דקה שמנווטת ל-`https://hameshiv.com/otzaria`, והמונה יושב ב-localStorage
של אותו דומיין:

| מפתח | תוכן |
|---|---|
| `guestId` | מזהה האורח (UUID) |
| `guestAsks` | `{"date":"2026-12-14","used":3}` |

גרסה קודמת של הכלי פשוט החליפה `guestId` ואיפסה `guestAsks` — וזה עבד, כי השרת ספר
לפי המזהה. **היום השרת סופר לפי כתובת ה-IP של הלקוח** (`POST /api/stream-token` עם
`X-Guest-Id`; תשובה `429 guest_quota_exhausted`). לכן:

* איפוס ה-localStorage מחזיר את המספר ל-0 במסך, אבל השרת עדיין חוסם;
* זיוף `X-Forwarded-For` / `X-Real-IP` / `CF-Connecting-IP` לא עוזר;
* גם ניתוק וחיבור מחדש של האינטרנט הסלולרי לא עוזר (ה-IP נשאר אותו דבר ב-CGNAT).

האתר עצמו אומר את זה בנוסח שלו: "בלי התחברות, כל מי שגולש מאותה רשת, למשל רימון או
נטפרי, חולק את אותן שאלות."

**המסקנה:** כדי לקבל מכסה חדשה צריך פשוט לצאת לרשת מ-IP אחר.

## הפתרון: פרוקסי שמעביר רק את hameshiv.com

`hameshiv_proxy.py` מאזין על `127.0.0.1:11090` ומעביר **רק** את `hameshiv.com`
(וכל תת-דומיין שלה) דרך מנהרת SOCKS5 (`ssh -N -D 127.0.0.1:11080 <server>`).
כל שאר התעבורה של אוצריא — הורדות ספרים, עדכוני ספרייה, Sentry — ממשיכה ישירות.

```
אוצריא (WPE WebKit)
   │  GIO_USE_PROXY_RESOLVER=libproxy + http_proxy/https_proxy
   ▼
127.0.0.1:11090  ── hameshiv.com ──▶ SOCKS5 127.0.0.1:11080 ──▶ ssh ──▶ server ──▶ hameshiv.com
                 └─ כל השאר ─────────────────────────────────────────▶ ישירות
```

למה דווקא ככה:

* WPE WebKit משתמש ב-GIO proxy resolver; `GIO_USE_PROXY_RESOLVER=libproxy` +
  `http_proxy`/`https_proxy` גורמים ל-libsoup3 לנתב דרך הפרוקסי.
* `no_proxy=localhost,127.0.0.1,::1` הכרחי כדי שה-IPC בין Flutter ל-WPE יישאר ישיר.
* libproxy **מתעלם** מ-`no_proxy` בהחלטה על מארח, ולכן הסלקטיביות ממומשת בתוך הפרוקסי
  ולא בהגדרות הסביבה.
* פרוקסי גלובלי היה דוחף גם הורדות ספרים דרך השרת — מכאן הסינון לפי מארח.

## מה יש כאן

| קובץ | תפקיד |
|---|---|
| `scripts/hameshiv_ls.py` | קורא/כותב את ה-localStorage של `hameshiv.com` (UTF-16LE BLOB בטבלת `ItemTable`), עם גיבוי. `show` / `reset [--keep-id]` / `check [--proxy URL]` |
| `scripts/hameshiv_proxy.py` | הפרוקסי הסלקטיבי + ניהול המנהרה. `ensure` (מדפיס שורות `export` ל-`eval`) / `status` / `stop` / `serve` |
| `scripts/hameshiv-reset-fast.sh` | נקודת הכניסה מתפריט APPS: מפעיל פרוקסי → מאפס → **בודק מול השרת** → מפעיל מחדש את אוצריא ומדווח את האמת |
| `desktop/hameshiv-reset-fast.desktop.in` | תבנית קיצור ה-APPS |
| `launcher/otzaria-proxy-env.sh` | הקטע שמתווסף למשגר `~/.local/bin/otzaria` |
| `install.sh` | מתקין/מסיר את כל הנ"ל |

## התקנה

דרישות: לינוקס, `python3`, `ssh` עם מארח מוגדר ב-`~/.ssh/config`, ו-`zenity`/`notify-send`
(אופציונלי, לחלון האישור ולהודעות).

```bash
git clone https://github.com/aagprojectsteam-max/aag-hameshiv-reset.git
cd aag-hameshiv-reset
./install.sh
```

המארח שדרכו יוצאים לרשת מוגדר בראש `scripts/hameshiv_proxy.py`:

```python
SSH_TARGET = 'aag-server-smart'
```

החלף אותו בכל מארח SSH שיש לך (צריך שרק `ssh -N -D` יעבוד דרכו).

## שימוש

**פשוט מפעילים "איפוס המשיב (מהיר)" מתפריט APPS.** זה הכל.

הסקריפט:

1. מפעיל את הפרוקסי (אם עוד לא רץ),
2. מגבה את ה-localStorage ל-`~/TEMPORARY/hameshiv-reset-<stamp>/`,
3. כותב `guestId` חדש ו-`guestAsks.used = 0`,
4. שולח `POST /api/stream-token` דרך הפרוקסי — כלומר **בודק שהשרת באמת מאפשר לשאול**,
5. מפעיל מחדש את אוצריא.

קודי יציאה: `0` המכסה חזרה · `1` האיפוס נכשל · `2` אוצריא פתוחה (עם `--no-restart`) ·
`3` המונה אופס אבל השרת עדיין חוסם.

מרגע ההתקנה, **אוצריא עצמה עולה עם הפרוקסי**, כך שגם בלי לחיצה על האיפוס השאלות עוברות
דרך ה-IP השני. השאלה הראשונה אחרי עלייה קרה עשויה לקחת ~2 שניות נוספות בזמן שהמנהרה נפתחת.

### דגלים

```bash
hameshiv-reset-fast.sh --keep-id     # אפס רק את המונה, השאר את המזהה
hameshiv-reset-fast.sh --no-restart  # אל תסגור/תפתח את אוצריא (רק כשהוא סגור)
hameshiv-reset-fast.sh --no-proxy    # איפוס מקומי בלבד
hameshiv-reset-fast.sh --quiet       # בלי חלון אישור (לסקריפטים)
```

### כיבוי הפרוקסי

```bash
AAG_HAMESHIV_PROXY=0 otzaria          # הפעלה בודדת בלי פרוקסי
python3 ~/scripts/hameshiv_proxy.py stop
```

### בדיקות ידניות

```bash
python3 ~/scripts/hameshiv_ls.py show
python3 ~/scripts/hameshiv_ls.py check                 # ישיר  → {"ok": false, ...}
python3 ~/scripts/hameshiv_ls.py check --proxy http://127.0.0.1:11090   # דרך המנהרה → {"ok": true}
python3 ~/scripts/hameshiv_proxy.py status
AAG_HAMESHIV_PROXY_LOG=/tmp/hm.log python3 ~/scripts/hameshiv_proxy.py serve   # לוג tunnel/direct
```

## הסרה

```bash
./install.sh --uninstall
```

מסיר את קיצור ה-APPS ואת הקטע מהמשגר (גיבוי: `~/.local/bin/otzaria.bak-hameshiv`).
הסקריפטים ב-`~/scripts` נשארים.

## הערות

* הגיבוי של כל איפוס נשמר ב-`~/TEMPORARY/hameshiv-reset-<stamp>/` (`localstorage.sqlite3`
  + `values.json`) — אפשר לשחזר משם.
* ה-`guestId` מתגלגל בכל איפוס; השיחות השמורות באתר לא נמחקות.
* אם ה-IP של השרת עצמו יסומן כמי שניצל את המכסה, צריך מארח יציאה אחר — הכלי לא מנסה
  לעקוף את השרת, רק לצאת ממנו מכתובת אחרת.
