import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import imaplib
import email
import re
import threading
import os
import time
from flask import Flask

# ==========================================
# YAHAN APNI DETAILS DAALEIN (IMPORTANT)
# ==========================================
BOT_TOKEN = '8984233377:AAEWF996LcfMoyegoF9jArYXfBgBdZPHKjE'
GMAIL_USER = 'paravkashyap296@gmail.com' 
GMAIL_APP_PASSWORD = 'jbeecactejyjzrad' 
ADMIN_CHAT_ID = '7899590100' 

# ==========================================
# BOT START
# ==========================================
bot = telebot.TeleBot(BOT_TOKEN)
user_data = {}
QR_FILE_ID = None 
used_emails = [] # Ek email ek hi baar verify ho sake

# 1. START COMMAND AUR PAY BUTTON
@bot.message_handler(commands=['start'])
def send_welcome(message):
    markup = InlineKeyboardMarkup()
    pay_btn = InlineKeyboardButton("💳 Pay Now / Payment Karein", callback_data="show_qr")
    markup.add(pay_btn)
    bot.send_message(message.chat.id, "Welcome! Niche diye gaye button par click karke payment karein:", reply_markup=markup)

# ==========================================
# ADMIN COMMAND: QR CODE SET KARNE KE LIYE
# ==========================================
@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if str(message.chat.id) != str(ADMIN_CHAT_ID):
        bot.reply_to(message, "❌ Aap admin nahi hain!")
        return
    
    msg = bot.reply_to(message, "📸 Kripya apna naya QR Code photo ke roop mein bhejein:")
    bot.register_next_step_handler(msg, save_qr_code)

def save_qr_code(message):
    global QR_FILE_ID
    if message.photo:
        QR_FILE_ID = message.photo[-1].file_id
        bot.reply_to(message, "✅ QR Code successfully set ho gaya hai! Ab users ko yahi photo dikhegi.")
    else:
        bot.reply_to(message, "❌ Aapne photo nahi bheji. Kripya /admin karke dobara try karein.")

# ==========================================
# 2. QR CODE SHOW KARNA
# ==========================================
@bot.callback_query_handler(func=lambda call: call.data == "show_qr")
def show_qr(call):
    chat_id = call.message.chat.id
    
    if not QR_FILE_ID:
        bot.send_message(chat_id, "⚠️ Admin ne abhi tak QR Code set nahi kiya hai. Kripya thodi der baad try karein.")
        return

    try:
        bot.send_photo(chat_id, QR_FILE_ID, caption="📸 Upar diye gaye QR Code ko scan karein aur payment karein.\n\nPayment karne ke baad niche 'Verify Payment' par click karein.")
        
        markup = InlineKeyboardMarkup()
        verify_btn = InlineKeyboardButton("✅ Verify Payment", callback_data="start_verify")
        markup.add(verify_btn)
        
        bot.send_message(chat_id, "Payment ho gayi hai? Toh verify karein:", reply_markup=markup)
    except Exception as e:
        bot.send_message(chat_id, f"Photo bhejne me error aaya: {e}")

# ==========================================
# 3. VERIFY PROCESS START (Amount Puchna)
# ==========================================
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

# ==========================================
# 4. EMAIL SE VERIFY KARNA (AUTO-RETRY SYSTEM)
# ==========================================
def process_verification(message):
    chat_id = message.chat.id
    sender_name = message.text.strip()
    
    if chat_id not in user_data:
        bot.send_message(chat_id, "❌ Kuch error aaya hai, kripya /start se dobara try karein.")
        return

    amount = user_data[chat_id]['amount']
    
    status_msg = bot.send_message(chat_id, "⏳ Aapki payment verify ki ja rahi hai... Kripya wait karein.")
    
    # Auto Retry Logic: 3 baar check karega, har baar 15 second ka gap
    is_verified = False
    for attempt in range(3):
        is_verified = check_binance_email(amount, sender_name)
        if is_verified:
            break
        else:
            if attempt < 2: # Agar pehli ya doosri baar nahi mila
                bot.edit_message_text(f"⏳ Payment abhi nahi mili. Bot check kar raha hai... (Try {attempt+1}/3)", chat_id, status_msg.message_id)
                time.sleep(15) # 15 second wait karega
    
    if is_verified:
        bot.edit_message_text(f"✅ Payment Verified!\nAmount: {amount} USDT\nFrom: {sender_name}\n\nAapka order confirm ho gaya hai!", chat_id, status_msg.message_id)
        bot.send_message(ADMIN_CHAT_ID, f"🔔 New Payment Received!\nUser ID: {chat_id}\nAmount: {amount} USDT\nFrom: {sender_name}")
    else:
        bot.edit_message_text("❌ Payment verify nahi ho payi! Kripya check karein ki aapne amount aur sender name sahi daala hai. Agar aapne abhi payment kiya hai toh 1 minute baad wapas try karein.", chat_id, status_msg.message_id)
    
    if chat_id in user_data:
        del user_data[chat_id]

# ==========================================
# 5. GMAIL PADHNE KA FUNCTION (LIMIT 100)
# ==========================================
def check_binance_email(expected_amount, expected_sender):
    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com")
        mail.login(GMAIL_USER, GMAIL_APP_PASSWORD)
        mail.select("inbox")
        
        # Sirf Binance wale emails search karein
        status, messages = mail.search(None, '(FROM "binance")')
        
        if status != "OK":
            return False
            
        mail_ids = messages[0].split()
        if not mail_ids:
            return False

        # Hum pichle 100 emails check karenge, taaki Gmail block na kare
        recent_emails = mail_ids[-100:] 
        
        for i in reversed(recent_emails): # Latest pehle
            status, data = mail.fetch(i, "(RFC822)")
            for response_part in data:
                if isinstance(response_part, tuple):
                    msg = email.message_from_bytes(response_part[1])
                    
                    email_id = msg.get("Message-ID")
                    if email_id in used_emails:
                        continue 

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
                            used_emails.append(email_id)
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
    t = threading.Thread(target=run_bot)
    t.start()
    
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
