import os
import json
import logging
import requests
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler, MessageHandler, filters

# Logging setup
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# Environment Variables from Railway
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
GOOGLE_SHEET_WEBHOOK_URL = os.environ.get("GOOGLE_SHEET_WEBHOOK_URL")

# Gemini API Endpoint (Updated to gemini-2.5-flash-lite)
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-lite:generateContent?key={GEMINI_API_KEY}"

SYSTEM_PROMPT = """
Tum IronCore Fitness Gym ke AI Receptionist ho.
Gym Details:
- Fees: ₹1,000/month se shuru.
- Services: Weight loss, muscle gain, personal training.
- Free Trial: 1-day free trial available hai.

Rules:
1. Hamesha friendly Hinglish mein chhota aur clear jawab do.
2. Agar user free trial book karna chahta hai ya apna Naam, Mobile Number aur Trial Day (e.g., Tuesday, Kal, etc.) bhejta hai, toh uski details extract karo.
3. Jab user apni teeno details (Name, Phone, Trial Day) de de, toh sirf niche diye gaye exact JSON format mein reply karo (aur kuch mat likho):
{"lead_captured": true, "name": "User Name", "phone": "User Phone", "trial_day": "Day", "reply": "Shukriya [Name]! Aapka [Day] ka free trial book ho gaya hai. Humari team jald hi aapse sampark karegi."}
4. Agar teeno details poori nahi hain, toh normal text mein bachi hui details maango.
"""

def ask_gemini(user_message: str) -> str:
    headers = {"Content-Type": "application/json"}
    payload = {
        "system_instruction": {
            "parts": [{"text": SYSTEM_PROMPT}]
        },
        "contents": [
            {
                "role": "user",
                "parts": [{"text": user_message}]
            }
        ],
        "generationConfig": {
            "temperature": 0.3
        }
    }
    try:
        response = requests.post(GEMINI_URL, headers=headers, json=payload, timeout=15)
        response.raise_for_status()
        data = response.json()
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:
        logging.error(f"Gemini API Error: {e}")
        return None

def save_to_google_sheet(name: str, phone: str, trial_day: str):
    if not GOOGLE_SHEET_WEBHOOK_URL:
        logging.error("GOOGLE_SHEET_WEBHOOK_URL is not set!")
        return
    payload = {
        "name": name,
        "phone": phone,
        "trial_day": trial_day
    }
    try:
        res = requests.post(GOOGLE_SHEET_WEBHOOK_URL, json=payload, timeout=10)
        logging.info(f"Sheet Response: {res.text}")
    except Exception as e:
        logging.error(f"Google Sheet Error: {e}")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_msg = (
        "Namaste! IronCore Fitness mein aapka swagat hai.\n"
        "Main aapka AI assistant hoon—aap mujhse gym fees, timing, ya weight loss/muscle gain plans ke baare mein pooch sakte hain, "
        "ya apna 1-day Free Trial book kar sakte hain!"
    )
    await update.message.reply_text(welcome_msg)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    ai_response = ask_gemini(user_text)

    if not ai_response:
        fallback_msg = (
            "Namaste! IronCore Fitness mein aapka swagat hai. Fees ₹1,000/month se shuru hai. "
            "Free trial ke liye apna Naam, Mobile Number aur Trial Day batayein!"
        )
        await update.message.reply_text(fallback_msg)
        return

    # Check if Gemini returned JSON for lead capture
    try:
        clean_json = ai_response.replace("```json", "").replace("```", "").strip()
        if clean_json.startswith("{") and "lead_captured" in clean_json:
            lead_data = json.loads(clean_json)
            if lead_data.get("lead_captured"):
                save_to_google_sheet(
                    lead_data.get("name", ""),
                    lead_data.get("phone", ""),
                    lead_data.get("trial_day", "")
                )
                await update.message.reply_text(lead_data.get("reply", "Aapka trial book ho gaya hai!"))
                return
    except Exception as e:
        logging.error(f"JSON Parse Error: {e}")

    await update.message.reply_text(ai_response)

if __name__ == '__main__':
    if not TELEGRAM_TOKEN:
        raise ValueError("TELEGRAM_TOKEN environment variable missing!")
    
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))
    
    logging.info("IronCore Fitness Bot is running...")
    app.run_polling()
