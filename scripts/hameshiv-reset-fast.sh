#!/usr/bin/env bash
# איפוס מהיר של המשיב: מקצה מחדש את מכסת השאלות היומית.
#
# בשונה מ-reset-hameshiv.sh (שמעביר את כל פרופיל האוצריא וגורם לאיבוד
# כל ההגדרות), כאן נוגעים בשני מפתחות בלבד ב-localStorage של hameshiv.com:
#   guestId   - מזהה אורח חדש
#   guestAsks - {"date":...,"used":0}
# כל שאר ההגדרות והשיחות השמורות נשמרות.
#
# מאז שהאתר עבר לספור את 10 השאלות החינמיות לפי כתובת IP (ולא לפי guestId),
# איפוס ה-localStorage לבדו לא מחזיר מכסה כשהרשת ניצלה אותה. לכן הסקריפט:
#   1. מפעיל פרוקסי מקומי שמעביר רק את hameshiv.com דרך השרת (IP אחר),
#   2. מאפס את ה-localStorage,
#   3. בודק מול השרת אם באמת נשארו שאלות, ומדווח את האמת.
#
# דגלים:
#   --keep-id     השאר את המזהה, אפס רק את המונה
#   --no-restart  אל תסגור/תפתח את אוצריא (רק כשהוא סגור!)
#   --no-proxy    בלי פרוקסי (איפוס מקומי בלבד)
#   --quiet       בלי חלון אישור
set -u

# The three scripts live together; the desktop entry may point anywhere.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OTZARIA_LAUNCHER="$HOME/.local/bin/otzaria"
ICON="$HOME/.local/share/icons/otzaria.png"

KEEP_ID=0
NO_RESTART=0
QUIET=0
USE_PROXY=1
for arg in "$@"; do
  case "$arg" in
    --keep-id)    KEEP_ID=1 ;;
    --no-restart) NO_RESTART=1 ;;
    --no-proxy)   USE_PROXY=0 ;;
    --quiet)      QUIET=1 ;;
  esac
done

PROXY_URL="http://127.0.0.1:11090"

if [ "$QUIET" = 0 ]; then
  if [ "$NO_RESTART" = 1 ]; then
    TXT="לאפס את מכסת השאלות של המשיב?\n\nאוצריא סגורה — האיפוס מיידי, בלי הפעלה מחדש."
  else
    TXT="לאפס את מכסת השאלות של המשיב?\n\nאוצריא תיסגר ותיפתח מחדש (כ-4 שניות).\nההגדרות והשיחות השמורות יישארו כפי שהן."
  fi
  zenity --question --title="איפוס המשיב" --width=420 --text="$TXT" \
    --ok-label="אפס" --cancel-label="ביטול" || exit 0
fi

PAT='^/opt/otzaria/(otzaria|otzaria\.bin)($| )'
RUNNING=0
pgrep -f "$PAT" >/dev/null && RUNNING=1

if [ "$RUNNING" = 1 ]; then
  if [ "$NO_RESTART" = 1 ]; then
    notify-send -i "$ICON" "המשיב" \
      "אוצריא פתוחה — סגור אותה קודם, או הרץ בלי --no-restart."
    exit 2
  fi
  pkill -TERM -f "$PAT"
  for _ in $(seq 1 20); do pgrep -f "$PAT" >/dev/null || break; sleep 0.25; done
  pkill -KILL -f "$PAT" 2>/dev/null
  sleep 0.5
fi

if [ "$USE_PROXY" = 1 ]; then
  python3 "$HERE/hameshiv_proxy.py" ensure >/dev/null 2>&1
fi

ARGS="reset"
[ "$KEEP_ID" = 1 ] && ARGS="reset --keep-id"
OUT=$(python3 "$HERE/hameshiv_ls.py" $ARGS 2>&1)
RC=$?
echo "$OUT"

if [ "$RC" != 0 ]; then
  notify-send -i "$ICON" "המשיב — האיפוס נכשל" "$OUT"
  exit 1
fi

# בדיקת אמת מול השרת: האם באמת אפשר לשאול עכשיו?
CHECK_ARGS="check"
[ "$USE_PROXY" = 1 ] && CHECK_ARGS="check --proxy $PROXY_URL"
CHECK=$(python3 "$HERE/hameshiv_ls.py" $CHECK_ARGS 2>&1)
echo "$CHECK"
if printf '%s' "$CHECK" | grep -q '"ok": true'; then
  QUOTA_OK=1
else
  QUOTA_OK=0
fi

if [ "$RUNNING" = 1 ]; then
  nohup "$OTZARIA_LAUNCHER" >/dev/null 2>&1 &
fi

if [ "$QUOTA_OK" = 1 ]; then
  if [ "$RUNNING" = 1 ]; then
    MSG="המכסה היומית חזרה ל-0. אוצריא נפתחת מחדש."
  else
    MSG="המכסה היומית חזרה ל-0."
  fi
  notify-send -i "$ICON" "המשיב אופס" "$MSG"
  exit 0
fi

# האיפוס המקומי עבר, אבל השרת עדיין חוסם את כתובת הרשת הזו.
if [ "$USE_PROXY" = 1 ]; then
  MSG="המונה אופס, אבל השרת עדיין חוסם את הרשת הזו.\nנסה שוב בעוד רגע, או התחבר עם Google."
else
  MSG="המונה אופס מקומית, אבל השרת סופר לפי IP של הרשת.\nהרץ שוב בלי --no-proxy כדי לעבור דרך IP אחר."
fi
notify-send -i "$ICON" "המשיב — המכסה לא חזרה" "$MSG"
exit 3