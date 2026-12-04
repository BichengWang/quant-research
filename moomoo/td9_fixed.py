# Moomoo Algo Python; runtime APIs are supplied by Moomoo.
# Use the 1D trigger for this daily version. See the README for 1h and 1W.
class Strategy(StrategyBase):

    def initialize(self): # Initialize
        declare_strategy_type(AlgoStrategyType.SECURITY)
        self.trigger_symbols()
        self.custom_indicator()
        self.global_variables()

    def trigger_symbols(self):  # Define the trigger symbol
        self.trigger_symbol_1 = declare_trig_symbol(is_trade_symbol=True)

    def global_variables(self):  # Define the global variables
        pass

    def custom_indicator(self):  # 
        self.register_indicator('NINE', '''COUNTUP:=BARSLASTCOUNT(C>REF(C,4));\r\nNINEUPOTHER:=ISLASTBAR AND BETWEEN(COUNTUP, 5,8);\r\nNUMBERUP:=COUNTUP*( BACKSET((COUNTUP=9) > 0, 9)  OR BACKSET(NINEUPOTHER > 0, COUNTUP))\r\nDRAWNUMBER((NUMBERUP > 4 AND NUMBERUP < 9), H*1.005, NUMBERUP), COLORGREEN;\r\nDRAWTEXT(COUNTUP = 9, H*1.005, '🍅'), COLORGREEN;\r\nCOUNTDOWN:= BARSLASTCOUNT(C<REF(C,4));\r\nNINEDOWNOTHER:=ISLASTBAR AND BETWEEN(COUNTDOWN, 5,8);\r\nNUMBERDOWN:= COUNTDOWN*( BACKSET((COUNTDOWN =9) > 0, 9)  OR BACKSET(NINEDOWNOTHER > 0, COUNTDOWN))\r\nDRAWNUMBER((NUMBERDOWN > 6 AND NUMBERDOWN < 9), L*0.995, NUMBERDOWN), COLORRED;\r\nDRAWTEXT(COUNTDOWN = 9, L*0.995, '🤢'), COLORRED;''', [])

    def handle_data(self):
        # Backtest trigger: each regular-session daily bar open.
        # select=2 reads the last completed bar, not the bar just opening.
        symbol = self.trigger_symbol_1
        holding = position_holding_qty(symbol=symbol)
        if holding == 0:
            if is_nine_down_structure(symbol=symbol, bar_type=BarType.K_DAY, session_type=THType.RTH, select=2):
                place_market(symbol=symbol, qty=100, side=OrderSide.BUY, time_in_force=TimeInForce.DAY)
        elif holding > 0:
            if is_nine_up_structure(symbol=symbol, bar_type=BarType.K_DAY, session_type=THType.RTH, select=2):
                place_market(symbol=symbol, qty=holding, side=OrderSide.SELL, time_in_force=TimeInForce.DAY)
