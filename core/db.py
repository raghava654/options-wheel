import sqlite3
import pandas as pd
from datetime import datetime
from pathlib import Path

DB_PATH = "trades.db"

class TradeDB:
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                symbol TEXT,
                action TEXT,
                qty INTEGER,
                price REAL,
                pnl REAL,
                strategy_type TEXT,
                notes TEXT
            )
        ''')
        conn.commit()
        conn.close()

    def log_trade(self, symbol, action, qty, price, pnl=0.0, strategy_type="WHEEL", notes=""):
        """
        Log a trade execution.
        timestamp: ISO format string
        """
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        timestamp = datetime.now().isoformat()
        
        c.execute('''
            INSERT INTO trades (timestamp, symbol, action, qty, price, pnl, strategy_type, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (timestamp, symbol, action, qty, price, pnl, strategy_type, notes))
        
        conn.commit()
        conn.close()
        print(f"[DB] Logged Trade: {action} {symbol} @ ${price} (PnL: ${pnl:.2f})")

    def get_trades(self):
        """Returns a pandas DataFrame of all trades"""
        conn = sqlite3.connect(self.db_path)
        try:
            df = pd.read_sql_query("SELECT * FROM trades ORDER BY timestamp DESC", conn)
            # Convert timestamp to datetime objects
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            return df
        except Exception as e:
            print(f"Error reading trades: {e}")
            return pd.DataFrame()
        finally:
            conn.close()

    def get_summary(self):
        """Get high level stats"""
        df = self.get_trades()
        if df.empty:
            return {"total_pnl": 0.0, "trades_count": 0, "win_rate": 0.0}
            
        total_pnl = df['pnl'].sum()
        trades_count = len(df)
        
        # Win rate (only count closing trades that have PnL != 0 or Action=BUY_CLOSE)
        closed_trades = df[df['pnl'] != 0]
        if not closed_trades.empty:
            wins = len(closed_trades[closed_trades['pnl'] > 0])
            win_rate = (wins / len(closed_trades)) * 100
        else:
            win_rate = 0.0
            
        return {
            "total_pnl": total_pnl,
            "trades_count": trades_count,
            "win_rate": win_rate
        }
