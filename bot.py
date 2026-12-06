import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import imaplib
import email
import re
import threading
import os
from flask import Flask

# ==========================================
# YAHAN APNI DETAILS DAALEIN (IMPORTANT)
# ==========================================
BOT_TOKEN = '8984233377:AAEWF996LcfMoyegoF9jArYXfBgBdZPHKjE'
GMAIL_USER = 'paravkashyap296@gmail.com' 
GMAIL_APP_PASSWORD = 'jbeecactejyjzrad' # Bina space ke
ADMIN_CHAT_ID = '7899590100' 

# Admin ka QR Code
QR_CODE_IMAGE = "https://i.ibb.co/6PZqX9M/binance-qr.png" 

# ==========================================
# BOT START
# ==========================================
bot = telebot.TeleBot(BOT_TOKEN)
user_data = {}

# 1. START COMMAND AUR PAY BUTTON
@bot.message_handler(commands=['start'])
def send_welcome(message):
    markup = InlineKeyboardMarkup()
    pay_btn = InlineKeyboardButton("💳 Pay Now / Payment Karein", callback_data="show_qr")
    markup.add(pay_btn)
    bot.send_message(message.chat.id, "Welcome! Niche diye gaye button par click karke payment karein:", reply_markup=markup)

# 2. QR CODE SHOW KARNA AUR VERIFY BUTTON
@bot.callback_query_handler(func=lambda call: call.data == "show_qr")
def show_qr(call):
    chat_id = call.message.chat.id
    try:
        bot.send_photo(chat_id, QR_CODE_IMAGE, caption="📸 Upar diye gaye QR Code ko scan karein aur payment karein.\n\nPayment karne ke baad niche 'Verify Payment' par click karein.")
        
        markup = InlineKeyboardMarkup()
        verify_btn = InlineKeyboardButton("✅ Verify Payment", callback_data="start_verify")
        markup.add(verify_btn)
        
        bot.send_message(chat_id, "Payment ho gayi hai? Toh verify karein:", reply_markup=markup)
    except Exception as e:
        bot.send_message(chat_id, f"Photo bhejne me error aaya: {e}")

# 3. VERIFY PROCESS START (Amount Puchna)
@bot.callback_query_handler(func=lambda call: call.data == "start_verify")
def ask_amount(call):
    chat_id = call.message.chat.id
    msg = bot.send_message(chat_id, "🔢 Aapne kitna payment kiya hai? Sirf amount likhein (jaise: 3):")
    bot.register_next_step_handler(msg, ask_sender)

def ask_sender(message):
    chat_id = message.chat.id
    try:
        amount = float(message.text)
    except ValueError:
        bot.send_message(chat_id, "❌ Galat format! Sirf number likhein (jaise 3). Phir se /start karein.")
        return
    
    user_data[chat_id] = {'amount': amount}
    msg = bot.send_message(chat_id, "👤 Aapka 'From' name kya tha jisse aapne payment kiya? (jaise: User-71171):")
    bot.register_next_step_handler(msg, process_verification)

# 4. EMAIL SE VERIFY KARNA
def process_verification(message):
    chat_id = message.chat.id
    sender_name = message.text.strip()
    
    if chat_id not in user_data:
        bot.send_message(chat_id, "❌ Kuch error aaya hai, kripya /start se dobara try karein.")
        return

    amount = user_data[chat_id]['amount']
    
    bot.send_message(chat_id, "⏳ Aapki payment verify ki ja rahi hai... Kripya 10-15 second wait karein.")
    
    is_verified = check_binance_email(amount, sender_name)
    
    if is_verified:
        bot.send_message(chat_id, f"✅ Payment Verified!\nAmount: {amount} USDT\nFrom: {sender_name}\n\nAapka order confirm ho gaya hai!")
        bot.send_message(ADMIN_CHAT_ID, f"🔔 New Payment Received!\nUser ID: {chat_id}\nAmount: {amount} USDT\nFrom: {sender_name}")
    else:
        bot.send_message(chat_id, "❌ Payment verify nahi ho payi! Kripya check karein ki aapne amount aur sender name sahi daala hai. Ya thodi der baad try karein.")
    
    if chat_id in user_data:
        del user_data[chat_id]

# 5. GMAIL PADHNE KA FUNCTION
def check_binance_email(expected_amount, expected_sender):
    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com")
        mail.login(GMAIL_USER, GMAIL_APP_PASSWORD)
        mail.select("inbox")
        
        status, messages = mail.search(None, '(FROM "binance")')
        
        if status != "OK":
            return False
            
        mail_ids = messages[0].split()
        if not mail_ids:
            return False

        for i in mail_ids[-10:]:
            status, data = mail.fetch(i, "(RFC822)")
            for response_part in data:
                if isinstance(response_part, tuple):
                    msg = email.message_from_bytes(response_part[1])
                    body = ""
                    if msg.is_multipart():
                        for part in msg.walk():
                            if part.get_content_type() == "text/plain":
                                body = part.get_payload(decode=True).decode(errors='ignore')
                                break
                    else:
                        body = msg.get_payload(decode=True).decode(errors='ignore')
                    
                    amount_match = re.search(r'Amount:\s*([\d\.]+)\s*USDT', body)
                    sender_match = re.search(r'From:\s*(User-\d+)', body)
                    
                    if amount_match and sender_match:
                        email_amount = float(amount_match.group(1))
                        email_sender = sender_match.group(1)
                        
                        if email_amount == expected_amount and email_sender == expected_sender:
                            mail.logout()
                            return True
        
        mail.logout()
        return False
    except Exception as e:
        print(f"Email error: {e}")
        return False

# ==========================================
# RENDER DEPLOYMENT FIX (FLASK + THREADING)
# ==========================================
app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is running successfully!"

def run_bot():
    print("Telegram Bot start ho raha hai...")
    bot.infinity_polling()

if __name__ == "__main__":
    # 1. Bot ko alag thread mein start karein
    t = threading.Thread(target=run_bot)
    t.start()
    
    # 2. Render ke liye dummy web server start karein
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)