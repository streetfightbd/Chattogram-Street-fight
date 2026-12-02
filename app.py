import os, threading, sqlite3, time, random, string
from flask import Flask, render_template, request, jsonify
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo, MenuButtonWebApp

BOT_TOKEN = "9069664425:AAEVbB6fBYYJt8BMSfEnW_zixo680louEDc"
ADMIN_ID = 7086003511
GAME_URL = "https://chattogram-street-fight.onrender.com"

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

conn = sqlite3.connect('ctgfight.db', check_same_thread=False)
c = conn.cursor()

c.execute('''CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT,
    phone TEXT UNIQUE,
    pin TEXT,
    coins INTEGER DEFAULT 0,
    wins INTEGER DEFAULT 0
)''')

c.execute('''CREATE TABLE IF NOT EXISTS coin_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id TEXT,
    method TEXT,
    coins INTEGER,
    amount INTEGER,
    trx_id TEXT UNIQUE,
    status TEXT DEFAULT 'Pending',
    created_at TEXT
)''')

c.execute('''CREATE TABLE IF NOT EXISTS rooms (
    room_code TEXT PRIMARY KEY,
    host_id TEXT,
    guest_id TEXT DEFAULT '',
    host_char TEXT DEFAULT 'Raozan_Tiger',
    guest_char TEXT DEFAULT 'Karnaphuli_Dragon',
    host_hp INTEGER DEFAULT 100,
    guest_hp INTEGER DEFAULT 100,
    host_x INTEGER DEFAULT 110,
    guest_x INTEGER DEFAULT 470,
    host_action TEXT DEFAULT 'idle',
    guest_action TEXT DEFAULT 'idle',
    status TEXT DEFAULT 'waiting',
    updated_at INTEGER
)''')
conn.commit()
def gen_pid():
    while True:
        pid = "CTG" + "".join(random.choices(string.digits, k=5))
        c.execute("SELECT player_id FROM players WHERE player_id = ?", (pid,))
        if not c.fetchone():
            return pid

@app.route('/')
def index():
    return render_template('index.html')
@app.route('/api/auth', methods=['POST'])
def api_auth():
    d = request.json
    mode = d.get("mode")
    phone = d.get("phone", "").strip()
    pin = d.get("pin", "").strip()
    name = d.get("name", "Raozan Fighter").strip()

    if len(phone) < 11 or len(pin) < 4:
        return jsonify({"ok": False, "msg": "সঠিক ১১ ডিজিটের নম্বর ও ৪ সংখ্যার PIN দিন!"})

    c.execute("SELECT player_id, pin FROM players WHERE phone = ?", (phone,))
    row = c.fetchone()

    if mode == "register":
        if row:
            return jsonify({"ok": False, "msg": "এই নম্বরে আগেই অ্যাকাউন্ট খোলা আছে! লগইন করুন।"})
        pid = gen_pid()
        c.execute("INSERT INTO players (player_id, name, phone, pin, coins, wins) VALUES (?, ?, ?, ?, 0, 0)", (pid, name, phone, pin))
        conn.commit()
        try:
            bot.send_message(ADMIN_ID, f"🥊 **নতুন ফাইটার যুক্ত হয়েছে!**\n• নাম: **{name}**\n• ফোন: `{phone}`\n• ID: `{pid}`", parse_mode="Markdown")
        except Exception:
            pass
        return jsonify({"ok": True, "player_id": pid})
    else:
        if not row or row[1] != pin:
            return jsonify({"ok": False, "msg": "ভুল মোবাইল নম্বর বা PIN!"})
        return jsonify({"ok": True, "player_id": row[0]})

@app.route('/api/profile/<pid>')
def api_profile(pid):
    c.execute("SELECT player_id, name, phone, coins, wins FROM players WHERE player_id = ?", (pid,))
    r = c.fetchone()
    if not r:
        return jsonify({"ok": False})
    return jsonify({"ok": True, "player": {"id": r[0], "name": r[1], "phone": r[2], "coins": r[3], "wins": r[4]}})
