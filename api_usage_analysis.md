# API Usage Analysis & System Flow

## 📊 API Call Volume Estimates
Alpaca Free Tier Limits: ~200 requests / minute.

### 1. The "Daily Driver" Scenario (2 Symbols, e.g., RIVN, F)
| Step | API Calls | Description |
| :--- | :--- | :--- |
| **Startup** | 2 | `get_account`, `get_positions` |
| **Price Check** | 1 | `get_stock_latest_trade([List])` (Batched) |
| **Trend Filter** | 2 | `get_stock_bars(Symbol)` x 2 (Loop) |
| **Option Scan** | 2 | `get_option_contracts(Symbol)` x 2 (Loop) |
| **Execution** | 2 | `submit_order` x 2 (Max) |
| **TOTAL** | **~9 Calls** | **✅ Safe** (Way below 200/min) |

### 2. The "Portfolio" Scenario (50 Symbols)
| Step | API Calls | Description |
| :--- | :--- | :--- |
| **Startup** | 2 | - |
| **Price Check** | 1 | Batched |
| **Trend Filter** | **50** | ⚠️ Loop: One call per symbol for SMA history |
| **Option Scan** | **50** | ⚠️ Loop: One call per symbol to get chain |
| **Execution** | 10 | Assuming 10 good trades found |
| **TOTAL** | **~113 Calls** | **⚠️ Caution** (approaching rate limit if fast connection) |

> **Optimization Tip**: If scaling to >50 symbols, we must refactor `get_stock_bars` to use batching (`symbol_or_symbols` list) similar to `get_stock_latest_trade`.

---

## 🧬 Sequence Diagrams

### 1. Fresh Entry Flow (Happy Path)
```mermaid
sequenceDiagram
    participant Scheduler as Run Script
    participant Strat as Strategy Logic
    participant API as Alpaca API

    Scheduler->>API: get_positions()
    API-->>Scheduler: [] (Empty)
    
    Scheduler->>Strat: filter_underlying([RIVN, F])
    Strat->>API: get_stock_latest_trade([RIVN, F])
    API-->>Strat: {RIVN: $12, F: $11}
    
    loop For Each Symbol
        Strat->>API: get_stock_bars(RIVN)
        API-->>Strat: 50 Days History
        Strat->>Strat: Calculate SMA (Check Price > SMA)
    end
    
    Strat-->>Scheduler: [RIVN, F] (passed)
    
    Scheduler->>Strat: sell_puts([RIVN, F])
    
    loop For Each Symbol
        Strat->>API: get_option_contracts(RIVN)
        API-->>Strat: [List of Puts]
        Strat->>Strat: Score & Select Best
        Strat->>API: submit_order(SELL 1 Put)
    end
```

### 2. Active Management (Profit Take)
```mermaid
sequenceDiagram
    participant Scheduler
    participant Logic as manage_positions
    participant API

    Scheduler->>API: get_positions()
    API-->>Scheduler: [Short Put RIVN]
    
    Scheduler->>Logic: check(RIVN Position)
    
    Logic->>Logic: Calc Profit %
    
    alt Profit > 50%
        Logic->>API: submit_order(BUY RIVN Put)
        API-->>Logic: Order Filled
        Logic-->>Scheduler: Position Closed
    else Profit < 50%
        Logic-->>Scheduler: Hold
    end
```

### 3. Defensive Rolling (The Save)
```mermaid
sequenceDiagram
    participant Scheduler
    participant Logic as manage_positions
    participant API
    
    Scheduler->>Logic: check(RIVN Position)
    Logic->>Logic: Check DTE (Is it < 2 Days?)
    
    alt Time to Roll
        Logic->>API: get_stock_latest_trade(RIVN)
        API-->>Logic: Price $9.00
        
        Logic->>Logic: Check ITM (Strike $10 > $9)
        
        alt In The Money (Danger)
             Logic->>API: submit_order(BUY TO CLOSE)
             Note right of Logic: "Roll" = Close now, let Strategy re-open later
        end
    end
```
