#!/usr/bin/env bash
# מתקין את "איפוס המשיב" על המחשב הזה.
#
#   ./install.sh            # התקנה
#   ./install.sh --uninstall
#
# מה הוא עושה:
#   1. מעתיק את שלושת הסקריפטים ל-~/scripts (המקום שאוצריא והתפריט מצפים לו).
#   2. יוצר קיצור ב-APPS: ~/.local/share/applications/hameshiv-reset-fast.desktop
#   3. מוסיף ל-~/.local/bin/otzaria שורה שמפעילה את הפרוקסי לפני עליית אוצריא
#      (השורה מסומנת, כך שאפשר להסיר אותה בחזרה).
set -Eeuo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HOME/scripts"
APPS="$HOME/.local/share/applications"
LAUNCHER="$HOME/.local/bin/otzaria"
ICON="$HOME/.local/share/icons/otzaria.png"
MARK_BEGIN="# >>> aag-hameshiv-reset >>>"
MARK_END="# <<< aag-hameshiv-reset <<<"

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -f "$APPS/hameshiv-reset-fast.desktop"
    if [[ -f "$LAUNCHER" ]] && grep -qF "$MARK_BEGIN" "$LAUNCHER"; then
        sed -i "/^$(sed 's/[][\.*^$/]/\\&/g' <<<"$MARK_BEGIN")\$/,/^$(sed 's/[][\.*^$/]/\\&/g' <<<"$MARK_END")\$/d" "$LAUNCHER"
        echo "הוסר מ-$LAUNCHER"
    fi
    echo "הוסר $APPS/hameshiv-reset-fast.desktop"
    echo "הסקריפטים ב-$DEST נשארו (מחק ידנית אם צריך)."
    exit 0
fi

mkdir -p "$DEST" "$APPS"
install -m 755 "$HERE/scripts/hameshiv_proxy.py" "$DEST/hameshiv_proxy.py"
install -m 755 "$HERE/scripts/hameshiv_ls.py" "$DEST/hameshiv_ls.py"
install -m 755 "$HERE/scripts/hameshiv-reset-fast.sh" "$DEST/hameshiv-reset-fast.sh"

sed -e "s|@SCRIPTS@|$DEST|g" -e "s|@ICON@|$ICON|g" \
    "$HERE/desktop/hameshiv-reset-fast.desktop.in" > "$APPS/hameshiv-reset-fast.desktop"
chmod 644 "$APPS/hameshiv-reset-fast.desktop"

if [[ -f "$LAUNCHER" ]]; then
    if grep -qF "$MARK_BEGIN" "$LAUNCHER"; then
        echo "המשגר כבר מעודכן."
    else
        cp -a "$LAUNCHER" "$LAUNCHER.bak-hameshiv"
        # Insert right before the final exec, so the proxy env reaches Otzaria.
        python3 - "$LAUNCHER" "$HERE/launcher/otzaria-proxy-env.sh" "$MARK_BEGIN" "$MARK_END" <<'PY'
import sys
launcher, snippet, begin, end = sys.argv[1:5]
lines = open(launcher, encoding='utf-8').read().splitlines(True)
body = open(snippet, encoding='utf-8').read().rstrip('\n').splitlines(True)
idx = next((i for i, ln in enumerate(lines) if ln.startswith('exec ')), len(lines))
lines[idx:idx] = [begin + '\n'] + body + [end + '\n']
open(launcher, 'w', encoding='utf-8').writelines(lines)
PY
        echo "עודכן $LAUNCHER (גיבוי: $LAUNCHER.bak-hameshiv)"
    fi
else
    echo "לא נמצא $LAUNCHER — דלג על חיבור הפרוקסי למשגר."
fi

echo
echo "מוכן. 'איפוס המשיב (מהיר)' מופיע עכשיו ב-APPS."
echo "בדיקה:  $DEST/hameshiv-reset-fast.sh --quiet"
