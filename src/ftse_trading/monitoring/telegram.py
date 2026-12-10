"""The daily Telegram message. The token and chat id come from the environment only."""

import os

import pandas as pd
import requests

DISCLAIMER = "Research only. Not investment advice. Paper portfolio, nothing is traded."
LIMIT = 4000  # Telegram allows 4096 characters


def build_message(sheet: pd.DataFrame, health: dict, day: str) -> str:
    """Plain text: new trades, current holdings and a health line."""
    lines = [f"FTSE signals for {day}"]
    for name in ["BUY", "SELL", "HOLD"]:
        part = sheet[sheet["action"] == name]
        if part.empty:
            continue
        items = ", ".join(
            f"{r.ticker} ({r.probability:.0%})" + (f" ({r.reason})" if name == "SELL" else "")
            for r in part.itertuples()
        )
        lines.append(f"{name}: {items}")
    if sheet["action"].isin(["BUY", "SELL", "HOLD"]).sum() == 0 and health.get(
        "rate_regime_rising", False
    ):
        lines.append("Bank Rate is rising, so the strategy holds no positions and has no orders.")
    elif sheet["action"].isin(["BUY", "SELL", "HOLD"]).sum() == 0:
        lines.append("No positions and no orders today.")
    status = "fresh" if health.get("fresh", False) else "STALE data"
    drift = "drift warning" if health.get("drift_warning", False) else "no drift warning"
    lines.append(f"Data: {status}, {drift}.")
    lines.append(DISCLAIMER)
    return "\n".join(lines)[:LIMIT]


def send(text: str) -> bool:
    """Send the message if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set. Otherwise print it."""
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("Telegram not configured. Message:\n" + text)
        return False
    reply = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data={"chat_id": chat, "text": text},
        timeout=30,
    )
    if not reply.ok:  # do not raise the HTTP error: its text holds the URL with the token
        raise RuntimeError(f"Telegram refused the message (HTTP {reply.status_code})")
    return True
