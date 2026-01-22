import unittest
from unittest.mock import MagicMock, patch
import datetime
from core.execution import manage_positions
from core.strategy import filter_underlying
from alpaca.trading.enums import AssetClass, PositionSide

class TestAdvancedFeatures(unittest.TestCase):

    def setUp(self):
        # Mock Client
        self.mock_client = MagicMock()
        self.mock_logger = MagicMock()
        
        # Base Position Mock
        self.mock_position = MagicMock()
        self.mock_position.asset_class = AssetClass.US_OPTION
        self.mock_position.side = PositionSide.SHORT
        self.mock_position.qty = "-1"
        self.mock_position.symbol = "RIVN230101P00010000" 
        self.mock_position.avg_entry_price = "1.00"
        
        # Global Default: Safe Stock Price (OTM)
        self.default_trade = MagicMock()
        self.default_trade.price = 1000.0
        self.mock_client.get_stock_latest_trade.return_value = {"RIVN": self.default_trade}

    @patch('core.execution.PROFIT_TAKE_RATIO', 0.50)
    def test_profit_taking(self):
        self.mock_position.current_price = "0.40" # 60% profit
        manage_positions(self.mock_client, [self.mock_position], self.mock_logger)
        self.mock_client.market_buy.assert_called_with(self.mock_position.symbol, qty=1)
        print("[PASS] Profit Taking Triggered")

    @patch('core.execution.PROFIT_TAKE_RATIO', 0.50)
    def test_profit_taking_hold(self):
        self.mock_position.current_price = "0.60" # 40% profit
        manage_positions(self.mock_client, [self.mock_position], self.mock_logger)
        self.mock_client.market_buy.assert_not_called()
        print("[PASS] Profit Taking Held")

    @patch('core.execution.get_today')
    def test_rolling_trigger(self, mock_get_today):
        # Setup Date: Jan 1 2026. 
        mock_get_today.return_value = datetime.date(2026, 1, 1)
        
        # Expiry: Jan 2 2026 (DTE=1)
        symbol = "RIVN260102P00010000" 
        self.mock_position.symbol = symbol
        self.mock_position.current_price = "2.00"
        
        # ITM Price check (Strike 10 > Stock 9)
        mock_trade = MagicMock()
        mock_trade.price = 9.00
        self.mock_client.get_stock_latest_trade.return_value = {"RIVN": mock_trade}
        
        manage_positions(self.mock_client, [self.mock_position], self.mock_logger)
        
        self.mock_client.market_buy.assert_called_with(symbol, qty=1)
        print("[PASS] Rolling Triggered")

    @patch('core.execution.get_today')
    def test_rolling_no_trigger_otm(self, mock_get_today):
        # Explicitly enforce rolling param for this test
        from config import params
        params.ROLL_WHEN_ITM = True
        
        mock_get_today.return_value = datetime.date(2026, 1, 1)
        
        symbol = "RIVN260102P00010000"
        self.mock_position.symbol = symbol
        self.mock_position.current_price = "0.80" # 20% Profit (No Take)
        
        # OTM from stock 11 > strike 10
        mock_trade = MagicMock()
        mock_trade.price = 11.00 
        # Using side_effect to ensure dict return
        self.mock_client.get_stock_latest_trade.side_effect = lambda x: {"RIVN": mock_trade}
        
        manage_positions(self.mock_client, [self.mock_position], self.mock_logger)
        
        self.mock_client.market_buy.assert_not_called()
        print("[PASS] Rolling OTM Held")

    @patch('core.strategy.USE_SMA_FILTER', True)
    def test_sma_filter_pass(self):
        symbol = "RIVN"
        mock_trade = MagicMock()
        mock_trade.price = 12.00
        self.mock_client.get_stock_latest_trade.return_value = {symbol: mock_trade}
        mock_bar = MagicMock()
        mock_bar.close = 10.00
        self.mock_client.get_stock_bars.return_value = {symbol: [mock_bar] * 50}
        
        result = filter_underlying(self.mock_client, [symbol], 100000)
        self.assertIn(symbol, result)
        print("[PASS] SMA Filter Pass")

    @patch('core.strategy.USE_SMA_FILTER', True)
    def test_sma_filter_block(self):
        symbol = "RIVN"
        mock_trade = MagicMock()
        mock_trade.price = 8.00
        self.mock_client.get_stock_latest_trade.return_value = {symbol: mock_trade}
        mock_bar = MagicMock()
        mock_bar.close = 10.00
        self.mock_client.get_stock_bars.return_value = {symbol: [mock_bar] * 50}
        
        result = filter_underlying(self.mock_client, [symbol], 100000)
        self.assertNotIn(symbol, result)
        print("[PASS] SMA Filter Block")

if __name__ == '__main__':
    unittest.main()
