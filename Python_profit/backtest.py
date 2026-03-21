import pandas as pd
import numpy as np
import plotly.graph_objects as go
import streamlit as st
import random

st.set_page_config(page_title="BTC Quant Lab Pro", layout="wide")

# --- 1. FUNÇÕES DE SUPORTE E CARGA ---
def limpar_numeros(valor):
    if pd.isna(valor): return 0.0
    if isinstance(valor, str):
        valor = valor.strip().replace('.', '').replace(',', '.')
    try: return float(valor)
    except: return 0.0

@st.cache_data
def load_data():
    df = pd.read_csv(r"C:\Users\abreu\Downloads\Profit\BITFUT_F_0_15min.csv", sep=';', encoding='latin-1')
    df = df.rename(columns={
        'Data': 'Date', 'Hora': 'Time', 'Abertura': 'Open', 
        'Máximo': 'High', 'Mínimo': 'Low', 'Fechamento': 'Close', 'Volume': 'Volume'
    })
    # Une Data e Hora para quebrar os candles de 15min
    df['DateTime'] = pd.to_datetime(df['Date'].astype(str) + ' ' + df['Time'].astype(str), dayfirst=True)
    for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
        df[col] = df[col].apply(limpar_numeros)
    return df.sort_values('DateTime').reset_index(drop=True)

# --- 2. MOTOR DA ESTRATÉGIA ---
def run_strategy(df, f, s, t_risco, v_risco, vwap_respiro):
    df = df.copy()
    df['EMA_F'] = df['Close'].ewm(span=f, adjust=False).mean()
    df['EMA_S'] = df['Close'].ewm(span=s, adjust=False).mean()
    df['TP'] = (df['High'] + df['Low'] + df['Close']) / 3
    df['PV'] = df['TP'] * df['Volume']
    df['VWAP'] = df.groupby(df['DateTime'].dt.date)['PV'].transform(lambda x: x.cumsum()) / \
                 df.groupby(df['DateTime'].dt.date)['Volume'].transform(lambda x: x.cumsum())
    
    buffer = vwap_respiro / 100
    df['Signal'] = 0
    df.loc[(df['EMA_F'] > df['EMA_S']) & (df['Close'] > df['VWAP'] * (1 + buffer)), 'Signal'] = 1
    df.loc[(df['EMA_F'] < df['EMA_S']) & (df['Close'] < df['VWAP'] * (1 - buffer)), 'Signal'] = -1
    
    df['Trade_Result'], df['Trade_Value'] = "", 0.0
    
    for i in range(len(df)):
        if df['Signal'].iloc[i] != 0:
            entrada, lado = df['Close'].iloc[i], df['Signal'].iloc[i]
            # Cálculo de Alvo/Stop Dinâmico
            if t_risco == "Percentual (%)":
                alvo, stop = entrada * (1 + (v_risco/100) * lado), entrada * (1 - (v_risco/100) * lado)
                val_gain = v_risco
            else:
                alvo, stop = entrada + (v_risco * lado), entrada - (v_risco * lado)
                val_gain = v_risco # Representa pontos
            
            # Varredura de saída (limite 50 candles)
            for j in range(i + 1, min(i + 51, len(df))):
                low, high = df['Low'].iloc[j], df['High'].iloc[j]
                if (lado == 1 and high >= alvo) or (lado == -1 and low <= alvo):
                    df.at[df.index[i], 'Trade_Result'], df.at[df.index[i], 'Trade_Value'] = "GAIN", val_gain
                    break
                elif (lado == 1 and low <= stop) or (lado == -1 and high >= stop):
                    df.at[df.index[i], 'Trade_Result'], df.at[df.index[i], 'Trade_Value'] = "LOSS", -val_gain
                    break
    df['Equity_Curve'] = df['Trade_Value'].cumsum()
    return df

# --- 3. SIDEBAR E CONFIGURAÇÕES ---
st.sidebar.header("🗓️ Período e Filtros")
df_raw = load_data()
min_d, max_d = df_raw['DateTime'].min().date(), df_raw['DateTime'].max().date()
date_range = st.sidebar.date_input("Intervalo de Datas", value=(min_d, max_d))

st.sidebar.header("⚙️ Médias e VWAP")
ema_f_val = st.sidebar.number_input("EMA Rápida", 9)
ema_s_val = st.sidebar.number_input("EMA Lenta", 21)
respiro_val = st.sidebar.slider("Respiro VWAP (%)", 0.0, 0.5, 0.05)

st.sidebar.header("🎯 Gestão de Risco")
tipo_risco = st.sidebar.selectbox("Tipo de Alvo", ["Percentual (%)", "Pontos (Fixo)"])
v_risco = st.sidebar.number_input(f"Valor do Alvo", value=1.0 if "Perc" in tipo_risco else 500.0)

