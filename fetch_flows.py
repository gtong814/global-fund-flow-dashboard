import json
from datetime import datetime, timezone, timedelta
import pandas as pd
import numpy as np
import yfinance as yf

# 設定香港時間
HKT = timezone(timedelta(hours=8))
now_str = datetime.now(HKT).strftime("%Y-%m-%d %H:%M HKT")

# 1. 定義跨資產核心 ETF 指標
ASSETS = {
    "SPY": {"name": "標普500 (美股核心)", "category": "股票"},
    "QQQ": {"name": "納斯達克100 (科技)", "category": "股票"},
    "EEM": {"name": "新興市場 ETF", "category": "股票"},
    "FXI": {"name": "中國大盤 ETF", "category": "股票"},
    "TLT": {"name": "20年+美國國債", "category": "債券"},
    "HYG": {"name": "高收益企業債", "category": "債券"},
    "BIL": {"name": "1-3月短債 (現金替代)", "category": "現金/貨幣"},
    "GLD": {"name": "SPDR 黃金 ETF", "category": "商品/避險"},
    "UUP": {"name": "美元指數 ETF", "category": "匯率"}
}

def calc_etf_flow_proxy(ticker):
    df = yf.download(ticker, period="3mo", progress=False)
    if df.empty or len(df) < 25:
        return None
    
    # 處理 yfinance 多層欄位
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    volume = df["Volume"]

    # 計算 Chaikin Money Flow (CMF 20日) 作為機構資金流向強度 (-1 到 +1)
    mf_multiplier = ((close - low) - (high - close)) / (high - low).replace(0, np.nan)
    mf_volume = mf_multiplier.fillna(0) * volume
    cmf_20 = mf_volume.rolling(20).sum() / volume.rolling(20).sum()

    # 計算 5 日與 20 日價格動能及成交額變化
    ret_5d = (close.iloc[-1] / close.iloc[-6] - 1) * 100
    ret_20d = (close.iloc[-1] / close.iloc[-21] - 1) * 100
    dollar_vol_avg5 = (close * volume).iloc[-5:].mean() / 1e8 # 億美元

    latest_cmf = round(float(cmf_20.iloc[-1]), 3)
    status = "強勢流入" if latest_cmf > 0.1 else ("溫和流入" if latest_cmf > 0 else ("溫和流出" if latest_cmf > -0.1 else "顯著流出"))

    return {
        "ticker": ticker,
        "name": ASSETS[ticker]["name"],
        "category": ASSETS[ticker]["category"],
        "price": round(float(close.iloc[-1]), 2),
        "ret_5d": round(float(ret_5d), 2),
        "ret_20d": round(float(ret_20d), 2),
        "dollar_vol_5d_B": round(float(dollar_vol_avg5), 2),
        "cmf_20": latest_cmf,
        "status": status
    }

# 2. 抓取 FRED 宏觀流動性指標 (免 API Key)
def fetch_fred_latest(series_id):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    try:
        df = pd.read_csv(url)
        df.columns = ["DATE", "VALUE"]
        df = df[df["VALUE"] != "."].dropna()
        df["VALUE"] = pd.to_numeric(df["VALUE"])
        latest = df.iloc[-1]
        prev = df.iloc[-6] if len(df) >= 6 else df.iloc[0]
        return {
            "date": latest["DATE"],
            "value": round(float(latest["VALUE"]), 2),
            "change_5d": round(float(latest["VALUE"] - prev["VALUE"]), 2)
        }
    except Exception as e:
        return {"date": "N/A", "value": 0, "change_5d": 0}

def main():
    etf_results = []
    for t in ASSETS:
        res = calc_etf_flow_proxy(t)
        if res:
            etf_results.append(res)

    macro_data = {
        "us_10y_yield": fetch_fred_latest("DGS10"),       # 10年期美債收益率 (%)
        "fed_rrp": fetch_fred_latest("RRPONTSYD"),        # 美聯儲隔夜逆回購 (十億美元)
        "usd_index": fetch_fred_latest("DTWEXBGS")        # 廣義美元指數
    }

    output = {
        "updated_at": now_str,
        "macro": macro_data,
        "etf_flows": etf_results
    }

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("Successfully updated data.json at", now_str)

if __name__ == "__main__":
    main()
