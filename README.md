# Options Wheel Strategy (Alpaca Paper Trading)

This repository is configured to run an automated **Options Wheel Strategy** using Alpaca's Paper Trading API.
It is currently tuned for **RIVN** and **F**, but the logic works for any symbol in your list.

## 🚀 Quick Start

We have created a one-click setup script to handle everything for you.

### 2. Run the Dashboard
To see your "Command Center" with P&L charts and active trades:
```powershell
.\.venv\Scripts\streamlit run dashboard.py
```

### 3. Run the Strategy
Open PowerShell in this folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup_and_run.ps1
```

This script will:
1.  **Check for Python**: It looks for your specific Python installation.
### 2. Configure API Keys
Copy the example file and fill in your keys:
1.  Copy `.env.example` to `.env`.
2.  Edit `.env` and paste your Alpaca API Key and Secret.
    *   (Get these from your Alpaca Dashboard).
3.  **Setup Environment**: Creates a virtual environment and installs dependencies.
4.  **Run Strategy**: Executes the wheel strategy algorithm.

---

## 📉 Strategy Overview

The "Wheel" is a systematic income strategy:

1.  **Sell Cash-Secured Puts**:
    *   The bot sells Put options on RIVN and F.
    *   **Goal**: Collect premium (cash) while waiting to buy the stock at a discount.
    *   **risk**: If the stock drops below the strike price, you are "assigned" and must buy the shares.

2.  **Sell Covered Calls** (if assigned):
    *   If you own the stock (from step 1), the bot sells Call options against it.
    *   **Goal**: Collect more premium while waiting for the stock to rise.
    *   **Exit**: If the stock rises above the strike price, your shares are sold (called away), and you return to Step 1.

## ⚙️ Configuration

### Symbols
The bot is currently trading only these symbols:
*   [config/symbol_list.txt](config/symbol_list.txt) contains:
    ```
    RIVN
    F
    ```

### Credentials
Your API keys are stored in [.env](.env).
*   **Mode**: Paper Trading (`IS_PAPER=true`)
*   **Keys**: Using your configured Paper Trading API keys.

---

## 🧠 Strategy Deep Dive

Curious why the bot picks a specific contract? Here is the exact logic it uses every time it runs:

### 1. The "Universe" of Options
First, it asks Alpaca for a list of Put options for the **Target Symbols** (defined in `config/symbol_list.txt`) that match these basic criteria:
*   **Expiration**: Between **0 and 21 days** (Short-term focus for faster decay/income).
*   **Strike Price**: Below the current stock price (Selling Puts).

### 2. Filtering (The Safety Checks)
It throws away any option that doesn't meet these strict safety and liquidity rules:
*   **Delta (Risk)**: Must be between **0.15 and 0.30**.
    *   *Translation*: It targets strikes with an ~85% chance of expiring worthless (you keep the cash). It avoids "risky" bets close to the stock price.
*   **Open Interest**: Must be **> 100**. Ensures there are other people trading this contract so you can get out if needed.
*   **Yield**: Annualized return must be **> 4%**. It won't pick pennies.

### 3. Scoring (Picking the Winner)
If multiple options pass the tests, how does it choose **one**? It calculates a "Score" for each:

$$ \text{Score} = (1 - \text{Delta}) \times \frac{250}{\text{DaysToExpiry} + 5} \times \frac{\text{Premium}}{\text{StrikePrice}} $$

**What this means:**
*   It prefers **High Safety** (Low Delta).
*   It prefers **Fast Turnaround** (Short time to expiry).
*   It prefers **High Premium** (More cash relative to the collateral).

It ranks all valid options by this score and executes the **#1 Best Option**.

---

## 🛡️ Advanced Safety Features (New!)

To protect your capital, this bot now includes professional-grade risk management logic.

### 1. Active Profit Taking 💰
*   **The Logic**: Why wait for the last penny? The bot automatically monitors your **open short positions**.
*   **Trigger**: If you have made **50% profit** (or your custom `PROFIT_TAKE_RATIO` setting).
*   **Action**: It executes a **Buy-to-Close** order immediately.
*   **Benefit**: Frees up your cash to enter new trades faster and eliminates the risk of a late-game reversal.

### 2. Defensive Rolling 🔄
*   **The Logic**: If a trade goes against you, the bot tries to "repair" it before you get assigned shares.
*   **Trigger**:
    *   **Time**: Less than **2 days** to expiration.
    *   **Price**: The stock price is **BELOW** your strike price (In-The-Money).
*   **Action**: It **Buys back** the losing Put and lets the strategy resell a *new* Put for a later date on the next scan ("Rolling out").
*   **Benefit**: Avoids forced assignment during a crash and collects more premium while waiting for the stock to recover.

### 3. Trend Filtering (SMA) 📈
*   **The Logic**: "The Trend is your Friend." The bot checks the long-term trend before entering.
*   **Trigger**: Calculates the **50-Day Simple Moving Average (SMA)** of the stock.
*   **Action**:
    *   **Price > SMA**: ✅ Safe to trade (Bullish/Neutral).
    *   **Price < SMA**: 🛑 **SKIP**. The stock is in a downtrend.
*   **Benefit**: Prevents selling Puts on stocks that are "falling knives" (crashing).

---
*Original README has been moved to `README_original.md`.*
