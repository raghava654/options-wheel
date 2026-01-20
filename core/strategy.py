from config.params import DELTA_MIN, DELTA_MAX, YIELD_MIN, YIELD_MAX, OPEN_INTEREST_MIN, SCORE_MIN, USE_SMA_FILTER, SMA_WINDOW
from alpaca.data.timeframe import TimeFrame
from datetime import datetime, timedelta
import numpy as np

def filter_underlying(client, symbols, buying_power_limit):
    """
    Filter underlying symbols based on buying power and optional technical trends (SMA).
    """
    # 1. Price check (Buying Power)
    resp = client.get_stock_latest_trade(symbols)
    filtered_symbols = [symbol for symbol in resp if 100*resp[symbol].price <= buying_power_limit]

    # 2. Technical Trend Check (Defensive)
    if USE_SMA_FILTER and filtered_symbols:
        trend_filtered = []
        # We need enough data for the SMA window
        start_date = datetime.now() - timedelta(days=SMA_WINDOW * 2) # Fetch extra buffer for weekends/holidays

        for symbol in filtered_symbols:
            try:
                bars = client.get_stock_bars(symbol, TimeFrame.Day, start_date)
                # bars is a BarSet. bars[symbol] gives List[Bar]
                data = bars[symbol]
                
                if len(data) < SMA_WINDOW:
                    # Not enough data? Skip or Allow? Safety says Skip.
                    print(f"Skipping {symbol}: Not enough history for SMA calculation.")
                    continue
                
                # Get closing prices
                closes = [b.close for b in data]
                
                # Calculate SMA
                # We want the MOST RECENT SMA value.
                # Take the last N closes.
                recent_closes = closes[-SMA_WINDOW:]
                sma = sum(recent_closes) / len(recent_closes)
                
                current_price = resp[symbol].price
                
                if current_price > sma:
                    trend_filtered.append(symbol)
                else:
                    print(f"Skipping {symbol}: Price ${current_price:.2f} < SMA{SMA_WINDOW} ${sma:.2f} (Downtrend detected)")
            except Exception as e:
                print(f"Error calculating SMA for {symbol}: {e}")
                # If error, maybe skip to be safe?
                continue
        
        filtered_symbols = trend_filtered

    return filtered_symbols

def filter_options(options, min_strike = 0):
    """
    Filter put options based on delta and open interest.
    """
    filtered_contracts = [contract for contract in options 
                          if contract.delta 
                          and abs(contract.delta) > DELTA_MIN 
                          and abs(contract.delta) < DELTA_MAX
                          and (contract.bid_price / contract.strike) * (365 / (contract.dte + 1)) > YIELD_MIN
                          and (contract.bid_price / contract.strike) * (365 / (contract.dte + 1)) < YIELD_MAX
                          and contract.oi 
                          and contract.oi > OPEN_INTEREST_MIN
                          and contract.strike >= min_strike]
    
    return filtered_contracts

def score_options(options):
    """
    Score options based on delta, days to expiration, and bid price.  
    The score is the annualized rate of return on selling the contract, discounted by the probability of assignment.
    """
    scores = [(1 - abs(p.delta)) * (250 / (p.dte + 5)) * (p.bid_price / p.strike) for p in options]
    return scores

def select_options(options, scores, n=None):
    """
    Select the top n options, keeping only the highest-scoring option per underlying symbol.
    """
    # Filter out low scores
    filtered = [(option, score) for option, score in zip(options, scores) if score > SCORE_MIN]

    # Pick the best option per underlying
    best_per_underlying = {}
    for option, score in filtered:
        underlying = option.underlying
        if (underlying not in best_per_underlying) or (score > best_per_underlying[underlying][1]):
            best_per_underlying[underlying] = (option, score)

    # Sort the best options by score
    sorted_best = sorted(best_per_underlying.values(), key=lambda x: x[1], reverse=True)

    # Return top n (or all if n not specified)
    return [option for option, _ in sorted_best[:n]] if n else [option for option, _ in sorted_best]