# Botão Otimizador
if st.sidebar.button("🔍 Otimizar Parâmetros"):
    with st.spinner('Testando combinações...'):
        results_opt = []
        for f_opt in [9, 12, 21]:
            for s_opt in [21, 34, 50]:
                tmp = run_strategy(df_raw, f_opt, s_opt, tipo_risco, v_risco, 0.05)
                results_opt.append({'f': f_opt, 's': s_opt, 'res': tmp['Equity_Curve'].iloc[-1]})
        best = max(results_opt, key=lambda x: x['res'])
        st.sidebar.success(f"Sugestão: EMA {best['f']} e {best['s']}")

# --- 4. EXECUÇÃO DO FILTRO ---
if len(date_range) == 2:
    mask = (df_raw['DateTime'].dt.date >= date_range[0]) & (df_raw['DateTime'].dt.date <= date_range[1])
    df_filtered = df_raw.loc[mask].copy()
else:
    df_filtered = df_raw.copy()

res = run_strategy(df_filtered, ema_f_val, ema_s_val, tipo_risco, v_risco, respiro_val)

# --- 5. PAINEL VISUAL (DASHBOARD) ---
st.title("📊 BTC Algo-Trading: Dashboard Profissional")

# Cards de Métricas
log = res[res['Trade_Result'] != ""]
total_trades = len(log)
win_rate = (log['Trade_Result'] == "GAIN").mean() if total_trades > 0 else 0
final_profit = res['Equity_Curve'].iloc[-1]
unidade = "%" if "Perc" in tipo_risco else "pts"

c1, c2, c3, c4 = st.columns(4)
c1.metric("Resultado Final", f"{final_profit:.2f} {unidade}")
c2.metric("Taxa de Acerto", f"{win_rate:.1%}")
c3.metric("Total de Trades", total_trades)
c4.metric("Expectativa/Trade", f"{(final_profit/total_trades if total_trades > 0 else 0):.2f}")

# Gráfico de Candles
fig = go.Figure()
fig.add_trace(go.Candlestick(x=res['DateTime'], open=res['Open'], high=res['High'], low=res['Low'], close=res['Close'], name='BTC'))
fig.add_trace(go.Scatter(x=res['DateTime'], y=res['EMA_F'], line=dict(color='orange', width=1), name='EMA Rápida'))
fig.add_trace(go.Scatter(x=res['DateTime'], y=res['EMA_S'], line=dict(color='yellow', width=1), name='EMA Lenta'))
fig.add_trace(go.Scatter(x=res['DateTime'], y=res['VWAP'], line=dict(color='cyan', dash='dot'), name='VWAP'))
# Sinais
fig.add_trace(go.Scatter(x=res[res['Signal']==1]['DateTime'], y=res[res['Signal']==1]['Low']*0.998, mode='markers', marker=dict(symbol='triangle-up', size=12, color='lime'), name='Compra'))
fig.add_trace(go.Scatter(x=res[res['Signal']==-1]['DateTime'], y=res[res['Signal']==-1]['High']*1.002, mode='markers', marker=dict(symbol='triangle-down', size=12, color='red'), name='Venda'))

fig.update_xaxes(type='date', tickformat="%d/%m %H:%M", rangeslider_visible=False)
fig.update_layout(height=500, template="plotly_dark", margin=dict(l=0, r=0, t=30, b=0))
st.plotly_chart(fig, use_container_width=True)

# Layout Inferior: Equity Curve e Monte Carlo
col_left, col_right = st.columns(2)

with col_left:
    st.subheader("📈 Curva de Patrimônio Real")
    fig_eq = go.Figure()
    fig_eq.add_trace(go.Scatter(x=res['DateTime'], y=res['Equity_Curve'], fill='tozeroy', line=dict(color='lime')))
    fig_eq.update_layout(height=300, template="plotly_dark")
    st.plotly_chart(fig_eq, use_container_width=True)

with col_right:
    st.subheader("🎲 Monte Carlo (100 Simulações)")
    trades_list = log['Trade_Value'].tolist()
    if trades_list:
        fig_mc = go.Figure()
        for _ in range(100):
            shuffled = random.sample(trades_list, len(trades_list))
            fig_mc.add_trace(go.Scatter(y=np.cumsum(shuffled), mode='lines', line=dict(width=1), opacity=0.2, showlegend=False))
        fig_mc.update_layout(height=300, template="plotly_dark")
        st.plotly_chart(fig_mc, use_container_width=True)

# Tabela e Exportação
st.subheader("📑 Diário de Trades Detalhado")
st.dataframe(log[['DateTime', 'Close', 'Trade_Result', 'Trade_Value']].style.applymap(
    lambda x: 'color: lime' if x == 'GAIN' else 'color: red', subset=['Trade_Result']), use_container_width=True)

st.download_button("📥 Exportar Relatório para CSV", log.to_csv().encode('utf-8'), "trades_btc.csv", "text/csv")