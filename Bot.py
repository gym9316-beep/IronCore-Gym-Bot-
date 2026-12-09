import os
import re
import logging
import requests
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters

logging.basicConfig(level=logging.INFO)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
SHEET_URL = os.environ.get("SHEET_URL", "")

SYSTEM_PROMPT = """
Tum 'IronCore Fitness' gym ke smart aur friendly AI receptionist ho.
Gym Details:
- Timing: Subah 5:00 AM se Raat 10:00 PM tak (Monday to Saturday, Sunday closed).
- Fees: Basic ₹1,000/month, Transformation Plan (Cardio + Strength + Diet) ₹2,500/month.
- Free Trial: 1 din ka Free Trial available hai.
- Location: Main Market Road.

Tumhara kaam:
1. User ke sawalon (fees, timing, weight loss, muscle gain) ka chhota, natural aur friendly jawab dena (Hinglish/Hindi mein).
2. Baat-cheet ke dauran user se unka **Naam**, **10-digit Mobile Number**, aur **Trial Day** (kis din aana hai) poochhna.
3. Jab user teeno cheezein (Naam, 10-digit Number, aur Trial Day) bata de, toh apna normal confirmation reply likhne ke baad bilkul aakhir mein ek nayi line par is exact format mein tag likhna:
[LEAD: Naam | Phone | Day]

Example:
Aapka Monday ka free trial confirm ho gaya hai Rahul ji! Hum aapko jaldi call karenge.
[LEAD: Rahul | 9876543210 | Monday]

Note: Jab tak teeno details na mil jayein, [LEAD: ...] tag mat likhna.
"""

user_histories = {}

def ask_gemini(user_id: int, user_text: str) -> str:
    if user_id not in user_histories:
        user_histories[user_id] = []
    
    user_histories[user_id].append({"role": "user", "parts": [{"text": user_text}]})
    user_histories[user_id] = user_histories[user_id][-8:]

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": user_histories[user_id]
    }

    try:
        res = requests.post(url, json=payload, timeout=15)
        data = res.json()
        if "candidates" in data:
            reply = data["candidates"][0]["content"]["parts"][0]["text"]
            user_histories[user_id].append({"role": "model", "parts": [{"text": reply}]})
            return reply
        else:
            logging.error(f"Gemini API Error: {data}")
            return "Namaste! IronCore Fitness mein aapka swagat hai. Fees ₹1,000/month se shuru hai. Free trial ke liye apna Naam, Mobile Number aur Trial Day batayein!"
    except Exception as e:
        logging.error(f"Request failed: {e}")
        return "Network issue aa raha hai, kripya thodi der mein dobara message karein."

def save_to_sheet(name: str, phone: str, day: str):
    if not SHEET_URL:
        logging.warning("SHEET_URL set nahi hai!")
        return
    try:
        requests.post(SHEET_URL, json={"name": name, "phone": phone, "day": day}, timeout=10)
        logging.info(f"Saved lead: {name} | {phone} | {day}")
    except Exception as e:
        logging.error(f"Sheet save error: {e}")

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    user_id = update.message.from_user.id
    user_histories[user_id] = []
    await update.message.reply_text(
        "Namaste! IronCore Fitness mein aapka swagat hai 💪\n"
        "Main aapka AI assistant hoon—aap mujhse gym fees, timing, ya weight loss/muscle gain plans ke baare mein poochh sakte hain, ya apna 1-day Free Trial book kar sakte hain!"
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    user_id = update.message.from_user.id
    user_text = update.message.text

    raw_reply = ask_gemini(user_id, user_text)

    match = re.search(r"\[LEAD:\s*(.*?)\s*\|\s*(.*?)\s*\|\s*(.*?)\s*\]", raw_reply)
    if match:
        name, phone, day = match.group(1), match.group(2), match.group(3)
        save_to_sheet(name, phone, day)
        clean_reply = re.sub(r"\[LEAD:.*?\]", "", raw_reply).strip()
        user_histories[user_id] = []
    else:
        clean_reply = raw_reply

    await update.message.reply_text(clean_reply)

if __name__ == "__main__":
    if not TELEGRAM_TOKEN or not GEMINI_API_KEY:
        logging.error("TELEGRAM_TOKEN ya GEMINI_API_KEY missing hai!")
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logging.info("Bot chal raha hai...")
    app.run_polling()