@app.route('/api/buy_coins', methods=['POST'])
def api_buy_coins():
    d = request.json
    pid = d.get("player_id")
    method = d.get("method")
    coins = int(d.get("coins", 0))
    trx_id = d.get("trx_id", "").strip().upper()
    amount = coins * 2

    if coins < 5 or len(trx_id) < 5:
        return jsonify({"ok": False, "msg": "সর্বনিম্ন ৫ কয়েন (১০ টাকা) এবং সঠিক TrxID দিন!"})

    c.execute("SELECT id FROM coin_orders WHERE trx_id = ?", (trx_id,))
    if c.fetchone():
        return jsonify({"ok": False, "msg": "এই TrxID ইতিপূর্বে ব্যবহার করা হয়েছে!"})

    now_s = time.strftime("%d %b %I:%M %p")
    c.execute("INSERT INTO coin_orders (player_id, method, coins, amount, trx_id, status, created_at) VALUES (?, ?, ?, ?, ?, 'Pending', ?)", (pid, method, coins, amount, trx_id, now_s))
    oid = c.lastrowid
    conn.commit()

    mk = InlineKeyboardMarkup()
    mk.add(
        InlineKeyboardButton(f"✅ Approve ({coins} Coins)", callback_data=f"ctg_ok_{oid}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"ctg_no_{oid}")
    )
    msg = (
        f"🥊 **Chattogram Street Fight 1v1 - Coin Order!**\n"
        f"• Player ID: `{pid}`\n"
        f"• মাধ্যম: **{method}**\n"
        f"• কয়েন: **{coins} Coins** (মোট: **{amount} টাকা**)\n"
        f"• TrxID: `{trx_id}`"
    )
    try:
        bot.send_message(ADMIN_ID, msg, parse_mode="Markdown", reply_markup=mk)
    except Exception:
        pass
    return jsonify({"ok": True, "msg": f"রিকোয়েস্ট পাঠানো হয়েছে! অ্যাডমিন ভেরিফাই করলে {coins} কয়েন যোগ হবে।"})
@app.route('/api/room', methods=['POST'])
def api_room():
    d = request.json
    action = d.get("action")
    pid = d.get("player_id")
    char_name = d.get("char", "Raozan_Tiger")
    is_online = d.get("is_online", False)

    if action == "create":
        if is_online:
            c.execute("SELECT coins FROM players WHERE player_id = ?", (pid,))
            r = c.fetchone()
            if not r or r[0] < 1:
                return jsonify({"ok": False, "msg": "অনলাইন 1v1 খেলতে ১ কয়েন (২ টাকা) লাগবে! আগে কয়েন কিনুন।"})
            c.execute("UPDATE players SET coins = coins - 1 WHERE player_id = ?", (pid,))
        code = "".join(random.choices(string.digits, k=4))
        c.execute("INSERT OR REPLACE INTO rooms (room_code, host_id, guest_id, host_char, host_hp, guest_hp, host_x, guest_x, status, updated_at) VALUES (?, ?, '', ?, 100, 100, 110, 470, 'waiting', ?)", (code, pid, char_name, int(time.time())))
        conn.commit()
        return jsonify({"ok": True, "room_code": code, "role": "host"})

    elif action == "join":
        code = d.get("room_code", "").strip()
        c.execute("SELECT host_id, status FROM rooms WHERE room_code = ?", (code,))
        r = c.fetchone()
        if not r:
            return jsonify({"ok": False, "msg": "ভুল রুম কোড!"})
        if is_online:
            c.execute("SELECT coins FROM players WHERE player_id = ?", (pid,))
            pr = c.fetchone()
            if not pr or pr[0] < 1:
                return jsonify({"ok": False, "msg": "অনলাইন 1v1 খেলতে ১ কয়েন (২ টাকা) লাগবে!"})
            c.execute("UPDATE players SET coins = coins - 1 WHERE player_id = ?", (pid,))
        c.execute("UPDATE rooms SET guest_id = ?, guest_char = ?, status = 'fighting', updated_at = ? WHERE room_code = ?", (pid, char_name, int(time.time()), code))
        conn.commit()
        return jsonify({"ok": True, "room_code": code, "role": "guest"})
    elif action == "auto_match":
        c.execute("SELECT coins FROM players WHERE player_id = ?", (pid,))
        pr = c.fetchone()
        if not pr or pr[0] < 1:
            return jsonify({"ok": False, "msg": "Online Search-এ খেলতে ১ কয়েন (২ টাকা) প্রয়োজন!"})
        c.execute("SELECT room_code FROM rooms WHERE status = 'waiting' AND host_id != ? ORDER BY updated_at DESC LIMIT 1", (pid,))
        w = c.fetchone()
        c.execute("UPDATE players SET coins = coins - 1 WHERE player_id = ?", (pid,))
        if w:
            code = w[0]
            c.execute("UPDATE rooms SET guest_id = ?, guest_char = ?, status = 'fighting', updated_at = ? WHERE room_code = ?", (pid, char_name, int(time.time()), code))
            conn.commit()
            return jsonify({"ok": True, "room_code": code, "role": "guest"})
        else:
            code = "".join(random.choices(string.digits, k=4))
            c.execute("INSERT INTO rooms (room_code, host_id, host_char, status, updated_at) VALUES (?, ?, ?, 'waiting', ?)", (code, pid, char_name, int(time.time())))
            conn.commit()
            return jsonify({"ok": True, "room_code": code, "role": "host"})
    elif action == "sync":
        code = d.get("room_code")
        role = d.get("role")
        x = int(d.get("x", 110))
        act = d.get("act", "idle")
        dmg = int(d.get("dmg", 0))
        if role == "host":
            c.execute("UPDATE rooms SET host_x = ?, host_action = ?, guest_hp = MAX(0, guest_hp - ?), updated_at = ? WHERE room_code = ?", (x, act, dmg, int(time.time()), code))
        else:
            c.execute("UPDATE rooms SET guest_x = ?, guest_action = ?, host_hp = MAX(0, host_hp - ?), updated_at = ? WHERE room_code = ?", (x, act, dmg, int(time.time()), code))
        conn.commit()
        c.execute("SELECT host_char, guest_char, host_hp, guest_hp, host_x, guest_x, host_action, guest_action, status FROM rooms WHERE room_code = ?", (code,))
        rm = c.fetchone()
        if not rm:
            return jsonify({"ok": False})
        return jsonify({
            "ok": True,
            "state": {
                "host_char": rm[0], "guest_char": rm[1],
                "host_hp": rm[2], "guest_hp": rm[3],
                "host_x": rm[4], "guest_x": rm[5],
                "host_action": rm[6], "guest_action": rm[7],
                "status": rm[8]
            }
        })

    elif action == "win":
        c.execute("UPDATE players SET wins = wins + 1 WHERE player_id = ?", (pid,))
        conn.commit()
        return jsonify({"ok": True})

    return jsonify({"ok": False})
@bot.message_handler(commands=['start', 'admin'])
def tg_start(m):
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("🥊 Play Chattogram Street Fight 1v1", web_app=WebAppInfo(url=GAME_URL)))
    mk.add(InlineKeyboardButton("🌐 Open in Browser / Download APK", url=GAME_URL))

    if m.from_user.id != ADMIN_ID:
        bot.reply_to(m, "🐯 **স্বাগতম Chattogram Street Fight 1v1 গেমে!**\nরাউজান ও চট্টগ্রাম এরিনায় ১v১ ফাইট খেলতে নিচের বাটনে চাপুন:", parse_mode="Markdown", reply_markup=mk)
        return

    msg = (
        "👑 **Chattogram Street Fight 1v1 অ্যাডমিন প্যানেল**\n\n"
        "🪙 **কয়েন ও ফাইটার কন্ট্রোল (১ কয়েন = ২ টাকা):**\n"
        "• কয়েন যোগ: `/addcoins CTG12345 10`\n"
        "• কয়েন বিয়োগ: `/cutcoins CTG12345 5`\n"
        "• ফাইটার চেক: `/player CTG12345`\n"
        "• সব ফাইটার: `/players`\n"
        "• ডাটাবেস ব্যাকআপ: `/backup`"
    )
    bot.reply_to(m, msg, parse_mode="Markdown", reply_markup=mk)
