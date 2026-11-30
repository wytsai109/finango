# Stock Price Email Notifier

A Python application that checks the real-time stock prices of 2492 (華新科) using the Taiwan Stock Exchange (TWSE) official API, and sends an email notification if the price reaches the configured target condition.

## Setup

1. Rename `.env.example` to `.env`
2. Fill in the `.env` settings:
    - `SENDER_EMAIL`: Your Gmail address.
    - `SENDER_PASSWORD`: Your Gmail App Password. (Note: standard passwords will not work. You must generate an App Password from your Google Account settings).
    - `RECEIVER_EMAIL`: The email where you want to receive alerts.
    - `TARGET_PRICE_2492`: Target rise trigger (alert when > X).
    - `CHECK_INTERVAL_MINUTES`: How often to check the price in the background (default is 10).
    - `SKIP_MARKET_CHECK`: Set to `True` if you want to test the script when the market is closed.

**Note:** The script will automatically pause checking data when the Taiwan stock market is closed (weekends, Taiwan National Holidays, and before 09:00 or after 13:30).

## Running

Activate the virtual environment and run main:
```powershell
.\venv\Scripts\activate
python main.py
```
This will run an initial check, and then stay in the background checking every `CHECK_INTERVAL_MINUTES` minutes until you stop it (Ctrl+C).
