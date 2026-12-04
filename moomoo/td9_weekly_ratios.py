# Moomoo Algo Python; runtime APIs are supplied by Moomoo.
# Match this weekly signal to the 1W trigger in Backtest Settings.
class Strategy(StrategyBase):

    def initialize(self): # Initialize
        declare_strategy_type(AlgoStrategyType.SECURITY)
        self.trigger_symbols()
        self.custom_indicator()
        self.global_variables()

    def trigger_symbols(self):  # Define the trigger symbol
        self.trigger_symbol_1 = declare_trig_symbol(is_trade_symbol=True)

    def global_variables(self):  # Define the global variables
        self.buy_percent = show_variable(100, GlobalType.INT)
        self.sell_percent = show_variable(10, GlobalType.INT)

    def custom_indicator(self):  # 
        self.register_indicator('NINE', '''COUNTUP:=BARSLASTCOUNT(C>REF(C,4));\r\nNINEUPOTHER:=ISLASTBAR AND BETWEEN(COUNTUP, 5,8);\r\nNUMBERUP:=COUNTUP*( BACKSET((COUNTUP=9) > 0, 9)  OR BACKSET(NINEUPOTHER > 0, COUNTUP))\r\nDRAWNUMBER((NUMBERUP > 4 AND NUMBERUP < 9), H*1.005, NUMBERUP), COLORGREEN;\r\nDRAWTEXT(COUNTUP = 9, H*1.005, '🍅'), COLORGREEN;\r\nCOUNTDOWN:= BARSLASTCOUNT(C<REF(C,4));\r\nNINEDOWNOTHER:=ISLASTBAR AND BETWEEN(COUNTDOWN, 5,8);\r\nNUMBERDOWN:= COUNTDOWN*( BACKSET((COUNTDOWN =9) > 0, 9)  OR BACKSET(NINEDOWNOTHER > 0, COUNTDOWN))\r\nDRAWNUMBER((NUMBERDOWN > 6 AND NUMBERDOWN < 9), L*0.995, NUMBERDOWN), COLORRED;\r\nDRAWTEXT(COUNTDOWN = 9, L*0.995, '🤢'), COLORRED;''', [])

    def handle_data(self):
        # Trigger at the open of a new weekly bar, using the last completed week.
        symbol = self.trigger_symbol_1
        if self.buy_percent > 0 and is_nine_down_structure(symbol=symbol, bar_type=BarType.K_WEEK, session_type=THType.RTH, select=2):
            price = current_price(symbol=symbol, price_type=THType.ALL)
            cash_qty = max_qty_to_buy_on_cash(symbol=symbol, order_type=OrdType.MKT, price=price, order_trade_session_type=TSType.RTH)
            qty = int(cash_qty * min(self.buy_percent, 100) / 100)
            if qty > 0:
                place_market(symbol=symbol, qty=qty, side=OrderSide.BUY, time_in_force=TimeInForce.DAY)
        elif self.sell_percent > 0 and is_nine_up_structure(symbol=symbol, bar_type=BarType.K_WEEK, session_type=THType.RTH, select=2):
            holding = position_holding_qty(symbol=symbol)
            if holding > 0:
                target = max(1, int(holding * min(self.sell_percent, 100) / 100))
                qty = min(target, int(max_qty_to_sell(symbol=symbol)))
                if qty > 0:
                    place_market(symbol=symbol, qty=qty, side=OrderSide.SELL, time_in_force=TimeInForce.DAY)