@bot.message_handler(commands=['addcoins'])
def tg_add_coins(m):
    if m.from_user.id != ADMIN_ID:
        return
    try:
        _, pid, cnt_str = m.text.strip().split()
        pid, cnt = pid.upper().strip(), int(cnt_str)
        c.execute("UPDATE players SET coins = coins + ? WHERE player_id = ?", (cnt, pid))
        if c.rowcount == 0:
            bot.reply_to(m, "❌ ভুল Player ID!")
            return
        conn.commit()
        bot.reply_to(m, f"✅ `{pid}` এর অ্যাকাউন্টে **{cnt} Coins** যোগ করা হয়েছে!", parse_mode="Markdown")
    except Exception:
        bot.reply_to(m, "❌ নিয়ম: `/addcoins CTG12345 10`", parse_mode="Markdown")

@bot.message_handler(commands=['cutcoins'])
def tg_cut_coins(m):
    if m.from_user.id != ADMIN_ID:
        return
    try:
        _, pid, cnt_str = m.text.strip().split()
        pid, cnt = pid.upper().strip(), abs(int(cnt_str))
        c.execute("UPDATE players SET coins = MAX(0, coins - ?) WHERE player_id = ?", (cnt, pid))
        if c.rowcount == 0:
            bot.reply_to(m, "❌ ভুল Player ID!")
            return
        conn.commit()
        bot.reply_to(m, f"➖ `{pid}` এর অ্যাকাউন্ট থেকে **{cnt} Coins** কেটে নেওয়া হয়েছে!", parse_mode="Markdown")
    except Exception:
        bot.reply_to(m, "❌ নিয়ম: `/cutcoins CTG12345 5`", parse_mode="Markdown")
