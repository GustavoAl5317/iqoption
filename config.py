import os
from dotenv import load_dotenv

load_dotenv()

EMAIL = os.getenv("IQ_EMAIL")
PASSWORD = os.getenv("IQ_PASSWORD")
TIPO_CONTA = os.getenv("TIPO_CONTA", "PRACTICE")

_ativos_raw = os.getenv("ATIVOS", "EURUSD,EURUSD-OTC")
ATIVOS = [a.strip() for a in _ativos_raw.split(",") if a.strip()]

TIMEFRAME = int(os.getenv("TIMEFRAME", 300))
EXPIRACAO = int(os.getenv("EXPIRACAO", 5))
VALOR_BASE = float(os.getenv("VALOR_BASE", 10))
GESTAO_BANCA = os.getenv("GESTAO_BANCA", "soros").lower()
SOROS_NIVEIS = int(os.getenv("SOROS_NIVEIS", 2))
MARTINGALE_NIVEIS = int(os.getenv("MARTINGALE_NIVEIS", 3))
MARTINGALE_MULTI = float(os.getenv("MARTINGALE_MULTI", 2.2))
STOP_LOSS_PCT = float(os.getenv("STOP_LOSS_PCT", 0.10))
STOP_GAIN_PCT = float(os.getenv("STOP_GAIN_PCT", 0.20))
MAX_OPERACOES = int(os.getenv("MAX_OPERACOES", 10))
TIPO_OPCAO = os.getenv("TIPO_OPCAO", "digital")
PAYOUT_MINIMO = float(os.getenv("PAYOUT_MINIMO", 0.80))
ADX_MINIMO = float(os.getenv("ADX_MINIMO", 25))
FILTRO_SESSAO = os.getenv("FILTRO_SESSAO", "True").lower() == "true"
CONFIRMAR_VELA = os.getenv("CONFIRMAR_VELA", "False").lower() == "true"
# Excluir pares OTC (sinteticos da corretora) — opera so mercado real
EXCLUIR_OTC = os.getenv("EXCLUIR_OTC", "False").lower() == "true"

# Meta e stop por hora
META_HORA = float(os.getenv("META_HORA", 50.0))
STOP_HORA_PCT = float(os.getenv("STOP_HORA_PCT", 0.20))

CANDLES_QUANTIDADE = 150

# Indicadores — ajustados automaticamente por timeframe
if TIMEFRAME <= 60:       # M1
    RSI_PERIODO    = 7
    RSI_OVERSOLD   = 25
    RSI_OVERBOUGHT = 75
    BB_PERIODO     = 15
    BB_STD         = 2.0
    MACD_FAST      = 5
    MACD_SLOW      = 13
    MACD_SIGNAL    = 3
elif TIMEFRAME <= 300:    # M5
    RSI_PERIODO    = 14
    RSI_OVERSOLD   = 30
    RSI_OVERBOUGHT = 70
    BB_PERIODO     = 20
    BB_STD         = 2.0
    MACD_FAST      = 12
    MACD_SLOW      = 26
    MACD_SIGNAL    = 9
else:                     # M15+
    RSI_PERIODO    = 14
    RSI_OVERSOLD   = 30
    RSI_OVERBOUGHT = 70
    BB_PERIODO     = 20
    BB_STD         = 2.0
    MACD_FAST      = 12
    MACD_SLOW      = 26
    MACD_SIGNAL    = 9

ADX_PERIODO = 14

# ADX minimo para entrar — abaixo disso o mercado esta sem direcao
ADX_ENTRADA_MIN = float(os.getenv("ADX_ENTRADA_MIN", 20))
# A partir deste ADX aplica o filtro de direcao (nao opera contra a tendencia)
ADX_FILTRO_DIRECAO = float(os.getenv("ADX_FILTRO_DIRECAO", 25))
# A partir deste ADX ativa o modo "seguir tendencia": basta o MACD confirmar
# a direcao da tendencia para entrar (reversao nao se forma em tendencia forte)
ADX_TENDENCIA_FORTE = float(os.getenv("ADX_TENDENCIA_FORTE", 35))
