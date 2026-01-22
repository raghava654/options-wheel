# The max dollar risk allowed by the strategy.  
MAX_RISK = 10_000

# The range of allowed Delta (absolute value) when choosing puts or calls to sell.  
# The goal is to balance low assignment risk (lower Delta) with high premiums (higher Delta).
DELTA_MIN = 0.15 
DELTA_MAX = 0.30

# The range of allowed yield when choosing puts or calls to sell.
YIELD_MIN = 0.04
YIELD_MAX = 1.00

# The range of allowed days till expiry when choosing puts or calls to sell.
# The goal is to balance shorter expiry for consistent income generation with longer expiry for time value premium.
EXPIRATION_MIN = 0
EXPIRATION_MAX = 21

# Only trade contracts with at least this much open interest.
OPEN_INTEREST_MIN = 100

# The minimum score passed to core.strategy.select_options().
SCORE_MIN = 0.05

# Percentage of max profit to capture before closing (Buy-to-Close).
# 0.80 means we close when we have captured 50% of the premium (price dropped 50%).
PROFIT_TAKE_RATIO = 0.80

# Rolling Triggers
ROLL_WHEN_DTE_LESS_THAN = 2  # Roll when 2 days or less to expiration
ROLL_WHEN_ITM = True         # Only roll if In-The-Money (Price < Strike)

# Technical Filters
USE_SMA_FILTER = True        # If True, only sell Puts if Price > SMA 50 (Bullish trend)
SMA_WINDOW = 50              # Number of days for Simple Moving Average