@bot.message_handler(commands=['player'])
def tg_player_info(m):
    if m.from_user.id != ADMIN_ID:
        return
    try:
        _, pid = m.text.strip().split()
        pid = pid.upper().strip()
        c.execute("SELECT name, phone, coins, wins FROM players WHERE player_id = ?", (pid,))
        r = c.fetchone()
        if not r:
            bot.reply_to(m, "❌ এই Player ID খুঁজে পাওয়া যায়নি!")
            return
        bot.reply_to(m, f"🥊 নাম: **{r[0]}** (`{pid}`)\n📞 ফোন: `{r[1]}`\n🪙 কয়েন: **{r[2]} Coins**\n🏆 মোট জয়: **{r[3]}**", parse_mode="Markdown")
    except Exception:
        bot.reply_to(m, "❌ নিয়ম: `/player CTG12345`", parse_mode="Markdown")

@bot.message_handler(commands=['players'])
def tg_all_players(m):
    if m.from_user.id != ADMIN_ID:
        return
    c.execute("SELECT player_id, name, phone, coins, wins FROM players ORDER BY wins DESC")
    rows = c.fetchall()
    msg = f"👥 **মোট ফাইটার: {len(rows)} জন**\n\n"
    for pid, name, phone, coins, wins in rows[:40]:
        msg += f"• `{pid}` ({name} - {phone}) ➔ 🪙 **{coins}** | 🏆 **{wins}**\n"
    bot.reply_to(m, msg, parse_mode="Markdown")

@bot.message_handler(commands=['backup'])
def tg_backup(m):
    if m.from_user.id != ADMIN_ID:
        return
    with open('ctgfight.db', 'rb') as f:
        bot.send_document(ADMIN_ID, f, caption="💾 **Chattogram Street Fight 1v1 Database Backup!**", parse_mode="Markdown")
@bot.callback_query_handler(func=lambda call: True)
def cb_handler(call):
    if call.from_user.id != ADMIN_ID:
        return
    bot.answer_callback_query(call.id)
    parts = call.data.split("_")

    if call.data.startswith("ctg_ok_"):
        oid = int(parts[-1])
        c.execute("SELECT player_id, coins, status FROM coin_orders WHERE id = ?", (oid,))
        row = c.fetchone()
        if not row or row[-1] != "Pending":
            bot.edit_message_text("⚠️ এই অর্ডারটি আগেই প্রসেস করা হয়েছে।", ADMIN_ID, call.message.message_id)
            return
        pid, coins, _ = row
        c.execute("UPDATE coin_orders SET status = 'Approved' WHERE id = ?", (oid,))
        c.execute("UPDATE players SET coins = coins + ? WHERE player_id = ?", (coins, pid))
        conn.commit()
        bot.edit_message_text(f"✅ **Approved!** `{pid}` এর অ্যাকাউন্টে **{coins} Coins** যোগ করা হয়েছে।", ADMIN_ID, call.message.message_id, parse_mode="Markdown")

    elif call.data.startswith("ctg_no_"):
        oid = int(parts[-1])
        c.execute("UPDATE coin_orders SET status = 'Rejected' WHERE id = ? AND status = 'Pending'", (oid,))
        conn.commit()
        bot.edit_message_text("❌ কয়েন অর্ডার বাতিল করা হয়েছে।", ADMIN_ID, call.message.message_id)
def run_bot():
    while True:
        try:
            bot.remove_webhook()
            time.sleep(2)
            bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    type="web_app",
                    text="Play Fight 1v1",
                    web_app=WebAppInfo(url=GAME_URL)
                )
            )
            bot.infinity_polling(timeout=20, long_polling_timeout=10, skip_pending=True)
        except Exception as e:
            print("Bot restart:", e)
            time.sleep(5)

if __name__ == "__main__":
    threading.Thread(target=run_bot, daemon=True).start()
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
