import requests
import smtplib
from email.message import EmailMessage
import schedule
import time
from datetime import datetime, timezone, timedelta
from config import config
from workalendar.asia import Taiwan

# Taiwan is UTC+8
TW_TIMEZONE = timezone(timedelta(hours=8))
cal = Taiwan()

def is_market_open():
    """Checks if the Taiwan stock market is currently open (Working days 09:00 - 13:30)."""
    now = datetime.now(TW_TIMEZONE)
    
    # Check if today is a working day according to Taiwan's calendar (handles weekends and holidays)
    if not cal.is_working_day(now.date()):
        return False
    
    current_time = now.time()
    market_start = datetime.strptime("09:00", "%H:%M").time()
    market_end = datetime.strptime("13:30", "%H:%M").time()
    
    return market_start <= current_time <= market_end

def get_stock_price(ticker_code):
    """Fetches the current stock price using TWSE API."""
    try:
        url = f"https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_{ticker_code}.tw"
        res = requests.get(url, timeout=10)
        data = res.json()
        if data.get('msgArray'):
            stock_info = data['msgArray'][0]
            # 'z' is the latest traded price, 'y' is yesterday's closing price
            current_price = stock_info.get('z')
            if current_price == '-':
                current_price = stock_info.get('y')
            return float(current_price)
        return None
    except Exception as e:
        print(f"[{datetime.now(TW_TIMEZONE)}] Error fetching {ticker_code}: {e}")
        return None

def send_email_notification(subject, body):
    """Sends an email notification using Gmail SMTP."""
    msg = EmailMessage()
    msg.set_content(body)
    msg['Subject'] = subject
    msg['From'] = config.SENDER_EMAIL
    msg['To'] = config.RECEIVER_EMAIL

    try:
        # Connect to Gmail's SMTP server
        server = smtplib.SMTP_SSL('smtp.gmail.com', 465)
        server.login(config.SENDER_EMAIL, config.SENDER_PASSWORD)
        server.send_message(msg)
        server.quit()
        print(f"[{datetime.now(TW_TIMEZONE)}] Email notification sent successfully.")
    except Exception as e:
        print(f"[{datetime.now(TW_TIMEZONE)}] Failed to send email: {e}")

def check_prices():
    """Checks the prices of 2492, and sends notifications if targets are met."""
    if not config.SKIP_MARKET_CHECK and not is_market_open():
        print(f"[{datetime.now(TW_TIMEZONE)}] Market is closed. Skipping price check.")
        return
    elif config.SKIP_MARKET_CHECK:
        print(f"[{datetime.now(TW_TIMEZONE)}] Market check bypassed by configuration.")

    print(f"[{datetime.now(TW_TIMEZONE)}] Checking stock prices...")
    
    # Check 2492 (華新科) - NOTE: target is GREATER THAN
    price_2492 = get_stock_price("2492")
    if price_2492 is not None:
        print(f"  2492 (華新科) Current Price: {price_2492:.2f} | Target: > {config.TARGET_PRICE_2492:.2f}")
        if price_2492 > config.TARGET_PRICE_2492:
            subject = f"Stock Alert: 2492 (華新科) Target Reached ({price_2492:.2f})"
            body = f"The price of 2492 (華新科) has reached {price_2492:.2f}, which is above your target of {config.TARGET_PRICE_2492:.2f}."
            send_email_notification(subject, body)

def main():
    try:
        config.validate()
    except ValueError as e:
        print(f"Configuration error: {e}")
        return

    # Run once immediately
    check_prices()

    # Schedule the job
    print(f"Starting continuous monitoring every {config.CHECK_INTERVAL_MINUTES} minutes. Press Ctrl+C to exit.")
    schedule.every(config.CHECK_INTERVAL_MINUTES).minutes.do(check_prices)

    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nMonitoring stopped.")

if __name__ == "__main__":
    main()
